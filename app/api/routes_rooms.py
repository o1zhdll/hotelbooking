from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, status

from app.api.container import get_facade
from app.api.schemas import RoomCreate, RoomOut, error_responses
from app.services.booking_facade import BookingFacade

router = APIRouter(prefix="/rooms", tags=["rooms"], responses=error_responses(404, 422))


@router.post("", response_model=RoomOut, status_code=status.HTTP_201_CREATED)
def create_room(body: RoomCreate, facade: BookingFacade = Depends(get_facade)) -> RoomOut:
    room = facade.add_room(body.type, body.number, body.base_rate)
    return RoomOut.from_domain(room)


@router.get("", response_model=list[RoomOut])
def list_rooms(facade: BookingFacade = Depends(get_facade)) -> list[RoomOut]:
    return [RoomOut.from_domain(r) for r in facade.list_rooms()]


@router.get("/available", response_model=list[RoomOut])
def available_rooms(
    check_in: date,
    check_out: date,
    guests: int = Query(default=1, ge=1),
    facade: BookingFacade = Depends(get_facade),
) -> list[RoomOut]:
    return [RoomOut.from_domain(r) for r in facade.find_available(check_in, check_out, guests)]


@router.get("/{room_id}", response_model=RoomOut)
def get_room(room_id: int, facade: BookingFacade = Depends(get_facade)) -> RoomOut:
    return RoomOut.from_domain(facade.get_room(room_id))
