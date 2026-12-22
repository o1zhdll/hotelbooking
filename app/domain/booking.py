"""Сущность брони. Её статус управляется паттерном State (booking_states.py)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from app.domain.booking_states import BookingState, BookingStatus, PendingState
from app.domain.room import RoomType
from app.domain.stay import StayType


@dataclass
class Guest:
    full_name: str
    email: str
    phone: str


@dataclass
class Booking:
    room_type: RoomType
    guest: Guest
    check_in: date
    check_out: date
    guests_count: int
    stay_type: StayType = StayType.NIGHT
    # Конкретный номер подбирает система при создании брони; гостю он показывается после оплаты
    room_id: int | None = None
    room_number: str | None = None
    extras: tuple[str, ...] = ()
    pricing_strategy: str = "standard"
    total_price: Decimal = Decimal("0")
    price_breakdown: tuple[str, ...] = ()
    payment_reference: str | None = None
    payment_provider: str | None = None  # через кого платили: через него же и возвращаем
    refund_reference: str | None = None
    client_ip: str | None = None  # кто создал бронь: для лимита неоплаченных, наружу не отдаём
    created_at: datetime | None = None
    # Хэш секретного кода брони (сам код знает только гость)
    access_code_hash: str = ""
    # Сам код: заполняется только в момент создания, чтобы показать гостю один раз. В базу не пишется
    issued_access_code: str | None = field(default=None, repr=False, compare=False)
    id: int | None = None
    _state: BookingState = field(default_factory=PendingState, repr=False)

    @property
    def nights(self) -> int:
        return (self.check_out - self.check_in).days

    @property
    def status(self) -> BookingStatus:
        return self._state.status

    @property
    def blocks_room(self) -> bool:
        return self._state.blocks_room

    @property
    def room_revealed(self) -> bool:
        """Номер комнаты сообщаем гостю только после оплаты."""
        return self.status in (BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN, BookingStatus.COMPLETED)

    def refund_due(self, today: date) -> bool:
        """Полный возврат положен, если оплаченную бронь отменяют не позже дня заезда."""
        return self._state.refundable and self.payment_reference is not None and today <= self.check_in

    def assign_room(self, room_id: int, room_number: str) -> None:
        self.room_id = room_id
        self.room_number = room_number

    def overlaps(self, check_in: date, check_out: date) -> bool:
        return self.check_in < check_out and check_in < self.check_out

    # Делегирование текущему состоянию
    def ensure_payable(self) -> None:
        self._state.ensure_payable()

    def confirm(self) -> None:
        self._state.confirm(self)

    def start_stay(self) -> None:
        self._state.check_in(self)

    def finish_stay(self) -> None:
        self._state.check_out(self)

    def cancel(self) -> None:
        self._state.cancel(self)

    def expire(self) -> None:
        self._state.expire(self)

    def payment_deadline(self, timeout: timedelta) -> datetime | None:
        """До какого момента нужно оплатить. Только для неоплаченных броней."""
        if self.status is not BookingStatus.PENDING or self.created_at is None:
            return None
        return self.created_at + timeout

    def transition_to(self, state: BookingState) -> None:
        self._state = state
