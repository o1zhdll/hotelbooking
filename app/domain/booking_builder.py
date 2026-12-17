"""
Паттерн: BUILDER (порождающий).

У брони много параметров: обязательные (категория, гость, даты) и необязательные
(тариф «Ночь»/«Сутки», доп. услуги, стратегия цены). Конструктор с десятком аргументов плохо читается,
поэтому BookingBuilder собирает объект пошагово через fluent-интерфейс
и проверяет обязательные поля в build().

    booking = (BookingBuilder()
               .in_category(RoomType.COMFORT)
               .with_stay_type(StayType.DAY)
               .for_guest(guest)
               .stay(date(2027, 1, 10), date(2027, 1, 15))
               .with_guests(2)
               .add_extra("breakfast")
               .build())
"""

from __future__ import annotations

from datetime import date

from app.domain.booking import Booking, Guest
from app.domain.room import RoomType
from app.domain.stay import StayType


class BookingBuilder:
    def __init__(self) -> None:
        self._room_type: RoomType | None = None
        self._stay_type: StayType = StayType.NIGHT
        self._guest: Guest | None = None
        self._check_in: date | None = None
        self._check_out: date | None = None
        self._guests_count: int = 1
        self._extras: list[str] = []
        self._pricing_strategy: str = "standard"

    def in_category(self, room_type: RoomType) -> BookingBuilder:
        self._room_type = room_type
        return self

    def with_stay_type(self, stay_type: StayType) -> BookingBuilder:
        self._stay_type = stay_type
        return self

    def for_guest(self, guest: Guest) -> BookingBuilder:
        self._guest = guest
        return self

    def stay(self, check_in: date, check_out: date) -> BookingBuilder:
        self._check_in = check_in
        self._check_out = check_out
        return self

    def with_guests(self, count: int) -> BookingBuilder:
        self._guests_count = count
        return self

    def add_extra(self, extra: str) -> BookingBuilder:
        if extra not in self._extras:
            self._extras.append(extra)
        return self

    def with_pricing(self, strategy: str) -> BookingBuilder:
        self._pricing_strategy = strategy
        return self

    def build(self) -> Booking:
        room_type, guest, check_in, check_out = self._room_type, self._guest, self._check_in, self._check_out
        if room_type is None or guest is None or check_in is None or check_out is None:
            missing = [
                name
                for name, value in (
                    ("category", room_type),
                    ("guest", guest),
                    ("check_in", check_in),
                    ("check_out", check_out),
                )
                if value is None
            ]
            raise ValueError(f"Booking is incomplete, missing: {', '.join(missing)}")

        return Booking(
            room_type=room_type,
            stay_type=self._stay_type,
            guest=guest,
            check_in=check_in,
            check_out=check_out,
            guests_count=self._guests_count,
            extras=tuple(self._extras),
            pricing_strategy=self._pricing_strategy,
        )
