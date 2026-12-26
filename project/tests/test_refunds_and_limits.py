"""Возврат денег при отмене, лимит неоплаченных броней и отсутствие скидок."""

import sqlite3
from contextlib import closing
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.payments.adapters import GlobalPayAdapter, KaspiPayAdapter
from app.payments.gateway import PaymentResult, RefundRequest
from app.pricing.strategies import available_strategies, get_pricing_strategy
from tests.conftest import ADMIN_PASSWORD, code_header


@pytest.fixture
def body(guest_json) -> dict:
    return {
        "room_type": "comfort",
        "stay_type": "day",
        "guest": guest_json,
        "check_in": "2027-01-10",
        "check_out": "2027-01-12",
    }


def _paid(client, body, provider="kaspi") -> dict:
    booking = client.post("/bookings", json=body).json()
    r = client.post(
        f"/bookings/{booking['id']}/pay", json={"provider": provider}, headers=code_header(booking)
    )
    assert r.status_code == 200
    return booking


def _cancel(client, booking):
    return client.post(f"/bookings/{booking['id']}/cancel", headers=code_header(booking))


def _events(client, booking) -> list[str]:
    notes = client.get(f"/bookings/{booking['id']}/notifications", headers=code_header(booking)).json()
    return [n["event"] for n in notes]


# ---------- Возврат ----------
@pytest.mark.parametrize(
    "adapter, payment, prefix",
    [(KaspiPayAdapter(), "KASPI-1", "KASPI-R-"), (GlobalPayAdapter(), "gp_1", "gpr_")],
)
def test_adapters_unify_refunds(adapter, payment, prefix):
    ok = adapter.refund(RefundRequest(payment, Decimal("40000")))
    assert ok.success and ok.reference.startswith(prefix)
    bad = adapter.refund(RefundRequest("unknown", Decimal("40000")))
    assert not bad.success and bad.error


@pytest.mark.parametrize("provider, prefix", [("kaspi", "KASPI-R-"), ("globalpay", "gpr_")])
def test_cancelling_paid_booking_refunds_via_same_provider(client, body, provider, prefix):
    booking = _paid(client, body, provider)
    cancelled = _cancel(client, booking).json()
    assert cancelled["status"] == "cancelled"
    assert cancelled["refund_reference"].startswith(prefix)
    assert _events(client, booking).count("booking.refunded") == 2  # email и SMS


def test_full_amount_is_refunded_only_once(client, body, monkeypatch):
    refunds = []

    def spy(self, request):
        refunds.append(request.amount)
        return PaymentResult(success=True, reference="R-1")

    monkeypatch.setattr(KaspiPayAdapter, "refund", spy)
    booking = _paid(client, body)
    assert _cancel(client, booking).status_code == 200
    assert _cancel(client, booking).status_code == 409
    assert refunds == [Decimal(booking["total_price"])]


def test_unpaid_booking_is_cancelled_without_refund(client, body):
    booking = client.post("/bookings", json=body).json()
    assert _cancel(client, booking).json()["refund_reference"] is None
    assert "booking.refunded" not in _events(client, booking)


@pytest.mark.parametrize("day, refunded", [(10, True), (11, False)])
def test_refund_only_until_check_in_day(client, body, clock, day, refunded):
    booking = _paid(client, body)
    clock.set_day(date(2027, 1, day))
    cancelled = _cancel(client, booking).json()
    assert cancelled["status"] == "cancelled"
    assert (cancelled["refund_reference"] is not None) is refunded


def test_failed_refund_keeps_booking_active(client, body, monkeypatch):
    monkeypatch.setattr(
        KaspiPayAdapter, "refund", lambda self, request: PaymentResult(success=False, error="bank is down")
    )
    booking = _paid(client, body)
    assert _cancel(client, booking).status_code == 402
    current = client.get(f"/bookings/{booking['id']}", headers=code_header(booking)).json()
    assert current["status"] == "confirmed" and current["refund_reference"] is None


def test_v3_database_is_migrated_and_old_payment_can_be_refunded(db_path, client, clock, body):
    booking = _paid(client, body, "globalpay")
    with closing(sqlite3.connect(db_path)) as conn:  # откатываем схему к v3
        for column in ("payment_provider", "refund_reference", "client_ip"):
            conn.execute(f"ALTER TABLE bookings DROP COLUMN {column}")
        conn.execute("PRAGMA user_version = 3")
        conn.commit()
    app = create_app(
        today=lambda: clock.today,
        now=lambda: clock.now,
        database_path=db_path,
        admin_password=ADMIN_PASSWORD,
    )
    assert _cancel(TestClient(app), booking).json()["refund_reference"].startswith("gpr_")


# ---------- Лимит неоплаченных броней ----------
def test_unpaid_limit_blocks_fourth_booking(client, body):
    bookings = [client.post("/bookings", json=body).json() for _ in range(3)]
    blocked = client.post("/bookings", json=body)
    assert blocked.status_code == 429
    assert "unpaid" in blocked.json()["detail"]
    assert client.post("/bookings/quote", json=body).status_code == 200  # цену смотреть можно

    _cancel(client, bookings[0])  # отмена освобождает место в лимите
    assert client.post("/bookings", json=body).status_code == 201


def test_paid_and_expired_bookings_do_not_count(client, body, clock):
    for _ in range(4):
        _paid(client, body)
    for _ in range(3):
        client.post("/bookings", json=body)
    assert client.post("/bookings", json=body).status_code == 429
    clock.advance(minutes=31)
    assert client.post("/bookings", json=body).status_code == 201


def test_limit_is_per_client_and_ipv6_network(client, body):
    def book(ip):
        return TestClient(client.app, client=(ip, 50000)).post("/bookings", json=body).status_code

    assert [book(f"2001:db8:1:1::{i}") for i in range(1, 5)] == [201, 201, 201, 429]
    assert book("2001:db8:1:2::1") == 201  # другая сеть
    assert book("203.0.113.5") == 201


def test_client_ip_is_not_exposed(client, body, admin):
    created = client.post("/bookings", json=body).json()
    assert "client_ip" not in created
    assert "client_ip" not in client.get("/bookings", headers=admin).json()[0]


# ---------- Скидок нет ----------
def test_no_strategy_is_cheaper_than_price_list():
    assert "long_stay" not in available_strategies()
    rate, start, end = Decimal("20000"), date(2027, 1, 10), date(2027, 2, 9)
    for name in available_strategies():
        assert get_pricing_strategy(name).calculate(rate, start, end) >= rate * 30


def test_long_stay_discount_is_rejected_by_api(client, body):
    long_stay = {**body, "check_out": "2027-01-20", "pricing_strategy": "long_stay"}
    assert client.post("/bookings/quote", json=long_stay).status_code == 422
