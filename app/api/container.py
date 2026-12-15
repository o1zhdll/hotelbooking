"""
Композиционный корень: здесь создаются и связываются все зависимости.
Это единственное место, где известны конкретные реализации; остальной
код получает их через конструктор (Dependency Injection).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from fastapi import Request

from app.core.config import Settings
from app.events.event_bus import EventBus, EventType
from app.events.listeners import AuditLog, EmailNotifier, NotificationOutbox, SmsNotifier
from app.repositories.database import Database
from app.repositories.sqlite import SqliteBookingRepository, SqliteRoomRepository
from app.services.booking_facade import BookingFacade


@dataclass
class Container:
    facade: BookingFacade
    outbox: NotificationOutbox
    audit: AuditLog


def build_container(today: Callable[[], date] = date.today, database_path: str | None = None) -> Container:
    db = Database(database_path or Settings().database_path)
    events = EventBus()
    outbox = NotificationOutbox()
    audit = AuditLog()

    events.subscribe_all(EmailNotifier(outbox))
    events.subscribe_all(audit)
    sms = SmsNotifier(outbox)
    for event_type in (EventType.BOOKING_CONFIRMED, EventType.BOOKING_CANCELLED):
        events.subscribe(event_type, sms)

    facade = BookingFacade(
        rooms=SqliteRoomRepository(db),
        bookings=SqliteBookingRepository(db),
        events=events,
        today=today,
    )
    facade.seed_inventory()  # 60 номеров при первом запуске
    return Container(facade=facade, outbox=outbox, audit=audit)


def get_container(request: Request) -> Container:
    return request.app.state.container


def get_facade(request: Request) -> BookingFacade:
    return get_container(request).facade
