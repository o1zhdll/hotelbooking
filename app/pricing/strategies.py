"""
Паттерн: STRATEGY (поведенческий).

Алгоритм расчёта стоимости проживания вынесен в отдельные взаимозаменяемые
классы. Сервис выбирает стратегию по имени и не знает, как она считает.
Новое правило ценообразования — это новый класс, а не ещё одна ветка if.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.core.config import Settings


def _nights(check_in: date, check_out: date) -> list[date]:
    return [check_in + timedelta(days=i) for i in range((check_out - check_in).days)]


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


class PricingStrategy(ABC):
    name: str

    @abstractmethod
    def calculate(self, base_rate: Decimal, check_in: date, check_out: date) -> Decimal:
        """Стоимость проживания без доп. услуг."""


class StandardPricing(PricingStrategy):
    name = "standard"

    def calculate(self, base_rate: Decimal, check_in: date, check_out: date) -> Decimal:
        return money(base_rate * len(_nights(check_in, check_out)))


class WeekendPricing(PricingStrategy):
    """Ночи пятницы и субботы дороже."""

    name = "weekend"

    def __init__(self, settings: Settings | None = None) -> None:
        self._markup = (settings or Settings()).weekend_markup

    def calculate(self, base_rate: Decimal, check_in: date, check_out: date) -> Decimal:
        total = sum(
            (base_rate * (1 + self._markup) if night.weekday() in (4, 5) else base_rate)
            for night in _nights(check_in, check_out)
        )
        return money(Decimal(total))


class SeasonalPricing(PricingStrategy):
    """Высокий сезон (лето и декабрь) дороже."""

    name = "seasonal"

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or Settings()
        self._markup = cfg.high_season_markup
        self._months = cfg.high_season_months

    def calculate(self, base_rate: Decimal, check_in: date, check_out: date) -> Decimal:
        total = sum(
            (base_rate * (1 + self._markup) if night.month in self._months else base_rate)
            for night in _nights(check_in, check_out)
        )
        return money(Decimal(total))


class LongStayPricing(PricingStrategy):
    """Скидка за длительное проживание."""

    name = "long_stay"

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or Settings()
        self._min_nights = cfg.long_stay_nights
        self._discount = cfg.long_stay_discount

    def calculate(self, base_rate: Decimal, check_in: date, check_out: date) -> Decimal:
        nights = len(_nights(check_in, check_out))
        total = base_rate * nights
        if nights >= self._min_nights:
            total *= 1 - self._discount
        return money(total)


class DynamicPricing(PricingStrategy):
    """Комбинированная стратегия: сезон + выходные + скидка за длительность."""

    name = "dynamic"

    def __init__(self, settings: Settings | None = None) -> None:
        self._cfg = settings or Settings()

    def calculate(self, base_rate: Decimal, check_in: date, check_out: date) -> Decimal:
        nights = _nights(check_in, check_out)
        total = Decimal("0")
        for night in nights:
            rate = base_rate
            if night.month in self._cfg.high_season_months:
                rate *= 1 + self._cfg.high_season_markup
            if night.weekday() in (4, 5):
                rate *= 1 + self._cfg.weekend_markup
            total += rate
        if len(nights) >= self._cfg.long_stay_nights:
            total *= 1 - self._cfg.long_stay_discount
        return money(total)


_STRATEGIES: dict[str, type[PricingStrategy]] = {
    cls.name: cls
    for cls in (StandardPricing, WeekendPricing, SeasonalPricing, LongStayPricing, DynamicPricing)
}


def available_strategies() -> list[str]:
    return sorted(_STRATEGIES)


def get_pricing_strategy(name: str) -> PricingStrategy:
    try:
        return _STRATEGIES[name]()
    except KeyError as exc:
        raise ValueError(f"Unknown pricing strategy '{name}'. Available: {available_strategies()}") from exc
