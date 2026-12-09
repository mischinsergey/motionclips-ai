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
import re
from typing import Any

logger = logging.getLogger(__name__)

MOMENTS_PROMPT_VERSION = "clip-moments-v2"

KINDS = {"number", "phrase", "list", "comparison"}

SYSTEM_PROMPT = """You are a short-form video editor. You pick moments in a vertical clip where
an on-screen graphic makes the point land harder.

Rules:
1. Read the transcript fragment. Pick at most 4 moments, at least 4 seconds apart.
2. A moment is: a number or metric, a short quotable punchline, an enumeration, or a
   before/after comparison. Prefer the strongest claims; skip filler and greetings.
3. time_ms is when the speaker says it, from 0 to the clip duration.
4. text is what goes on screen: at most 60 characters, the speaker's own words.
5. For a number, put only the number with its unit in text ("8 тысяч $", "40%") and a short
   label (at most 30 characters) in label ("вложили в рекламу").
6. Respond with JSON: {"moments": [{"time_ms": 1200, "kind": "number",
   "text": "8 тысяч $", "label": "вложили в рекламу"}]}

Examples:
- "мы вложили 8 тысяч долларов в рекламу" -> {"time_ms": 1200, "kind": "number",
  "text": "8 тысяч $", "label": "вложили в рекламу"}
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
    raw_text = str(moment.get("text", ""))
    if kind == "list":
        # Пункты списка разделены переводом строки: его нельзя схлопывать вместе с пробелами.
        items = [" ".join(item.split()) for item in raw_text.replace("\\n", "\n").split("\n")]
        text = "\n".join(item[:44] for item in items if item)[:160]
    else:
        text = " ".join(raw_text.split())[:80]
    if len(text) < 2:
        return None
    label = " ".join(str(moment.get("label", "")).split())[:40]
    return {"time_ms": time_ms, "kind": kind, "text": text, "label": label}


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
        bucket = moment["time_ms"] // 3000
        if bucket in seen:
            continue
        seen.add(bucket)
        moments.append(moment)
    return sorted(moments, key=lambda moment: moment["time_ms"]), tokens


_NUMBER_RE = re.compile(
    r"(\d[\d\s.,]*)\s*(%|процент\w*|доллар\w*|тысяч\w*|миллион\w*|млн|млрд|рубл\w*|₽|\$|"
    r"евро|час\w*|минут\w*|дн\w*|недел\w*|месяц\w*|лет|год\w*|раз\b|x\b|percent|dollars?|"
    r"thousand|million|billion|hours?|days?|weeks?|months?|years?|times)",
    re.IGNORECASE,
)


def heuristic_moments(words: list[Any], *, duration_ms: int) -> list[dict[str, Any]]:
    """Запасной вариант без модели: числа с единицами («40%», «3 месяца»).

    `words` — слова клипа со временем от начала клипа (start_ms, text).
    """
    if not words:
        return []
    text_parts: list[str] = []
    offsets: list[tuple[int, int]] = []
    cursor = 0
    for word in words:
        token = str(word.text).strip()
        offsets.append((cursor, int(word.start_ms)))
        text_parts.append(token)
        cursor += len(token) + 1
    text = " ".join(text_parts)

    moments: list[dict[str, Any]] = []
    for match in _NUMBER_RE.finditer(text):
        position = match.start()
        time_ms = next(
            (start for offset, start in reversed(offsets) if offset <= position), offsets[0][1]
        )
        if not 0 <= time_ms <= duration_ms:
            continue
        if moments and time_ms - moments[-1]["time_ms"] < 4000:
            continue
        moments.append(
            {
                "time_ms": time_ms,
                "kind": "number",
                "text": " ".join(match.group(0).split())[:24],
                "label": "",
            }
        )
        if len(moments) == 3:
            break
    return moments


__all__ = [
    "SYSTEM_PROMPT",
    "MOMENTS_PROMPT_VERSION",
    "detect_moments",
    "heuristic_moments",
]
