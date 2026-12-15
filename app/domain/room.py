"""Номера отеля. Иерархия используется паттерном Factory Method (см. room_factory.py)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum


class RoomType(StrEnum):
    COMFORT = "comfort"
    SUPERIOR = "superior"
    DELUXE = "deluxe"
    PRESIDENTIAL = "presidential"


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
    def title(self) -> str:
        """Название категории для гостя."""

    @property
    @abstractmethod
    def capacity(self) -> int: ...

    @property
    @abstractmethod
    def amenities(self) -> tuple[str, ...]: ...


@dataclass
class ComfortRoom(Room):
    @property
    def room_type(self) -> RoomType:
        return RoomType.COMFORT

    @property
    def title(self) -> str:
        return "Comfort"

    @property
    def capacity(self) -> int:
        return 2

    @property
    def amenities(self) -> tuple[str, ...]:
        return ("wifi", "tv", "shower")


@dataclass
class SuperiorRoom(Room):
    @property
    def room_type(self) -> RoomType:
        return RoomType.SUPERIOR

    @property
    def title(self) -> str:
        return "Superior"

    @property
    def capacity(self) -> int:
        return 3

    @property
    def amenities(self) -> tuple[str, ...]:
        return ("wifi", "smart_tv", "minibar", "work_desk")


@dataclass
class DeluxeRoom(Room):
    @property
    def room_type(self) -> RoomType:
        return RoomType.DELUXE

    @property
    def title(self) -> str:
        return "Deluxe"

    @property
    def capacity(self) -> int:
        return 3

    @property
    def amenities(self) -> tuple[str, ...]:
        return ("wifi", "smart_tv", "minibar", "mountain_view", "bathtub")


@dataclass
class PresidentialSuite(Room):
    @property
    def room_type(self) -> RoomType:
        return RoomType.PRESIDENTIAL

    @property
    def title(self) -> str:
        return "Presidential Suite"

    @property
    def capacity(self) -> int:
        return 4

    @property
    def amenities(self) -> tuple[str, ...]:
        return ("wifi", "smart_tv", "minibar", "jacuzzi", "living_room", "panoramic_view", "butler")
