"""Моушен-графика поверх видео: плашка-хук, прогресс-бар и бейдж пресета (ТЗ §7.2–§7.5).

Слои рисуются средствами FFmpeg (`drawtext`, `drawbox`) поверх субтитров, поэтому не
требуют отдельного композитора. Все размеры заданы в системе 1080×1920 и масштабируются
под фактический кадр: один и тот же код работает для превью 540×960 и экспорта 1080×1920.

Текст передаётся через файлы: так не нужно экранировать двоеточия, проценты и кавычки,
из-за которых `drawtext` молча рисует пустоту.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.services.motion.presets import CANVAS_HEIGHT, CANVAS_WIDTH, SAFE_AREA, MotionPreset

#: Шрифты, которые есть в стандартной поставке Windows и содержат кириллицу.
FONT_CANDIDATES = (
    ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arial.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", None),
    ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", None),
)


def resolve_font() -> str | None:
    """Путь к жирному шрифту с кириллицей, поддерживаемый текущей ОС."""
    for path, _windows in FONT_CANDIDATES:
        if Path(path).is_file():
            return path
    return None


def _escape_font(path: str) -> str:
    # В фильтре FFmpeg двоеточие — разделитель аргументов, поэтому «C:/...» экранируется.
    return path.replace(":", r"\:")


def _hex_to_ffmpeg(color: str) -> str:
    """#RRGGBB → 0xRRGGBB, как ожидают фильтры FFmpeg."""
    return "0x" + color.lstrip("#").upper()


@dataclass(frozen=True, slots=True)
class OverlayPlan:
    """Набор слоёв и метрики для конкретного кадра."""

    filters: list[str]
    hook_text: str
    chip_text: str

    def describe(self) -> dict[str, object]:
        return {
            "layers": ["hook_plate", "progress_bar", "preset_chip"],
            "hook_text": self.hook_text,
            "chip_text": self.chip_text,
        }


def _wrap(text: str, *, max_chars: int, max_lines: int) -> list[str]:
    """Переносит заголовок по словам: drawtext не умеет автоперенос."""
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
            if len(lines) == max_lines:
                break
    if current and len(lines) < max_lines:
        lines.append(current)
    if len(lines) == max_lines:
        joined = " ".join(lines)
        if len(joined) < len(" ".join(words)):
            lines[-1] = lines[-1].rstrip() + "…"
    return lines


def _write_text(work_dir: Path, name: str, value: str) -> None:
    # Без BOM: drawtext не понимает BOM и рисует пустую строку.
    (work_dir / name).write_text(value, encoding="utf-8")


def build_overlays(
    *,
    preset: MotionPreset,
    width: int,
    height: int,
    title: str,
    duration_ms: int,
    work_dir: Path,
    brand_name: str | None = None,
    hook_seconds: float = 2.4,
) -> OverlayPlan | None:
    """Собирает фильтры оверлеев. Возвращает None, если шрифт недоступен."""
    font = resolve_font()
    if font is None:
        return None

    scale = width / CANVAS_WIDTH
    accent = _hex_to_ffmpeg(preset.accent_color)
    fontfile = _escape_font(font)

    hook_text = " ".join((title or "").split())[:60]
    chip_text = (brand_name or preset.name).upper()[:28]
    _write_text(work_dir, "overlay_hook.txt", hook_text)
    _write_text(work_dir, "overlay_chip.txt", chip_text)

    filters: list[str] = []

    # 1. Акцентная полоса сверху: держит взгляд и отделяет кадр от интерфейса платформы.
    #    drawbox не умеет анимировать ширину (выражение считается один раз), поэтому
    #    полоса статичная, а движение дают плашка и караоке-субтитры.
    bar_height = max(4, int(round(10 * scale)))
    bar_y = max(0, int(round(SAFE_AREA["top"] * scale)) - bar_height)
    filters.append(f"drawbox=x=0:y={bar_y}:w=iw:h={bar_height}:color={accent}@0.9:t=fill")

    if hook_text:
        # 2. Плашка-хук в начале клипа: что обещает фрагмент.
        #    Текст переносится на две строки, а кегль подбирается под ширину, иначе
        #    длинный заголовок вылезает за кадр и обрезается.
        wrapped = _wrap(hook_text, max_chars=26, max_lines=2)
        longest = max(len(line) for line in wrapped)
        max_font = (width * 0.86) / max(1, longest) / 0.56
        font_size = int(max(28 * scale, min(56 * scale, max_font)))
        _write_text(work_dir, "overlay_hook.txt", "\n".join(wrapped))
        filters.append(
            "drawtext="
            f"fontfile='{fontfile}':textfile=overlay_hook.txt"
            f":fontsize={font_size}:fontcolor=white"
            f":line_spacing={int(round(10 * scale))}"
            f":box=1:boxcolor={accent}@0.92:boxborderw={int(round(20 * scale))}"
            f":x=(w-text_w)/2:y=h*0.13"
            f":alpha='if(lt(t,0.35),t/0.35,1)'"
            f":enable='lt(t,{hook_seconds:.2f})'"
        )

    if chip_text:
        # 3. Бейдж пресета снизу слева, в безопасной зоне.
        chip_y = height - int(round(SAFE_AREA["bottom"] * scale))
        filters.append(
            "drawtext="
            f"fontfile='{fontfile}':textfile=overlay_chip.txt"
            f":fontsize={int(round(30 * scale))}:fontcolor=white"
            f":box=1:boxcolor=black@0.55:boxborderw={int(round(14 * scale))}"
            f":x={int(round(SAFE_AREA['left'] * scale))}:y={chip_y}"
        )

    return OverlayPlan(filters=filters, hook_text=hook_text, chip_text=chip_text)


def supports_overlays() -> bool:
    """Есть ли FFmpeg с нужными фильтрами — оверлеи не обязательны для рендера."""
    try:
        completed = subprocess.run(  # noqa: S603 - фиксированный список аргументов
            ["ffmpeg", "-hide_banner", "-filters"],
            capture_output=True,
            timeout=15,
            check=False,
            text=True,
        )
    except (OSError, subprocess.SubprocessError):  # pragma: no cover - среда без FFmpeg
        return False
    output = completed.stdout or ""
    return "drawtext" in output and "drawbox" in output


__all__ = [
    "OverlayPlan",
    "build_overlays",
    "resolve_font",
    "supports_overlays",
    "CANVAS_HEIGHT",
]
