"""Проект (ТЗ §13, сущность Project и §4.3)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

WORKFLOW_REPURPOSE = "repurpose"
WORKFLOW_PRODUCT_ADS = "product_ads"
VALID_WORKFLOWS = {WORKFLOW_REPURPOSE, WORKFLOW_PRODUCT_ADS}

STATUS_DRAFT = "draft"
STATUS_PROCESSING = "processing"
STATUS_READY = "ready"
STATUS_FAILED = "failed"
STATUS_ARCHIVED = "archived"
VALID_STATUSES = {
    STATUS_DRAFT,
    STATUS_PROCESSING,
    STATUS_READY,
    STATUS_FAILED,
    STATUS_ARCHIVED,
}


class Project(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "projects"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    workflow_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default=STATUS_DRAFT, nullable=False)
    brand_kit_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("brand_kits.id", ondelete="SET NULL")
    )
    # Настройки генерации: язык, длина клипов, стиль, инструкции (ТЗ §4.3).
    settings: Mapped[dict[str, Any]] = mapped_column(
        "settings_json", JSON, default=dict, nullable=False
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def __repr__(self) -> str:
        return f"<Project {self.id} {self.workflow_type} {self.title!r}>"
