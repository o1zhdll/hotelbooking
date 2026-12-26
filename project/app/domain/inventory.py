"""
Номерной фонд отеля: 60 номеров на 7 этажах.

    Этажи 1–3  Comfort             30 номеров   20 000 ₸ / ночь
    Этажи 4–5  Superior            19 номеров   45 000 ₸ / ночь
    Этаж  6    Deluxe              10 номеров   80 000 ₸ / ночь
    Этаж  7    Presidential Suite   1 номер    150 000 ₸ / ночь

Тариф «Сутки» стоит ×2.2 от цены за ночь (см. StayType).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.domain.room import RoomType


@dataclass(frozen=True)
class Category:
    room_type: RoomType
    nightly_rate: Decimal
    floors: tuple[int, ...]
    count: int


HOTEL_CATEGORIES: tuple[Category, ...] = (
    Category(RoomType.COMFORT, Decimal("20000"), floors=(1, 2, 3), count=30),
    Category(RoomType.SUPERIOR, Decimal("45000"), floors=(4, 5), count=19),
    Category(RoomType.DELUXE, Decimal("80000"), floors=(6,), count=10),
    Category(RoomType.PRESIDENTIAL, Decimal("150000"), floors=(7,), count=1),
)

ROOMS_PER_FLOOR = 10


def room_numbers(category: Category) -> list[str]:
    """Номера вида 101–110, 201–210 … по этажам категории, ровно count штук."""
    numbers = [
        f"{floor}{position:02d}" for floor in category.floors for position in range(1, ROOMS_PER_FLOOR + 1)
    ]
    return numbers[: category.count]


def total_rooms() -> int:
    return sum(c.count for c in HOTEL_CATEGORIES)
