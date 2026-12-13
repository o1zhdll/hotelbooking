"""Сущность брони. Её статус управляется паттерном State (booking_states.py)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.domain.booking_states import BookingState, BookingStatus, PendingState


@dataclass
class Guest:
    full_name: str
    email: str
    phone: str


@dataclass
class Booking:
    room_id: int
    guest: Guest
    check_in: date
    check_out: date
    guests_count: int
    extras: tuple[str, ...] = ()
    pricing_strategy: str = "dynamic"
    total_price: Decimal = Decimal("0")
    price_breakdown: tuple[str, ...] = ()
    payment_reference: str | None = None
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

    def transition_to(self, state: BookingState) -> None:
        self._state = state
