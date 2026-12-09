"""Кандидат клипа (ТЗ §5.5, §13).

Кандидат всегда порождён конкретной версией транскрипции и конкретной версией промпта:
это позволяет воспроизвести результат и объяснить пользователю, откуда взялась оценка.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

# proposed — предложен AI; accepted — выбран пользователем; rejected — отклонён.
CLIP_PROPOSED = "proposed"
CLIP_ACCEPTED = "accepted"
CLIP_REJECTED = "rejected"
VALID_CLIP_STATUSES = {CLIP_PROPOSED, CLIP_ACCEPTED, CLIP_REJECTED}

# Типы фрагментов из ТЗ §5.3.
CLIP_TYPES = {
    "story",
    "tip",
    "opinion",
    "fact",
    "list",
    "comparison",
    "qa",
    "instruction",
    "lesson",
    "case",
}


class ClipCandidate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "clip_candidates"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    transcript_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("transcripts.id", ondelete="SET NULL"), index=True
    )

    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    hook: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    clip_type: Mapped[str] = mapped_column(String(24), default="story", nullable=False)

    # Внутренняя редакторская оценка. НЕ прогноз просмотров (ТЗ §5.4).
    editorial_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Текст фрагмента на момент предложения плюс правка пользователя.
    transcript_snapshot: Mapped[str] = mapped_column(Text, default="", nullable=False)
    edited_transcript: Mapped[str | None] = mapped_column(Text)

    speaker_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    suggested_graphics: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)

    status: Mapped[str] = mapped_column(String(16), default=CLIP_PROPOSED, nullable=False)
    is_manual: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Происхождение результата для воспроизводимости (ТЗ §14.1).
    llm_provider: Mapped[str | None] = mapped_column(String(32))
    llm_model: Mapped[str | None] = mapped_column(String(64))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    confidence: Mapped[float | None] = mapped_column(Float)

    # --- Auto Reframe и превью (Stage 8) ---
    crop_mode: Mapped[str] = mapped_column(String(16), default="center", nullable=False)
    crop_offset: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    # none | rendering | ready | failed
    preview_status: Mapped[str] = mapped_column(String(16), default="none", nullable=False)
    preview_storage_key: Mapped[str | None] = mapped_column(String(512))
    preview_width: Mapped[int | None] = mapped_column(Integer)
    preview_height: Mapped[int | None] = mapped_column(Integer)
    preview_error: Mapped[str | None] = mapped_column(Text)
    preview_rendered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reframe_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # --- Motion Design (Stage 9) ---
    motion_preset: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    captions_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    composition_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # --- Монтаж: настройки вырезки пауз и зумов, кэш акцентных моментов, итог плана ---
    edit_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    def __repr__(self) -> str:
        return (
            f"<ClipCandidate {self.id} {self.start_ms}-{self.end_ms} score={self.editorial_score}>"
        )

    @property
    def duration_ms(self) -> int:
        return max(0, self.end_ms - self.start_ms)

    @property
    def suggested_at(self) -> datetime:
        return self.created_at
