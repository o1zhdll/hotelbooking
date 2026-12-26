"""Тесты безопасности: код брони, вход администратора, права (Protection Proxy)."""

import pytest

from app.domain.access_code import generate_code, hash_code, normalize, verify_code
from tests.conftest import ADMIN_PASSWORD, code_header

BODY = {
    "room_type": "comfort",
    "stay_type": "day",
    "guest": {"full_name": "Victim Guest", "email": "victim@mail.kz", "phone": "+77011234567"},
    "check_in": "2027-01-10",
    "check_out": "2027-01-12",
}


@pytest.fixture
def booking(client) -> dict:
    return client.post("/bookings", json=BODY).json()


# ---------- Код брони ----------
def test_code_format_and_hash():
    code = generate_code()
    assert len(code) == 11 and code[5] == "-"
    assert not set(code.replace("-", "")) & set("01ILO")  # нет похожих символов
    assert verify_code(code, hash_code(code))
    assert verify_code(code.lower().replace("-", " "), hash_code(code))  # регистр и разделители не важны
    assert not verify_code("AAAAA-AAAAA", hash_code(code))
    assert not verify_code("", hash_code(code))
    assert normalize("k7qf2 - 9mzra") == "K7QF29MZRA"


def test_codes_are_unique():
    assert len({generate_code() for _ in range(2000)}) == 2000


def test_code_not_stored_in_plain_text(client, booking, db_path):
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(db_path)) as conn:
        dump = "\n".join(conn.iterdump())
    assert booking["access_code"] not in dump
    assert normalize(booking["access_code"]) not in dump
    assert hash_code(booking["access_code"]) in dump


def test_code_shown_only_once(client, booking):
    again = client.get(f"/bookings/{booking['id']}", headers=code_header(booking)).json()
    assert "access_code" not in again


# ---------- Гость видит и меняет только свою бронь ----------
def test_anonymous_cannot_read_booking(client, booking):
    assert client.get(f"/bookings/{booking['id']}").status_code == 401


def test_wrong_code_looks_like_missing_booking(client, booking):
    wrong = client.get(f"/bookings/{booking['id']}", headers={"X-Booking-Code": "AAAAA-BBBBB"})
    missing = client.get("/bookings/999", headers={"X-Booking-Code": "AAAAA-BBBBB"})
    assert wrong.status_code == missing.status_code == 404
    assert wrong.json()["detail"].replace(str(booking["id"]), "N") == missing.json()["detail"].replace(
        "999", "N"
    )


def test_code_of_one_booking_does_not_open_another(client, booking):
    other = client.post("/bookings", json=BODY).json()
    assert client.get(f"/bookings/{other['id']}", headers=code_header(booking)).status_code == 404
    assert client.post(f"/bookings/{other['id']}/cancel", headers=code_header(booking)).status_code == 404
    pay = client.post(
        f"/bookings/{other['id']}/pay", json={"provider": "kaspi"}, headers=code_header(booking)
    )
    assert pay.status_code == 404


def test_guest_cannot_do_admin_actions(client, booking):
    h = code_header(booking)
    client.post(f"/bookings/{booking['id']}/pay", json={"provider": "kaspi"}, headers=h)
    assert client.get("/bookings", headers=h).status_code == 403
    assert client.get("/notifications", headers=h).status_code == 403
    assert client.get("/rooms", headers=h).status_code == 403
    assert client.post(f"/bookings/{booking['id']}/check-in", headers=h).status_code == 403


def test_anonymous_cannot_list_or_see_contacts(client, booking):
    for path in ("/bookings", "/notifications", "/rooms", f"/bookings/{booking['id']}/notifications"):
        assert client.get(path).status_code == 401, path


def test_public_endpoints_stay_public(client):
    assert client.get("/occupancy").status_code == 200
    assert client.get("/rooms/categories").status_code == 200
    assert client.get("/options").status_code == 200
    assert client.post("/bookings/quote", json=BODY).status_code == 200


def test_guest_notifications_are_only_their_own(client, booking):
    other = client.post(
        "/bookings", json={**BODY, "guest": {**BODY["guest"], "email": "other@mail.kz"}}
    ).json()
    mine = client.get(f"/bookings/{booking['id']}/notifications", headers=code_header(booking)).json()
    assert mine and all(n["booking_id"] == booking["id"] for n in mine)
    assert all(n["recipient"] != "other@mail.kz" for n in mine)
    assert other["id"] != booking["id"]


# ---------- Администратор ----------
def test_admin_login_and_logout(client, booking):
    r = client.post("/admin/login", json={"password": ADMIN_PASSWORD})
    assert r.status_code == 200
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/bookings", headers=h).status_code == 200
    assert client.post("/admin/logout", headers=h).status_code == 204
    assert client.get("/bookings", headers=h).status_code == 401


def test_wrong_password_and_fake_token(client):
    r = client.post("/admin/login", json={"password": "nope"})
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
    assert client.get("/bookings", headers={"Authorization": "Bearer forged-token"}).status_code == 401
    assert client.get("/bookings", headers={"Authorization": "Basic YWRtaW46YWRtaW4="}).status_code == 401


def test_bruteforce_lockout(client, clock):
    for _ in range(5):
        assert client.post("/admin/login", json={"password": "guess"}).status_code == 401
    # шестая попытка заблокирована, даже с правильным паролем
    assert client.post("/admin/login", json={"password": ADMIN_PASSWORD}).status_code == 429
    clock.advance(minutes=6)
    assert client.post("/admin/login", json={"password": ADMIN_PASSWORD}).status_code == 200


def test_admin_session_expires(client, clock):
    token = client.post("/admin/login", json={"password": ADMIN_PASSWORD}).json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    clock.advance(hours=7, minutes=59)
    assert client.get("/bookings", headers=h).status_code == 200
    clock.advance(minutes=2)
    assert client.get("/bookings", headers=h).status_code == 401


def test_admin_can_cancel_any_booking(client, booking, admin):
    assert client.post(f"/bookings/{booking['id']}/cancel", headers=admin).json()["status"] == "cancelled"


def test_generated_admin_password_when_not_configured(monkeypatch, capsys, db_path):
    from app.api.security import AdminAuthenticator
    from app.core.config import Settings

    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    Settings.reset()
    auth = AdminAuthenticator()
    printed = capsys.readouterr().out
    assert "Admin password for /admin:" in printed
    password = printed.split("Admin password for /admin:")[1].split()[0]
    assert len(password) >= 12
    token, _ = auth.login(password, "127.0.0.1")
    assert auth.is_valid(token)
