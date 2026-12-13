from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.booking import Guest
from app.main import create_app

TODAY = date(2027, 1, 4)  # понедельник, январь — не высокий сезон


@pytest.fixture(autouse=True)
def fresh_settings():
    Settings.reset()
    yield
    Settings.reset()


@pytest.fixture
def db_path(tmp_path) -> str:
    return str(tmp_path / "test.db")


@pytest.fixture
def client(db_path) -> TestClient:
    return TestClient(create_app(today=lambda: TODAY, database_path=db_path))


@pytest.fixture
def guest() -> Guest:
    return Guest(full_name="Olzhas Test", email="olzhas@example.com", phone="+77011234567")


@pytest.fixture
def guest_json() -> dict:
    return {"full_name": "Olzhas Test", "email": "olzhas@example.com", "phone": "+77011234567"}
