"""
Вход администратора и определение того, кто делает запрос.

* Пароль админа берётся из ADMIN_PASSWORD. Если переменная не задана,
  при запуске генерируется случайный пароль и печатается в консоль сервера.
* После входа выдаётся случайный токен (Bearer) с ограниченным сроком жизни.
* Подбор пароля ограничен: после 5 неудачных попыток с одного IP вход
  блокируется на 5 минут.
* Гость подтверждает бронь заголовком X-Booking-Code.
"""

from __future__ import annotations

import hmac
import ipaddress
import logging
import secrets
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi import Request

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, TooManyAttemptsError
from app.services.access_proxy import ANONYMOUS, AdminPrincipal, GuestPrincipal, Principal

logger = logging.getLogger("hotel.security")

BOOKING_CODE_HEADER = "X-Booking-Code"


class AdminAuthenticator:
    def __init__(
        self,
        password: str | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        settings: Settings | None = None,
    ) -> None:
        cfg = settings or Settings()
        self._password = password or cfg.admin_password or self._generate_password()
        self._now = now
        self._session = timedelta(hours=cfg.admin_session_hours)
        self._max_failures = cfg.admin_max_failed_logins
        self._lockout = timedelta(minutes=cfg.admin_lockout_minutes)
        self._tokens: dict[str, datetime] = {}
        self._failures: dict[str, list[datetime]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _generate_password() -> str:
        password = secrets.token_urlsafe(9)
        logger.warning("ADMIN_PASSWORD is not set. Generated admin password for this run: %s", password)
        print(f"\n  >>> Admin password for /admin: {password}  (set ADMIN_PASSWORD to fix it)\n", flush=True)
        return password

    def login(self, password: str, client: str) -> tuple[str, datetime]:
        now = self._now()
        with self._lock:
            recent = [t for t in self._failures.get(client, []) if now - t < self._lockout]
            self._failures[client] = recent
            if len(recent) >= self._max_failures:
                raise TooManyAttemptsError("Too many failed attempts. Try again in a few minutes")
            if not hmac.compare_digest(password.encode(), self._password.encode()):
                recent.append(now)
                raise AuthenticationError("Wrong password")
            self._failures.pop(client, None)
            token = secrets.token_urlsafe(32)
            expires = now + self._session
            self._tokens[token] = expires
            return token, expires

    def logout(self, token: str) -> None:
        with self._lock:
            self._tokens.pop(token, None)

    def is_valid(self, token: str) -> bool:
        with self._lock:
            expires = self._tokens.get(token)
            if expires is None:
                return False
            if expires <= self._now():
                del self._tokens[token]
                return False
            return True


def client_key(request: Request) -> str:
    """
    Кого считать одним клиентом в лимитах: IPv4-адрес или сеть IPv6 /64.
    Провайдер выдаёт абоненту целую сеть /64, поэтому перебор её адресов лимит не обходит.
    """
    host = request.client.host if request.client else "unknown"
    try:
        address = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return host
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


def bearer_token(request: Request) -> str | None:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


def resolve_principal(request: Request, auth: AdminAuthenticator) -> Principal:
    token = bearer_token(request)
    if token is not None:
        if not auth.is_valid(token):
            raise AuthenticationError("Session expired, please log in again")
        return AdminPrincipal()
    code = request.headers.get(BOOKING_CODE_HEADER)
    if code:
        return GuestPrincipal(access_code=code[:64])
    return ANONYMOUS
