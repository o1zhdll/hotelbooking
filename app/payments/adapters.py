"""
Паттерн: ADAPTER (структурный).

KaspiPayClient и GlobalPayApi имеют разные сигнатуры, единицы измерения
суммы и форматы ответа. Адаптеры приводят их к единому интерфейсу
PaymentGateway, поэтому сервис бронирования не зависит от конкретного SDK
(принцип инверсии зависимостей, DIP).
"""

from __future__ import annotations

from decimal import Decimal

from app.payments.gateway import PaymentGateway, PaymentRequest, PaymentResult, RefundRequest
from app.payments.third_party import GlobalPayApi, KaspiPayClient


class KaspiPayAdapter(PaymentGateway):
    def __init__(self, client: KaspiPayClient | None = None) -> None:
        self._client = client or KaspiPayClient()

    def pay(self, request: PaymentRequest) -> PaymentResult:
        response = self._client.make_transfer(
            phone=request.payer_phone,
            amount_tenge=int(request.amount),
            comment=f"Booking #{request.booking_id}",
        )
        if response.get("status") == "SUCCESS":
            return PaymentResult(success=True, reference=response["txn"])
        return PaymentResult(success=False, error=response.get("reason", "Kaspi rejected payment"))

    def refund(self, request: RefundRequest) -> PaymentResult:
        response = self._client.return_transfer(
            txn=request.payment_reference, amount_tenge=int(request.amount)
        )
        if response.get("status") == "SUCCESS":
            return PaymentResult(success=True, reference=response["txn"])
        return PaymentResult(success=False, error=response.get("reason", "Kaspi rejected refund"))


class GlobalPayAdapter(PaymentGateway):
    def __init__(self, api: GlobalPayApi | None = None) -> None:
        self._api = api or GlobalPayApi()

    def pay(self, request: PaymentRequest) -> PaymentResult:
        charge = self._api.charge(
            amount_minor=int(request.amount * Decimal(100)),
            currency=request.currency,
            email=request.payer_email,
            reference=f"booking-{request.booking_id}",
        )
        if charge.succeeded:
            return PaymentResult(success=True, reference=charge.id)
        return PaymentResult(success=False, error=charge.failure_message)

    def refund(self, request: RefundRequest) -> PaymentResult:
        refund = self._api.create_refund(
            charge_id=request.payment_reference, amount_minor=int(request.amount * Decimal(100))
        )
        if refund.succeeded:
            return PaymentResult(success=True, reference=refund.id)
        return PaymentResult(success=False, error=refund.failure_message)


_GATEWAYS: dict[str, type[PaymentGateway]] = {
    "kaspi": KaspiPayAdapter,
    "globalpay": GlobalPayAdapter,
}


def available_providers() -> list[str]:
    return sorted(_GATEWAYS)


def get_payment_gateway(provider: str) -> PaymentGateway:
    try:
        return _GATEWAYS[provider]()
    except KeyError as exc:
        raise ValueError(
            f"Unknown payment provider '{provider}'. Available: {available_providers()}"
        ) from exc
