"""
Паттерн: STRATEGY (поведенческий) — второе применение, кроме ценообразования.

Гость выбирает только категорию, а конкретный номер подбирает система.
Алгоритм подбора вынесен в стратегию, чтобы его можно было менять:

* FirstFreeAllocation — первый свободный номер по порядку (просто, но «дырявит» календарь).
* BestFitAllocation   — номер, где бронь плотнее всего прилегает к соседним броням.
  Так меньше коротких «окон», которые потом никто не сможет занять,
  и отель реже отказывает гостю, когда свободные ночи вроде бы есть.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from app.core.ids import require_id
from app.domain.booking import Booking
from app.domain.room import Room

_FAR = 10_000  # «нет соседней брони» — считаем, что окно очень большое


class RoomAllocationStrategy(ABC):
    def choose(
        self,
        rooms: list[Room],
        bookings_by_room: dict[int, list[Booking]],
        check_in: date,
        check_out: date,
    ) -> Room | None:
        free = [
            r for r in rooms if self._is_free(bookings_by_room.get(require_id(r.id), []), check_in, check_out)
        ]
        if not free:
            return None
        return self.pick(free, bookings_by_room, check_in, check_out)

    @abstractmethod
    def pick(
        self,
        free_rooms: list[Room],
        bookings_by_room: dict[int, list[Booking]],
        check_in: date,
        check_out: date,
    ) -> Room: ...

    @staticmethod
    def _is_free(bookings: list[Booking], check_in: date, check_out: date) -> bool:
        return not any(b.blocks_room and b.overlaps(check_in, check_out) for b in bookings)


class FirstFreeAllocation(RoomAllocationStrategy):
    def pick(self, free_rooms, bookings_by_room, check_in, check_out) -> Room:
        return min(free_rooms, key=lambda r: r.number)


class BestFitAllocation(RoomAllocationStrategy):
    def pick(self, free_rooms, bookings_by_room, check_in, check_out) -> Room:
        def gap(room: Room) -> tuple[int, str]:
            active = [b for b in bookings_by_room.get(require_id(room.id), []) if b.blocks_room]
            before = min(
                ((check_in - b.check_out).days for b in active if b.check_out <= check_in), default=_FAR
            )
            after = min(
                ((b.check_in - check_out).days for b in active if b.check_in >= check_out), default=_FAR
            )
            return before + after, room.number

        return min(free_rooms, key=gap)
