"""Базовая схема ответов API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class APIModel(BaseModel):
    """Схема, которую можно собрать напрямую из ORM-объекта."""

    model_config = ConfigDict(from_attributes=True)
