"""Pydantic-схемы запросов и ответов (DTO). Домен не зависит от них."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.domain.booking import Booking
from app.domain.room import Room, RoomType


class RoomCreate(BaseModel):
    type: RoomType
    number: str = Field(min_length=1, max_length=10, examples=["101"])
    base_rate: Decimal = Field(gt=0, examples=[25000])

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"type": "standard", "number": "101", "base_rate": 20000}]}
    )


class RoomOut(BaseModel):
    id: int
    number: str
    type: RoomType
    capacity: int
    base_rate: Decimal = Field(examples=["20000"])
    amenities: list[str]

    @classmethod
    def from_domain(cls, room: Room) -> RoomOut:
        return cls(
            id=room.id,
            number=room.number,
            type=room.room_type,
            capacity=room.capacity,
            base_rate=room.base_rate,
            amenities=list(room.amenities),
        )


class GuestIn(BaseModel):
    full_name: str = Field(min_length=2, examples=["Olzhas Nurlanov"])
    email: EmailStr = Field(examples=["olzhas@example.com"])
    phone: str = Field(pattern=r"^\+?\d{10,15}$", examples=["+77011234567"])


class BookingCreate(BaseModel):
    room_id: int
    guest: GuestIn
    check_in: date
    check_out: date
    guests_count: int = Field(default=1, ge=1)
    extras: list[str] = Field(default_factory=list, examples=[["breakfast", "parking"]])
    pricing_strategy: str = Field(default="dynamic", examples=["dynamic"])

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "room_id": 1,
                    "guest": {
                        "full_name": "Olzhas Nurlanov",
                        "email": "olzhas@example.com",
                        "phone": "+77011234567",
                    },
                    "check_in": "2027-07-02",
                    "check_out": "2027-07-05",
                    "guests_count": 2,
                    "extras": ["breakfast", "airport_transfer"],
                    "pricing_strategy": "dynamic",
                }
            ]
        }
    )


class PaymentIn(BaseModel):
    provider: str = Field(examples=["kaspi"])


class QuoteOut(BaseModel):
    total: Decimal = Field(examples=["130400"])
    currency: str = Field(examples=["KZT"])
    breakdown: list[str] = Field(
        examples=[["Stay 3 night(s) [dynamic]: 88400", "Breakfast: 30000", "Airport transfer: 12000"]]
    )


class BookingOut(BaseModel):
    id: int
    room_id: int
    guest_name: str
    check_in: date
    check_out: date
    nights: int
    guests_count: int
    extras: list[str]
    status: str = Field(examples=["pending"])
    total_price: Decimal = Field(examples=["130400"])
    price_breakdown: list[str]
    payment_reference: str | None = Field(examples=["KASPI-1A2B3C4D5E"])

    @classmethod
    def from_domain(cls, booking: Booking) -> BookingOut:
        return cls(
            id=booking.id,
            room_id=booking.room_id,
            guest_name=booking.guest.full_name,
            check_in=booking.check_in,
            check_out=booking.check_out,
            nights=booking.nights,
            guests_count=booking.guests_count,
            extras=list(booking.extras),
            status=booking.status.value,
            total_price=booking.total_price,
            price_breakdown=list(booking.price_breakdown),
            payment_reference=booking.payment_reference,
        )


class NotificationOut(BaseModel):
    channel: str
    recipient: str
    message: str
    event: str


class ErrorOut(BaseModel):
    detail: str = Field(examples=["Room 101 is already booked for these dates"])


def error_responses(*codes: int) -> dict[int, dict]:
    """Описание доменных ошибок для Swagger (их возвращает обработчик в main.py)."""
    titles = {
        402: "Платёж отклонён провайдером",
        404: "Не найдено",
        409: "Недопустимый переход статуса брони (State)",
        422: "Нарушено бизнес-правило или неверные данные",
    }
    return {code: {"model": ErrorOut, "description": titles[code]} for code in codes}
