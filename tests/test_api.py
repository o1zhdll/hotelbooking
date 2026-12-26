"""Интеграционные тесты REST API: сценарии целиком через фасад, Proxy и SQLite."""

from datetime import date

from tests.conftest import ADMIN_PASSWORD, code_header


def _body(guest_json, **overrides):
    body = {
        "room_type": "comfort",
        "stay_type": "day",
        "guest": guest_json,
        "check_in": "2027-01-10",
        "check_out": "2027-01-13",
        "guests_count": 2,
        "extras": ["breakfast"],
    }
    body.update(overrides)
    return body


def _book(client, guest_json, **overrides) -> dict:
    response = client.post("/bookings", json=_body(guest_json, **overrides))
    assert response.status_code == 201, response.text
    return response.json()


def _login(client) -> dict:
    token = client.post("/admin/login", json={"password": ADMIN_PASSWORD}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def _pay(client, booking, provider="kaspi"):
    return client.post(
        f"/bookings/{booking['id']}/pay", json={"provider": provider}, headers=code_header(booking)
    )


# ---------- Номерной фонд ----------
def test_hotel_has_60_rooms(client, admin):
    rooms = client.get("/rooms", headers=admin).json()
    assert len(rooms) == 60
    by_type = {}
    for r in rooms:
        by_type[r["type"]] = by_type.get(r["type"], 0) + 1
    assert by_type == {"comfort": 30, "superior": 19, "deluxe": 10, "presidential": 1}
    assert {r["number"] for r in rooms if r["type"] == "presidential"} == {"701"}


def test_categories_with_night_and_day_prices(client):
    cats = {c["type"]: c for c in client.get("/rooms/categories").json()}
    prices = {t: (c["night_rate"], c["day_rate"]) for t, c in cats.items()}
    assert prices == {
        "comfort": ("20000", "44000"),
        "superior": ("45000", "99000"),
        "deluxe": ("80000", "176000"),
        "presidential": ("150000", "330000"),
    }
    assert cats["presidential"]["title"] == "Presidential Suite"


def test_rooms_cannot_be_added_via_api(client, admin):
    body = {"type": "comfort", "number": "999", "base_rate": 1}
    assert client.post("/rooms", json=body, headers=admin).status_code == 405


# ---------- Цена ----------
def test_quote_night(client, guest_json, admin):
    q = client.post(
        "/bookings/quote", json=_body(guest_json, stay_type="night", check_out="2027-01-11")
    ).json()
    assert q["total"] == "30000"  # 20000 + завтрак 5000 * 2
    assert client.get("/bookings", headers=admin).json() == []


def test_quote_day_is_2_2_times(client, guest_json):
    q = client.post("/bookings/quote", json=_body(guest_json, stay_type="day", extras=[])).json()
    assert q["total"] == "132000"  # 20000 * 2.2 * 3


def test_night_rate_is_for_one_night_only(client, guest_json):
    one = _body(guest_json, stay_type="night", check_out="2027-01-11")
    assert client.post("/bookings", json=one).status_code == 201
    two = _body(guest_json, stay_type="night", check_out="2027-01-12")
    for path in ("/bookings", "/bookings/quote"):
        r = client.post(path, json=two)
        assert r.status_code == 422
        assert "one night only" in r.json()["detail"]
    assert client.post("/bookings", json={**two, "stay_type": "day"}).status_code == 201


# ---------- Бронь по категории, номер после оплаты ----------
def test_room_number_hidden_until_paid(client, guest_json):
    booking = _book(client, guest_json, stay_type="night", check_out="2027-01-11")
    assert booking["status"] == "pending"
    assert booking["room_number"] is None
    assert (booking["check_in_time"], booking["check_out_time"]) == ("20:00", "10:00")

    paid = _pay(client, booking).json()
    assert paid["status"] == "confirmed"
    assert paid["room_number"] in {f"{f}{n:02d}" for f in (1, 2, 3) for n in range(1, 11)}

    notes = client.get(f"/bookings/{booking['id']}/notifications", headers=code_header(booking)).json()
    confirmed = [n for n in notes if n["event"] == "booking.confirmed"]
    assert confirmed and all(n["room"] == paid["room_number"] for n in confirmed)


def test_full_lifecycle(client, guest_json, clock):
    booking = _book(client, guest_json)
    _pay(client, booking, "globalpay")
    clock.set_day(date(2027, 1, 10))  # день заезда; прошлая сессия админа уже истекла
    admin = _login(client)
    bid = booking["id"]
    assert client.post(f"/bookings/{bid}/check-in", headers=admin).json()["status"] == "checked_in"
    assert client.post(f"/bookings/{bid}/check-out", headers=admin).json()["status"] == "completed"
    events = [
        n["event"] for n in client.get("/notifications", headers=admin).json() if n["channel"] == "email"
    ]
    assert events == ["booking.created", "booking.confirmed", "guest.checked_in", "guest.checked_out"]


def test_presidential_suite_sold_out_and_freed_by_cancel(client, guest_json):
    first = _book(client, guest_json, room_type="presidential")
    second = client.post("/bookings", json=_body(guest_json, room_type="presidential"))
    assert second.status_code == 422
    assert "No Presidential Suite rooms available" in second.json()["detail"]

    client.post(f"/bookings/{first['id']}/cancel", headers=code_header(first))
    assert client.post("/bookings", json=_body(guest_json, room_type="presidential")).status_code == 201


def test_different_guests_get_different_rooms(client, guest_json):
    bookings = [_book(client, guest_json, room_type="deluxe") for _ in range(3)]
    rooms = {_pay(client, b).json()["room_number"] for b in bookings}
    assert len(rooms) == 3


def test_category_too_small_for_guests(client, guest_json):
    r = client.post("/bookings", json=_body(guest_json, guests_count=3))
    assert r.status_code == 422
    assert "fits 2" in r.json()["detail"]


# ---------- Занятость ----------
def test_occupancy_today_and_for_dates(client, guest_json):
    today = client.get("/occupancy").json()
    assert (today["total"], today["occupied"], today["free"]) == (60, 0, 60)

    _book(client, guest_json, room_type="superior")
    occ = client.get("/occupancy", params={"check_in": "2027-01-11", "check_out": "2027-01-12"}).json()
    assert (occ["occupied"], occ["free"]) == (1, 59)
    superior = next(c for c in occ["categories"] if c["type"] == "superior")
    assert (superior["total"], superior["occupied"], superior["free"]) == (19, 1, 18)

    after = client.get("/occupancy", params={"check_in": "2027-01-13", "check_out": "2027-01-14"}).json()
    assert after["occupied"] == 0  # гость выехал 13-го


# ---------- Автоотмена неоплаченных броней ----------
def test_unpaid_booking_expires_after_30_minutes(client, guest_json, clock):
    booking = _book(client, guest_json, room_type="presidential")
    assert booking["payment_deadline"].startswith("2027-01-04T09:30")

    clock.advance(minutes=29)
    assert (
        client.get(f"/bookings/{booking['id']}", headers=code_header(booking)).json()["status"] == "pending"
    )

    clock.advance(minutes=2)
    expired = client.get(f"/bookings/{booking['id']}", headers=code_header(booking)).json()
    assert expired["status"] == "expired"
    assert expired["payment_deadline"] is None
    assert _pay(client, booking).status_code == 409  # оплатить просроченную нельзя
    # люкс снова свободен
    assert client.post("/bookings", json=_body(guest_json, room_type="presidential")).status_code == 201
    notes = client.get(f"/bookings/{booking['id']}/notifications", headers=code_header(booking)).json()
    assert {n["channel"] for n in notes if n["event"] == "booking.expired"} == {"email", "sms"}


def test_paid_booking_does_not_expire(client, guest_json, clock):
    booking = _book(client, guest_json)
    _pay(client, booking)
    clock.advance(hours=5)
    assert (
        client.get(f"/bookings/{booking['id']}", headers=code_header(booking)).json()["status"] == "confirmed"
    )


# ---------- Даты ----------
def test_check_in_only_from_arrival_date(client, guest_json, admin, clock):
    booking = _book(client, guest_json)  # заезд 10 января, сегодня 4-е
    _pay(client, booking)
    early = client.post(f"/bookings/{booking['id']}/check-in", headers=admin)
    assert early.status_code == 422
    assert "possible from 2027-01-10" in early.json()["detail"]

    clock.set_day(date(2027, 1, 13))  # день выезда — поздно
    admin = _login(client)
    assert client.post(f"/bookings/{booking['id']}/check-in", headers=admin).status_code == 422

    clock.set_day(date(2027, 1, 11))  # опоздал на день, но ещё в датах брони — можно
    assert client.post(f"/bookings/{booking['id']}/check-in", headers=admin).json()["status"] == "checked_in"


def test_booking_today_can_check_in_today(client, guest_json, admin):
    booking = _book(client, guest_json, check_in="2027-01-04", check_out="2027-01-05")
    _pay(client, booking)
    assert client.post(f"/bookings/{booking['id']}/check-in", headers=admin).status_code == 200


def test_bookings_at_most_6_months_ahead(client, guest_json):
    ok = client.post("/bookings", json=_body(guest_json, check_in="2027-07-04", check_out="2027-07-05"))
    assert ok.status_code == 201
    too_far = client.post("/bookings", json=_body(guest_json, check_in="2027-07-05", check_out="2027-07-06"))
    assert too_far.status_code == 422
    assert "6 months ahead" in too_far.json()["detail"]


# ---------- Ошибки ----------
def test_invalid_transition_returns_409(client, guest_json, admin):
    booking = _book(client, guest_json)
    assert client.post(f"/bookings/{booking['id']}/check-in", headers=admin).status_code == 409


def test_paying_twice_returns_409(client, guest_json):
    booking = _book(client, guest_json)
    _pay(client, booking, "globalpay")
    assert _pay(client, booking, "globalpay").status_code == 409


def test_unknown_options_rejected(client, guest_json):
    assert client.post("/bookings", json=_body(guest_json, pricing_strategy="vip")).status_code == 422
    assert client.post("/bookings", json=_body(guest_json, extras=["spa"])).status_code == 422
    assert client.post("/bookings", json=_body(guest_json, room_type="penthouse")).status_code == 422
    assert client.post("/bookings", json=_body(guest_json, stay_type="hour")).status_code == 422


def test_unknown_provider_rejected(client, guest_json):
    booking = _book(client, guest_json)
    r = client.post(
        f"/bookings/{booking['id']}/pay", json={"provider": "paypal"}, headers=code_header(booking)
    )
    assert r.status_code == 422
    assert (
        client.get(f"/bookings/{booking['id']}", headers=code_header(booking)).json()["status"] == "pending"
    )


def test_not_found(client, admin):
    assert client.get("/bookings/999", headers=admin).status_code == 404
    assert client.get("/rooms/999", headers=admin).status_code == 404


def test_options(client):
    data = client.get("/options").json()
    assert "standard" in data["pricing_strategies"]
    assert data["payment_providers"] == ["globalpay", "kaspi"]
    assert data["stay_types"] == ["night", "day"]


# ---------- Страницы ----------
def test_web_ui_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="themeToggle"' in page.text
    assert 'data-lang="en"' in page.text
    for asset in ("theme.css", "styles.css", "app.js", "i18n.js"):
        assert client.get(f"/static/{asset}").status_code == 200


def test_docs_served_locally(client):
    page = client.get("/docs")
    assert page.status_code == 200
    assert "/static/swagger/swagger-ui-bundle.js" in page.text
    assert client.get("/openapi.json").status_code == 200


def test_frontend_is_not_cached_stale(client):
    for path in ("/", "/docs", "/static/app.js"):
        assert client.get(path).headers["cache-control"] == "no-cache"


def test_security_headers(client, admin):
    r = client.get("/")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert client.get("/bookings", headers=admin).headers["cache-control"] == "no-store"


# ---------- Регрессии, найденные при проверке кода ----------
def test_guest_name_of_spaces_rejected(client, guest_json):
    assert client.post("/bookings", json=_body({**guest_json, "full_name": "    "})).status_code == 422


def test_guest_fields_are_trimmed(client, guest_json):
    booking = _book(client, {**guest_json, "full_name": "  Olzhas  "})
    assert booking["guest_name"] == "Olzhas"


def test_oversized_input_rejected(client, guest_json):
    assert client.post("/bookings", json=_body({**guest_json, "full_name": "A" * 101})).status_code == 422
    assert client.post("/bookings", json=_body(guest_json, guests_count=11)).status_code == 422
    assert client.post("/bookings", json=_body(guest_json, extras=["breakfast"] * 11)).status_code == 422
