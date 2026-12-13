"""Номера отеля. Иерархия используется паттерном Factory Method (см. room_factory.py)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum


class RoomType(StrEnum):
    STANDARD = "standard"
    DELUXE = "deluxe"
    SUITE = "suite"


@dataclass
class Room(ABC):
    number: str
    base_rate: Decimal
    id: int | None = field(default=None)

    @property
    @abstractmethod
    def room_type(self) -> RoomType: ...

    @property
    @abstractmethod
    def capacity(self) -> int: ...

    @property
    @abstractmethod
    def amenities(self) -> tuple[str, ...]: ...


@dataclass
class StandardRoom(Room):
    @property
    def room_type(self) -> RoomType:
        return RoomType.STANDARD

    @property
    def capacity(self) -> int:
        return 2

    @property
    def amenities(self) -> tuple[str, ...]:
        return ("wifi", "tv")


@dataclass
class DeluxeRoom(Room):
    @property
    def room_type(self) -> RoomType:
        return RoomType.DELUXE

    @property
    def capacity(self) -> int:
        return 3

    @property
    def amenities(self) -> tuple[str, ...]:
        return ("wifi", "tv", "minibar", "city_view")


@dataclass
class SuiteRoom(Room):
    @property
    def room_type(self) -> RoomType:
        return RoomType.SUITE

    @property
    def capacity(self) -> int:
        return 4

    @property
    def amenities(self) -> tuple[str, ...]:
        return ("wifi", "tv", "minibar", "jacuzzi", "living_room")
