"""Word-level субтитры в формате ASS (ТЗ §5.10, §7.2).

Почему ASS, а не SRT: нужен активный подсвет слова, точные таймкоды и управление
типографикой. ASS понимает libass внутри FFmpeg, поэтому отдельный движок не нужен.

Кириллица: шрифт задаётся в пресете (Arial/Georgia/Segoe UI), кодировка файла UTF-8,
жёсткие переносы не вставляются — строки переносит libass по WrapStyle.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.motion.presets import MotionPreset

STYLE_FORMAT = (
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
    "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
    "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding"
)
EVENT_FORMAT = "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"


@dataclass(slots=True)
class CaptionWord:
    start_ms: int
    end_ms: int
    text: str
    #: Ключевое слово фразы: выделяется цветом и размером.
    emphasis: bool = False


@dataclass(slots=True)
class CaptionLine:
    start_ms: int
    end_ms: int
    words: list[CaptionWord]

    @property
    def text(self) -> str:
        return " ".join(word.text for word in self.words).strip()


def _hex_to_ass(color: str) -> str:
    """#RRGGBB → &HAABBGGRR (ASS хранит цвета в порядке BGR)."""
    value = color.strip().lstrip("#")
    if len(value) != 6:
        value = "FFFFFF"
    red, green, blue = value[0:2], value[2:4], value[4:6]
    return f"&H00{blue}{green}{red}".upper()


def _escape(text: str) -> str:
    """Фигурные скобки в ASS включают блоки override-тегов, поэтому их заменяем."""
    return text.replace("{", "(").replace("}", ")").replace("\n", " ").strip()


def _timestamp(ms: int) -> str:
    total_centiseconds = max(0, int(round(ms / 10)))
    hours, remainder = divmod(total_centiseconds, 360_000)
    minutes, remainder = divmod(remainder, 6_000)
    seconds, centiseconds = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{centiseconds:02d}"


def group_words(
    words: list[CaptionWord],
    *,
    max_chars: int,
    max_words: int,
    max_line_ms: int,
    max_gap_ms: int,
) -> list[CaptionLine]:
    """Собирает слова в строки по длине, времени и паузам между словами."""
    lines: list[CaptionLine] = []
    current: list[CaptionWord] = []

    def flush() -> None:
        nonlocal current
        if current:
            lines.append(
                CaptionLine(
                    start_ms=current[0].start_ms,
                    end_ms=max(current[-1].end_ms, current[0].start_ms + 200),
                    words=list(current),
                )
            )
            current = []

    for word in words:
        cleaned = _escape(word.text)
        if not cleaned:
            continue
        candidate = [*current, word]
        projected = len(" ".join(item.text for item in candidate))
        too_long = projected > max_chars or len(candidate) > max_words
        too_late = bool(current) and word.end_ms - current[0].start_ms > max_line_ms
        gap = bool(current) and word.start_ms - current[-1].end_ms > max_gap_ms
        if current and (too_long or too_late or gap):
            flush()
        current.append(word)

    flush()
    return lines


def _style_line(preset: MotionPreset) -> str:
    bold = -1 if preset.bold else 0
    return (
        f"Style: Caption,{preset.font_family},{preset.font_size},"
        f"{_hex_to_ass(preset.primary_color)},{_hex_to_ass(preset.accent_color)},"
        f"{_hex_to_ass('#000000')},&H80000000,{bold},0,0,0,100,100,0,0,"
        f"{preset.border_style},{preset.outline_width},{preset.shadow},{preset.alignment},"
        f"{preset.margin_h},{preset.margin_h},{preset.margin_v},1"
    )


def _header(width: int, height: int, preset: MotionPreset) -> str:
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        "",
        "[V4+ Styles]",
        STYLE_FORMAT,
        _style_line(preset),
        "",
        "[Events]",
        EVENT_FORMAT,
        "",
    ]
    return "\n".join(lines)


def build_ass(
    *,
    words: list[CaptionWord],
    preset: MotionPreset,
    width: int,
    height: int,
    uppercase: bool | None = None,
) -> str:
    """Возвращает содержимое ASS-файла с подсветкой активного слова."""
    grouped = group_words(
        words,
        max_chars=preset.max_chars_per_line,
        max_words=preset.max_words_per_line,
        max_line_ms=preset.max_line_ms,
        max_gap_ms=preset.max_gap_ms,
    )

    use_upper = preset.uppercase if uppercase is None else uppercase
    events: list[str] = []
    for line in grouped:
        parts: list[str] = []
        cursor = line.start_ms
        for word in line.words:
            # \k — длительность подсветки в сантисекундах; цвет меняется на акцентный.
            duration = max(1, int(round((word.end_ms - max(cursor, word.start_ms)) / 10)))
            text = _escape(word.text)
            if use_upper:
                text = text.upper()
            parts.append(f"{{\\k{duration}}}{text}")
            cursor = word.end_ms
        events.append(
            "Dialogue: 0,"
            f"{_timestamp(line.start_ms)},{_timestamp(line.end_ms)},Caption,,0,0,0,,"
            + " ".join(parts)
        )

    header = _header(width, height, preset)
    return header + "\n".join(events) + ("\n" if events else "")


_NUMBER = re.compile(r"\d")
_STOP = {
    # Служебные слова: их не выделяем, даже если они длинные.
    "который",
    "которая",
    "которые",
    "потому",
    "поэтому",
    "просто",
    "сейчас",
    "because",
    "something",
    "actually",
    "basically",
    "really",
    "everything",
    "anything",
    "который-то",
    "когда",
    "тогда",
    "вообще",
    "кстати",
    "значит",
    "получается",
    "therefore",
    "through",
}


def pick_keywords(
    lines: list[CaptionLine], *, terms: set[str] | None = None, min_length: int = 6
) -> None:
    """Отмечает в каждой строке не больше одного ключевого слова.

    Приоритет: число, слово из «моментов» модели, затем самое длинное содержательное слово.
    Одно цветное слово на строку читается; три — превращаются в шум.
    """
    from app.services.motion.edit_plan import normalize_word

    terms = {normalize_word(term) for term in (terms or set()) if term}
    for line in lines:
        best: CaptionWord | None = None
        best_score = 0.0
        for word in line.words:
            cleaned = normalize_word(word.text)
            if not cleaned or cleaned in _STOP:
                continue
            score = 0.0
            if _NUMBER.search(cleaned):
                score = 100.0
            elif cleaned in terms:
                score = 50.0 + len(cleaned)
            elif len(cleaned) >= min_length:
                score = float(len(cleaned))
            if score > best_score:
                best, best_score = word, score
        if best is not None:
            best.emphasis = True


def caption_line_count(words: list[CaptionWord], *, preset: MotionPreset) -> int:
    return len(
        group_words(
            words,
            max_chars=preset.max_chars_per_line,
            max_words=preset.max_words_per_line,
            max_line_ms=preset.max_line_ms,
            max_gap_ms=preset.max_gap_ms,
        )
    )
