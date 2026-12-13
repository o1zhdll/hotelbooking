"""Тесты базы данных: один номер нельзя забронировать дважды на пересекающиеся даты."""

import sqlite3
import threading
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ValidationError
from app.domain.room import RoomType
from app.events.event_bus import EventBus
from app.main import create_app
from app.repositories.database import Database
from app.repositories.sqlite import SqliteBookingRepository, SqliteRoomRepository
from app.services.booking_facade import BookingDraft, BookingFacade
from app.validation.chain import Validator
from tests.conftest import TODAY


def _facade(db: Database, validator: Validator | None = None) -> BookingFacade:
    return BookingFacade(
        rooms=SqliteRoomRepository(db),
        bookings=SqliteBookingRepository(db),
        events=EventBus(),
        today=lambda: TODAY,
        validator=validator,
    )


def _draft(guest, room_id=1, check_in=date(2027, 1, 10), check_out=date(2027, 1, 13)):
    return BookingDraft(room_id=room_id, guest=guest, check_in=check_in, check_out=check_out)


@pytest.fixture
def db(db_path) -> Database:
    return Database(db_path)


@pytest.fixture
def facade(db) -> BookingFacade:
    f = _facade(db)
    f.add_room(RoomType.STANDARD, "101", Decimal("20000"))
    return f


# ---------- Основной сценарий ----------
def test_second_booking_same_dates_rejected(facade, guest):
    facade.create_booking(_draft(guest))
    with pytest.raises(ValidationError, match="already booked"):
        facade.create_booking(_draft(guest, check_in=date(2027, 1, 12), check_out=date(2027, 1, 15)))


def test_adjacent_dates_allowed(facade, guest):
    facade.create_booking(_draft(guest))
    # выезд 13-го, следующий гость заезжает 13-го
    facade.create_booking(_draft(guest, check_in=date(2027, 1, 13), check_out=date(2027, 1, 15)))


def test_cancelled_booking_frees_room(facade, guest):
    first = facade.create_booking(_draft(guest))
    facade.cancel(first.id)
    facade.create_booking(_draft(guest))


# ---------- Одновременные запросы ----------
def test_parallel_requests_only_one_wins(db, facade, guest):
    """10 потоков одновременно бронируют один номер на одни даты — успешен ровно один."""
    attempts = 10
    barrier = threading.Barrier(attempts)
    results: list[str] = []
    lock = threading.Lock()

    def worker():
        f = _facade(db)  # у каждого «клиента» свой фасад, как у отдельных HTTP-запросов
        barrier.wait()
        try:
            f.create_booking(_draft(guest))
            outcome = "ok"
        except ValidationError:
            outcome = "rejected"
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(attempts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count("ok") == 1
    assert results.count("rejected") == attempts - 1
    assert len(facade.list_bookings()) == 1


# ---------- Защита на уровне базы (триггер) ----------
class _AlwaysPass(Validator):
    """Отключает проверки в коде, чтобы проверить, что база защищает сама."""

    def check(self, ctx):
        return None


def test_database_trigger_blocks_overlap_even_without_code_checks(db, guest):
    facade = _facade(db, validator=_AlwaysPass())
    facade.add_room(RoomType.STANDARD, "101", Decimal("20000"))
    facade.create_booking(_draft(guest))
    with pytest.raises(ValidationError, match="already booked"):
        facade.create_booking(_draft(guest))


def test_raw_sql_insert_is_rejected(db, facade, guest):
    facade.create_booking(_draft(guest))
    with sqlite3.connect(db.path) as conn, pytest.raises(sqlite3.IntegrityError, match="ROOM_ALREADY_BOOKED"):
        conn.execute(
            """INSERT INTO bookings (room_id, guest_name, guest_email, guest_phone, check_in, check_out,
                   guests_count, pricing_strategy, total_price)
               VALUES (1, 'Hacker', 'h@x.kz', '+77000000000',
                       '2027-01-11', '2027-01-12', 1, 'standard', '1')"""
        )


def test_database_rejects_bad_dates(db, facade):
    with sqlite3.connect(db.path) as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            """INSERT INTO bookings (room_id, guest_name, guest_email, guest_phone, check_in, check_out,
                   guests_count, pricing_strategy, total_price)
               VALUES (1, 'X', 'x@x.kz', '+77000000000', '2027-01-12', '2027-01-10', 1, 'standard', '1')"""
        )


# ---------- Данные переживают перезапуск ----------
def test_data_survives_restart(db_path, guest_json):
    first = TestClient(create_app(today=lambda: TODAY, database_path=db_path))
    room = first.post("/rooms", json={"type": "suite", "number": "301", "base_rate": 60000}).json()
    body = {
        "room_id": room["id"],
        "guest": guest_json,
        "check_in": "2027-01-10",
        "check_out": "2027-01-12",
        "guests_count": 2,
        "extras": ["breakfast"],
    }
    booking = first.post("/bookings", json=body).json()
    first.post(f"/bookings/{booking['id']}/pay", json={"provider": "kaspi"})

    restarted = TestClient(create_app(today=lambda: TODAY, database_path=db_path))
    saved = restarted.get(f"/bookings/{booking['id']}").json()
    assert saved["status"] == "confirmed"
    assert saved["extras"] == ["breakfast"]
    assert saved["total_price"] == booking["total_price"]
    assert restarted.get("/rooms").json()[0]["type"] == "suite"
    # и после перезапуска повторная бронь всё так же запрещена
    assert restarted.post("/bookings", json=body).status_code == 422
