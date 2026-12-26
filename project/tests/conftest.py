import os
import tempfile
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

# До импорта приложения: модуль app.main создаёт приложение при импорте,
# поэтому база и пароль админа не должны попасть в рабочую папку проекта
os.environ.setdefault("DATABASE_PATH", os.path.join(tempfile.mkdtemp(), "import.db"))
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-password")

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.booking import Guest
from app.main import create_app

TODAY = date(2027, 1, 4)  # понедельник, январь — не высокий сезон
ADMIN_PASSWORD = "test-admin-password"


@dataclass
class Clock:
    """Управляемые «часы» для тестов: можно перевести дату и время вперёд."""

    today: date = TODAY
    now: datetime = datetime(2027, 1, 4, 9, 0, tzinfo=UTC)

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)
        self.today = self.now.date()

    def set_day(self, day: date) -> None:
        self.today = day
        self.now = datetime(day.year, day.month, day.day, 9, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fresh_settings():
    Settings.reset()
    yield
    Settings.reset()


@pytest.fixture
def db_path(tmp_path) -> str:
    return str(tmp_path / "test.db")


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def client(db_path, clock) -> TestClient:
    app = create_app(
        today=lambda: clock.today,
        now=lambda: clock.now,
        database_path=db_path,
        admin_password=ADMIN_PASSWORD,
    )
    return TestClient(app)


@pytest.fixture
def admin(client) -> dict:
    """Заголовки администратора."""
    token = client.post("/admin/login", json={"password": ADMIN_PASSWORD}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def guest() -> Guest:
    return Guest(full_name="Olzhas Test", email="olzhas@example.com", phone="+77011234567")


@pytest.fixture
def guest_json() -> dict:
    return {"full_name": "Olzhas Test", "email": "olzhas@example.com", "phone": "+77011234567"}


def code_header(booking: dict) -> dict:
    """Заголовок гостя с кодом из ответа на создание брони."""
    return {"X-Booking-Code": booking["access_code"]}
