"""
Имитация сторонних платёжных SDK. Их интерфейсы несовместимы
друг с другом и с нашим PaymentGateway, а менять их мы не можем.
Поэтому их подключают через адаптеры (adapters.py).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass


class KaspiPayClient:
    """Принимает сумму в тенге целым числом и телефон, возвращает dict."""

    def make_transfer(self, phone: str, amount_tenge: int, comment: str) -> dict:
        if amount_tenge <= 0:
            return {"status": "REJECTED", "reason": "invalid amount"}
        return {"status": "SUCCESS", "txn": f"KASPI-{uuid.uuid4().hex[:10].upper()}", "comment": comment}

    def return_transfer(self, txn: str, amount_tenge: int) -> dict:
        if not txn.startswith("KASPI-") or amount_tenge <= 0:
            return {"status": "REJECTED", "reason": "unknown transaction or invalid amount"}
        return {"status": "SUCCESS", "txn": f"KASPI-R-{uuid.uuid4().hex[:10].upper()}"}


@dataclass
class GlobalPayCharge:
    id: str
    succeeded: bool
    failure_message: str | None = None


class GlobalPayApi:
    """Международный провайдер: сумма в центах (минимальных единицах) + валюта."""

    def charge(self, amount_minor: int, currency: str, email: str, reference: str) -> GlobalPayCharge:
        if amount_minor <= 0:
            return GlobalPayCharge(id="", succeeded=False, failure_message="amount must be positive")
        return GlobalPayCharge(id=f"gp_{uuid.uuid4().hex[:12]}", succeeded=True)

    def create_refund(self, charge_id: str, amount_minor: int) -> GlobalPayCharge:
        if not charge_id.startswith("gp_") or amount_minor <= 0:
            return GlobalPayCharge(id="", succeeded=False, failure_message="unknown charge or invalid amount")
        return GlobalPayCharge(id=f"gpr_{uuid.uuid4().hex[:12]}", succeeded=True)
