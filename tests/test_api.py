"""Интеграционные тесты REST API: сценарий целиком через фасад."""


def _room(client, number="101", type_="standard", rate=20000):
    r = client.post("/rooms", json={"type": type_, "number": number, "base_rate": rate})
    assert r.status_code == 201, r.text
    return r.json()


def _booking_body(room_id, guest_json, **overrides):
    body = {
        "room_id": room_id,
        "guest": guest_json,
        "check_in": "2027-01-10",
        "check_out": "2027-01-13",
        "guests_count": 2,
        "extras": ["breakfast"],
        "pricing_strategy": "standard",
    }
    body.update(overrides)
    return body


def test_create_and_list_rooms(client):
    _room(client, "101")
    _room(client, "201", "suite", 50000)
    rooms = client.get("/rooms").json()
    assert [r["type"] for r in rooms] == ["standard", "suite"]
    assert rooms[1]["capacity"] == 4


def test_duplicate_room_number_rejected(client):
    _room(client, "101")
    assert client.post("/rooms", json={"type": "deluxe", "number": "101", "base_rate": 1}).status_code == 422


def test_quote_does_not_create_booking(client, guest_json):
    room = _room(client)
    q = client.post("/bookings/quote", json=_booking_body(room["id"], guest_json)).json()
    assert q["total"] == "90000"  # 60000 + завтрак 5000*2*3
    assert client.get("/bookings").json() == []


def test_full_booking_flow(client, guest_json):
    room = _room(client)
    booking = client.post("/bookings", json=_booking_body(room["id"], guest_json)).json()
    assert booking["status"] == "pending"

    bid = booking["id"]
    paid = client.post(f"/bookings/{bid}/pay", json={"provider": "kaspi"}).json()
    assert paid["status"] == "confirmed"
    assert paid["payment_reference"].startswith("KASPI-")

    assert client.post(f"/bookings/{bid}/check-in").json()["status"] == "checked_in"
    assert client.post(f"/bookings/{bid}/check-out").json()["status"] == "completed"

    events = [n["event"] for n in client.get("/notifications").json() if n["channel"] == "email"]
    assert events == ["booking.created", "booking.confirmed", "guest.checked_in", "guest.checked_out"]


def test_double_booking_rejected_and_cancel_frees_room(client, guest_json):
    room = _room(client)
    first = client.post("/bookings", json=_booking_body(room["id"], guest_json)).json()
    assert client.post("/bookings", json=_booking_body(room["id"], guest_json)).status_code == 422

    client.post(f"/bookings/{first['id']}/cancel")
    assert client.post("/bookings", json=_booking_body(room["id"], guest_json)).status_code == 201


def test_availability_search(client, guest_json):
    a = _room(client, "101")
    _room(client, "102")
    client.post("/bookings", json=_booking_body(a["id"], guest_json))
    free = client.get("/rooms/available", params={"check_in": "2027-01-11", "check_out": "2027-01-12"}).json()
    assert [r["number"] for r in free] == ["102"]


def test_invalid_transition_returns_409(client, guest_json):
    room = _room(client)
    bid = client.post("/bookings", json=_booking_body(room["id"], guest_json)).json()["id"]
    assert client.post(f"/bookings/{bid}/check-in").status_code == 409


def test_paying_twice_returns_409(client, guest_json):
    room = _room(client)
    bid = client.post("/bookings", json=_booking_body(room["id"], guest_json)).json()["id"]
    client.post(f"/bookings/{bid}/pay", json={"provider": "globalpay"})
    assert client.post(f"/bookings/{bid}/pay", json={"provider": "globalpay"}).status_code == 409


def test_unknown_options_rejected(client, guest_json):
    room = _room(client)
    body = _booking_body(room["id"], guest_json, pricing_strategy="vip")
    assert client.post("/bookings", json=body).status_code == 422
    body = _booking_body(room["id"], guest_json, extras=["spa"])
    assert client.post("/bookings", json=body).status_code == 422


def test_unknown_provider_rejected(client, guest_json):
    room = _room(client)
    bid = client.post("/bookings", json=_booking_body(room["id"], guest_json)).json()["id"]
    assert client.post(f"/bookings/{bid}/pay", json={"provider": "paypal"}).status_code == 422
    assert client.get(f"/bookings/{bid}").json()["status"] == "pending"


def test_not_found(client):
    assert client.get("/bookings/999").status_code == 404
    assert client.get("/rooms/999").status_code == 404


def test_options(client):
    data = client.get("/options").json()
    assert "dynamic" in data["pricing_strategies"]
    assert data["payment_providers"] == ["globalpay", "kaspi"]


def test_web_ui_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="themeToggle"' in page.text
    assert 'data-lang="en"' in page.text
    assert client.get("/static/i18n.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200


def test_docs_served_locally(client):
    page = client.get("/docs")
    assert page.status_code == 200
    assert "/static/swagger/swagger-ui-bundle.js" in page.text
    assert client.get("/static/swagger/swagger-ui-bundle.js").status_code == 200
    assert client.get("/openapi.json").status_code == 200
