"""
Секретный код брони: им гость подтверждает, что бронь его.

* Код показывается гостю один раз, при создании брони.
* В базе хранится только SHA-256 хэш: утечка базы не раскрывает коды.
* 10 символов из 31-символьного алфавита дают около 49,5 бит случайности,
  поэтому перебрать код через API нереально.
* Сравнение идёт за постоянное время (hmac.compare_digest), чтобы
  по времени ответа нельзя было подбирать код посимвольно.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

# Без похожих символов (0/O, 1/I/L), чтобы код было легко переписать
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_LENGTH = 10


def generate_code() -> str:
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(_LENGTH))
    return f"{raw[:5]}-{raw[5:]}"


def normalize(code: str) -> str:
    """Регистр, пробелы и дефисы не важны: «k7qf2 9mzra» == «K7QF2-9MZRA»."""
    return "".join(ch for ch in code.upper() if ch.isalnum())


def hash_code(code: str) -> str:
    return hashlib.sha256(normalize(code).encode()).hexdigest()


def verify_code(code: str | None, expected_hash: str) -> bool:
    if not code or not expected_hash:
        return False
    return hmac.compare_digest(hash_code(code), expected_hash)
