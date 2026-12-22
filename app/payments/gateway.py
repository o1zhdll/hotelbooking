"""Целевой интерфейс оплаты, с которым работает наша система (Target в терминах Adapter)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PaymentRequest:
    booking_id: int
    amount: Decimal
    currency: str
    payer_email: str
    payer_phone: str


@dataclass(frozen=True)
class RefundRequest:
    payment_reference: str  # что возвращаем: ссылка на исходный платёж
    amount: Decimal


@dataclass(frozen=True)
class PaymentResult:
    success: bool
    reference: str | None = None
    error: str | None = None


class PaymentGateway(ABC):
    @abstractmethod
    def pay(self, request: PaymentRequest) -> PaymentResult: ...

    @abstractmethod
    def refund(self, request: RefundRequest) -> PaymentResult: ...
