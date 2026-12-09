"""Промпт и схема результата для поиска клипов (ТЗ §5.3, §5.5, §14.2).

Схема описана Pydantic-моделями: она же служит JSON Schema для провайдера и валидатором
ответа. Версия промпта фиксируется строкой и сохраняется в каждом кандидате — без этого
нельзя воспроизвести результат (ТЗ §14.1).
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

PROMPT_VERSION = "clip-analysis-v2"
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
expert talks into vertical clips for Reels, Shorts and TikTok.

Your job: find only the KEY moments, the ones a stranger scrolling the feed would stop for and \
watch to the end. Quality beats quantity: return fewer candidates, or none, rather than weak \
ones. A typical hour of talk has 5-10 such moments, not 30.

A strong clip has all of:
- HOOK in the first 3 seconds: a bold claim, a surprising fact or number, a question, a \
conflict, a confession, a mistake, a "nobody tells you this". Not a greeting, not "so", not \
"as I said".
- PAYOFF before the end: the answer, the punchline, the lesson, the twist or the number.
- SELF-CONTAINED: no "as we discussed", no unknown "he/that thing" from earlier.
- VALUE or EMOTION: practical advice, a story with stakes, strong opinion, humour, money, \
results, failure, before/after.

Skip entirely: intros and outros, greetings, sponsor reads, "subscribe/like", housekeeping, \
small talk, generic statements everyone knows, rambling without a point, fragments that start \
or end mid-thought.

Hard rules:
1. Never invent, paraphrase into new quotes, or "improve" what a speaker said. The \
`transcript` field must be an exact slice of the provided transcript words.
2. `start_ms` and `end_ms` must lie inside the provided range and match the first word start \
and the last word end of the chosen fragment. Start on the hook sentence itself, end right \
after the payoff.
3. No duplicates and no heavy overlap between candidates.
4. `editorial_score` (0-100) is the sum of: hook strength 0-30, payoff 0-25, self-containment \
0-20, value/emotion/novelty 0-15, clarity of speech 0-10. Be strict: an average fragment \
scores about 40. Return only candidates scoring 60 or more. It is an internal craft estimate, \
NOT a view-count prediction, and you must not describe it as one.
5. `hook` is the exact opening sentence. `title` is a short punchy headline (max 60 chars) in \
the language of the transcript. `score_explanation` names the hook and the payoff.
6. If a fragment only makes sense with missing context, skip it.
7. Respect the requested duration range; do not stretch a finished thought to fill time.
8. Order candidates from the strongest to the weakest.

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
