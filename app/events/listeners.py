"""Конкретные подписчики (Concrete Observers). Отправка имитируется записью в outbox."""

from __future__ import annotations

from dataclasses import dataclass

from app.events.event_bus import DomainEvent, EventListener, EventType

_MESSAGES: dict[EventType, str] = {
    EventType.BOOKING_CREATED: "Your booking #{id} is created and awaits payment.",
    EventType.BOOKING_CONFIRMED: "Payment received. Booking #{id} is confirmed. Your room: {room}.",
    EventType.BOOKING_CANCELLED: "Booking #{id} has been cancelled.",
    EventType.BOOKING_REFUNDED: "The payment for booking #{id} has been refunded in full.",
    EventType.BOOKING_EXPIRED: "Booking #{id} was not paid in time and has been cancelled.",
    EventType.GUEST_CHECKED_IN: "Welcome! You are checked in (booking #{id}).",
    EventType.GUEST_CHECKED_OUT: "Thank you for staying with us (booking #{id}).",
}


def _message(event: DomainEvent) -> str:
    return _MESSAGES[event.type].format(id=event.booking_id, room=event.payload.get("room") or "—")


@dataclass(frozen=True)
class Notification:
    channel: str
    recipient: str
    message: str
    event: str
    booking_id: int
    room: str | None = None


class NotificationOutbox:
    """Хранилище отправленных уведомлений, чтобы их было видно через API и в тестах."""

    def __init__(self) -> None:
        self._items: list[Notification] = []

    def add(self, notification: Notification) -> None:
        self._items.append(notification)

    def all(self) -> list[Notification]:
        return list(self._items)


class EmailNotifier(EventListener):
    def __init__(self, outbox: NotificationOutbox) -> None:
        self._outbox = outbox

    def handle(self, event: DomainEvent) -> None:
        self._outbox.add(
            Notification(
                channel="email",
                recipient=event.payload["email"],
                message=_message(event),
                event=event.type.value,
                booking_id=event.booking_id,
                room=event.payload.get("room"),
            )
        )


class SmsNotifier(EventListener):
    """SMS шлём только по важным событиям."""

    def __init__(self, outbox: NotificationOutbox) -> None:
        self._outbox = outbox

    def handle(self, event: DomainEvent) -> None:
        self._outbox.add(
            Notification(
                channel="sms",
                recipient=event.payload["phone"],
                message=_message(event),
                event=event.type.value,
                booking_id=event.booking_id,
                room=event.payload.get("room"),
            )
        )


class AuditLog(EventListener):
    def __init__(self) -> None:
        self.records: list[str] = []

    def handle(self, event: DomainEvent) -> None:
        self.records.append(f"{event.occurred_at.isoformat()} {event.type.value} booking={event.booking_id}")
