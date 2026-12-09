"""Рендер графического слоя через Remotion (ТЗ §7.5).

Remotion рисует композицию в ProRes 4444 с альфа-каналом, FFmpeg накладывает её поверх
готового кадра одним проходом. Если Node или проект `motion/` недоступны, слой не рендерится
и пайплайн откатывается на прежние FFmpeg-оверлеи: рендер клипа не должен падать из-за графики.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import settings
from app.services.motion.presets import MotionPreset

logger = logging.getLogger(__name__)

MOTION_DIR = Path(__file__).resolve().parents[4] / "motion"
RENDER_SCRIPT = MOTION_DIR / "scripts" / "render-overlay.mjs"
RENDER_TIMEOUT_SECONDS = 300


@dataclass(frozen=True, slots=True)
class OverlayCardSpec:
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


@dataclass(frozen=True, slots=True)
class OverlayRequest:
    title: str
    accent: str
    brand: str
    width: int
    height: int
    fps: int
    duration_frames: int
    cta_text: str = "Смотреть полностью"
    logo_data_url: str | None = None
    cards: list[OverlayCardSpec] = field(default_factory=list)

    def as_props(self) -> dict[str, object]:
        hook_frames = max(20, min(int(self.fps * 2.4), self.duration_frames // 3))
        cta_frames = max(20, min(int(self.fps * 3), self.duration_frames // 3))
        return {
            "title": self.title,
            "accent": self.accent,
            "brand": self.brand,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "durationInFrames": self.duration_frames,
            "hookFrames": hook_frames,
            "ctaFrames": cta_frames,
            "ctaText": self.cta_text,
            "showProgress": True,
            "logoDataUrl": self.logo_data_url,
            "cards": [card.as_props() for card in self.cards],
        }


def build_request(
    *,
    preset: MotionPreset,
    title: str,
    brand: str | None,
    width: int,
    height: int,
    fps: int,
    duration_ms: int,
    logo_data_url: str | None = None,
    cta_text: str = "Смотреть полностью",
) -> OverlayRequest:
    """Собирает параметры композиции. Карточка-заголовок ставится в первой трети клипа."""
    duration_frames = max(30, int(round(duration_ms / 1000 * fps)))
    cards: list[OverlayCardSpec] = []
    clean_title = " ".join((title or "").split())
    if clean_title:
        start = int(duration_frames * 0.18)
        cards.append(
            OverlayCardSpec(
                type="title",
                title=clean_title[:80],
                body="",
                from_frame=start,
                to_frame=min(duration_frames - 10, start + int(fps * 2.5)),
            )
        )
    return OverlayRequest(
        title=clean_title[:80],
        accent=preset.accent_color,
        brand=(brand or "MOTIONCLIPS").upper()[:28],
        width=width,
        height=height,
        fps=fps,
        duration_frames=duration_frames,
        cta_text=cta_text,
        logo_data_url=logo_data_url,
        cards=cards,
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
    import base64

    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def temp_work_dir(prefix: str = "motion-") -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))


__all__ = [
    "MOTION_DIR",
    "OverlayCardSpec",
    "OverlayRequest",
    "available",
    "build_request",
    "logo_data_url",
    "node_binary",
    "render_overlay",
    "temp_work_dir",
]
