"""Точка входа FastAPI. Запуск: uvicorn app.main:app --reload"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import routes_bookings, routes_rooms
from app.api.container import build_container
from app.core.config import Settings
from app.core.exceptions import (
    DomainError,
    InvalidTransitionError,
    NotFoundError,
    PaymentError,
    ValidationError,
)

STATIC_DIR = Path(__file__).parent / "static"

_STATUS_BY_ERROR: dict[type[DomainError], int] = {
    NotFoundError: 404,
    ValidationError: 422,
    InvalidTransitionError: 409,
    PaymentError: 402,
}


def create_app(today: Callable[[], date] = date.today, database_path: str | None = None) -> FastAPI:
    app = FastAPI(
        title=Settings().app_name,
        version="0.1.0",
        description="REST API системы бронирования отелей. Курсовой проект по паттернам проектирования.",
        docs_url=None,  # свой /docs: локальный Swagger UI + светлая/тёмная тема
        redoc_url=None,
    )
    app.state.container = build_container(today, database_path)

    @app.exception_handler(DomainError)
    async def handle_domain_error(_: Request, exc: DomainError) -> JSONResponse:
        code = next((c for t, c in _STATUS_BY_ERROR.items() if isinstance(exc, t)), 400)
        return JSONResponse(status_code=code, content={"detail": str(exc)})

    app.include_router(routes_rooms.router)
    app.include_router(routes_bookings.router)

    @app.middleware("http")
    async def no_stale_frontend(request: Request, call_next):
        # Браузер обязан перепроверять страницу и скрипты у сервера (по ETag),
        # иначе после обновления проекта Chrome может показывать старую версию из кэша
        response = await call_next(request)
        path = request.url.path
        if path in ("/", "/docs") or path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/docs", include_in_schema=False)
    def docs() -> FileResponse:
        return FileResponse(STATIC_DIR / "docs.html")

    return app


app = create_app()
