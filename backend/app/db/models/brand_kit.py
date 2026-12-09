"""Brand Kit (ТЗ §4.5, §13, сущность BrandKit)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class BrandKit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "brand_kits"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    # Логотип убран из продукта; колонки остаются в БД ради совместимости старых данных.
    logo_asset_id: Mapped[str | None] = mapped_column(String(36))
    colors_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    font_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    caption_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    motion_preset: Mapped[str] = mapped_column(String(64), default="bold_creator", nullable=False)
    logo_position: Mapped[str] = mapped_column(String(32), default="bottom_right", nullable=False)
    cta_style: Mapped[str] = mapped_column(String(32), default="pill", nullable=False)
    # Термины и написание бренда (ТЗ §4.5).
    glossary: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
