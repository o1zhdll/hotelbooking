"""
Паттерн: CHAIN OF RESPONSIBILITY (поведенческий).

Проверки новой брони выстроены в цепочку обработчиков. Каждый проверяет одно
правило (принцип единственной ответственности, SRP) и либо выбрасывает
ValidationError, либо передаёт запрос дальше. Правило добавляется или
убирается без правки остальных, порядок задаётся при сборке цепочки.
"""

from __future__ import annotations

import calendar
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date

from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.core.ids import require_id
from app.domain.booking import Booking
from app.domain.room import Room
from app.repositories.base import BookingRepository


@dataclass(frozen=True)
class BookingRequestContext:
    booking: Booking
    room: Room
    today: date


class Validator(ABC):
    def __init__(self) -> None:
        self._next: Validator | None = None

    def set_next(self, validator: Validator) -> Validator:
        self._next = validator
        return validator

    def validate(self, ctx: BookingRequestContext) -> None:
        self.check(ctx)
        if self._next:
            self._next.validate(ctx)

    @abstractmethod
    def check(self, ctx: BookingRequestContext) -> None: ...


class DateRangeValidator(Validator):
    def check(self, ctx: BookingRequestContext) -> None:
        if ctx.booking.check_in < ctx.today:
            raise ValidationError("Check-in date cannot be in the past")
        if ctx.booking.check_out <= ctx.booking.check_in:
            raise ValidationError("Check-out must be after check-in")


def add_months(day: date, months: int) -> date:
    """31 января + 1 месяц = 28/29 февраля (последний день месяца)."""
    month_index = day.month - 1 + months
    year, month = day.year + month_index // 12, month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


class AdvanceBookingValidator(Validator):
    """Бронировать можно не дальше чем на N месяцев вперёд (по умолчанию 6)."""

    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__()
        self._months = (settings or Settings()).max_advance_months

    def check(self, ctx: BookingRequestContext) -> None:
        limit = add_months(ctx.today, self._months)
        if ctx.booking.check_in > limit:
            raise ValidationError(
                f"Bookings are accepted at most {self._months} months ahead (until {limit})"
            )


class MaxStayValidator(Validator):
    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__()
        self._max = (settings or Settings()).max_stay_nights

    def check(self, ctx: BookingRequestContext) -> None:
        if ctx.booking.nights > self._max:
            raise ValidationError(f"Stay cannot exceed {self._max} nights")


class CapacityValidator(Validator):
    def check(self, ctx: BookingRequestContext) -> None:
        if ctx.booking.guests_count < 1:
            raise ValidationError("At least one guest is required")
        if ctx.booking.guests_count > ctx.room.capacity:
            room, requested = ctx.room, ctx.booking.guests_count
            raise ValidationError(f"Room {room.number} fits {room.capacity} guest(s), requested {requested}")


class AvailabilityValidator(Validator):
    def __init__(self, bookings: BookingRepository) -> None:
        super().__init__()
        self._bookings = bookings

    def check(self, ctx: BookingRequestContext) -> None:
        for existing in self._bookings.for_room(require_id(ctx.room.id)):
            if existing.blocks_room and existing.overlaps(ctx.booking.check_in, ctx.booking.check_out):
                raise ValidationError(f"Room {ctx.room.number} is already booked for these dates")


def build_validation_chain(bookings: BookingRepository) -> Validator:
    head = DateRangeValidator()
    (
        head.set_next(AdvanceBookingValidator())
        .set_next(MaxStayValidator())
        .set_next(CapacityValidator())
        .set_next(AvailabilityValidator(bookings))
    )
    return head
