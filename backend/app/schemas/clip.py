"""Схемы кандидатов клипа (ТЗ §5.5, §5.7)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import Field, StringConstraints

from app.schemas.base import APIModel

ClipType = Annotated[str, StringConstraints(min_length=2, max_length=24)]
ClipStatus = Annotated[str, StringConstraints(min_length=2, max_length=16)]


class ClipOut(APIModel):
    id: str
    project_id: str
    transcript_id: str | None
    start_ms: int
    end_ms: int
    duration_ms: int
    title: str
    hook: str
    description: str
    clip_type: str
    editorial_score: int
    explanation: str
    transcript_snapshot: str
    edited_transcript: str | None
    speaker_ids: list[str]
    suggested_graphics: list[dict[str, Any]]
    warnings: list[dict[str, Any]]
    status: str
    is_manual: bool
    prompt_version: str | None
    llm_provider: str | None
    llm_model: str | None
    crop_mode: str
    crop_offset: float
    preview_status: str
    preview_width: int | None
    preview_height: int | None
    preview_error: str | None
    preview_rendered_at: datetime | None
    reframe: dict[str, Any]
    motion_preset: str
    captions_enabled: bool
    composition: dict[str, Any]
    edit: dict[str, Any]
    created_at: datetime


class PreviewRequest(APIModel):
    """Параметры рендера превью: кадрирование, motion-пресет и субтитры."""

    crop_mode: Annotated[str, StringConstraints(pattern="^(center|manual|face_follow)$")] | None = (
        None
    )
    crop_offset: float | None = Field(default=None, ge=0.0, le=1.0)
    motion_preset: Annotated[str, StringConstraints(max_length=32)] | None = None
    #: Плотность монтажа: off — без вырезки пауз, natural — как живая речь, tight — плотно.
    pace: Annotated[str, StringConstraints(pattern="^(off|natural|tight)$")] | None = None
    remove_fillers: bool | None = None
    zooms: bool | None = None
    captions: bool | None = None
    #: Вид субтитров и плашек: style, highlight, text_color, accent_color, font, size,
    #: uppercase, position (auto|top|middle|bottom), callouts, hook. Пустая строка — как в пресете.
    look: dict[str, Any] | None = None


class PreviewUrlOut(APIModel):
    url: str
    expires_at: str


class ClipCreate(APIModel):
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    title: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    hook: Annotated[str, StringConstraints(max_length=400)] = ""
    description: Annotated[str, StringConstraints(max_length=4000)] = ""
    clip_type: ClipType = "story"


class ClipUpdate(APIModel):
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, gt=0)
    title: Annotated[str, StringConstraints(min_length=1, max_length=200)] | None = None
    hook: Annotated[str, StringConstraints(max_length=400)] | None = None
    description: Annotated[str, StringConstraints(max_length=4000)] | None = None
    clip_type: ClipType | None = None
    explanation: Annotated[str, StringConstraints(max_length=4000)] | None = None
    edited_transcript: Annotated[str, StringConstraints(max_length=8000)] | None = None
    status: ClipStatus | None = None
    motion_preset: Annotated[str, StringConstraints(max_length=32)] | None = None
    captions: bool | None = None
    #: Частичный вид субтитров (см. PreviewRequest.look); сливается с сохранённым.
    look: dict[str, Any] | None = None


class ClipLookBatch(APIModel):
    """Один вид субтитров для нескольких клипов проекта.

    `clip_ids` пуст — применяется ко всем принятым клипам проекта.
    """

    clip_ids: list[str] = Field(default_factory=list, max_length=200)
    look: dict[str, Any] | None = None
    #: Полная замена вида на значения по умолчанию перед слиянием с `look`.
    reset: bool = False
    motion_preset: Annotated[str, StringConstraints(max_length=32)] | None = None
    captions: bool | None = None


class ClipsAnalyzeRequest(APIModel):
    instructions: Annotated[str | None, StringConstraints(max_length=2000)] = None
    max_candidates: int = Field(default=8, ge=1, le=20)
