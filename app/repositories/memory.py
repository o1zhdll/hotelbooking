"""Хранилища в памяти: быстрые, используются в модульных тестах. Данные теряются при перезапуске."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import count

from app.core.exceptions import NotFoundError
from app.core.ids import require_id
from app.domain.booking import Booking
from app.domain.booking_states import BookingStatus
from app.domain.room import Room
from app.repositories.base import BookingRepository, RoomRepository


class InMemoryRoomRepository(RoomRepository):
    def __init__(self) -> None:
        self._rooms: dict[int, Room] = {}
        self._ids = count(1)

    def add(self, room: Room) -> Room:
        room.id = next(self._ids)
        self._rooms[room.id] = room
        return room

    def get(self, room_id: int) -> Room:
        try:
            return self._rooms[room_id]
        except KeyError as exc:
            raise NotFoundError(f"Room {room_id} not found") from exc

    def all(self) -> list[Room]:
        return list(self._rooms.values())

    def exists_number(self, number: str) -> bool:
        return any(room.number == number for room in self._rooms.values())


class InMemoryBookingRepository(BookingRepository):
    def __init__(self) -> None:
        self._bookings: dict[int, Booking] = {}
        self._ids = count(1)
        self._lock = threading.RLock()

    def add(self, booking: Booking) -> Booking:
        booking.id = next(self._ids)
        self._bookings[booking.id] = booking
        return booking

    def update(self, booking: Booking) -> None:
        self._bookings[require_id(booking.id)] = booking

    def get(self, booking_id: int) -> Booking:
        try:
            return self._bookings[booking_id]
        except KeyError as exc:
            raise NotFoundError(f"Booking {booking_id} not found") from exc

    def all(self) -> list[Booking]:
        return list(self._bookings.values())

    def for_room(self, room_id: int) -> list[Booking]:
        return [b for b in self._bookings.values() if b.room_id == room_id]

    def count_unpaid(self, client_ip: str) -> int:
        return sum(
            b.client_ip == client_ip and b.status is BookingStatus.PENDING for b in self._bookings.values()
        )

    @contextmanager
    def atomic(self) -> Iterator[None]:
        with self._lock:
            yield
