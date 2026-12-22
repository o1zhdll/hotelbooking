"""
Паттерн: FACADE (структурный).

BookingFacade даёт API-слою простой интерфейс вида «создать бронь» или
«оплатить» и прячет за ним взаимодействие подсистем: фабрику номеров,
билдер, подбор номера, цепочку валидации, стратегии цен, декораторы услуг,
платёжные адаптеры, State и шину событий. Контроллеры вызывают один метод
фасада и ничего не знают о внутреннем устройстве.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from app.core.config import Settings
from app.core.exceptions import InvalidTransitionError, PaymentError, ValidationError
from app.core.ids import require_id
from app.domain.access_code import generate_code, hash_code
from app.domain.allocation import BestFitAllocation, RoomAllocationStrategy
from app.domain.booking import Booking, Guest
from app.domain.booking_builder import BookingBuilder
from app.domain.booking_states import BookingStatus
from app.domain.inventory import HOTEL_CATEGORIES, room_numbers
from app.domain.room import Room, RoomType
from app.domain.room_factory import get_room_creator
from app.domain.stay import StayType
from app.events.event_bus import DomainEvent, EventBus, EventType
from app.payments.adapters import get_payment_gateway
from app.payments.gateway import PaymentRequest, RefundRequest
from app.pricing.extras import PriceComponent, StayPrice, apply_extras
from app.pricing.strategies import get_pricing_strategy, money
from app.repositories.base import BookingRepository, RoomRepository
from app.validation.chain import BookingRequestContext, Validator, build_validation_chain


@dataclass(frozen=True)
class BookingDraft:
    room_type: RoomType
    guest: Guest
    check_in: date
    check_out: date
    stay_type: StayType = StayType.NIGHT
    guests_count: int = 1
    extras: tuple[str, ...] = ()
    pricing_strategy: str = "standard"
    client_ip: str | None = None


@dataclass(frozen=True)
class Quote:
    total: Decimal
    currency: str
    breakdown: list[str]


@dataclass(frozen=True)
class CategoryInfo:
    room_type: RoomType
    title: str
    capacity: int
    amenities: tuple[str, ...]
    night_rate: Decimal
    day_rate: Decimal
    total_rooms: int


@dataclass(frozen=True)
class CategoryOccupancy:
    room_type: RoomType
    title: str
    total: int
    occupied: int

    @property
    def free(self) -> int:
        return self.total - self.occupied


@dataclass(frozen=True)
class Occupancy:
    check_in: date
    check_out: date
    categories: list[CategoryOccupancy]

    @property
    def total(self) -> int:
        return sum(c.total for c in self.categories)

    @property
    def occupied(self) -> int:
        return sum(c.occupied for c in self.categories)

    @property
    def free(self) -> int:
        return self.total - self.occupied


class BookingFacade:
    def __init__(
        self,
        rooms: RoomRepository,
        bookings: BookingRepository,
        events: EventBus,
        today: Callable[[], date] = date.today,
        validator: Validator | None = None,
        allocation: RoomAllocationStrategy | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._rooms = rooms
        self._bookings = bookings
        self._events = events
        self._today = today
        self._validator = validator or build_validation_chain(bookings)
        self._allocation = allocation or BestFitAllocation()
        self._now = now
        settings = Settings()
        self._currency = settings.currency
        self.payment_timeout = timedelta(minutes=settings.payment_timeout_minutes)

    # ---------- Неоплаченные брони ----------
    def expire_stale(self) -> int:
        """
        Отменяет брони, не оплаченные за payment_timeout (30 минут), и освобождает номера.
        Вызывается в начале каждой операции, поэтому отдельный фоновый процесс не нужен:
        устаревшая бронь «истекает» при первом же обращении к системе.
        """
        deadline = self._now() - self.payment_timeout
        stale = [
            b
            for b in self._bookings.all()
            if b.status is BookingStatus.PENDING and b.created_at is not None and b.created_at <= deadline
        ]
        if not stale:
            return 0
        expired = []
        with self._bookings.atomic():
            for candidate in stale:
                booking = self._bookings.get(require_id(candidate.id))
                if booking.status is BookingStatus.PENDING:  # могли оплатить параллельно
                    booking.expire()
                    self._bookings.update(booking)
                    expired.append(booking)
        for booking in expired:
            self._publish(EventType.BOOKING_EXPIRED, booking)
        return len(expired)

    def payment_deadline(self, booking: Booking) -> datetime | None:
        return booking.payment_deadline(self.payment_timeout)

    # ---------- Номерной фонд ----------
    def seed_inventory(self) -> int:
        """Заполняет пустую базу 60 номерами отеля. Возвращает число созданных номеров."""
        # Одной транзакцией: если запуск прервут, база не останется с частью номеров
        with self._bookings.atomic():
            if self._rooms.all():
                return 0
            created = 0
            for category in HOTEL_CATEGORIES:
                for number in room_numbers(category):
                    self.add_room(category.room_type, number, category.nightly_rate)
                    created += 1
            return created

    def add_room(self, room_type: RoomType, number: str, base_rate: Decimal) -> Room:
        room = get_room_creator(room_type).register(number, base_rate)
        if self._rooms.exists_number(room.number):
            raise ValidationError(f"Room {room.number} already exists")
        return self._rooms.add(room)

    def list_rooms(self) -> list[Room]:
        return self._rooms.all()

    def get_room(self, room_id: int) -> Room:
        return self._rooms.get(room_id)

    def categories(self) -> list[CategoryInfo]:
        by_type = self._rooms_by_type()
        day_multiplier = StayType.DAY.multiplier()
        result = []
        for room_type, rooms in by_type.items():
            sample = rooms[0]
            result.append(
                CategoryInfo(
                    room_type=room_type,
                    title=sample.title,
                    capacity=sample.capacity,
                    amenities=sample.amenities,
                    night_rate=sample.base_rate,
                    day_rate=money(sample.base_rate * day_multiplier),
                    total_rooms=len(rooms),
                )
            )
        return result

    def occupancy(self, check_in: date | None = None, check_out: date | None = None) -> Occupancy:
        """Сколько номеров каждой категории занято на даты. Без дат — на сегодняшнюю ночь."""
        self.expire_stale()
        check_in = check_in or self._today()
        if check_out is None and check_in == date.max:
            raise ValidationError("Check-in date is too far in the future")
        check_out = check_out or check_in + timedelta(days=1)
        if check_out <= check_in:
            raise ValidationError("Check-out must be after check-in")

        bookings = self._bookings_by_room()
        categories = []
        for room_type, rooms in self._rooms_by_type().items():
            occupied = len(
                [
                    room
                    for room in rooms
                    if any(
                        b.blocks_room and b.overlaps(check_in, check_out)
                        for b in bookings.get(require_id(room.id), [])
                    )
                ]
            )
            categories.append(
                CategoryOccupancy(
                    room_type=room_type, title=rooms[0].title, total=len(rooms), occupied=occupied
                )
            )
        return Occupancy(check_in=check_in, check_out=check_out, categories=categories)

    # ---------- Расчёт цены ----------
    def quote(self, draft: BookingDraft) -> Quote:
        self.expire_stale()
        booking = self._build(draft)
        room = self._allocate(booking)
        self._validator.validate(BookingRequestContext(booking, room, self._today()))
        price = self._price(booking, room)
        return Quote(total=price.total(), currency=self._currency, breakdown=price.breakdown())

    # ---------- Жизненный цикл брони ----------
    def create_booking(self, draft: BookingDraft) -> Booking:
        """Создаёт бронь. Секретный код возвращается один раз в booking.issued_access_code."""
        self.expire_stale()
        booking = self._build(draft)
        code = generate_code()
        booking.access_code_hash = hash_code(code)
        booking.created_at = self._now()
        booking.client_ip = draft.client_ip

        # Подбор номера, проверка и запись — одна атомарная операция:
        # параллельный запрос дождётся окончания и увидит этот номер занятым.
        with self._bookings.atomic():
            room = self._allocate(booking)
            booking.assign_room(require_id(room.id), room.number)
            self._validator.validate(BookingRequestContext(booking, room, self._today()))
            price = self._price(booking, room)
            booking.total_price = price.total()
            booking.price_breakdown = tuple(price.breakdown())
            self._bookings.add(booking)

        booking.issued_access_code = code
        self._publish(EventType.BOOKING_CREATED, booking)
        return booking

    def pay(self, booking_id: int, provider: str) -> Booking:
        try:
            gateway = get_payment_gateway(provider)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        self.expire_stale()  # просроченную бронь оплатить уже нельзя
        # Атомарно, чтобы одну бронь нельзя было оплатить дважды параллельными запросами
        with self._bookings.atomic():
            booking = self._bookings.get(booking_id)
            booking.ensure_payable()  # State: InvalidTransitionError, если бронь не PENDING
            result = gateway.pay(
                PaymentRequest(
                    booking_id=require_id(booking.id),
                    amount=booking.total_price,
                    currency=self._currency,
                    payer_email=booking.guest.email,
                    payer_phone=booking.guest.phone,
                )
            )
            if not result.success:
                raise PaymentError(result.error or "Payment failed")
            booking.payment_reference = result.reference
            booking.payment_provider = provider
            booking.confirm()
            self._bookings.update(booking)

        self._publish(EventType.BOOKING_CONFIRMED, booking)
        return booking

    def check_in(self, booking_id: int) -> Booking:
        self.expire_stale()
        with self._bookings.atomic():
            booking = self._bookings.get(booking_id)
            if booking.status is BookingStatus.CONFIRMED:
                self._ensure_check_in_date(booking)
                self._ensure_room_vacated(booking)
            booking.start_stay()
            self._bookings.update(booking)
        self._publish(EventType.GUEST_CHECKED_IN, booking)
        return booking

    def check_out(self, booking_id: int) -> Booking:
        self.expire_stale()
        with self._bookings.atomic():
            booking = self._bookings.get(booking_id)
            booking.finish_stay()
            self._bookings.update(booking)
        self._publish(EventType.GUEST_CHECKED_OUT, booking)
        return booking

    def cancel(self, booking_id: int) -> Booking:
        """Отмена. Если бронь оплачена и день заезда ещё не прошёл, деньги возвращаются полностью."""
        self.expire_stale()
        with self._bookings.atomic():
            booking = self._bookings.get(booking_id)
            # Сначала возврат: если провайдер откажет, бронь останется действующей
            if booking.refund_due(self._today()):
                booking.refund_reference = self._refund(booking)
            booking.cancel()
            self._bookings.update(booking)
        self._publish(EventType.BOOKING_CANCELLED, booking)
        if booking.refund_reference:
            self._publish(EventType.BOOKING_REFUNDED, booking)
        return booking

    def get_booking(self, booking_id: int) -> Booking:
        self.expire_stale()
        return self._bookings.get(booking_id)

    def list_bookings(self) -> list[Booking]:
        self.expire_stale()
        return self._bookings.all()

    # ---------- Внутренние шаги ----------
    @staticmethod
    def _refund(booking: Booking) -> str:
        """Возвращает деньги через того же провайдера, которым платили (Adapter)."""
        if not booking.payment_provider or not booking.payment_reference:
            raise PaymentError("Cannot refund: the payment provider of this booking is unknown")
        result = get_payment_gateway(booking.payment_provider).refund(
            RefundRequest(payment_reference=booking.payment_reference, amount=booking.total_price)
        )
        if not result.success or not result.reference:
            raise PaymentError(result.error or "Refund failed")
        return result.reference

    def _ensure_check_in_date(self, booking: Booking) -> None:
        """Заселить можно с даты заезда и до даты выезда."""
        today = self._today()
        if today < booking.check_in:
            raise ValidationError(f"Check-in is possible from {booking.check_in.isoformat()}")
        if today >= booking.check_out:
            raise ValidationError("The stay dates have already passed")

    def _ensure_room_vacated(self, booking: Booking) -> None:
        """Прошлый гость мог задержаться: пока его не выселили, в номер никого не заселяем."""
        for other in self._bookings.for_room(require_id(booking.room_id)):
            if other.id != booking.id and other.status is BookingStatus.CHECKED_IN:
                raise InvalidTransitionError(
                    f"Room {booking.room_number} is still occupied: check out booking #{other.id} first"
                )

    @staticmethod
    def _build(draft: BookingDraft) -> Booking:
        builder = (
            BookingBuilder()
            .in_category(draft.room_type)
            .with_stay_type(draft.stay_type)
            .for_guest(draft.guest)
            .stay(draft.check_in, draft.check_out)
            .with_guests(draft.guests_count)
            .with_pricing(draft.pricing_strategy)
        )
        for extra in draft.extras:
            builder.add_extra(extra)
        return builder.build()

    def _allocate(self, booking: Booking) -> Room:
        """Подбирает свободный номер нужной категории (Strategy)."""
        if booking.check_out <= booking.check_in:
            raise ValidationError("Check-out must be after check-in")
        rooms = self._rooms_by_type().get(booking.room_type, [])
        room = self._allocation.choose(rooms, self._bookings_by_room(), booking.check_in, booking.check_out)
        if room is None:
            title = rooms[0].title if rooms else booking.room_type.value
            raise ValidationError(f"No {title} rooms available for these dates")
        return room

    @staticmethod
    def _price(booking: Booking, room: Room) -> PriceComponent:
        try:
            strategy = get_pricing_strategy(booking.pricing_strategy)
            rate = room.base_rate * booking.stay_type.multiplier()
            stay = StayPrice(
                amount=strategy.calculate(rate, booking.check_in, booking.check_out),
                nights=booking.nights,
                strategy_name=strategy.name,
                unit=booking.stay_type.value,
            )
            return apply_extras(stay, booking.extras, booking.nights, booking.guests_count)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def _rooms_by_type(self) -> dict[RoomType, list[Room]]:
        grouped: dict[RoomType, list[Room]] = {t: [] for t in RoomType}
        for room in self._rooms.all():
            grouped[room.room_type].append(room)
        return {t: sorted(rooms, key=lambda r: r.number) for t, rooms in grouped.items() if rooms}

    def _bookings_by_room(self) -> dict[int, list[Booking]]:
        grouped: dict[int, list[Booking]] = defaultdict(list)
        for booking in self._bookings.all():
            if booking.room_id is not None:
                grouped[booking.room_id].append(booking)
        return grouped

    def _publish(self, event_type: EventType, booking: Booking) -> None:
        self._events.publish(
            DomainEvent(
                type=event_type,
                booking_id=require_id(booking.id),
                payload={
                    "email": booking.guest.email,
                    "phone": booking.guest.phone,
                    "room": booking.room_number if booking.room_revealed else None,
                },
            )
        )
