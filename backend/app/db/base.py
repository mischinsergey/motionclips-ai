"""Базовые классы моделей SQLAlchemy 2.0."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.security import new_uuid


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Декларативная база; все модели наследуются от неё."""


class UUIDPrimaryKeyMixin:
    """UUID v4 строкой — переносимо между SQLite и PostgreSQL, не предсказуемо в ссылках."""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow, nullable=False)
