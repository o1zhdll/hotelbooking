"""
Маршруты бронирования. Права доступа проверяет защитный заместитель
BookingAccessProxy (паттерн Proxy), а не сами маршруты.

    Без входа:          /options, /bookings/quote, POST /bookings
    Гость (X-Booking-Code):  GET /bookings/{id}, pay, cancel, /bookings/{id}/notifications
    Админ (Bearer):     всё выше + GET /bookings, check-in, check-out, /notifications
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status

from app.api.container import Container, get_access, get_container, get_facade
from app.api.schemas import (
    AdminLoginIn,
    AdminLoginOut,
    BookingCreate,
    BookingCreatedOut,
    BookingOut,
    EntityId,
    NotificationOut,
    PaymentIn,
    QuoteOut,
    error_responses,
)
from app.api.security import bearer_token, client_key
from app.domain.booking import Booking, Guest
from app.domain.stay import StayType
from app.events.listeners import Notification
from app.payments.adapters import available_providers
from app.pricing.extras import EXTRAS
from app.pricing.strategies import available_strategies
from app.services.access_proxy import BookingAccessProxy
from app.services.booking_facade import BookingDraft, BookingFacade

router = APIRouter(tags=["bookings"], responses=error_responses(404, 422))
admin_router = APIRouter(prefix="/admin", tags=["admin"])

GUEST_OR_ADMIN = error_responses(401)
ADMIN_ONLY = error_responses(401, 403)


def _to_draft(body: BookingCreate, client_ip: str | None = None) -> BookingDraft:
    return BookingDraft(
        room_type=body.room_type,
        stay_type=body.stay_type,
        guest=Guest(full_name=body.guest.full_name, email=body.guest.email, phone=body.guest.phone),
        check_in=body.check_in,
        check_out=body.check_out,
        guests_count=body.guests_count,
        extras=tuple(body.extras),
        pricing_strategy=body.pricing_strategy,
        client_ip=client_ip,
    )


def _out(booking: Booking, facade: BookingFacade) -> BookingOut:
    return BookingOut.from_domain(booking, facade.payment_deadline(booking))


def _notifications(items: list[Notification]) -> list[NotificationOut]:
    return [NotificationOut(**n.__dict__) for n in items]


# ---------- Без входа ----------
@router.get("/options")
def options() -> dict[str, list[str]]:
    """Доступные стратегии цен, доп. услуги и платёжные провайдеры."""
    return {
        "pricing_strategies": available_strategies(),
        "extras": sorted(EXTRAS),
        "payment_providers": available_providers(),
        "stay_types": [s.value for s in StayType],
    }


@router.post("/bookings/quote", response_model=QuoteOut)
def quote(body: BookingCreate, facade: BookingFacade = Depends(get_facade)) -> QuoteOut:
    q = facade.quote(_to_draft(body))
    return QuoteOut(total=q.total, currency=q.currency, breakdown=q.breakdown)


@router.post(
    "/bookings",
    response_model=BookingCreatedOut,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(429),
)
def create_booking(
    body: BookingCreate, request: Request, facade: BookingFacade = Depends(get_facade)
) -> BookingCreatedOut:
    """Создаёт бронь. В ответе — секретный код (access_code), он показывается только один раз."""
    booking = facade.create_booking(_to_draft(body, client_key(request)))
    return BookingCreatedOut(
        **_out(booking, facade).model_dump(),
        access_code=booking.issued_access_code or "",
    )


# ---------- Гость (свой код) или админ ----------
@router.get("/bookings/{booking_id}", response_model=BookingOut, responses=GUEST_OR_ADMIN)
def get_booking(
    booking_id: EntityId,
    access: BookingAccessProxy = Depends(get_access),
    facade: BookingFacade = Depends(get_facade),
) -> BookingOut:
    return _out(access.get_booking(booking_id), facade)


@router.post(
    "/bookings/{booking_id}/pay",
    response_model=BookingOut,
    responses={**GUEST_OR_ADMIN, **error_responses(402, 409)},
)
def pay(
    booking_id: EntityId,
    body: PaymentIn,
    access: BookingAccessProxy = Depends(get_access),
    facade: BookingFacade = Depends(get_facade),
) -> BookingOut:
    return _out(access.pay(booking_id, body.provider), facade)


@router.post(
    "/bookings/{booking_id}/cancel",
    response_model=BookingOut,
    responses={**GUEST_OR_ADMIN, **error_responses(402, 409)},
)
def cancel(
    booking_id: EntityId,
    access: BookingAccessProxy = Depends(get_access),
    facade: BookingFacade = Depends(get_facade),
) -> BookingOut:
    """Отмена. Оплаченная бронь: полный возврат денег, если отменить не позже дня заезда."""
    return _out(access.cancel(booking_id), facade)


@router.get(
    "/bookings/{booking_id}/notifications", response_model=list[NotificationOut], responses=GUEST_OR_ADMIN
)
def booking_notifications(
    booking_id: EntityId, access: BookingAccessProxy = Depends(get_access)
) -> list[NotificationOut]:
    """Уведомления по одной брони (Observer)."""
    return _notifications(access.notifications_for(booking_id))


# ---------- Только админ ----------
@router.get("/bookings", response_model=list[BookingOut], responses=ADMIN_ONLY)
def list_bookings(
    access: BookingAccessProxy = Depends(get_access), facade: BookingFacade = Depends(get_facade)
) -> list[BookingOut]:
    return [_out(b, facade) for b in access.list_bookings()]


@router.post(
    "/bookings/{booking_id}/check-in",
    response_model=BookingOut,
    responses={**ADMIN_ONLY, **error_responses(409)},
)
def check_in(
    booking_id: EntityId,
    access: BookingAccessProxy = Depends(get_access),
    facade: BookingFacade = Depends(get_facade),
) -> BookingOut:
    """Заселение: с даты заезда и до даты выезда."""
    return _out(access.check_in(booking_id), facade)


@router.post(
    "/bookings/{booking_id}/check-out",
    response_model=BookingOut,
    responses={**ADMIN_ONLY, **error_responses(409)},
)
def check_out(
    booking_id: EntityId,
    access: BookingAccessProxy = Depends(get_access),
    facade: BookingFacade = Depends(get_facade),
) -> BookingOut:
    return _out(access.check_out(booking_id), facade)


@router.get("/notifications", response_model=list[NotificationOut], responses=ADMIN_ONLY)
def notifications(access: BookingAccessProxy = Depends(get_access)) -> list[NotificationOut]:
    """Все уведомления, отправленные подписчиками Observer (email/SMS)."""
    return _notifications(access.all_notifications())


# ---------- Вход администратора ----------
@admin_router.post("/login", response_model=AdminLoginOut, responses=error_responses(401, 429))
def admin_login(
    body: AdminLoginIn, request: Request, container: Container = Depends(get_container)
) -> AdminLoginOut:
    token, expires = container.auth.login(body.password, client_key(request))
    return AdminLoginOut(token=token, expires_at=expires)


@admin_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def admin_logout(request: Request, container: Container = Depends(get_container)) -> None:
    token = bearer_token(request)
    if token:
        container.auth.logout(token)
