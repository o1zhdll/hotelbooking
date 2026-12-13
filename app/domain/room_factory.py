"""
Паттерн: FACTORY METHOD (порождающий).

RoomCreator объявляет фабричный метод create_room(); каждый подкласс решает,
какой конкретный класс номера создать. Клиент (сервис) работает только
с абстракциями RoomCreator и Room и не знает о конкретных классах.

Новый тип номера добавляется новой парой Room + RoomCreator и одной строкой
в реестре. Существующий код не меняется (принцип открытости/закрытости, OCP).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal

from app.domain.room import DeluxeRoom, Room, RoomType, StandardRoom, SuiteRoom


class RoomCreator(ABC):
    @abstractmethod
    def create_room(self, number: str, base_rate: Decimal) -> Room:
        """Фабричный метод."""

    def register(self, number: str, base_rate: Decimal) -> Room:
        """Общая логика создателя, которая опирается на фабричный метод."""
        if base_rate <= 0:
            raise ValueError("Base rate must be positive")
        return self.create_room(number.strip().upper(), base_rate)


class StandardRoomCreator(RoomCreator):
    def create_room(self, number: str, base_rate: Decimal) -> Room:
        return StandardRoom(number=number, base_rate=base_rate)


class DeluxeRoomCreator(RoomCreator):
    def create_room(self, number: str, base_rate: Decimal) -> Room:
        return DeluxeRoom(number=number, base_rate=base_rate)


class SuiteRoomCreator(RoomCreator):
    def create_room(self, number: str, base_rate: Decimal) -> Room:
        return SuiteRoom(number=number, base_rate=base_rate)


_CREATORS: dict[RoomType, RoomCreator] = {
    RoomType.STANDARD: StandardRoomCreator(),
    RoomType.DELUXE: DeluxeRoomCreator(),
    RoomType.SUITE: SuiteRoomCreator(),
}


def get_room_creator(room_type: RoomType) -> RoomCreator:
    return _CREATORS[room_type]
