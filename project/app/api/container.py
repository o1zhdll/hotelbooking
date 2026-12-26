"""
Композиционный корень: здесь создаются и связываются все зависимости.
Это единственное место, где известны конкретные реализации; остальной
код получает их через конструктор (Dependency Injection).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from fastapi import Request, Security
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from app.api.security import AdminAuthenticator, resolve_principal
from app.core.config import Settings
from app.events.event_bus import EventBus, EventType
from app.events.listeners import AuditLog, EmailNotifier, NotificationOutbox, SmsNotifier
from app.repositories.database import Database
from app.repositories.sqlite import SqliteBookingRepository, SqliteRoomRepository
from app.services.access_proxy import BookingAccessProxy
from app.services.booking_facade import BookingFacade


@dataclass
class Container:
    facade: BookingFacade
    outbox: NotificationOutbox
    audit: AuditLog
    auth: AdminAuthenticator


def _utc_now() -> datetime:
    return datetime.now(UTC)


def build_container(
    today: Callable[[], date] = date.today,
    database_path: str | None = None,
    now: Callable[[], datetime] = _utc_now,
    admin_password: str | None = None,
) -> Container:
    db = Database(database_path or Settings().database_path)
    events = EventBus()
    outbox = NotificationOutbox()
    audit = AuditLog()

    events.subscribe_all(EmailNotifier(outbox))
    events.subscribe_all(audit)
    sms = SmsNotifier(outbox)
    for event_type in (
        EventType.BOOKING_CONFIRMED,
        EventType.BOOKING_CANCELLED,
        EventType.BOOKING_REFUNDED,
        EventType.BOOKING_EXPIRED,
    ):
        events.subscribe(event_type, sms)

    facade = BookingFacade(
        rooms=SqliteRoomRepository(db),
        bookings=SqliteBookingRepository(db),
        events=events,
        today=today,
        now=now,
    )
    facade.seed_inventory()  # 60 номеров при первом запуске
    auth = AdminAuthenticator(password=admin_password, now=now)
    return Container(facade=facade, outbox=outbox, audit=audit, auth=auth)


def get_container(request: Request) -> Container:
    return request.app.state.container


def get_facade(request: Request) -> BookingFacade:
    return get_container(request).facade


# Схемы нужны для кнопки «Authorize» в Swagger; сами проверки делает resolve_principal + Proxy
admin_scheme = HTTPBearer(auto_error=False, description="Токен из POST /admin/login")
booking_code_scheme = APIKeyHeader(
    name="X-Booking-Code", auto_error=False, description="Секретный код брони из ответа POST /bookings"
)


def require_admin(
    request: Request,
    _token: HTTPAuthorizationCredentials | None = Security(admin_scheme),
) -> None:
    """Зависимость для маршрутов, доступных только администратору."""
    container = get_container(request)
    principal = resolve_principal(request, container.auth)
    BookingAccessProxy(container.facade, container.outbox, principal).require_admin()


def get_access(
    request: Request,
    _token: HTTPAuthorizationCredentials | None = Security(admin_scheme),
    _code: str | None = Security(booking_code_scheme),
) -> BookingAccessProxy:
    """Защитный заместитель (Proxy) для текущего пользователя: аноним, гость с кодом или админ."""
    container = get_container(request)
    principal = resolve_principal(request, container.auth)
    return BookingAccessProxy(container.facade, container.outbox, principal)
