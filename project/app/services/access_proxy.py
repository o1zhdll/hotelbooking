"""
Паттерн: PROXY (структурный) — защитный заместитель (Protection Proxy).

BookingAccessProxy имеет тот же интерфейс, что и настоящий сервис
(BookingFacade), но перед каждым вызовом проверяет, кто его делает:

    Аноним    — может только смотреть цены и занятость и создавать бронь.
    Гость     — видит, оплачивает и отменяет только СВОЮ бронь (по секретному коду).
    Админ     — всё: список броней, заселение, выселение, уведомления.

Бизнес-логика (BookingFacade) ничего не знает о правах доступа, а проверки
прав не размазаны по контроллерам: они собраны в одном классе (SRP).
Ошибка «не тот код» и «нет такой брони» выглядят одинаково (404),
чтобы перебором id нельзя было узнать, какие брони существуют.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.core.exceptions import AuthenticationError, NotFoundError, PermissionDeniedError
from app.domain.access_code import verify_code
from app.domain.booking import Booking
from app.events.listeners import Notification, NotificationOutbox


# ---------- Кто делает запрос ----------
@dataclass(frozen=True)
class Principal:
    """Анонимный посетитель."""


@dataclass(frozen=True)
class GuestPrincipal(Principal):
    access_code: str


@dataclass(frozen=True)
class AdminPrincipal(Principal):
    pass


ANONYMOUS = Principal()


# ---------- Общий интерфейс настоящего сервиса и заместителя ----------
class BookingOperations(Protocol):
    def get_booking(self, booking_id: int) -> Booking: ...
    def list_bookings(self) -> list[Booking]: ...
    def pay(self, booking_id: int, provider: str) -> Booking: ...
    def cancel(self, booking_id: int) -> Booking: ...
    def check_in(self, booking_id: int) -> Booking: ...
    def check_out(self, booking_id: int) -> Booking: ...


class BookingAccessProxy:
    def __init__(self, real: BookingOperations, outbox: NotificationOutbox, principal: Principal) -> None:
        self._real = real
        self._outbox = outbox
        self._principal = principal

    # Гость или админ
    def get_booking(self, booking_id: int) -> Booking:
        return self._authorize_owner(booking_id)

    def pay(self, booking_id: int, provider: str) -> Booking:
        self._authorize_owner(booking_id)
        return self._real.pay(booking_id, provider)

    def cancel(self, booking_id: int) -> Booking:
        self._authorize_owner(booking_id)
        return self._real.cancel(booking_id)

    def notifications_for(self, booking_id: int) -> list[Notification]:
        self._authorize_owner(booking_id)
        return [n for n in self._outbox.all() if n.booking_id == booking_id]

    # Только админ
    def list_bookings(self) -> list[Booking]:
        self.require_admin()
        return self._real.list_bookings()

    def check_in(self, booking_id: int) -> Booking:
        self.require_admin()
        return self._real.check_in(booking_id)

    def check_out(self, booking_id: int) -> Booking:
        self.require_admin()
        return self._real.check_out(booking_id)

    def all_notifications(self) -> list[Notification]:
        self.require_admin()
        return self._outbox.all()

    # ---------- Проверки ----------
    def require_admin(self) -> None:
        if isinstance(self._principal, AdminPrincipal):
            return
        if isinstance(self._principal, GuestPrincipal):
            raise PermissionDeniedError("Only the hotel administrator can do this")
        raise AuthenticationError("Administrator login required")

    def _authorize_owner(self, booking_id: int) -> Booking:
        if isinstance(self._principal, AdminPrincipal):
            return self._real.get_booking(booking_id)
        if not isinstance(self._principal, GuestPrincipal):
            raise AuthenticationError("Booking code required")
        try:
            booking = self._real.get_booking(booking_id)
        except NotFoundError:
            booking = None
        if booking is None or not verify_code(self._principal.access_code, booking.access_code_hash):
            raise NotFoundError(f"Booking {booking_id} not found")  # не выдаём, существует ли бронь
        return booking
