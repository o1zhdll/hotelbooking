"""
Паттерн: STATE (поведенческий).

Поведение брони зависит от её статуса. Вместо if/elif по строке status
каждое состояние — отдельный класс, который сам знает, какие переходы
допустимы. Booking делегирует вызовы текущему объекту-состоянию.

    PENDING --pay--> CONFIRMED --check_in--> CHECKED_IN --check_out--> COMPLETED
       |   |             |
       |   +-----cancel--+--> CANCELLED
       |
       +--(не оплачена за 30 минут)--> EXPIRED
"""

from __future__ import annotations

from abc import ABC
from enum import StrEnum
from typing import TYPE_CHECKING

from app.core.exceptions import InvalidTransitionError

if TYPE_CHECKING:
    from app.domain.booking import Booking


class BookingStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class BookingState(ABC):
    status: BookingStatus

    def ensure_payable(self) -> None:
        self._reject("pay for")

    def confirm(self, booking: Booking) -> None:
        self._reject("confirm")

    def check_in(self, booking: Booking) -> None:
        self._reject("check in")

    def check_out(self, booking: Booking) -> None:
        self._reject("check out")

    def cancel(self, booking: Booking) -> None:
        self._reject("cancel")

    def expire(self, booking: Booking) -> None:
        self._reject("expire")

    @property
    def blocks_room(self) -> bool:
        """Занимает ли бронь номер на свои даты."""
        return True

    @property
    def refundable(self) -> bool:
        """Нужно ли при отмене возвращать деньги (бронь оплачена, но гость ещё не заселён)."""
        return False

    def _reject(self, action: str) -> None:
        raise InvalidTransitionError(f"Cannot {action} a booking in status '{self.status.value}'")


class PendingState(BookingState):
    status = BookingStatus.PENDING

    def ensure_payable(self) -> None:
        return None

    def confirm(self, booking: Booking) -> None:
        booking.transition_to(ConfirmedState())

    def cancel(self, booking: Booking) -> None:
        booking.transition_to(CancelledState())

    def expire(self, booking: Booking) -> None:
        booking.transition_to(ExpiredState())


class ConfirmedState(BookingState):
    status = BookingStatus.CONFIRMED

    @property
    def refundable(self) -> bool:
        return True

    def check_in(self, booking: Booking) -> None:
        booking.transition_to(CheckedInState())

    def cancel(self, booking: Booking) -> None:
        booking.transition_to(CancelledState())


class CheckedInState(BookingState):
    status = BookingStatus.CHECKED_IN

    def check_out(self, booking: Booking) -> None:
        booking.transition_to(CompletedState())


class CompletedState(BookingState):
    status = BookingStatus.COMPLETED

    @property
    def blocks_room(self) -> bool:
        return False


class CancelledState(BookingState):
    status = BookingStatus.CANCELLED

    @property
    def blocks_room(self) -> bool:
        return False


class ExpiredState(BookingState):
    """Бронь не оплатили вовремя: номер освобождается, оплатить её уже нельзя."""

    status = BookingStatus.EXPIRED

    @property
    def blocks_room(self) -> bool:
        return False


_STATE_BY_STATUS: dict[BookingStatus, type[BookingState]] = {
    cls.status: cls
    for cls in (PendingState, ConfirmedState, CheckedInState, CompletedState, CancelledState, ExpiredState)
}


def state_for(status: str | BookingStatus) -> BookingState:
    """Восстанавливает объект-состояние по статусу из базы."""
    return _STATE_BY_STATUS[BookingStatus(status)]()
