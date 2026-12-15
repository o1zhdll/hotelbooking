"""
Паттерн: FACTORY METHOD (порождающий).

RoomCreator объявляет фабричный метод create_room(); каждый подкласс решает,
какой конкретный класс номера создать. Клиент (сервис, загрузка из базы,
начальное заполнение отеля) работает только с абстракциями RoomCreator и Room.

Новая категория добавляется новой парой Room + RoomCreator и одной строкой
в реестре. Существующий код не меняется (принцип открытости/закрытости, OCP).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal

from app.domain.room import ComfortRoom, DeluxeRoom, PresidentialSuite, Room, RoomType, SuperiorRoom


class RoomCreator(ABC):
    @abstractmethod
    def create_room(self, number: str, base_rate: Decimal) -> Room:
        """Фабричный метод."""

    def register(self, number: str, base_rate: Decimal) -> Room:
        """Общая логика создателя, которая опирается на фабричный метод."""
        if base_rate <= 0:
            raise ValueError("Base rate must be positive")
        return self.create_room(number.strip().upper(), base_rate)


class ComfortRoomCreator(RoomCreator):
    def create_room(self, number: str, base_rate: Decimal) -> Room:
        return ComfortRoom(number=number, base_rate=base_rate)


class SuperiorRoomCreator(RoomCreator):
    def create_room(self, number: str, base_rate: Decimal) -> Room:
        return SuperiorRoom(number=number, base_rate=base_rate)


class DeluxeRoomCreator(RoomCreator):
    def create_room(self, number: str, base_rate: Decimal) -> Room:
        return DeluxeRoom(number=number, base_rate=base_rate)


class PresidentialSuiteCreator(RoomCreator):
    def create_room(self, number: str, base_rate: Decimal) -> Room:
        return PresidentialSuite(number=number, base_rate=base_rate)


_CREATORS: dict[RoomType, RoomCreator] = {
    RoomType.COMFORT: ComfortRoomCreator(),
    RoomType.SUPERIOR: SuperiorRoomCreator(),
    RoomType.DELUXE: DeluxeRoomCreator(),
    RoomType.PRESIDENTIAL: PresidentialSuiteCreator(),
}


def get_room_creator(room_type: RoomType) -> RoomCreator:
    return _CREATORS[room_type]
