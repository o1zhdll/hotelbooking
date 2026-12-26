"""
Тип проживания (тариф), который выбирает гость.

    NIGHT  «Ночь»   заезд 20:00, выезд 10:00 следующего дня   цена за ночь
    DAY    «Сутки»  заезд 12:00, выезд 12:00 следующего дня   цена за ночь × 2.2

«Ночь» — только на одну ночь: при нескольких ночах номер занят и днём,
поэтому доступен только тариф «Сутки» (правило — StayTypeValidator).

Обе брони занимают номер на одни и те же календарные ночи, поэтому проверка
пересечения дат одинакова: выезд в 10:00 или 12:00 и заезд следующего гостя
в тот же день (в 12:00 или 20:00) не конфликтуют.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum

from app.core.config import Settings


class StayType(StrEnum):
    NIGHT = "night"
    DAY = "day"

    @property
    def check_in_time(self) -> str:
        return "20:00" if self is StayType.NIGHT else "12:00"

    @property
    def check_out_time(self) -> str:
        return "10:00" if self is StayType.NIGHT else "12:00"

    def multiplier(self, settings: Settings | None = None) -> Decimal:
        if self is StayType.NIGHT:
            return Decimal("1")
        return (settings or Settings()).day_rate_multiplier
