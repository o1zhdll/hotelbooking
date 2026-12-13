"""
Паттерн: BUILDER (порождающий).

У брони много параметров: обязательные (номер, гость, даты) и необязательные
(доп. услуги, стратегия цены). Конструктор с десятком аргументов плохо читается,
поэтому BookingBuilder собирает объект пошагово через fluent-интерфейс
и проверяет обязательные поля в build().

    booking = (BookingBuilder()
               .for_room(1)
               .for_guest(guest)
               .stay(date(2027, 1, 10), date(2027, 1, 15))
               .with_guests(2)
               .add_extra("breakfast")
               .build())
"""

from __future__ import annotations

from datetime import date

from app.domain.booking import Booking, Guest


class BookingBuilder:
    def __init__(self) -> None:
        self._room_id: int | None = None
        self._guest: Guest | None = None
        self._check_in: date | None = None
        self._check_out: date | None = None
        self._guests_count: int = 1
        self._extras: list[str] = []
        self._pricing_strategy: str = "dynamic"

    def for_room(self, room_id: int) -> BookingBuilder:
        self._room_id = room_id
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
        missing = [
            name
            for name, value in (
                ("room", self._room_id),
                ("guest", self._guest),
                ("check_in", self._check_in),
                ("check_out", self._check_out),
            )
            if value is None
        ]
        if missing:
            raise ValueError(f"Booking is incomplete, missing: {', '.join(missing)}")

        return Booking(
            room_id=self._room_id,
            guest=self._guest,
            check_in=self._check_in,
            check_out=self._check_out,
            guests_count=self._guests_count,
            extras=tuple(self._extras),
            pricing_strategy=self._pricing_strategy,
        )
