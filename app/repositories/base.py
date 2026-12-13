"""
Абстракции хранилищ (архитектурный паттерн Repository, вне каталога GoF).

Бизнес-логика зависит только от этих интерфейсов (DIP), поэтому хранилище
меняется без правки сервиса: в памяти (тесты) или SQLite (по умолчанию).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager

from app.domain.booking import Booking
from app.domain.room import Room


class RoomRepository(ABC):
    @abstractmethod
    def add(self, room: Room) -> Room: ...

    @abstractmethod
    def get(self, room_id: int) -> Room: ...

    @abstractmethod
    def list(self) -> list[Room]: ...

    @abstractmethod
    def exists_number(self, number: str) -> bool: ...


class BookingRepository(ABC):
    @abstractmethod
    def add(self, booking: Booking) -> Booking: ...

    @abstractmethod
    def update(self, booking: Booking) -> None:
        """Сохраняет изменения статуса и оплаты."""

    @abstractmethod
    def get(self, booking_id: int) -> Booking: ...

    @abstractmethod
    def list(self) -> list[Booking]: ...

    @abstractmethod
    def for_room(self, room_id: int) -> list[Booking]: ...

    @abstractmethod
    def atomic(self) -> AbstractContextManager[None]:
        """
        Блок, в котором «проверить и записать» выполняется как одна операция.
        Пока один запрос внутри блока, другие ждут. Так два человека не смогут
        одновременно забронировать один номер на те же даты.
        """
