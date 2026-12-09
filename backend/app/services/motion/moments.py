"""Акцентные моменты клипа через LLM (ТЗ §7.5).

Модель читает текст фрагмента и говорит, где стоит показать графику: когда человек называет
число, перечисляет, сравнивает «было/стало» или произносит фразу, которую стоит вынести на
экран. Это заменяет прежнюю регулярку, которая находила только цифры с единицами.

Любой сбой модели означает пустой список: клип рендерится без акцентных карточек, но рендер
не падает.
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

MOMENTS_PROMPT_VERSION = "clip-moments-v1"

KINDS = {"number", "phrase", "list", "comparison"}

SYSTEM_PROMPT = """You pick moments in a short vertical clip where motion graphics help.

Rules:
1. Read the transcript fragment. Find at most 4 moments worth showing on screen.
2. A moment is: a number or metric, a short quotable phrase, an enumeration, or a
   before/after comparison.
3. time_ms must be inside the clip: from 0 to the clip duration.
4. Text on screen is short: at most 80 characters. Keep the speaker's exact words.
5. Skip filler, greetings and anything without a concrete claim.
6. Respond with JSON: {"moments": [{"time_ms": 1200, "kind": "number",
   "text": "8 тысяч долларов"}]}

Examples:
- "мы вложили 8 тысяч долларов" -> {"time_ms": 1200, "kind": "number", "text": "8 тысяч долларов"}
- "во-первых снимаем, во-вторых монтируем" -> {"time_ms": 4000, "kind": "list",
  "text": "снимаем\\nмонтируем"}
- "раньше это стоило дорого, теперь дешевле" -> {"time_ms": 7000, "kind": "comparison",
  "text": "раньше дорого | теперь дешевле"}"""


def build_user_prompt(text: str, duration_ms: int, title: str) -> str:
    return json.dumps(
        {
            "task": "pick_graphic_moments",
            "clip_title": title,
            "duration_ms": duration_ms,
            "transcript": text[:6000],
        },
        ensure_ascii=False,
    )


def _coerce(moment: Any, duration_ms: int) -> dict[str, Any] | None:
    if not isinstance(moment, dict):
        return None
    kind = str(moment.get("kind", "")).strip().lower()
    if kind not in KINDS:
        return None
    try:
        time_ms = int(moment.get("time_ms", -1))
    except (TypeError, ValueError):
        return None
    if time_ms < 0 or time_ms > duration_ms:
        return None
    text = " ".join(str(moment.get("text", "")).split())[:80]
    if len(text) < 2:
        return None
    return {"time_ms": time_ms, "kind": kind, "text": text}


def detect_moments(
    llm,
    *,
    text: str,
    title: str,
    duration_ms: int,
) -> tuple[list[dict[str, Any]], int]:
    """Возвращает валидные моменты и расход токенов. Пустой список при любой ошибке."""
    if llm is None or not text.strip() or duration_ms <= 0:
        return [], 0
    try:
        raw = llm.complete_json(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=build_user_prompt(text, duration_ms, title),
            json_schema=None,
            max_tokens=800,
        )
    except Exception as exc:  # noqa: BLE001 - провайдер не должен ломать рендер
        logger.info("moment detection skipped: %s", exc)
        return [], 0

    tokens = getattr(getattr(llm, "last_usage", None), "total_tokens", 0) or 0
    items = raw.get("moments") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return [], tokens

    moments: list[dict[str, Any]] = []
    seen: set[int] = set()
    for item in items[:6]:
        moment = _coerce(item, duration_ms)
        if moment is None:
            continue
        # Два момента в одном окне перекрывали бы друг друга.
        bucket = moment["time_ms"] // 1500
        if bucket in seen:
            continue
        seen.add(bucket)
        moments.append(moment)
    return sorted(moments, key=lambda moment: moment["time_ms"]), tokens


def moments_to_cards(
    moments: list[dict[str, Any]],
    *,
    duration_frames: int,
    duration_ms: int,
    fps: int,
) -> list[Any]:
    """Переводит моменты в карточки композиции с окном показа вокруг момента."""
    from app.services.motion.remotion import OverlayCardSpec

    cards: list[OverlayCardSpec] = []
    window = max(24, int(fps * 2.4))
    for moment in moments:
        start = int(round(moment["time_ms"] / max(1, duration_ms) * duration_frames))
        # Сдвиг на 0,3 с: карточка успевает проявиться, а не вспыхивает на первом кадре.
        start = start + int(round(fps * 0.3))
        start = max(0, min(duration_frames - window - 6, start))
        kind = moment["kind"]
        if kind == "number":
            cards.append(
                OverlayCardSpec(
                    type="number",
                    title="",
                    body=moment["text"][:24],
                    from_frame=start,
                    to_frame=start + window,
                )
            )
        elif kind == "list":
            cards.append(
                OverlayCardSpec(
                    type="list",
                    title="Что важно",
                    body=moment["text"],
                    from_frame=start,
                    to_frame=start + window,
                )
            )
        elif kind == "comparison":
            cards.append(
                OverlayCardSpec(
                    type="comparison",
                    title="",
                    body=moment["text"],
                    from_frame=start,
                    to_frame=start + window,
                )
            )
        else:
            cards.append(
                OverlayCardSpec(
                    type="quote",
                    title="",
                    body=moment["text"],
                    from_frame=start,
                    to_frame=start + window,
                )
            )
    return cards


__all__ = [
    "SYSTEM_PROMPT",
    "MOMENTS_PROMPT_VERSION",
    "detect_moments",
    "moments_to_cards",
]
