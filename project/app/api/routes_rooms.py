from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from app.api.container import get_facade, require_admin
from app.api.schemas import CategoryOut, EntityId, OccupancyOut, RoomOut, error_responses
from app.services.booking_facade import BookingFacade

router = APIRouter(tags=["rooms"], responses=error_responses(404, 422))


@router.get("/rooms/categories", response_model=list[CategoryOut])
def categories(facade: BookingFacade = Depends(get_facade)) -> list[CategoryOut]:
    """Категории номеров с ценами «Ночь» и «Сутки» (×2.2)."""
    return [CategoryOut.from_domain(c) for c in facade.categories()]


@router.get("/occupancy", response_model=OccupancyOut)
def occupancy(
    check_in: date | None = None,
    check_out: date | None = None,
    facade: BookingFacade = Depends(get_facade),
) -> OccupancyOut:
    """Сколько номеров занято и свободно. Без дат — на сегодняшнюю ночь."""
    return OccupancyOut.from_domain(facade.occupancy(check_in, check_out))


@router.get(
    "/rooms",
    response_model=list[RoomOut],
    dependencies=[Depends(require_admin)],
    responses=error_responses(401, 403),
)
def list_rooms(facade: BookingFacade = Depends(get_facade)) -> list[RoomOut]:
    """Весь номерной фонд (для администратора)."""
    return [RoomOut.from_domain(r) for r in facade.list_rooms()]


@router.get(
    "/rooms/{room_id}",
    response_model=RoomOut,
    dependencies=[Depends(require_admin)],
    responses=error_responses(401, 403),
)
def get_room(room_id: EntityId, facade: BookingFacade = Depends(get_facade)) -> RoomOut:
    return RoomOut.from_domain(facade.get_room(room_id))
