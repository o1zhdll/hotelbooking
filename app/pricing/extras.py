"""
Паттерн: DECORATOR (структурный).

Доп. услуги (завтрак, трансфер, поздний выезд) динамически «оборачивают»
базовую стоимость. Каждый декоратор добавляет свою сумму и строку в
расшифровку счёта. Набор услуг можно комбинировать в любом порядке без
взрыва подклассов вида RoomWithBreakfastAndTransfer.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal


class PriceComponent(ABC):
    @abstractmethod
    def total(self) -> Decimal: ...

    @abstractmethod
    def breakdown(self) -> list[str]: ...


class StayPrice(PriceComponent):
    """Базовый компонент: стоимость проживания, посчитанная стратегией."""

    def __init__(self, amount: Decimal, nights: int, strategy_name: str, unit: str = "night") -> None:
        self._amount = amount
        self._nights = nights
        self._strategy = strategy_name
        self._unit = unit

    def total(self) -> Decimal:
        return self._amount

    def breakdown(self) -> list[str]:
        return [f"Stay {self._nights} {self._unit}(s) [{self._strategy}]: {self._amount}"]


class ExtraDecorator(PriceComponent, ABC):
    label: str

    def __init__(self, wrapped: PriceComponent, nights: int, guests: int) -> None:
        self._wrapped = wrapped
        self._nights = nights
        self._guests = guests

    @abstractmethod
    def cost(self) -> Decimal: ...

    def total(self) -> Decimal:
        return self._wrapped.total() + self.cost()

    def breakdown(self) -> list[str]:
        return [*self._wrapped.breakdown(), f"{self.label}: {self.cost()}"]


class BreakfastDecorator(ExtraDecorator):
    label = "Breakfast"
    PER_GUEST_PER_NIGHT = Decimal("5000")

    def cost(self) -> Decimal:
        return self.PER_GUEST_PER_NIGHT * self._guests * self._nights


class AirportTransferDecorator(ExtraDecorator):
    label = "Airport transfer"
    FLAT = Decimal("12000")

    def cost(self) -> Decimal:
        return self.FLAT


class LateCheckoutDecorator(ExtraDecorator):
    label = "Late checkout"
    FLAT = Decimal("8000")

    def cost(self) -> Decimal:
        return self.FLAT


class ParkingDecorator(ExtraDecorator):
    label = "Parking"
    PER_NIGHT = Decimal("3000")

    def cost(self) -> Decimal:
        return self.PER_NIGHT * self._nights


EXTRAS: dict[str, type[ExtraDecorator]] = {
    "breakfast": BreakfastDecorator,
    "airport_transfer": AirportTransferDecorator,
    "late_checkout": LateCheckoutDecorator,
    "parking": ParkingDecorator,
}


def apply_extras(base: PriceComponent, extras: tuple[str, ...], nights: int, guests: int) -> PriceComponent:
    price = base
    for name in extras:
        decorator = EXTRAS.get(name)
        if decorator is None:
            raise ValueError(f"Unknown extra '{name}'. Available: {sorted(EXTRAS)}")
        price = decorator(price, nights, guests)
    return price
