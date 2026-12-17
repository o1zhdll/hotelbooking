"""Интеграционные тесты REST API: сценарии целиком через фасад и SQLite."""


def _body(guest_json, **overrides):
    body = {
        "room_type": "comfort",
        "stay_type": "night",
        "guest": guest_json,
        "check_in": "2027-01-10",
        "check_out": "2027-01-13",
        "guests_count": 2,
        "extras": ["breakfast"],
    }
    body.update(overrides)
    return body


# ---------- Номерной фонд ----------
def test_hotel_has_60_rooms(client):
    rooms = client.get("/rooms").json()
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


def test_rooms_cannot_be_added_via_api(client):
    assert client.post("/rooms", json={"type": "comfort", "number": "999", "base_rate": 1}).status_code == 405


# ---------- Цена ----------
def test_quote_night(client, guest_json):
    q = client.post("/bookings/quote", json=_body(guest_json)).json()
    assert q["total"] == "90000"  # 20000 * 3 + завтрак 5000 * 2 * 3
    assert client.get("/bookings").json() == []


def test_quote_day_is_2_2_times(client, guest_json):
    q = client.post("/bookings/quote", json=_body(guest_json, stay_type="day", extras=[])).json()
    assert q["total"] == "132000"  # 20000 * 2.2 * 3


# ---------- Бронь по категории, номер после оплаты ----------
def test_room_number_hidden_until_paid(client, guest_json):
    booking = client.post("/bookings", json=_body(guest_json)).json()
    assert booking["status"] == "pending"
    assert booking["room_number"] is None
    assert (booking["check_in_time"], booking["check_out_time"]) == ("20:00", "10:00")

    paid = client.post(f"/bookings/{booking['id']}/pay", json={"provider": "kaspi"}).json()
    assert paid["status"] == "confirmed"
    assert paid["room_number"] in {f"{f}{n:02d}" for f in (1, 2, 3) for n in range(1, 11)}

    confirmed = [n for n in client.get("/notifications").json() if n["event"] == "booking.confirmed"]
    assert confirmed and all(n["room"] == paid["room_number"] for n in confirmed)


def test_full_lifecycle(client, guest_json):
    bid = client.post("/bookings", json=_body(guest_json)).json()["id"]
    client.post(f"/bookings/{bid}/pay", json={"provider": "globalpay"})
    assert client.post(f"/bookings/{bid}/check-in").json()["status"] == "checked_in"
    assert client.post(f"/bookings/{bid}/check-out").json()["status"] == "completed"
    events = [n["event"] for n in client.get("/notifications").json() if n["channel"] == "email"]
    assert events == ["booking.created", "booking.confirmed", "guest.checked_in", "guest.checked_out"]


def test_presidential_suite_sold_out_and_freed_by_cancel(client, guest_json):
    body = _body(guest_json, room_type="presidential")
    first = client.post("/bookings", json=body).json()
    second = client.post("/bookings", json=body)
    assert second.status_code == 422
    assert "No Presidential Suite rooms available" in second.json()["detail"]

    client.post(f"/bookings/{first['id']}/cancel")
    assert client.post("/bookings", json=body).status_code == 201


def test_different_guests_get_different_rooms(client, guest_json):
    ids = [
        client.post("/bookings", json=_body(guest_json, room_type="deluxe")).json()["id"] for _ in range(3)
    ]
    rooms = {client.post(f"/bookings/{i}/pay", json={"provider": "kaspi"}).json()["room_number"] for i in ids}
    assert len(rooms) == 3


def test_category_too_small_for_guests(client, guest_json):
    r = client.post("/bookings", json=_body(guest_json, guests_count=3))
    assert r.status_code == 422
    assert "fits 2" in r.json()["detail"]


# ---------- Занятость ----------
def test_occupancy_today_and_for_dates(client, guest_json):
    today = client.get("/occupancy").json()
    assert (today["total"], today["occupied"], today["free"]) == (60, 0, 60)

    client.post("/bookings", json=_body(guest_json, room_type="superior"))
    occ = client.get("/occupancy", params={"check_in": "2027-01-11", "check_out": "2027-01-12"}).json()
    assert (occ["occupied"], occ["free"]) == (1, 59)
    superior = next(c for c in occ["categories"] if c["type"] == "superior")
    assert (superior["total"], superior["occupied"], superior["free"]) == (19, 1, 18)

    after = client.get("/occupancy", params={"check_in": "2027-01-13", "check_out": "2027-01-14"}).json()
    assert after["occupied"] == 0  # гость выехал 13-го


# ---------- Ошибки ----------
def test_invalid_transition_returns_409(client, guest_json):
    bid = client.post("/bookings", json=_body(guest_json)).json()["id"]
    assert client.post(f"/bookings/{bid}/check-in").status_code == 409


def test_paying_twice_returns_409(client, guest_json):
    bid = client.post("/bookings", json=_body(guest_json)).json()["id"]
    client.post(f"/bookings/{bid}/pay", json={"provider": "globalpay"})
    assert client.post(f"/bookings/{bid}/pay", json={"provider": "globalpay"}).status_code == 409


def test_unknown_options_rejected(client, guest_json):
    assert client.post("/bookings", json=_body(guest_json, pricing_strategy="vip")).status_code == 422
    assert client.post("/bookings", json=_body(guest_json, extras=["spa"])).status_code == 422
    assert client.post("/bookings", json=_body(guest_json, room_type="penthouse")).status_code == 422
    assert client.post("/bookings", json=_body(guest_json, stay_type="hour")).status_code == 422


def test_unknown_provider_rejected(client, guest_json):
    bid = client.post("/bookings", json=_body(guest_json)).json()["id"]
    assert client.post(f"/bookings/{bid}/pay", json={"provider": "paypal"}).status_code == 422
    assert client.get(f"/bookings/{bid}").json()["status"] == "pending"


def test_not_found(client):
    assert client.get("/bookings/999").status_code == 404
    assert client.get("/rooms/999").status_code == 404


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


# ---------- Регрессии, найденные при проверке кода ----------
def test_guest_name_of_spaces_rejected(client, guest_json):
    assert client.post("/bookings", json=_body({**guest_json, "full_name": "    "})).status_code == 422


def test_guest_fields_are_trimmed(client, guest_json):
    booking = client.post("/bookings", json=_body({**guest_json, "full_name": "  Olzhas  "})).json()
    assert booking["guest_name"] == "Olzhas"


def test_oversized_input_rejected(client, guest_json):
    assert client.post("/bookings", json=_body({**guest_json, "full_name": "A" * 101})).status_code == 422
    assert client.post("/bookings", json=_body(guest_json, guests_count=11)).status_code == 422
    assert client.post("/bookings", json=_body(guest_json, extras=["breakfast"] * 11)).status_code == 422
