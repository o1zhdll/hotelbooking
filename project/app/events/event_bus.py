"""
Паттерн: OBSERVER (поведенческий).

EventBus — издатель. Подписчики (уведомления, аудит) регистрируются на типы
событий и реагируют, когда сервис публикует событие. Сервис бронирования
не знает, кто и как обработает событие: новый канал (Telegram и т.п.)
подключается без изменения бизнес-логики.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

logger = logging.getLogger("hotel.events")


class EventType(StrEnum):
    BOOKING_CREATED = "booking.created"
    BOOKING_CONFIRMED = "booking.confirmed"
    BOOKING_CANCELLED = "booking.cancelled"
    BOOKING_REFUNDED = "booking.refunded"
    BOOKING_EXPIRED = "booking.expired"
    GUEST_CHECKED_IN = "guest.checked_in"
    GUEST_CHECKED_OUT = "guest.checked_out"


@dataclass(frozen=True)
class DomainEvent:
    type: EventType
    booking_id: int
    payload: dict
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class EventListener(ABC):
    @abstractmethod
    def handle(self, event: DomainEvent) -> None: ...


class EventBus:
    def __init__(self) -> None:
        self._listeners: dict[EventType, list[EventListener]] = defaultdict(list)

    def subscribe(self, event_type: EventType, listener: EventListener) -> None:
        if listener not in self._listeners[event_type]:
            self._listeners[event_type].append(listener)

    def subscribe_all(self, listener: EventListener) -> None:
        for event_type in EventType:
            self.subscribe(event_type, listener)

    def unsubscribe(self, event_type: EventType, listener: EventListener) -> None:
        if listener in self._listeners[event_type]:
            self._listeners[event_type].remove(listener)

    def publish(self, event: DomainEvent) -> None:
        for listener in list(self._listeners[event.type]):
            # Событие публикуется, когда данные уже сохранены. Сбой одного подписчика не должен
            # ломать ответ (гость не увидел бы код брони) и мешать остальным подписчикам.
            try:
                listener.handle(event)
            except Exception:
                logger.exception("Listener %s failed on %s", type(listener).__name__, event.type.value)
