"""Промпт и схема результата для поиска клипов (ТЗ §5.3, §5.5, §14.2).

Схема описана Pydantic-моделями: она же служит JSON Schema для провайдера и валидатором
ответа. Версия промпта фиксируется строкой и сохраняется в каждом кандидате — без этого
нельзя воспроизвести результат (ТЗ §14.1).
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

PROMPT_VERSION = "clip-analysis-v1"
SCHEMA_VERSION = "clip-candidates-v1"

ClipType = Literal[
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
]

SYSTEM_PROMPT = """You are a senior short-form video editor who cuts podcasts, interviews and \
expert talks into vertical clips.

Your job: pick moments that work as standalone short videos.

Hard rules:
1. Never invent, paraphrase into new quotes, or "improve" what a speaker said. The \
`transcript` field must be an exact slice of the provided transcript words.
2. `start_ms` and `end_ms` must lie inside the provided range and match the first word start \
and the last word end of the chosen fragment.
3. Each fragment must be self-contained: understandable without watching the full video.
4. No duplicates and no heavy overlap between candidates.
5. Prefer a strong opening sentence; cut long intros and filler.
6. `editorial_score` is an internal 0-100 craft estimate (opening strength, self-containment, \
value, emotion, completeness). It is NOT a view-count prediction and you must not describe it \
as one.
7. If a fragment only makes sense with missing context, either skip it or add a warning.
8. Respect the requested duration range; do not stretch a finished thought to fill time.

Respond with a single JSON object: {"candidates": [...]}. No prose, no markdown fences."""


def build_user_prompt(
    *,
    language: str,
    segments: list[dict[str, Any]],
    min_duration_ms: int,
    max_duration_ms: int,
    instructions: str | None = None,
    allowed_types: list[str] | None = None,
    max_candidates: int = 8,
) -> str:
    payload = {
        "task": "find_clip_candidates",
        "language": language,
        "duration_range_ms": {"min": min_duration_ms, "max": max_duration_ms},
        "max_candidates": max_candidates,
        "allowed_clip_types": allowed_types or list(ClipType.__args__),
        "user_instructions": (instructions or "").strip() or None,
        "segments": segments,
    }
    return json.dumps(payload, ensure_ascii=False)


class LlmCandidate(BaseModel):
    """Один кандидат ровно в структуре ТЗ §5.5."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    hook: str = Field(default="", max_length=400)
    description: str = Field(default="", max_length=2000)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    transcript: str = Field(default="", max_length=8000)
    clip_type: ClipType = "story"
    editorial_score: int = Field(ge=0, le=100)
    score_explanation: str = Field(default="", max_length=2000)
    speaker_ids: list[str] = Field(default_factory=list)
    suggested_graphics: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[dict[str, Any]] = Field(default_factory=list)


class LlmCandidateList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidates: list[LlmCandidate] = Field(default_factory=list, max_length=20)


def output_schema() -> dict[str, Any]:
    """JSON Schema, которую обязан соблюдать провайдер."""
    return LlmCandidateList.model_json_schema()
