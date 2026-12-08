"""Экспортированный файл (ТЗ §9.3, §13 ExportAsset)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin, utcnow

EXPORT_READY = "ready"
EXPORT_FAILED = "failed"


class ExportAsset(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "export_assets"

    # Экспорт клипа принадлежит проекту; экспорт рекламы — товару и концепции.
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    product_id: Mapped[str | None] = mapped_column(String(36), index=True)
    ad_concept_id: Mapped[str | None] = mapped_column(String(36), index=True)
    clip_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("clip_candidates.id", ondelete="SET NULL"), index=True
    )
    job_id: Mapped[str | None] = mapped_column(String(36), index=True)
    workspace_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)

    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=1080, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=1920, nullable=False)
    codec: Mapped[str] = mapped_column(String(32), default="h264", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=EXPORT_READY, nullable=False)

    # Метаданные экспорта по §9.3: что и как собрано.
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    template_id: Mapped[str | None] = mapped_column(String(64))
    template_version: Mapped[int | None] = mapped_column(Integer)
    motion_preset: Mapped[str | None] = mapped_column(String(32))
    render_settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    composition_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    ai_disclosure_required: Mapped[bool] = mapped_column(default=False, nullable=False)
    commercial_disclosure_required: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
