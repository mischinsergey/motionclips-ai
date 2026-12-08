"""Подключение к БД и сессии.

Целевая СУБД — PostgreSQL (ТЗ §10.1). SQLite используется для локальной
разработки и тестов через тот же SQLAlchemy-слой (ADR-009).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


def _engine_kwargs(url: str) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "echo": settings.database_echo,
        "future": True,
        "pool_pre_ping": True,
    }
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return kwargs


engine: Engine = create_engine(
    settings.resolved_database_url, **_engine_kwargs(settings.resolved_database_url)
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_session() -> Iterator[Session]:
    """FastAPI-зависимость: одна сессия на запрос."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
