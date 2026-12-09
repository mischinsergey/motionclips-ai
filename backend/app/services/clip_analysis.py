"""Поиск клипов: запрос к LLM, проверка и нормализация результата (ТЗ §5.3–§5.6, §14.2).

Ключевой принцип: модель предлагает, сервис проверяет. Всё, что не проходит валидацию
§5.5 (границы, длительность, соответствие транскрипту, дубли), отбрасывается или
исправляется, а не сохраняется «как пришло». Выдуманные реплики в базу не попадают.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.adapters.llm.base import LlmProvider
from app.core.config import settings
from app.db.models.clip import CLIP_PROPOSED, ClipCandidate
from app.db.models.project import Project
from app.db.models.transcript import Transcript
from app.services.prompts.clip_analysis import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    LlmCandidateList,
    build_user_prompt,
    output_schema,
)

# Пресеты длительности из ТЗ §5.6.
CLIP_LENGTH_PRESETS: dict[str, tuple[int, int]] = {
    "15-30": (15_000, 30_000),
    "30-45": (30_000, 45_000),
    "45-60": (45_000, 60_000),
    "60-90": (60_000, 90_000),
}
DEFAULT_PRESET = "30-45"
DURATION_TOLERANCE = 0.2  # допуск на границы слов, не на смысл
SNAP_TOLERANCE_MS = 1_500
MAX_OVERLAP_RATIO = 0.5
#: Ниже этой оценки кандидат не показывается: нужны только ключевые моменты.
MIN_EDITORIAL_SCORE = 55
#: Сколько баллов снимается за начало с середины мысли («и вот», «так что»).
WEAK_OPENING_PENALTY = 12

#: Служебные фрагменты, которые никогда не становятся клипом.
_HOUSEKEEPING_RE = re.compile(
    r"подпиш\w* на (канал|нас)|ставьте лайк|ставь лайк|колокольч|ссылк\w* в описани|промокод|"
    r"спонсор|subscribe to|smash that|link in the description|sponsored by|"
    r"this episode is brought",
    re.IGNORECASE,
)
#: Начало с середины мысли: зритель не понимает, о чём речь.
_WEAK_OPENING_RE = re.compile(
    r"^(и|а|но|так|ну|вот|то есть|в общем|короче|кстати|поэтому|потому что|как я (уже )?говорил|"
    r"всем привет|привет|добро пожаловать|с вами снова|welcome back|welcome to|hi everyone|"
    r"and|but|so|um|uh|like|anyway|because|as i said)\b",
    re.IGNORECASE,
)


def opening_penalty(text: str) -> int:
    """Штраф за слабое начало: первые слова — связка или отсылка к сказанному раньше."""
    return WEAK_OPENING_PENALTY if _WEAK_OPENING_RE.match(text.strip()) else 0


def is_housekeeping(text: str) -> bool:
    """Приветствия, призывы подписаться, реклама: такой клип никто не досмотрит."""
    head = " ".join(text.split()[:40])
    return bool(_HOUSEKEEPING_RE.search(head))

_WORD_RE = re.compile(r"[\w'’\-]+", re.UNICODE)


@dataclass(slots=True)
class AnalysisOutcome:
    created: list[ClipCandidate] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    #: Фактический расход токенов провайдера по этому вызову (ТЗ §11.3).
    tokens: int = 0
    llm_provider: str = ""
    llm_model: str = ""
    prompt_version: str = PROMPT_VERSION


def resolve_duration_range(project: Project) -> tuple[int, int]:
    """Диапазон длительности: явные границы проекта важнее пресета, иначе пресет."""
    project_settings = project.settings or {}

    custom_min = project_settings.get("clip_length_min_ms")
    custom_max = project_settings.get("clip_length_max_ms")
    if isinstance(custom_min, int) and isinstance(custom_max, int) and 0 < custom_min < custom_max:
        return custom_min, custom_max

    preset = str(project_settings.get("clip_length") or DEFAULT_PRESET)
    if preset in CLIP_LENGTH_PRESETS:
        return CLIP_LENGTH_PRESETS[preset]
    return CLIP_LENGTH_PRESETS[DEFAULT_PRESET]


def _normalize(text: str) -> str:
    return " ".join(_WORD_RE.findall(text.lower()))


def _segment_payload(transcript: Transcript) -> list[dict[str, Any]]:
    return [
        {
            "segment_id": segment.id,
            "start_ms": segment.start_ms,
            "end_ms": segment.end_ms,
            "text": segment.text,
            "speaker_id": segment.speaker_id,
        }
        for segment in transcript.segments
    ]


def _ordered_words(transcript: Transcript) -> list[Any]:
    words = [word for segment in transcript.segments for word in segment.words]
    return sorted(words, key=lambda word: (word.start_ms, word.end_ms))


def _snap(start_ms: int, end_ms: int, words: list[Any]) -> tuple[int, int]:
    """Притягивает границы к границам слов, если они рядом (ТЗ §5.5)."""
    if not words:
        return start_ms, end_ms
    nearest_start = min(words, key=lambda word: abs(word.start_ms - start_ms))
    nearest_end = min(words, key=lambda word: abs(word.end_ms - end_ms))
    if abs(nearest_start.start_ms - start_ms) <= SNAP_TOLERANCE_MS:
        start_ms = nearest_start.start_ms
    if abs(nearest_end.end_ms - end_ms) <= SNAP_TOLERANCE_MS:
        end_ms = nearest_end.end_ms
    return start_ms, end_ms


def _slice_text(start_ms: int, end_ms: int, words: list[Any]) -> str:
    inside = [word.word for word in words if word.start_ms >= start_ms and word.end_ms <= end_ms]
    return " ".join(inside).strip()


def _overlap_ratio(a_start: int, a_end: int, b_start: int, b_end: int) -> float:
    overlap = min(a_end, b_end) - max(a_start, b_start)
    if overlap <= 0:
        return 0.0
    shortest = min(a_end - a_start, b_end - b_start)
    return overlap / shortest if shortest > 0 else 0.0


def analyze_transcript(
    session: Session,
    *,
    project: Project,
    transcript: Transcript,
    llm: LlmProvider,
    instructions: str | None = None,
    max_candidates: int = 8,
    replace_existing: bool = False,
) -> AnalysisOutcome:
    """Просит модель найти фрагменты и сохраняет только прошедшие проверку."""
    min_ms, max_ms = resolve_duration_range(project)
    segments = _segment_payload(transcript)
    if not segments:
        return AnalysisOutcome()

    prompt = build_user_prompt(
        language=transcript.language,
        segments=segments,
        min_duration_ms=min_ms,
        max_duration_ms=max_ms,
        instructions=instructions,
        max_candidates=max_candidates,
    )
    raw = llm.complete_json(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=prompt,
        json_schema=output_schema(),
        max_tokens=settings.llm_max_output_tokens,
    )
    parsed = LlmCandidateList.model_validate(raw)
    tokens_used = getattr(getattr(llm, "last_usage", None), "total_tokens", 0) or 0

    if replace_existing:
        for existing in session.query(ClipCandidate).filter(
            ClipCandidate.project_id == project.id, ClipCandidate.is_manual.is_(False)
        ):
            session.delete(existing)
        session.flush()

    outcome = AnalysisOutcome(llm_provider=llm.name, llm_model=llm.model, tokens=tokens_used)
    words = _ordered_words(transcript)
    accepted_bounds: list[tuple[int, int]] = []

    # Сильные кандидаты первыми: при перекрытии остаётся лучший.
    ranked = sorted(parsed.candidates, key=lambda item: -item.editorial_score)
    for index, candidate in enumerate(ranked):
        start_ms, end_ms = _snap(candidate.start_ms, candidate.end_ms, words)
        start_ms = max(0, start_ms)
        end_ms = min(end_ms, transcript.duration_ms or end_ms)
        duration = end_ms - start_ms

        if duration <= 0:
            outcome.skipped.append({"reason": "invalid_bounds", "title": candidate.title})
            continue

        lower = int(min_ms * (1 - DURATION_TOLERANCE))
        upper = int(max_ms * (1 + DURATION_TOLERANCE))
        if not (lower <= duration <= upper):
            outcome.skipped.append(
                {
                    "reason": "duration_out_of_range",
                    "title": candidate.title,
                    "duration_ms": duration,
                    "allowed_ms": [min_ms, max_ms],
                }
            )
            continue

        authoritative = _slice_text(start_ms, end_ms, words)
        if not authoritative:
            outcome.skipped.append({"reason": "no_words_in_range", "title": candidate.title})
            continue

        warned: list[dict[str, Any]] = list(candidate.warnings)
        if _normalize(candidate.transcript) != _normalize(authoritative):
            # ТЗ §5.5 и §14.2: AI не переписывает речь. Берём текст из транскрипта.
            warned.append(
                {
                    "code": "transcript_corrected",
                    "message": "Model text differed from the transcript; the transcript is used.",
                }
            )
            if _normalize(candidate.transcript) and not _shares_content(
                candidate.transcript, authoritative
            ):
                outcome.skipped.append({"reason": "invented_transcript", "title": candidate.title})
                continue

        if is_housekeeping(authoritative):
            outcome.skipped.append({"reason": "housekeeping", "title": candidate.title})
            continue

        score = max(0, min(100, candidate.editorial_score))
        penalty = opening_penalty(authoritative)
        if penalty:
            score -= penalty
            warned.append(
                {
                    "code": "weak_opening",
                    "message": "The clip starts mid-thought; consider moving the start.",
                }
            )
        if score < MIN_EDITORIAL_SCORE:
            outcome.skipped.append(
                {"reason": "low_score", "title": candidate.title, "editorial_score": score}
            )
            continue

        if any(
            _overlap_ratio(start_ms, end_ms, other_start, other_end) > MAX_OVERLAP_RATIO
            for other_start, other_end in accepted_bounds
        ):
            outcome.skipped.append({"reason": "duplicate_overlap", "title": candidate.title})
            continue

        row = ClipCandidate(
            project_id=project.id,
            transcript_id=transcript.id,
            start_ms=start_ms,
            end_ms=end_ms,
            title=candidate.title.strip()[:200] or f"Moment {index + 1}",
            hook=candidate.hook.strip()[:400],
            description=candidate.description.strip(),
            clip_type=candidate.clip_type,
            editorial_score=score,
            explanation=candidate.score_explanation.strip(),
            transcript_snapshot=authoritative,
            speaker_ids=candidate.speaker_ids,
            suggested_graphics=candidate.suggested_graphics,
            warnings=warned,
            status=CLIP_PROPOSED,
            is_manual=False,
            llm_provider=llm.name,
            llm_model=llm.model,
            prompt_version=PROMPT_VERSION,
        )
        session.add(row)
        accepted_bounds.append((start_ms, end_ms))
        outcome.created.append(row)

    session.commit()
    for row in outcome.created:
        session.refresh(row)
    return outcome


def _shares_content(model_text: str, transcript_text: str) -> bool:
    """Проверяет, что модель не выдумала реплику целиком: должно совпасть хотя бы 3 слова."""
    model_words = set(_WORD_RE.findall(model_text.lower()))
    transcript_words = set(_WORD_RE.findall(transcript_text.lower()))
    return len(model_words & transcript_words) >= min(3, len(model_words))
