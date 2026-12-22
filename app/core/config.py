"""
Паттерн: SINGLETON (порождающий).

Settings — единственный экземпляр конфигурации приложения.
Любой модуль, вызвавший Settings(), получит один и тот же объект,
поэтому настройки не расходятся между частями системы.

Потокобезопасность обеспечивается блокировкой (double-checked locking).
"""

from __future__ import annotations

import os
import threading
from decimal import Decimal


class Settings:
    _instance: Settings | None = None
    _lock = threading.Lock()

    def __new__(cls) -> Settings:
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    instance = super().__new__(cls)
                    instance._load()
                    cls._instance = instance
        return cls._instance

    def _load(self) -> None:
        self.app_name: str = os.getenv("APP_NAME", "Hotel Booking API")
        self.currency: str = os.getenv("CURRENCY", "KZT")
        self.database_path: str = os.getenv("DATABASE_PATH", "hotel.db")
        self.day_rate_multiplier: Decimal = Decimal(os.getenv("DAY_RATE_MULTIPLIER", "2.2"))
        self.max_stay_nights: int = int(os.getenv("MAX_STAY_NIGHTS", "30"))
        self.max_advance_months: int = int(os.getenv("MAX_ADVANCE_MONTHS", "6"))
        self.payment_timeout_minutes: int = int(os.getenv("PAYMENT_TIMEOUT_MINUTES", "30"))
        # Сколько неоплаченных броней может одновременно держать один клиент (IP-адрес)
        self.max_unpaid_bookings: int = int(os.getenv("MAX_UNPAID_BOOKINGS", "3"))
        # Пароль администратора. Если не задан, при запуске генерируется случайный и печатается в консоль
        self.admin_password: str | None = os.getenv("ADMIN_PASSWORD") or None
        self.admin_session_hours: int = int(os.getenv("ADMIN_SESSION_HOURS", "8"))
        self.admin_max_failed_logins: int = 5
        self.admin_lockout_minutes: int = 5
        self.weekend_markup: Decimal = Decimal(os.getenv("WEEKEND_MARKUP", "0.20"))
        self.high_season_markup: Decimal = Decimal(os.getenv("HIGH_SEASON_MARKUP", "0.30"))
        self.high_season_months: frozenset[int] = frozenset({6, 7, 8, 12})

    @classmethod
    def reset(cls) -> None:
        """Только для тестов: сбрасывает экземпляр, чтобы перечитать окружение."""
        with cls._lock:
            cls._instance = None
