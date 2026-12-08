"""Общие фикстуры тестов.

Окружение задаётся до импорта приложения, поэтому настройки читают уже
тестовые значения (SQLite во временном каталоге, дешёвый bcrypt, mock-провайдеры).
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

TMP_DIR = Path(tempfile.mkdtemp(prefix="motionclips-test-"))

os.environ.update(
    {
        "APP_ENV": "test",
        "APP_DEBUG": "false",
        "APP_SECRET_KEY": "test-secret-key-not-for-production-0123456789",
        "DATABASE_URL": f"sqlite+pysqlite:///{(TMP_DIR / 'test.db').as_posix()}",
        "DATABASE_ECHO": "false",
        "AUTH_BCRYPT_ROUNDS": "4",
        "AUTH_EMAIL_CONFIRMATION_REQUIRED": "false",
        "STORAGE_LOCAL_ROOT": (TMP_DIR / "storage").as_posix(),
        "PROVIDER_LIVE_MODE": "false",
    }
)

from fastapi.testclient import TestClient  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema() -> None:
    import app.db.models  # noqa: F401  (регистрирует таблицы)

    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def _clean_tables():
    """Каждый тест начинается с пустой БД."""
    yield
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def register_user(
    client: TestClient,
    email: str = "creator@example.com",
    password: str = "Sup3rSecret!",
    display_name: str = "Creator",
) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}
