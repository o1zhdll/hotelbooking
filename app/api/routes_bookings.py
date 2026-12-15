from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.container import Container, get_container, get_facade
from app.api.schemas import (
    BookingCreate,
    BookingOut,
    NotificationOut,
    PaymentIn,
    QuoteOut,
    error_responses,
)
from app.domain.booking import Guest
from app.domain.stay import StayType
from app.payments.adapters import available_providers
from app.pricing.extras import EXTRAS
from app.pricing.strategies import available_strategies
from app.services.booking_facade import BookingDraft, BookingFacade

router = APIRouter(tags=["bookings"], responses=error_responses(404, 422))


def _to_draft(body: BookingCreate) -> BookingDraft:
    return BookingDraft(
        room_type=body.room_type,
        stay_type=body.stay_type,
        guest=Guest(full_name=body.guest.full_name, email=body.guest.email, phone=body.guest.phone),
        check_in=body.check_in,
        check_out=body.check_out,
        guests_count=body.guests_count,
        extras=tuple(body.extras),
        pricing_strategy=body.pricing_strategy,
    )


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


@router.post("/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_booking(body: BookingCreate, facade: BookingFacade = Depends(get_facade)) -> BookingOut:
    return BookingOut.from_domain(facade.create_booking(_to_draft(body)))


@router.get("/bookings", response_model=list[BookingOut])
def list_bookings(facade: BookingFacade = Depends(get_facade)) -> list[BookingOut]:
    return [BookingOut.from_domain(b) for b in facade.list_bookings()]


@router.get("/bookings/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: int, facade: BookingFacade = Depends(get_facade)) -> BookingOut:
    return BookingOut.from_domain(facade.get_booking(booking_id))


@router.post("/bookings/{booking_id}/pay", response_model=BookingOut, responses=error_responses(402, 409))
def pay(booking_id: int, body: PaymentIn, facade: BookingFacade = Depends(get_facade)) -> BookingOut:
    return BookingOut.from_domain(facade.pay(booking_id, body.provider))


@router.post("/bookings/{booking_id}/check-in", response_model=BookingOut, responses=error_responses(409))
def check_in(booking_id: int, facade: BookingFacade = Depends(get_facade)) -> BookingOut:
    return BookingOut.from_domain(facade.check_in(booking_id))


@router.post("/bookings/{booking_id}/check-out", response_model=BookingOut, responses=error_responses(409))
def check_out(booking_id: int, facade: BookingFacade = Depends(get_facade)) -> BookingOut:
    return BookingOut.from_domain(facade.check_out(booking_id))


@router.post("/bookings/{booking_id}/cancel", response_model=BookingOut, responses=error_responses(409))
def cancel(booking_id: int, facade: BookingFacade = Depends(get_facade)) -> BookingOut:
    return BookingOut.from_domain(facade.cancel(booking_id))


@router.get("/notifications", response_model=list[NotificationOut])
def notifications(container: Container = Depends(get_container)) -> list[NotificationOut]:
    """Уведомления, отправленные подписчиками Observer (email/SMS)."""
    return [NotificationOut(**n.__dict__) for n in container.outbox.all()]
