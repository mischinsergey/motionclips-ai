"""Плашки-образы клипа через LLM (ТЗ §7.5).

Субтитры уже показывают каждое слово, поэтому плашки над говорящим не содержат слов:
только эмодзи, числа и простые графики. Модель читает текст фрагмента и решает, где
такая картинка усилит мысль:

* ``number`` — число с единицей и эмодзи по смыслу («💰 8K $», «📈 40%»);
* ``emoji`` — 1–3 эмодзи, которые передают образ («🧠💡», «🔥»);
* ``trend`` — анимированный график роста или падения, можно с числом;
* ``compare`` — было → стало: два числа или два эмодзи («6 ч → 5 мин», «😩 → 😎»).

Любой сбой модели означает пустой список: клип рендерится без плашек, но не падает.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from typing import Any

logger = logging.getLogger(__name__)

MOMENTS_PROMPT_VERSION = "clip-moments-v3"

KINDS = {"number", "emoji", "trend", "compare"}
DIRECTIONS = {"up", "down"}

SYSTEM_PROMPT = """You add visual pop-ups to a vertical short video. Captions at the bottom
already show every spoken word, so a pop-up must contain NO words at all: only emoji,
numbers with a short unit, and simple animated charts.

Rules:
1. Read the transcript fragment. Pick at most 4 moments, at least 4 seconds apart.
   Pick only moments where a picture makes the point land harder: a number or metric,
   growth or decline, a before/after contrast, a strong emotion or a vivid image.
   Skip greetings, filler and abstract talk. Fewer good moments beat many weak ones.
2. time_ms is when the speaker says it, from 0 to the clip duration.
3. kind is one of:
   - "number": value is the number with a unit of at most 3 letters or a symbol
     ("8K $", "40%", "3 мес", "x10"); emoji is one emoji for the meaning.
   - "emoji": emoji is 1 to 3 emoji that show the idea (money, fire, brain, rocket...).
   - "trend": direction is "up" or "down"; value is optional ("+300%"); emoji optional.
   - "compare": from and to are each a short number with unit or one or two emoji
     ("6 ч" -> "5 мин", "😩" -> "😎").
4. Never put ordinary words in value, from or to. Units only: %, $, €, ₽, K, M, x,
   ч, мин, сек, дн, мес, лет, млн, млрд, тыс, h, min, s, d.
5. Respond with JSON: {"moments": [{"time_ms": 1200, "kind": "number",
   "value": "8K $", "emoji": "💰"}]}

Examples:
- "мы вложили 8 тысяч долларов в рекламу" -> {"time_ms": 1200, "kind": "number",
  "value": "8K $", "emoji": "💰"}
- "продажи выросли в три раза" -> {"time_ms": 3000, "kind": "trend", "direction": "up",
  "value": "x3", "emoji": "🚀"}
- "раньше монтаж занимал шесть часов, теперь пять минут" -> {"time_ms": 7000,
  "kind": "compare", "from": "6 ч", "to": "5 мин", "emoji": "⏱️"}
- "я был в полном шоке" -> {"time_ms": 9000, "kind": "emoji", "emoji": "🤯"}"""


def build_user_prompt(text: str, duration_ms: int, title: str) -> str:
    return json.dumps(
        {
            "task": "pick_visual_popups",
            "clip_title": title,
            "duration_ms": duration_ms,
            "transcript": text[:6000],
        },
        ensure_ascii=False,
    )


_JOINERS = {"‍", "️", "⃣"}


def _is_emoji_char(char: str) -> bool:
    if char in _JOINERS:
        return True
    code = ord(char)
    if 0x1F000 <= code <= 0x1FAFF or 0x2600 <= code <= 0x27BF or 0x2B00 <= code <= 0x2BFF:
        return True
    if 0x1F3FB <= code <= 0x1F3FF:  # оттенки кожи
        return True
    return code >= 0x2100 and unicodedata.category(char) == "So"


def clean_emoji(value: Any, *, limit: int = 3) -> str:
    """Оставляет только эмодзи (до `limit` штук)."""
    text = "".join(char for char in str(value or "") if _is_emoji_char(char))
    # Считаем «основные» символы: модификаторы и соединители не в счёт.
    result: list[str] = []
    count = 0
    for char in text:
        base = char not in _JOINERS and not 0x1F3FB <= ord(char) <= 0x1F3FF
        if base:
            if count >= limit and (not result or result[-1] != "‍"):
                break
            if not result or result[-1] != "‍":
                count += 1
        result.append(char)
    return "".join(result).strip("‍")


_UNITS = {
    "%",
    "$",
    "€",
    "₽",
    "k",
    "m",
    "x",
    "х",
    "ч",
    "мин",
    "сек",
    "с",
    "дн",
    "д",
    "мес",
    "лет",
    "г",
    "год",
    "млн",
    "млрд",
    "тыс",
    "h",
    "min",
    "s",
    "d",
    "mo",
    "y",
    "yr",
    "bn",
    "м",
    "к",
}
_TOKEN = re.compile(r"^[+\-−~≈×xх]?[\d.,\s]*\d[\d.,]*[%$€₽kKmMxх×]*$")


def clean_value(value: Any, *, max_len: int = 12) -> str:
    """Число с короткой единицей. Слова выбрасываются; без цифры — пустая строка."""
    tokens = " ".join(str(value or "").replace(" ", " ").split()).split(" ")
    kept: list[str] = []
    for token in tokens:
        if not token:
            continue
        if _TOKEN.match(token) or token.lower().strip(".") in _UNITS:
            kept.append(token)
    text = " ".join(kept)[:max_len].strip()
    return text if any(char.isdigit() for char in text) else ""


def _side(value: Any) -> str:
    """Сторона сравнения: число с единицей или эмодзи."""
    return clean_value(value, max_len=10) or clean_emoji(value, limit=2)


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

    emoji = clean_emoji(moment.get("emoji"), limit=3 if kind == "emoji" else 1)
    result: dict[str, Any] = {"time_ms": time_ms, "kind": kind, "emoji": emoji}
    if kind == "number":
        value = clean_value(moment.get("value"))
        if not value:
            return None
        result["value"] = value
    elif kind == "emoji":
        if not emoji:
            return None
    elif kind == "trend":
        direction = str(moment.get("direction", "up")).strip().lower()
        result["direction"] = direction if direction in DIRECTIONS else "up"
        result["value"] = clean_value(moment.get("value"))
    else:
        left, right = _side(moment.get("from")), _side(moment.get("to"))
        if not left or not right or left == right:
            return None
        result["from"], result["to"] = left, right
    return result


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
    for item in items[:8]:
        moment = _coerce(item, duration_ms)
        if moment is None:
            continue
        # Плашки чаще чем раз в 3 секунды мельтешат и перекрывают друг друга.
        if any(abs(moment["time_ms"] - other["time_ms"]) < 3000 for other in moments):
            continue
        moments.append(moment)
        if len(moments) == 4:
            break
    return sorted(moments, key=lambda moment: moment["time_ms"]), tokens


_NUMBER_RE = re.compile(
    r"(\d[\d\s.,]*)\s*(%|процент\w*|доллар\w*|тысяч\w*|миллион\w*|млн|млрд|рубл\w*|₽|\$|"
    r"евро|час\w*|минут\w*|дн\w*|недел\w*|месяц\w*|лет|год\w*|раз\b|x\b|percent|dollars?|"
    r"thousand|million|billion|hours?|days?|weeks?|months?|years?|times)",
    re.IGNORECASE,
)

#: Единица из речи → короткая подпись и эмодзи.
_UNIT_MAP: list[tuple[str, str, str]] = [
    ("процент", "%", "📈"),
    ("percent", "%", "📈"),
    ("%", "%", "📈"),
    ("доллар", "$", "💰"),
    ("dollar", "$", "💰"),
    ("$", "$", "💰"),
    ("рубл", "₽", "💰"),
    ("₽", "₽", "💰"),
    ("евро", "€", "💰"),
    ("тысяч", "K", "💰"),
    ("thousand", "K", "💰"),
    ("миллион", "M", "💰"),
    ("million", "M", "💰"),
    ("млн", "M", "💰"),
    ("млрд", "B", "💰"),
    ("billion", "B", "💰"),
    ("час", "ч", "⏱️"),
    ("hour", "h", "⏱️"),
    ("минут", "мин", "⏱️"),
    ("дн", "дн", "📅"),
    ("day", "d", "📅"),
    ("недел", "нед", "📅"),
    ("week", "wk", "📅"),
    ("месяц", "мес", "📅"),
    ("month", "mo", "📅"),
    ("лет", "лет", "📅"),
    ("год", "г", "📅"),
    ("year", "y", "📅"),
    ("раз", "x", "🚀"),
    ("times", "x", "🚀"),
    ("x", "x", "🚀"),
]

_UP = re.compile(r"вырос|выросл|рост|увелич|удвои|утрои|больше|grew|growth|increase|doubled", re.I)
_DOWN = re.compile(r"упал|снизи|сократи|меньше|потерял|dropped|fell|decrease|lost", re.I)

#: Образы без чисел: корень слова → эмодзи.
_EMOJI_WORDS: list[tuple[str, str]] = [
    ("деньг", "💰"),
    ("money", "💰"),
    ("идея", "💡"),
    ("idea", "💡"),
    ("ошибк", "❌"),
    ("mistake", "❌"),
    ("секрет", "🤫"),
    ("secret", "🤫"),
    ("огон", "🔥"),
    ("круто", "🔥"),
    ("шок", "🤯"),
    ("время", "⏳"),
    ("цель", "🎯"),
    ("goal", "🎯"),
    ("мозг", "🧠"),
    ("brain", "🧠"),
    ("сердц", "❤️"),
    ("любов", "❤️"),
    ("страх", "😱"),
    ("смех", "😂"),
    ("смешн", "😂"),
    ("побед", "🏆"),
    ("успех", "🏆"),
    ("работ", "💼"),
    ("бизнес", "💼"),
    ("телефон", "📱"),
    ("книг", "📚"),
    ("спорт", "💪"),
    ("здоров", "💪"),
    ("еда", "🍔"),
    ("путешеств", "✈️"),
]


def _unit_for(raw_unit: str) -> tuple[str, str]:
    lowered = raw_unit.lower()
    for root, unit, emoji in _UNIT_MAP:
        if lowered.startswith(root):
            return unit, emoji
    return "", "✨"


def _compact_number(raw: str) -> str:
    digits = "".join(raw.split()).rstrip(".,")
    return (
        digits.replace(",", ".")
        if digits.count(",") == 1 and len(digits.split(",")[1]) <= 2
        else digits
    )


def heuristic_moments(words: list[Any], *, duration_ms: int) -> list[dict[str, Any]]:
    """Запасной вариант без модели: числа с единицами и слова-образы.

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

    def time_at(position: int) -> int:
        return next(
            (start for offset, start in reversed(offsets) if offset <= position), offsets[0][1]
        )

    def free(time_ms: int) -> bool:
        return 0 <= time_ms <= duration_ms and all(
            abs(time_ms - other["time_ms"]) >= 4000 for other in moments
        )

    moments: list[dict[str, Any]] = []
    for match in _NUMBER_RE.finditer(text):
        time_ms = time_at(match.start())
        if not free(time_ms):
            continue
        unit, emoji = _unit_for(match.group(2))
        number = _compact_number(match.group(1))
        value = (
            f"x{number}"
            if unit == "x"
            else f"{number}{unit}"
            if unit in {"%", "K", "M", "B"}
            else f"{number} {unit}"
        )
        context = text[max(0, match.start() - 60) : match.end() + 20]
        if _UP.search(context) or _DOWN.search(context):
            moments.append(
                {
                    "time_ms": time_ms,
                    "kind": "trend",
                    "direction": "down"
                    if _DOWN.search(context) and not _UP.search(context)
                    else "up",
                    "value": clean_value(value),
                    "emoji": emoji,
                }
            )
        else:
            cleaned = clean_value(value)
            if not cleaned:
                continue
            moments.append({"time_ms": time_ms, "kind": "number", "value": cleaned, "emoji": emoji})
        if len(moments) == 3:
            break

    if len(moments) < 3:
        lowered = text.lower()
        for root, emoji in _EMOJI_WORDS:
            position = lowered.find(root)
            if position < 0:
                continue
            time_ms = time_at(position)
            if not free(time_ms):
                continue
            moments.append({"time_ms": time_ms, "kind": "emoji", "emoji": emoji})
            if len(moments) == 3:
                break
    return sorted(moments, key=lambda moment: moment["time_ms"])


__all__ = [
    "MOMENTS_PROMPT_VERSION",
    "SYSTEM_PROMPT",
    "clean_emoji",
    "clean_value",
    "detect_moments",
    "heuristic_moments",
]
