"""Графический слой клипа через Remotion (ТЗ §7.5).

Remotion рисует композицию в ProRes 4444 с альфа-каналом, FFmpeg накладывает её поверх
смонтированного видео одним проходом. В слое: хук первых секунд, субтитры по словам с
анимацией и ключевыми словами, плашки по смыслу (число, цитата, список, было/стало),
прогресс-бар и логотип. Все времена — на шкале уже смонтированного клипа (после вырезки пауз).

Если Node или проект `motion/` недоступны, слой не рендерится и пайплайн откатывается на
ASS-субтитры и FFmpeg-оверлеи: рендер клипа не должен падать из-за графики.
"""

from __future__ import annotations

import base64
import json
import logging
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.services.motion.captions import CaptionLine, group_words, pick_keywords
from app.services.motion.edit_plan import EditPlan
from app.services.motion.presets import MotionPreset

logger = logging.getLogger(__name__)

MOTION_DIR = Path(__file__).resolve().parents[4] / "motion"
RENDER_SCRIPT = MOTION_DIR / "scripts" / "render-overlay.mjs"
RENDER_TIMEOUT_SECONDS = 600

HOOK_SECONDS = 2.4
CALLOUT_SECONDS = 2.6


@dataclass(frozen=True, slots=True)
class CalloutSpec:
    type: str
    title: str
    body: str
    from_frame: int
    to_frame: int

    def as_props(self) -> dict[str, object]:
        return {
            "type": self.type,
            "title": self.title,
            "body": self.body,
            "fromFrame": self.from_frame,
            "toFrame": self.to_frame,
        }


@dataclass(slots=True)
class OverlayRequest:
    width: int
    height: int
    fps: int
    duration_frames: int
    style: dict[str, Any]
    hook: dict[str, Any] | None = None
    captions: list[dict[str, Any]] = field(default_factory=list)
    callouts: list[CalloutSpec] = field(default_factory=list)
    cuts: list[int] = field(default_factory=list)
    logo_data_url: str | None = None
    show_progress: bool = True

    def as_props(self) -> dict[str, object]:
        return {
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "durationInFrames": self.duration_frames,
            "style": self.style,
            "hook": self.hook,
            "captions": self.captions,
            "callouts": [callout.as_props() for callout in self.callouts],
            "cuts": self.cuts,
            "showProgress": self.show_progress,
            "logoDataUrl": self.logo_data_url,
        }


def _frame(ms: int, fps: int) -> int:
    return int(round(ms / 1000 * fps))


def style_props(preset: MotionPreset) -> dict[str, Any]:
    """Стиль графики из пресета. Кегль всегда в системе 1080×1920: Remotion масштабирует сам."""
    from app.services.motion.presets import get_preset

    base = get_preset(preset.id)
    return {
        "accent": preset.accent_color,
        "primary": preset.primary_color,
        "font": preset.display_font,
        "weight": preset.display_weight,
        "fontSize": base.font_size,
        "uppercase": preset.uppercase,
        "captionStyle": preset.caption_style,
        "highlight": preset.highlight,
        "captionY": preset.caption_y,
    }


def caption_lines(
    plan: EditPlan, preset: MotionPreset, *, terms: set[str] | None = None
) -> list[CaptionLine]:
    """Фразы субтитров на шкале смонтированного клипа, с отмеченными ключевыми словами."""
    lines = group_words(
        plan.words,
        max_chars=preset.max_chars_per_line,
        max_words=preset.max_words_per_line,
        max_line_ms=preset.max_line_ms,
        max_gap_ms=preset.max_gap_ms,
    )
    # Фраза не должна пересекать склейку: после неё начинается новая мысль.
    cuts = set(plan.cut_points_ms())
    split: list[CaptionLine] = []
    for line in lines:
        current: list = []
        for word in line.words:
            if current and any(current[-1].end_ms <= cut <= word.start_ms for cut in cuts):
                split.append(CaptionLine(current[0].start_ms, current[-1].end_ms, current))
                current = []
            current.append(word)
        if current:
            split.append(CaptionLine(current[0].start_ms, current[-1].end_ms, current))
    pick_keywords(split, terms=terms)
    return split


def captions_props(lines: list[CaptionLine], *, fps: int, duration_ms: int) -> list[dict]:
    result: list[dict[str, Any]] = []
    for index, line in enumerate(lines):
        start = line.words[0].start_ms
        # Строка держится до следующей, но не дольше 0,7 с после последнего слова.
        next_start = lines[index + 1].words[0].start_ms if index + 1 < len(lines) else duration_ms
        end = min(next_start, line.words[-1].end_ms + 700, duration_ms)
        if end <= start:
            continue
        result.append(
            {
                "fromFrame": _frame(start, fps),
                "toFrame": max(_frame(start, fps) + 2, _frame(end, fps)),
                "words": [
                    {
                        "text": word.text,
                        "fromFrame": _frame(word.start_ms, fps),
                        "toFrame": max(_frame(word.start_ms, fps) + 1, _frame(word.end_ms, fps)),
                        "emphasis": bool(word.emphasis),
                    }
                    for word in line.words
                ],
            }
        )
    return result


def callouts_from_moments(
    moments: list[dict[str, Any]],
    *,
    plan: EditPlan,
    clip_start_ms: int,
    fps: int,
    not_before_ms: int,
) -> list[CalloutSpec]:
    """Моменты модели (время от начала исходного клипа) → плашки на шкале монтажа."""
    duration = plan.duration_ms
    window = int(CALLOUT_SECONDS * 1000)
    callouts: list[CalloutSpec] = []
    last_end = not_before_ms
    for moment in sorted(moments, key=lambda item: item["time_ms"]):
        source = clip_start_ms + int(moment["time_ms"])
        out = plan.to_output_ms(source)
        if out is None:
            # Момент попал в вырезанную паузу: берём начало следующего куска.
            later = [shot.out_start_ms for shot in plan.shots if shot.src_start_ms >= source]
            if not later:
                continue
            out = later[0]
        start = max(out + 150, last_end + 300)
        end = min(start + window, duration - 200)
        if end - start < 1200:
            continue
        kind = moment["kind"]
        text = moment["text"]
        label = moment.get("label") or ""
        if kind == "number":
            spec = CalloutSpec("number", label, text[:24], _frame(start, fps), _frame(end, fps))
        elif kind == "list":
            spec = CalloutSpec("list", label, text, _frame(start, fps), _frame(end, fps))
        elif kind == "comparison":
            spec = CalloutSpec("comparison", "", text, _frame(start, fps), _frame(end, fps))
        else:
            spec = CalloutSpec("quote", "", text, _frame(start, fps), _frame(end, fps))
        callouts.append(spec)
        last_end = end
    return callouts


def build_request(
    *,
    plan: EditPlan,
    preset: MotionPreset,
    width: int,
    height: int,
    fps: int,
    clip_start_ms: int,
    hook_text: str = "",
    moments: list[dict[str, Any]] | None = None,
    logo_data_url: str | None = None,
    captions: bool = True,
) -> OverlayRequest:
    """Собирает параметры графического слоя по плану монтажа."""
    duration_ms = max(1000, plan.duration_ms)
    duration_frames = max(30, _frame(duration_ms, fps))
    hook_clean = " ".join((hook_text or "").split())[:90]

    hook = None
    hook_end_ms = 0
    if hook_clean:
        hook_end_ms = min(int(HOOK_SECONDS * 1000), duration_ms // 3)
        hook = {"text": hook_clean, "fromFrame": 0, "toFrame": _frame(hook_end_ms, fps)}

    terms: set[str] = set()
    for moment in moments or []:
        terms.update(str(moment.get("text", "")).split())

    lines = caption_lines(plan, preset, terms=terms) if captions else []
    return OverlayRequest(
        width=width,
        height=height,
        fps=fps,
        duration_frames=duration_frames,
        style=style_props(preset),
        hook=hook,
        captions=captions_props(lines, fps=fps, duration_ms=duration_ms),
        callouts=callouts_from_moments(
            moments or [],
            plan=plan,
            clip_start_ms=clip_start_ms,
            fps=fps,
            not_before_ms=hook_end_ms,
        ),
        cuts=[_frame(ms, fps) for ms in plan.cut_points_ms()],
        logo_data_url=logo_data_url,
    )


def node_binary() -> str | None:
    configured = getattr(settings, "node_binary", None)
    if configured and Path(configured).is_file():
        return configured
    return shutil.which("node")


def available() -> bool:
    return (
        node_binary() is not None
        and RENDER_SCRIPT.is_file()
        and (MOTION_DIR / "node_modules").is_dir()
    )


def render_overlay(request: OverlayRequest, work_dir: Path) -> Path | None:
    """Рендерит прозрачный .mov. Возвращает None, если графика недоступна."""
    node = node_binary()
    if node is None or not available():
        logger.info("remotion overlay skipped: node or motion project is missing")
        return None

    props_path = work_dir / "overlay-props.json"
    props_path.write_text(json.dumps(request.as_props(), ensure_ascii=False), encoding="utf-8")
    destination = work_dir / "overlay.mov"

    try:
        completed = subprocess.run(  # noqa: S603 - фиксированный список аргументов
            [node, str(RENDER_SCRIPT), str(destination), "--props", str(props_path)],
            capture_output=True,
            timeout=RENDER_TIMEOUT_SECONDS,
            check=False,
            cwd=str(MOTION_DIR),
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("remotion overlay failed to start: %s", exc)
        return None

    if completed.returncode != 0 or not destination.is_file():
        logger.warning(
            "remotion overlay failed: %s", (completed.stderr or completed.stdout or "")[-500:]
        )
        return None

    return destination


def logo_data_url(path: Path) -> str | None:
    """Логотип как data URL: Remotion не требует копировать файл в public/."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    suffix = path.suffix.lower().lstrip(".") or "png"
    mime = (
        "image/svg+xml"
        if suffix == "svg"
        else f"image/{'jpeg' if suffix in {'jpg', 'jpeg'} else suffix}"
    )
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def temp_work_dir(prefix: str = "motion-") -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))


__all__ = [
    "MOTION_DIR",
    "CalloutSpec",
    "OverlayRequest",
    "available",
    "build_request",
    "callouts_from_moments",
    "caption_lines",
    "captions_props",
    "logo_data_url",
    "node_binary",
    "render_overlay",
    "style_props",
    "temp_work_dir",
]
