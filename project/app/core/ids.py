"""Проверка, что сущность уже сохранена и у неё есть id."""


def require_id(value: int | None) -> int:
    """Номера и брони получают id при сохранении; дальше по коду id обязан быть."""
    if value is None:
        raise ValueError("Entity is not saved yet")
    return value
