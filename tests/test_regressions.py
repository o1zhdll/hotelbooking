"""Регрессии, найденные при аудите проекта: каждый тест падал до исправления."""

import json
import sqlite3
from contextlib import closing
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.events.event_bus import DomainEvent, EventBus, EventListener, EventType
from app.main import create_app
from app.repositories.database import Database
from app.services.booking_facade import BookingFacade
from tests.conftest import ADMIN_PASSWORD, code_header

HUGE_ID = 10**22


@pytest.fixture
def body(guest_json) -> dict:
    return {
        "room_type": "comfort",
        "stay_type": "day",
        "guest": guest_json,
        "check_in": "2027-01-10",
        "check_out": "2027-01-12",
    }


@pytest.fixture
def safe_client(client) -> TestClient:
    """Клиент, который возвращает ответ 500, а не пробрасывает исключение в тест."""
    return TestClient(client.app, raise_server_exceptions=False)


def _login(client) -> dict:
    token = client.post("/admin/login", json={"password": ADMIN_PASSWORD}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


# ---------- Ошибки 500 на неверных данных ----------
def test_huge_id_is_not_500(safe_client, admin):
    assert safe_client.get(f"/bookings/{HUGE_ID}", headers=admin).status_code == 422
    assert safe_client.post(f"/bookings/{HUGE_ID}/cancel", headers=admin).status_code == 422
    assert safe_client.get(f"/rooms/{HUGE_ID}", headers=admin).status_code == 422


def test_occupancy_on_last_possible_date_is_not_500(safe_client):
    assert safe_client.get("/occupancy", params={"check_in": "9999-12-31"}).status_code == 422


@pytest.mark.parametrize("value", ["NaN", "1e999", r'"\ud800"'])
@pytest.mark.parametrize("field", ["room_type", "guests_count", "pricing_strategy"])
def test_values_not_representable_in_json_are_not_500(safe_client, body, field, value):
    raw = json.dumps({**body, field: "PLACEHOLDER"}).replace('"PLACEHOLDER"', value)
    r = safe_client.post("/bookings", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert r.json()["detail"]


def test_broken_unicode_in_extras_is_not_500(safe_client, body):
    raw = json.dumps({**body, "extras": ["\ud800"]})
    r = safe_client.post("/bookings", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_validation_error_does_not_echo_password(client):
    secret = "my-secret-" * 30  # длиннее допустимых 200 символов
    r = client.post("/admin/login", json={"password": secret})
    assert r.status_code == 422
    assert "my-secret" not in r.text


def test_phone_accepts_only_ascii_digits(client, body, guest_json):
    r = client.post("/bookings", json={**body, "guest": {**guest_json, "phone": "٠١٢٣٤٥٦٧٨٩"}})
    assert r.status_code == 422


# ---------- Бизнес-правила ----------
def test_capacity_error_does_not_reveal_room_number(client, body):
    detail = client.post("/bookings/quote", json={**body, "guests_count": 5}).json()["detail"]
    assert detail == "Comfort fits 2 guest(s), requested 5"


def test_cannot_check_in_while_previous_guest_is_still_in_room(client, body, clock):
    first = client.post("/bookings", json={**body, "room_type": "presidential"}).json()
    second = client.post(
        "/bookings",
        json={**body, "room_type": "presidential", "check_in": "2027-01-12", "check_out": "2027-01-14"},
    ).json()
    for b in (first, second):
        client.post(f"/bookings/{b['id']}/pay", json={"provider": "kaspi"}, headers=code_header(b))

    clock.set_day(date(2027, 1, 10))
    client.post(f"/bookings/{first['id']}/check-in", headers=_login(client))
    clock.set_day(date(2027, 1, 12))
    admin = _login(client)
    blocked = client.post(f"/bookings/{second['id']}/check-in", headers=admin)
    assert blocked.status_code == 409
    assert "still occupied" in blocked.json()["detail"]

    client.post(f"/bookings/{first['id']}/check-out", headers=admin)
    assert client.post(f"/bookings/{second['id']}/check-in", headers=admin).status_code == 200


def test_swagger_example_can_be_booked_today(db_path):
    client = TestClient(create_app(database_path=db_path, admin_password=ADMIN_PASSWORD))  # настоящие часы
    schema = client.get("/openapi.json").json()["components"]["schemas"]["BookingCreate"]
    assert client.post("/bookings", json=schema["examples"][0]).status_code == 201


# ---------- Надёжность ----------
def test_broken_listener_does_not_break_others():
    received = []

    class Broken(EventListener):
        def handle(self, event):
            raise RuntimeError("SMTP is down")

    class Working(EventListener):
        def handle(self, event):
            received.append(event.booking_id)

    bus = EventBus()
    bus.subscribe(EventType.BOOKING_CREATED, Broken())
    bus.subscribe(EventType.BOOKING_CREATED, Working())
    bus.publish(DomainEvent(EventType.BOOKING_CREATED, 7, {}))
    assert received == [7]


def test_newer_database_is_not_wiped(db_path):
    create_app(database_path=db_path, admin_password=ADMIN_PASSWORD)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("PRAGMA user_version = 99")
    with pytest.raises(RuntimeError, match="newer than supported"):
        Database(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 60


def test_interrupted_first_start_does_not_leave_half_a_hotel(db_path, monkeypatch):
    original = BookingFacade.add_room
    calls = []

    def interrupted(self, *args):
        calls.append(args)
        if len(calls) > 10:
            raise KeyboardInterrupt
        return original(self, *args)

    monkeypatch.setattr(BookingFacade, "add_room", interrupted)
    with pytest.raises(KeyboardInterrupt):
        create_app(database_path=db_path, admin_password=ADMIN_PASSWORD)
    monkeypatch.undo()
    app = create_app(database_path=db_path, admin_password=ADMIN_PASSWORD)
    assert len(app.state.container.facade.list_rooms()) == 60
