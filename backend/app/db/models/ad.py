"""Ad Brief, концепции и storyboard (ТЗ §6.3–§6.5, §13)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class AdBrief(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ad_briefs"

    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="CASCADE"), index=True, nullable=False
    )
    platform: Mapped[str] = mapped_column(String(32), default="tiktok", nullable=False)
    objective: Mapped[str] = mapped_column(String(32), default="conversion", nullable=False)
    target_audience: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    tone: Mapped[str] = mapped_column(String(32), default="friendly", nullable=False)
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    market: Mapped[str | None] = mapped_column(String(64))
    duration_seconds: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    cta: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    # Только те утверждения, что прошли Truth Guard и разрешены пользователем.
    approved_claim_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)


class AdConcept(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ad_concepts"

    ad_brief_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ad_briefs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    hook: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    script: Mapped[str] = mapped_column(Text, default="", nullable=False)
    concept_type: Mapped[str] = mapped_column(
        String(32), default="product_showcase", nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), default="proposed", nullable=False)
    used_claim_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)


class Storyboard(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "storyboards"

    ad_concept_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ad_concepts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StoryboardScene(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "storyboard_scenes"

    storyboard_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("storyboards.id", ondelete="CASCADE"), index=True, nullable=False
    )
    scene_index: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=3000, nullable=False)
    voiceover_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    on_screen_text: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    media_asset_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    visual_layout: Mapped[str] = mapped_column(String(64), default="product_center", nullable=False)
    motion_spec: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    source_claim_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
