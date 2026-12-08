"""Схемы транскрипции (ТЗ §5.2, §5.5)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import StringConstraints

from app.schemas.base import APIModel


class WordOut(APIModel):
    id: str
    word_index: int
    start_ms: int
    end_ms: int
    word: str
    confidence: float | None


class SegmentOut(APIModel):
    id: str
    segment_index: int
    speaker_id: str | None
    start_ms: int
    end_ms: int
    text: str
    original_text: str
    is_edited: bool
    confidence: float | None
    words: list[WordOut]


class TranscriptOut(APIModel):
    id: str
    project_id: str
    asset_id: str | None
    language: str
    provider: str
    model_name: str
    duration_ms: int | None
    status: str
    version: int
    word_count: int
    created_at: datetime
    segments: list[SegmentOut]


class AnalyzeRequest(APIModel):
    """Параметры запуска анализа: какой файл и на каком языке распознавать."""

    asset_id: str | None = None
    language: Annotated[str | None, StringConstraints(min_length=2, max_length=8)] = None


class SegmentUpdate(APIModel):
    text: Annotated[str, StringConstraints(min_length=1, max_length=4000)]
