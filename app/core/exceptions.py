"""Доменные исключения. API-слой переводит их в HTTP-коды."""


class DomainError(Exception):
    """Базовое исключение предметной области."""


class NotFoundError(DomainError):
    """Сущность не найдена."""


class ValidationError(DomainError):
    """Нарушено бизнес-правило при создании брони."""


class InvalidTransitionError(DomainError):
    """Недопустимый переход между состояниями брони."""


class PaymentError(DomainError):
    """Платёж отклонён или провайдер недоступен."""
