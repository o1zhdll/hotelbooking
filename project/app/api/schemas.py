"""Pydantic-схемы запросов и ответов (DTO). Домен не зависит от них."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any

from fastapi import Path
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.ids import require_id
from app.domain.booking import Booking
from app.domain.room import Room, RoomType
from app.domain.stay import StayType
from app.services.booking_facade import CategoryInfo, Occupancy

# id в SQLite — 64-битное целое: большее число база не примет (раньше это давало ошибку 500)
EntityId = Annotated[int, Path(ge=1, le=2**63 - 1)]

# Даты для примера в Swagger: считаются от запуска, чтобы пример не устарел (правило «до 6 месяцев»)
_EXAMPLE_CHECK_IN = date.today() + timedelta(days=14)


class RoomOut(BaseModel):
    id: int
    number: str
    type: RoomType
    title: str
    capacity: int
    base_rate: Decimal = Field(examples=["20000"])
    amenities: list[str]

    @classmethod
    def from_domain(cls, room: Room) -> RoomOut:
        return cls(
            id=require_id(room.id),
            number=room.number,
            type=room.room_type,
            title=room.title,
            capacity=room.capacity,
            base_rate=room.base_rate,
            amenities=list(room.amenities),
        )


class CategoryOut(BaseModel):
    type: RoomType
    title: str = Field(examples=["Comfort"])
    capacity: int
    amenities: list[str]
    night_rate: Decimal = Field(examples=["20000"])
    day_rate: Decimal = Field(examples=["44000"])
    total_rooms: int = Field(examples=[30])

    @classmethod
    def from_domain(cls, c: CategoryInfo) -> CategoryOut:
        return cls(
            type=c.room_type,
            title=c.title,
            capacity=c.capacity,
            amenities=list(c.amenities),
            night_rate=c.night_rate,
            day_rate=c.day_rate,
            total_rooms=c.total_rooms,
        )


class CategoryOccupancyOut(BaseModel):
    type: RoomType
    title: str
    total: int
    occupied: int
    free: int


class OccupancyOut(BaseModel):
    check_in: date
    check_out: date
    total: int = Field(examples=[60])
    occupied: int = Field(examples=[12])
    free: int = Field(examples=[48])
    categories: list[CategoryOccupancyOut]

    @classmethod
    def from_domain(cls, o: Occupancy) -> OccupancyOut:
        return cls(
            check_in=o.check_in,
            check_out=o.check_out,
            total=o.total,
            occupied=o.occupied,
            free=o.free,
            categories=[
                CategoryOccupancyOut(
                    type=c.room_type, title=c.title, total=c.total, occupied=c.occupied, free=c.free
                )
                for c in o.categories
            ],
        )


class GuestIn(BaseModel):
    # str_strip_whitespace: «   » превращается в пустую строку и не проходит min_length
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(min_length=2, max_length=100, examples=["Olzhas Nurlanov"])
    email: EmailStr = Field(max_length=254, examples=["olzhas@example.com"])
    phone: str = Field(pattern=r"^\+?[0-9]{10,15}$", examples=["+77011234567"])


class BookingCreate(BaseModel):
    room_type: RoomType = Field(examples=["comfort"])
    stay_type: StayType = Field(
        default=StayType.NIGHT, examples=["day"], description="night — только на одну ночь"
    )
    guest: GuestIn
    check_in: date
    check_out: date
    guests_count: int = Field(default=1, ge=1, le=10)
    extras: list[str] = Field(default_factory=list, max_length=10, examples=[["breakfast", "parking"]])
    pricing_strategy: str = Field(default="standard", max_length=30, examples=["standard"])

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "room_type": "comfort",
                    "stay_type": "day",
                    "guest": {
                        "full_name": "Olzhas Nurlanov",
                        "email": "olzhas@example.com",
                        "phone": "+77011234567",
                    },
                    "check_in": _EXAMPLE_CHECK_IN.isoformat(),
                    "check_out": (_EXAMPLE_CHECK_IN + timedelta(days=3)).isoformat(),
                    "guests_count": 2,
                    "extras": ["breakfast", "airport_transfer"],
                    "pricing_strategy": "standard",
                }
            ]
        }
    )


class PaymentIn(BaseModel):
    provider: str = Field(max_length=30, examples=["kaspi"])


class QuoteOut(BaseModel):
    total: Decimal = Field(examples=["174000"])
    currency: str = Field(examples=["KZT"])
    breakdown: list[str] = Field(
        examples=[["Stay 3 day(s) [standard]: 132000", "Breakfast: 30000", "Airport transfer: 12000"]]
    )


class BookingOut(BaseModel):
    id: int
    room_type: RoomType
    stay_type: StayType
    room_number: str | None = Field(
        description="Номер комнаты. Сообщается после оплаты, до этого null.", examples=["305"]
    )
    guest_name: str
    guest_email: str
    guest_phone: str
    check_in: date
    check_out: date
    check_in_time: str = Field(examples=["20:00"])
    check_out_time: str = Field(examples=["10:00"])
    nights: int
    guests_count: int
    extras: list[str]
    status: str = Field(examples=["pending"])
    total_price: Decimal = Field(examples=["174000"])
    price_breakdown: list[str]
    payment_reference: str | None = Field(examples=["KASPI-1A2B3C4D5E"])
    refund_reference: str | None = Field(
        description="Ссылка на возврат. Заполнена, если оплаченную бронь отменили и деньги вернули.",
        examples=[None],
    )
    created_at: datetime | None
    payment_deadline: datetime | None = Field(
        description="До какого момента нужно оплатить. После этого бронь отменяется автоматически."
    )

    @classmethod
    def from_domain(cls, booking: Booking, payment_deadline: datetime | None = None) -> BookingOut:
        return cls(
            id=require_id(booking.id),
            room_type=booking.room_type,
            stay_type=booking.stay_type,
            room_number=booking.room_number if booking.room_revealed else None,
            guest_name=booking.guest.full_name,
            guest_email=booking.guest.email,
            guest_phone=booking.guest.phone,
            check_in=booking.check_in,
            check_out=booking.check_out,
            check_in_time=booking.stay_type.check_in_time,
            check_out_time=booking.stay_type.check_out_time,
            nights=booking.nights,
            guests_count=booking.guests_count,
            extras=list(booking.extras),
            status=booking.status.value,
            total_price=booking.total_price,
            price_breakdown=list(booking.price_breakdown),
            payment_reference=booking.payment_reference,
            refund_reference=booking.refund_reference,
            created_at=booking.created_at,
            payment_deadline=payment_deadline,
        )


class BookingCreatedOut(BookingOut):
    access_code: str = Field(
        description=(
            "Секретный код брони. Показывается один раз: с ним гость смотрит, оплачивает и отменяет бронь."
        ),
        examples=["K7QF2-9MZRA"],
    )


class AdminLoginIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class AdminLoginOut(BaseModel):
    token: str
    expires_at: datetime


class NotificationOut(BaseModel):
    channel: str
    recipient: str
    message: str
    event: str
    booking_id: int
    room: str | None = None


class ErrorOut(BaseModel):
    detail: str = Field(examples=["No Comfort rooms available for these dates"])


def error_responses(*codes: int) -> dict[int | str, dict[str, Any]]:
    """Описание доменных ошибок для Swagger (их возвращает обработчик в main.py)."""
    titles = {
        401: "Нужен вход администратора или код брони",
        402: "Платёж отклонён провайдером",
        403: "Недостаточно прав (действие только для администратора)",
        404: "Не найдено",
        409: "Недопустимый переход статуса брони (State)",
        422: "Нарушено бизнес-правило или неверные данные",
        429: "Слишком много попыток входа или неоплаченных броней",
    }
    return {code: {"model": ErrorOut, "description": titles[code]} for code in codes}
