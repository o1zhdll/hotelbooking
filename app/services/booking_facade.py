"""
Паттерн: FACADE (структурный).

BookingFacade даёт API-слою простой интерфейс вида «создать бронь» или
«оплатить» и прячет за ним взаимодействие подсистем: фабрику номеров,
билдер, цепочку валидации, стратегии цен, декораторы услуг, платёжные
адаптеры, State и шину событий. Контроллеры вызывают один метод фасада
и ничего не знают о внутреннем устройстве.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.core.config import Settings
from app.core.exceptions import PaymentError, ValidationError
from app.domain.booking import Booking, Guest
from app.domain.booking_builder import BookingBuilder
from app.domain.room import Room, RoomType
from app.domain.room_factory import get_room_creator
from app.events.event_bus import DomainEvent, EventBus, EventType
from app.payments.adapters import get_payment_gateway
from app.payments.gateway import PaymentRequest
from app.pricing.extras import PriceComponent, StayPrice, apply_extras
from app.pricing.strategies import get_pricing_strategy
from app.repositories.base import BookingRepository, RoomRepository
from app.validation.chain import BookingRequestContext, Validator, build_validation_chain


@dataclass(frozen=True)
class BookingDraft:
    room_id: int
    guest: Guest
    check_in: date
    check_out: date
    guests_count: int = 1
    extras: tuple[str, ...] = ()
    pricing_strategy: str = "dynamic"


@dataclass(frozen=True)
class Quote:
    total: Decimal
    currency: str
    breakdown: list[str]


class BookingFacade:
    def __init__(
        self,
        rooms: RoomRepository,
        bookings: BookingRepository,
        events: EventBus,
        today: Callable[[], date] = date.today,
        validator: Validator | None = None,
    ) -> None:
        self._rooms = rooms
        self._bookings = bookings
        self._events = events
        self._today = today
        self._validator = validator or build_validation_chain(bookings)
        self._currency = Settings().currency

    # ---------- Номера ----------
    def add_room(self, room_type: RoomType, number: str, base_rate: Decimal) -> Room:
        room = get_room_creator(room_type).register(number, base_rate)
        if self._rooms.exists_number(room.number):
            raise ValidationError(f"Room {room.number} already exists")
        return self._rooms.add(room)

    def list_rooms(self) -> list[Room]:
        return self._rooms.list()

    def get_room(self, room_id: int) -> Room:
        return self._rooms.get(room_id)

    def find_available(self, check_in: date, check_out: date, guests: int = 1) -> list[Room]:
        if check_out <= check_in:
            raise ValidationError("Check-out must be after check-in")
        return [
            room
            for room in self._rooms.list()
            if room.capacity >= guests and self._is_free(room, check_in, check_out)
        ]

    # ---------- Расчёт цены ----------
    def quote(self, draft: BookingDraft) -> Quote:
        booking = self._build(draft)
        room = self._rooms.get(booking.room_id)
        self._validator.validate(BookingRequestContext(booking, room, self._today()))
        price = self._price(booking, room)
        return Quote(total=price.total(), currency=self._currency, breakdown=price.breakdown())

    # ---------- Жизненный цикл брони ----------
    def create_booking(self, draft: BookingDraft) -> Booking:
        booking = self._build(draft)
        room = self._rooms.get(booking.room_id)

        # Проверка свободности и запись — одна атомарная операция:
        # параллельный запрос на тот же номер дождётся окончания и увидит эту бронь.
        with self._bookings.atomic():
            self._validator.validate(BookingRequestContext(booking, room, self._today()))
            price = self._price(booking, room)
            booking.total_price = price.total()
            booking.price_breakdown = tuple(price.breakdown())
            self._bookings.add(booking)

        self._publish(EventType.BOOKING_CREATED, booking)
        return booking

    def pay(self, booking_id: int, provider: str) -> Booking:
        try:
            gateway = get_payment_gateway(provider)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        # Атомарно, чтобы одну бронь нельзя было оплатить дважды параллельными запросами
        with self._bookings.atomic():
            booking = self._bookings.get(booking_id)
            booking.ensure_payable()  # State: InvalidTransitionError, если бронь не PENDING
            result = gateway.pay(
                PaymentRequest(
                    booking_id=booking.id,
                    amount=booking.total_price,
                    currency=self._currency,
                    payer_email=booking.guest.email,
                    payer_phone=booking.guest.phone,
                )
            )
            if not result.success:
                raise PaymentError(result.error or "Payment failed")
            booking.payment_reference = result.reference
            booking.confirm()
            self._bookings.update(booking)

        self._publish(EventType.BOOKING_CONFIRMED, booking)
        return booking

    def check_in(self, booking_id: int) -> Booking:
        with self._bookings.atomic():
            booking = self._bookings.get(booking_id)
            booking.start_stay()
            self._bookings.update(booking)
        self._publish(EventType.GUEST_CHECKED_IN, booking)
        return booking

    def check_out(self, booking_id: int) -> Booking:
        with self._bookings.atomic():
            booking = self._bookings.get(booking_id)
            booking.finish_stay()
            self._bookings.update(booking)
        self._publish(EventType.GUEST_CHECKED_OUT, booking)
        return booking

    def cancel(self, booking_id: int) -> Booking:
        with self._bookings.atomic():
            booking = self._bookings.get(booking_id)
            booking.cancel()
            self._bookings.update(booking)
        self._publish(EventType.BOOKING_CANCELLED, booking)
        return booking

    def get_booking(self, booking_id: int) -> Booking:
        return self._bookings.get(booking_id)

    def list_bookings(self) -> list[Booking]:
        return self._bookings.list()

    # ---------- Внутренние шаги ----------
    @staticmethod
    def _build(draft: BookingDraft) -> Booking:
        builder = (
            BookingBuilder()
            .for_room(draft.room_id)
            .for_guest(draft.guest)
            .stay(draft.check_in, draft.check_out)
            .with_guests(draft.guests_count)
            .with_pricing(draft.pricing_strategy)
        )
        for extra in draft.extras:
            builder.add_extra(extra)
        return builder.build()

    @staticmethod
    def _price(booking: Booking, room: Room) -> PriceComponent:
        try:
            strategy = get_pricing_strategy(booking.pricing_strategy)
            stay = StayPrice(
                amount=strategy.calculate(room.base_rate, booking.check_in, booking.check_out),
                nights=booking.nights,
                strategy_name=strategy.name,
            )
            return apply_extras(stay, booking.extras, booking.nights, booking.guests_count)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def _is_free(self, room: Room, check_in: date, check_out: date) -> bool:
        return not any(
            b.blocks_room and b.overlaps(check_in, check_out) for b in self._bookings.for_room(room.id)
        )

    def _publish(self, event_type: EventType, booking: Booking) -> None:
        self._events.publish(
            DomainEvent(
                type=event_type,
                booking_id=booking.id,
                payload={"email": booking.guest.email, "phone": booking.guest.phone},
            )
        )
