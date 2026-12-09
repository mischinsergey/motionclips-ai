"""План монтажа клипа: вырезка пауз и слов-паразитов, jump cuts и зумы.

Раньше клип был одним куском `start–end`: все паузы, «э-э» и вдохи оставались в ролике.
Здесь из word-level таймкодов транскрипта и тишины, найденной по аудио, строится список
«оставляемых» кусков (shots). Каждый shot получает свой масштаб: на склейке кадр меняет
крупность (панч), поэтому склейка выглядит как монтажный приём, а не как скачок картинки.
Длинные куски получают медленный наезд, чтобы картинка не стояла.

Модуль чистый: он ничего не кодирует и проверяется числами в тестах.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any

from app.services.motion.captions import CaptionWord

PACES = ("off", "natural", "tight")

#: Звуки-заминки. Слова вроде «ну» или «вот» несут смысл в половине случаев, их не трогаем.
FILLER_WORDS = {
    "э",
    "ээ",
    "эээ",
    "эм",
    "эмм",
    "эм-м",
    "мм",
    "ммм",
    "хм",
    "хмм",
    "а-а",
    "uh",
    "uhh",
    "um",
    "umm",
    "uhm",
    "erm",
    "er",
    "ah",
    "hmm",
    "mhm",
}

_WORD_CLEAN = re.compile(r"[^\w\-]+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class PaceRule:
    """Насколько плотно режем: сколько тишины терпим и сколько воздуха оставляем у слов."""

    #: Пауза между словами длиннее этого значения вырезается.
    max_pause_ms: int
    #: Запас перед словом: чтобы не съесть атаку согласной.
    lead_ms: int
    #: Запас после слова: чтобы фраза не обрывалась на полуслове.
    tail_ms: int
    #: Тишина по аудио длиннее этого значения вырезается даже внутри «слова» Whisper.
    min_silence_ms: int
    #: Куски короче этого значения выбрасываются: мелькание хуже паузы.
    min_shot_ms: int


PACE_RULES: dict[str, PaceRule] = {
    "natural": PaceRule(
        max_pause_ms=420, lead_ms=80, tail_ms=160, min_silence_ms=550, min_shot_ms=260
    ),
    "tight": PaceRule(
        max_pause_ms=220, lead_ms=50, tail_ms=100, min_silence_ms=320, min_shot_ms=200
    ),
}


@dataclass(frozen=True, slots=True)
class EditSettings:
    """Настройки монтажа клипа, которые выбирает пользователь."""

    pace: str = "natural"
    remove_fillers: bool = True
    zooms: bool = True

    @classmethod
    def from_json(cls, data: dict[str, Any] | None) -> EditSettings:
        data = data or {}
        pace = str(data.get("pace") or "natural")
        return cls(
            pace=pace if pace in PACES else "natural",
            remove_fillers=bool(data.get("remove_fillers", True)),
            zooms=bool(data.get("zooms", True)),
        )

    def as_json(self) -> dict[str, Any]:
        return {"pace": self.pace, "remove_fillers": self.remove_fillers, "zooms": self.zooms}


@dataclass(frozen=True, slots=True)
class ZoomStyle:
    """Сила зумов: часть пресета, у спокойного стиля зумы мягче."""

    punch: float = 1.14
    emphasis_punch: float = 1.24
    push: float = 0.06
    #: Наезд включается на кусках длиннее этого значения.
    push_min_ms: int = 2800
    #: По вертикали зум центрируется чуть выше середины: там обычно лицо.
    focus_y: float = 0.38


@dataclass(frozen=True, slots=True)
class SourceWord:
    """Слово транскрипта в абсолютном времени исходника."""

    start_ms: int
    end_ms: int
    text: str


@dataclass(slots=True)
class Shot:
    """Оставляемый кусок исходника и его место на выходной шкале времени."""

    src_start_ms: int
    src_end_ms: int
    out_start_ms: int = 0
    zoom_from: float = 1.0
    zoom_to: float = 1.0
    emphasis: bool = False

    @property
    def duration_ms(self) -> int:
        return self.src_end_ms - self.src_start_ms

    @property
    def out_end_ms(self) -> int:
        return self.out_start_ms + self.duration_ms


@dataclass(slots=True)
class EditPlan:
    shots: list[Shot]
    words: list[CaptionWord] = field(default_factory=list)
    source_duration_ms: int = 0
    fillers_removed: int = 0
    settings: EditSettings = field(default_factory=EditSettings)

    @property
    def duration_ms(self) -> int:
        return sum(shot.duration_ms for shot in self.shots)

    @property
    def removed_ms(self) -> int:
        return max(0, self.source_duration_ms - self.duration_ms)

    @property
    def cut_count(self) -> int:
        return max(0, len(self.shots) - 1)

    def to_output_ms(self, source_ms: int) -> int | None:
        """Время исходника → время готового клипа; None, если момент вырезан."""
        for shot in self.shots:
            if shot.src_start_ms <= source_ms < shot.src_end_ms:
                return shot.out_start_ms + (source_ms - shot.src_start_ms)
        return None

    def cut_points_ms(self) -> list[int]:
        return [shot.out_start_ms for shot in self.shots[1:]]

    def summary(self) -> dict[str, Any]:
        return {
            "source_ms": self.source_duration_ms,
            "duration_ms": self.duration_ms,
            "removed_ms": self.removed_ms,
            "cuts": self.cut_count,
            "fillers_removed": self.fillers_removed,
            "settings": self.settings.as_json(),
            "shots": [
                {
                    "src": [shot.src_start_ms, shot.src_end_ms],
                    "out": shot.out_start_ms,
                    "zoom": [round(shot.zoom_from, 3), round(shot.zoom_to, 3)],
                }
                for shot in self.shots[:200]
            ],
        }


def normalize_word(text: str) -> str:
    return _WORD_CLEAN.sub("", text.lower().replace("ё", "е")).strip("-")


def is_filler(text: str) -> bool:
    # «э-э», «м-м»: дефис внутри заминки ничего не меняет.
    cleaned = normalize_word(text).replace("-", "")
    if not cleaned:
        return False
    if cleaned in FILLER_WORDS:
        return True
    # «ээээ», «мммм», «uhhhh»: растянутые заминки любой длины.
    return bool(re.fullmatch(r"(э+м*|м{2,}|а-?а+|u+h+m*|u+m+|h?m{2,})", cleaned))


Range = tuple[int, int]


def _merge(ranges: list[Range], max_gap_ms: int) -> list[Range]:
    merged: list[Range] = []
    for start, end in sorted(ranges):
        if end <= start:
            continue
        if merged and start - merged[-1][1] <= max_gap_ms:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _subtract(ranges: list[Range], holes: list[Range]) -> list[Range]:
    """Вычитает из отрезков «дыры» (вырезаемые интервалы)."""
    result = list(ranges)
    for hole_start, hole_end in sorted(holes):
        if hole_end <= hole_start:
            continue
        next_result: list[Range] = []
        for start, end in result:
            if hole_end <= start or hole_start >= end:
                next_result.append((start, end))
                continue
            if hole_start > start:
                next_result.append((start, hole_start))
            if hole_end < end:
                next_result.append((hole_end, end))
        result = next_result
    return result


def keep_ranges(
    words: list[SourceWord],
    *,
    clip_start_ms: int,
    clip_end_ms: int,
    settings: EditSettings,
    silences: list[Range] | None = None,
) -> tuple[list[Range], int]:
    """Какие куски исходника остаются в клипе. Возвращает отрезки и число убранных заминок."""
    full = [(clip_start_ms, clip_end_ms)]
    inside = [
        word
        for word in words
        if word.end_ms > clip_start_ms and word.start_ms < clip_end_ms and word.text.strip()
    ]
    if settings.pace == "off" or not inside:
        return full, 0

    rule = PACE_RULES[settings.pace]
    fillers = [word for word in inside if settings.remove_fillers and is_filler(word.text)]
    filler_ids = {id(word) for word in fillers}
    spoken = [word for word in inside if id(word) not in filler_ids]
    if not spoken:
        return full, 0

    ranges = [
        (
            max(clip_start_ms, word.start_ms - rule.lead_ms),
            min(clip_end_ms, word.end_ms + rule.tail_ms),
        )
        for word in spoken
    ]
    ranges = _merge(ranges, rule.max_pause_ms)

    holes: list[Range] = []
    # Заминку вырезаем вместе с её краями, но не залезаем в соседние слова.
    for filler in fillers:
        before = max((w.end_ms for w in spoken if w.end_ms <= filler.start_ms), default=None)
        after = min((w.start_ms for w in spoken if w.start_ms >= filler.end_ms), default=None)
        hole_start = filler.start_ms if before is None else max(before + 30, filler.start_ms - 40)
        hole_end = filler.end_ms if after is None else min(after - 30, filler.end_ms + 40)
        if hole_end - hole_start >= 80:
            holes.append((hole_start, hole_end))

    # Тишина по аудио точнее таймкодов Whisper: слово часто «растянуто» на паузу после него.
    for silence_start, silence_end in silences or []:
        if silence_end - silence_start < rule.min_silence_ms:
            continue
        hole_start = silence_start + rule.tail_ms
        hole_end = silence_end - rule.lead_ms
        if hole_end - hole_start >= 120:
            holes.append((hole_start, hole_end))

    ranges = _subtract(ranges, holes)
    ranges = [(start, end) for start, end in ranges if end - start >= rule.min_shot_ms]
    if not ranges:
        return full, 0
    return ranges, len(fillers)


def build_plan(
    words: list[SourceWord],
    *,
    clip_start_ms: int,
    clip_end_ms: int,
    settings: EditSettings | None = None,
    silences: list[Range] | None = None,
    zoom: ZoomStyle | None = None,
    emphasis_ms: list[int] | None = None,
) -> EditPlan:
    """Полный план: куски, масштаб каждого куска и слова на новой шкале времени.

    `emphasis_ms` — моменты исходника (абсолютное время), на которых стоит сильнее приблизить
    кадр: число, яркая фраза, вывод.
    """
    settings = settings or EditSettings()
    zoom = zoom or ZoomStyle()
    ranges, fillers_removed = keep_ranges(
        words,
        clip_start_ms=clip_start_ms,
        clip_end_ms=clip_end_ms,
        settings=settings,
        silences=silences,
    )

    shots: list[Shot] = []
    cursor = 0
    for start, end in ranges:
        shots.append(Shot(src_start_ms=start, src_end_ms=end, out_start_ms=cursor))
        cursor += end - start

    if settings.zooms:
        _assign_zooms(shots, zoom, emphasis_ms or [])

    plan = EditPlan(
        shots=shots,
        source_duration_ms=clip_end_ms - clip_start_ms,
        fillers_removed=fillers_removed,
        settings=settings,
    )
    plan.words = remap_words(plan, words, drop_fillers=settings.remove_fillers)
    return plan


def _assign_zooms(shots: list[Shot], style: ZoomStyle, emphasis_ms: list[int]) -> None:
    if not shots:
        return
    if len(shots) == 1:
        # Склеек нет: картинку оживляет только медленный наезд через весь клип.
        shots[0].zoom_from = 1.0
        shots[0].zoom_to = 1.0 + style.push
        return

    previous = None
    for index, shot in enumerate(shots):
        shot.emphasis = any(shot.src_start_ms <= ms < shot.src_end_ms for ms in emphasis_ms)
        if shot.emphasis:
            base = style.emphasis_punch
        else:
            # Чередование крупностей: соседние куски никогда не стоят в одном масштабе.
            base = 1.0 if index % 2 == 0 else style.punch
            if previous is not None and abs(base - previous) < 0.03:
                base = style.punch if base == 1.0 else 1.0
        shot.zoom_from = base
        shot.zoom_to = base + (style.push if shot.duration_ms >= style.push_min_ms else 0.0)
        previous = shot.zoom_to


def remap_words(
    plan: EditPlan, words: list[SourceWord], *, drop_fillers: bool = True
) -> list[CaptionWord]:
    """Переносит слова на шкалу готового клипа; вырезанные слова пропадают."""
    result: list[CaptionWord] = []
    for word in sorted(words, key=lambda item: item.start_ms):
        if not word.text.strip() or (drop_fillers and is_filler(word.text)):
            continue
        middle = (word.start_ms + word.end_ms) // 2
        shot = next(
            (item for item in plan.shots if item.src_start_ms <= middle < item.src_end_ms), None
        )
        if shot is None:
            continue
        start = max(word.start_ms, shot.src_start_ms)
        end = min(word.end_ms, shot.src_end_ms)
        out_start = shot.out_start_ms + (start - shot.src_start_ms)
        out_end = max(out_start + 1, shot.out_start_ms + (end - shot.src_start_ms))
        result.append(CaptionWord(start_ms=out_start, end_ms=out_end, text=word.text.strip()))
    return result


def scale_zoom(style: ZoomStyle, factor: float) -> ZoomStyle:
    """Ослабляет или усиливает зумы (для спокойных пресетов)."""
    return replace(
        style,
        punch=1.0 + (style.punch - 1.0) * factor,
        emphasis_punch=1.0 + (style.emphasis_punch - 1.0) * factor,
        push=style.push * factor,
    )


def zoom_expression(plan: EditPlan, fps: int) -> str:
    """Выражение масштаба для FFmpeg zoompan как функция номера выходного кадра."""
    if not plan.shots:
        return "1"
    time = f"(on/{fps})"
    expression = _shot_zoom(plan.shots[-1], time)
    for shot in reversed(plan.shots[:-1]):
        boundary = f"{shot.out_end_ms / 1000:.3f}"
        expression = f"if(lt({time},{boundary}),{_shot_zoom(shot, time)},{expression})"
    return expression


def _shot_zoom(shot: Shot, time: str) -> str:
    if abs(shot.zoom_to - shot.zoom_from) < 1e-4:
        return f"{shot.zoom_from:.4f}"
    seconds = max(0.001, shot.duration_ms / 1000)
    progress = f"min(1,max(0,({time}-{shot.out_start_ms / 1000:.3f})/{seconds:.3f}))"
    # Плавный старт и остановка наезда (smoothstep), без рывка на склейке.
    eased = f"({progress}*{progress}*(3-2*{progress}))"
    return f"({shot.zoom_from:.4f}+{shot.zoom_to - shot.zoom_from:.4f}*{eased})"


__all__ = [
    "FILLER_WORDS",
    "PACES",
    "PACE_RULES",
    "EditPlan",
    "EditSettings",
    "PaceRule",
    "Shot",
    "SourceWord",
    "ZoomStyle",
    "build_plan",
    "is_filler",
    "keep_ranges",
    "remap_words",
    "scale_zoom",
    "zoom_expression",
]
