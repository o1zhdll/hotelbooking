"""Хранилища на SQLite. Данные сохраняются в файл и переживают перезапуск сервера."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal

from app.core.exceptions import NotFoundError, ValidationError
from app.domain.booking import Booking, Guest
from app.domain.booking_states import BookingStatus, state_for
from app.domain.room import Room, RoomType
from app.domain.room_factory import get_room_creator
from app.domain.stay import StayType
from app.repositories.base import BookingRepository, RoomRepository
from app.repositories.database import OVERLAP_ERROR, Database

_SELECT_BOOKINGS = "SELECT b.*, r.number AS room_number FROM bookings b JOIN rooms r ON r.id = b.room_id"


class SqliteRoomRepository(RoomRepository):
    def __init__(self, db: Database) -> None:
        self._db = db

    def add(self, room: Room) -> Room:
        try:
            with self._db.connection() as conn:
                cur = conn.execute(
                    "INSERT INTO rooms (number, type, base_rate) VALUES (?, ?, ?)",
                    (room.number, room.room_type.value, str(room.base_rate)),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Room {room.number} already exists") from exc
        room.id = cur.lastrowid
        return room

    def get(self, room_id: int) -> Room:
        with self._db.connection() as conn:
            row = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Room {room_id} not found")
        return self._to_room(row)

    def all(self) -> list[Room]:
        with self._db.connection() as conn:
            rows = conn.execute("SELECT * FROM rooms ORDER BY id").fetchall()
        return [self._to_room(r) for r in rows]

    def exists_number(self, number: str) -> bool:
        with self._db.connection() as conn:
            return conn.execute("SELECT 1 FROM rooms WHERE number = ?", (number,)).fetchone() is not None

    @staticmethod
    def _to_room(row: sqlite3.Row) -> Room:
        # Восстанавливаем объект через тот же Factory Method, что и при создании
        room = get_room_creator(RoomType(row["type"])).create_room(row["number"], Decimal(row["base_rate"]))
        room.id = row["id"]
        return room


class SqliteBookingRepository(BookingRepository):
    def __init__(self, db: Database) -> None:
        self._db = db

    def add(self, booking: Booking) -> Booking:
        try:
            with self._db.connection() as conn:
                cur = conn.execute(
                    """INSERT INTO bookings (created_at, access_code_hash, room_id, room_type, stay_type,
                           guest_name, guest_email, guest_phone,
                           check_in, check_out, guests_count, extras, pricing_strategy,
                           total_price, price_breakdown,
                           payment_reference, payment_provider, refund_reference, client_ip, status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        (booking.created_at or datetime.now(UTC)).isoformat(),
                        booking.access_code_hash,
                        booking.room_id,
                        booking.room_type.value,
                        booking.stay_type.value,
                        booking.guest.full_name,
                        booking.guest.email,
                        booking.guest.phone,
                        booking.check_in.isoformat(),
                        booking.check_out.isoformat(),
                        booking.guests_count,
                        json.dumps(list(booking.extras)),
                        booking.pricing_strategy,
                        str(booking.total_price),
                        json.dumps(list(booking.price_breakdown), ensure_ascii=False),
                        booking.payment_reference,
                        booking.payment_provider,
                        booking.refund_reference,
                        booking.client_ip,
                        booking.status.value,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise self._translate(exc) from exc
        booking.id = cur.lastrowid
        return booking

    def update(self, booking: Booking) -> None:
        try:
            with self._db.connection() as conn:
                conn.execute(
                    """UPDATE bookings SET status = ?, payment_reference = ?, payment_provider = ?,
                           refund_reference = ? WHERE id = ?""",
                    (
                        booking.status.value,
                        booking.payment_reference,
                        booking.payment_provider,
                        booking.refund_reference,
                        booking.id,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise self._translate(exc) from exc

    def get(self, booking_id: int) -> Booking:
        with self._db.connection() as conn:
            row = conn.execute(_SELECT_BOOKINGS + " WHERE b.id = ?", (booking_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Booking {booking_id} not found")
        return self._to_booking(row)

    def all(self) -> list[Booking]:
        with self._db.connection() as conn:
            rows = conn.execute(_SELECT_BOOKINGS + " ORDER BY b.id").fetchall()
        return [self._to_booking(r) for r in rows]

    def for_room(self, room_id: int) -> list[Booking]:
        with self._db.connection() as conn:
            rows = conn.execute(
                _SELECT_BOOKINGS + " WHERE b.room_id = ? ORDER BY b.id", (room_id,)
            ).fetchall()
        return [self._to_booking(r) for r in rows]

    def count_unpaid(self, client_ip: str) -> int:
        with self._db.connection() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM bookings WHERE status = ? AND client_ip = ?",
                (BookingStatus.PENDING.value, client_ip),
            ).fetchone()[0]

    @contextmanager
    def atomic(self) -> Iterator[None]:
        with self._db.transaction():
            yield

    @staticmethod
    def _translate(exc: sqlite3.IntegrityError) -> Exception:
        if OVERLAP_ERROR in str(exc):
            return ValidationError("The room is already booked for these dates")
        return ValidationError(f"Cannot save booking: {exc}")

    @staticmethod
    def _to_booking(row: sqlite3.Row) -> Booking:
        booking = Booking(
            id=row["id"],
            room_id=row["room_id"],
            room_number=row["room_number"],
            room_type=RoomType(row["room_type"]),
            stay_type=StayType(row["stay_type"]),
            guest=Guest(full_name=row["guest_name"], email=row["guest_email"], phone=row["guest_phone"]),
            check_in=date.fromisoformat(row["check_in"]),
            check_out=date.fromisoformat(row["check_out"]),
            guests_count=row["guests_count"],
            extras=tuple(json.loads(row["extras"])),
            pricing_strategy=row["pricing_strategy"],
            total_price=Decimal(row["total_price"]),
            price_breakdown=tuple(json.loads(row["price_breakdown"])),
            payment_reference=row["payment_reference"],
            payment_provider=row["payment_provider"],
            refund_reference=row["refund_reference"],
            client_ip=row["client_ip"],
            created_at=datetime.fromisoformat(row["created_at"]),
            access_code_hash=row["access_code_hash"],
        )
        booking.transition_to(state_for(row["status"]))
        return booking
