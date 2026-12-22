"""Точка входа FastAPI. Запуск: uvicorn app.main:app --reload"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api import routes_bookings, routes_rooms
from app.api.container import build_container
from app.core.config import Settings
from app.core.exceptions import (
    AuthenticationError,
    DomainError,
    InvalidTransitionError,
    NotFoundError,
    PaymentError,
    PermissionDeniedError,
    TooManyAttemptsError,
    UnpaidLimitError,
    ValidationError,
)

STATIC_DIR = Path(__file__).parent / "static"

_STATUS_BY_ERROR: dict[type[DomainError], int] = {
    AuthenticationError: 401,
    PermissionDeniedError: 403,
    TooManyAttemptsError: 429,
    UnpaidLimitError: 429,
    NotFoundError: 404,
    ValidationError: 422,
    InvalidTransitionError: 409,
    PaymentError: 402,
}


def _error_response(code: int, detail: object, headers: dict[str, str] | None = None) -> Response:
    """JSON только из ASCII: «битый» Unicode из запроса экранируется, а не роняет ответ с ошибкой 500."""
    body = json.dumps({"detail": detail})
    return Response(body, status_code=code, headers=headers, media_type="application/json")


def _utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(
    today: Callable[[], date] = date.today,
    database_path: str | None = None,
    now: Callable[[], datetime] = _utc_now,
    admin_password: str | None = None,
) -> FastAPI:
    app = FastAPI(
        title=Settings().app_name,
        version="0.1.0",
        description="REST API системы бронирования отелей. Курсовой проект по паттернам проектирования.",
        docs_url=None,  # свой /docs: локальный Swagger UI + светлая/тёмная тема
        redoc_url=None,
    )
    app.state.container = build_container(today, database_path, now, admin_password)

    @app.exception_handler(DomainError)
    async def handle_domain_error(_: Request, exc: DomainError) -> Response:
        code = next((c for t, c in _STATUS_BY_ERROR.items() if isinstance(exc, t)), 400)
        headers = {"WWW-Authenticate": "Bearer"} if code == 401 else None
        return _error_response(code, str(exc), headers)

    @app.exception_handler(RequestValidationError)
    async def handle_invalid_input(_: Request, exc: RequestValidationError) -> Response:
        # Стандартный обработчик возвращает и само значение (input): на NaN и «битом» Unicode
        # это давало ошибку 500, а при входе администратора в ответ попадал введённый пароль.
        detail = [{"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]
        return _error_response(422, detail)

    app.include_router(routes_rooms.router)
    app.include_router(routes_bookings.router)
    app.include_router(routes_bookings.admin_router)

    @app.middleware("http")
    async def no_stale_frontend(request: Request, call_next):
        # Браузер обязан перепроверять страницу и скрипты у сервера (по ETag),
        # иначе после обновления проекта Chrome может показывать старую версию из кэша
        response = await call_next(request)
        path = request.url.path
        if path in ("/", "/docs", "/admin") or path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        elif path.startswith(("/bookings", "/admin/", "/notifications", "/rooms")):
            # ответы с персональными данными и токенами не кэшируем вообще
            response.headers["Cache-Control"] = "no-store"
        # Базовые заголовки безопасности
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/admin", include_in_schema=False)
    def admin_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "admin.html")

    @app.get("/docs", include_in_schema=False)
    def docs() -> FileResponse:
        return FileResponse(STATIC_DIR / "docs.html")

    return app


logging.basicConfig(level=logging.INFO)
app = create_app()
