"""Проверка живости сервиса."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import SessionDep
from app.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/health", summary="Состояние сервиса")
def health(session: SessionDep) -> dict[str, str]:
    try:
        session.execute(text("SELECT 1"))
        database = "ok"
    except Exception:  # noqa: BLE001 - health не должен падать
        database = "error"
    return {
        "status": "ok" if database == "ok" else "degraded",
        "database": database,
        "env": settings.app_env,
        "version": settings.app_version,
    }
