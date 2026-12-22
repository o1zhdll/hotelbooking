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


class UnpaidLimitError(DomainError):
    """У клиента слишком много неоплаченных броней (HTTP 429)."""


class AuthenticationError(DomainError):
    """Нет учётных данных или они неверны (HTTP 401)."""


class PermissionDeniedError(DomainError):
    """Учётные данные верны, но прав на действие нет (HTTP 403)."""


class TooManyAttemptsError(DomainError):
    """Слишком много неудачных попыток входа (HTTP 429)."""
