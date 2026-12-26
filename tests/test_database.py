"""Тесты базы данных: один номер нельзя забронировать дважды на пересекающиеся даты."""

import sqlite3
import threading
from contextlib import closing
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ValidationError
from app.domain.allocation import RoomAllocationStrategy
from app.domain.room import RoomType
from app.domain.stay import StayType
from app.events.event_bus import EventBus
from app.main import create_app
from app.repositories.database import Database
from app.repositories.sqlite import SqliteBookingRepository, SqliteRoomRepository
from app.services.booking_facade import BookingDraft, BookingFacade
from app.validation.chain import Validator
from tests.conftest import ADMIN_PASSWORD, TODAY, code_header


def _facade(
    db: Database, validator: Validator | None = None, allocation: RoomAllocationStrategy | None = None
) -> BookingFacade:
    return BookingFacade(
        rooms=SqliteRoomRepository(db),
        bookings=SqliteBookingRepository(db),
        events=EventBus(),
        today=lambda: TODAY,
        validator=validator,
        allocation=allocation,
    )


def _draft(guest, check_in=date(2027, 1, 10), check_out=date(2027, 1, 13)):
    return BookingDraft(
        room_type=RoomType.COMFORT,
        guest=guest,
        check_in=check_in,
        check_out=check_out,
        stay_type=StayType.DAY,
    )


@pytest.fixture
def db(db_path) -> Database:
    return Database(db_path)


@pytest.fixture
def facade(db) -> BookingFacade:
    f = _facade(db)
    f.add_room(RoomType.COMFORT, "101", Decimal("20000"))  # в этих тестах в отеле один номер
    return f


# ---------- Основной сценарий ----------
def test_second_booking_same_dates_rejected(facade, guest):
    facade.create_booking(_draft(guest))
    with pytest.raises(ValidationError, match="No Comfort rooms available"):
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


class _IgnoreAvailability(RoomAllocationStrategy):
    """«Сломанный» подбор номера: всегда отдаёт первый номер, даже занятый."""

    def choose(self, rooms, bookings_by_room, check_in, check_out):
        return rooms[0]

    def pick(self, free_rooms, bookings_by_room, check_in, check_out):
        return free_rooms[0]


def test_database_trigger_blocks_overlap_even_without_code_checks(db, guest):
    facade = _facade(db, validator=_AlwaysPass(), allocation=_IgnoreAvailability())
    facade.add_room(RoomType.COMFORT, "101", Decimal("20000"))
    facade.create_booking(_draft(guest))
    with pytest.raises(ValidationError, match="already booked"):
        facade.create_booking(_draft(guest))


def test_raw_sql_insert_is_rejected(db, facade, guest):
    facade.create_booking(_draft(guest))
    with (
        closing(sqlite3.connect(db.path)) as conn,
        pytest.raises(sqlite3.IntegrityError, match="ROOM_ALREADY_BOOKED"),
    ):
        conn.execute(
            """INSERT INTO bookings (room_id, room_type, guest_name, guest_email, guest_phone,
                   check_in, check_out,
                   guests_count, pricing_strategy, total_price)
               VALUES (1, 'comfort', 'Hacker', 'h@x.kz', '+77000000000',
                       '2027-01-11', '2027-01-12', 1, 'standard', '1')"""
        )


def test_database_rejects_bad_dates(db, facade):
    with closing(sqlite3.connect(db.path)) as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            """INSERT INTO bookings (room_id, room_type, guest_name, guest_email, guest_phone,
                   check_in, check_out,
                   guests_count, pricing_strategy, total_price)
               VALUES (1, 'comfort', 'X', 'x@x.kz', '+77000000000',
                       '2027-01-12', '2027-01-10', 1, 'standard', '1')"""
        )


def test_parallel_requests_fill_exactly_available_rooms(db, facade, guest):
    """3 номера, 12 одновременных запросов — успешны ровно 3, каждому достался свой номер."""
    facade.add_room(RoomType.COMFORT, "102", Decimal("20000"))
    facade.add_room(RoomType.COMFORT, "103", Decimal("20000"))
    barrier = threading.Barrier(12)
    rooms: list[str] = []
    lock = threading.Lock()

    def worker():
        f = _facade(db)
        barrier.wait()
        try:
            booking = f.create_booking(_draft(guest))
        except ValidationError:
            return
        with lock:
            rooms.append(booking.room_number)

    threads = [threading.Thread(target=worker) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(rooms) == ["101", "102", "103"]


# ---------- Данные переживают перезапуск ----------
def _app(db_path):
    return TestClient(create_app(today=lambda: TODAY, database_path=db_path, admin_password=ADMIN_PASSWORD))


def _admin(client) -> dict:
    token = client.post("/admin/login", json={"password": ADMIN_PASSWORD}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_data_survives_restart(db_path, guest_json):
    first = _app(db_path)
    body = {
        "room_type": "presidential",
        "stay_type": "day",
        "guest": guest_json,
        "check_in": "2027-01-10",
        "check_out": "2027-01-12",
        "guests_count": 2,
        "extras": ["breakfast"],
    }
    booking = first.post("/bookings", json=body).json()
    paid = first.post(
        f"/bookings/{booking['id']}/pay", json={"provider": "kaspi"}, headers=code_header(booking)
    ).json()

    restarted = _app(db_path)
    assert len(restarted.get("/rooms", headers=_admin(restarted)).json()) == 60  # номера не задвоились
    saved = restarted.get(
        f"/bookings/{booking['id']}", headers=code_header(booking)
    ).json()  # код всё ещё работает
    assert saved["status"] == "confirmed"
    assert saved["room_number"] == paid["room_number"] == "701"
    assert saved["stay_type"] == "day"
    assert saved["total_price"] == booking["total_price"]
    # и после перезапуска единственный люкс всё так же занят
    assert restarted.post("/bookings", json=body).status_code == 422


def test_old_database_is_recreated(db_path):
    """Файл базы от первой версии проекта (другие категории) пересоздаётся автоматически."""
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("CREATE TABLE rooms (id INTEGER PRIMARY KEY, number TEXT, type TEXT, base_rate TEXT)")
        conn.execute("INSERT INTO rooms (number, type, base_rate) VALUES ('101', 'standard', '20000')")
        conn.commit()
    client = _app(db_path)
    assert len(client.get("/rooms", headers=_admin(client)).json()) == 60


def test_v2_database_is_migrated_without_losing_bookings(db_path, guest):
    """База предыдущей версии (v2) обновляется до текущей с сохранением броней."""
    from app.repositories import database as db_module

    # Собираем базу «как в v2»: без новых колонок и со старыми триггерами
    old_schema = (
        db_module.SCHEMA.replace(
            "    created_at        TEXT    NOT NULL DEFAULT '1970-01-01T00:00:00+00:00',  -- ISO, UTC\n", ""
        )
        .replace(
            "    access_code_hash  TEXT    NOT NULL DEFAULT '',  -- SHA-256 кода брони, сам код не храним\n",
            "",
        )
        .replace("    payment_provider ", "    -- ")
        .replace("    refund_reference ", "    -- ")
        .replace("    client_ip ", "    -- ")
        .replace("'cancelled', 'completed', 'expired'", "'cancelled', 'completed'")
    )
    assert "created_at" not in old_schema
    with closing(sqlite3.connect(db_path)) as conn:
        conn.executescript(old_schema)
        conn.execute("INSERT INTO rooms (number, type, base_rate) VALUES ('701', 'presidential', '150000')")
        conn.execute(
            """INSERT INTO bookings (room_id, room_type, guest_name, guest_email, guest_phone,
                   check_in, check_out, guests_count, pricing_strategy, total_price, status)
               VALUES (1, 'presidential', 'Old Guest', 'old@mail.kz', '+77011234567',
                       '2027-01-10', '2027-01-12', 2, 'standard', '300000', 'confirmed')"""
        )
        conn.execute("PRAGMA user_version = 2")
        conn.commit()

    client = _app(db_path)
    bookings = client.get("/bookings", headers=_admin(client)).json()
    assert [(b["guest_name"], b["status"]) for b in bookings] == [("Old Guest", "confirmed")]
    with closing(sqlite3.connect(db_path)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 4
        triggers = " ".join(
            r[0] for r in conn.execute("SELECT sql FROM sqlite_master WHERE type = 'trigger'")
        )
    assert "'expired'" in triggers  # триггеры обновлены
