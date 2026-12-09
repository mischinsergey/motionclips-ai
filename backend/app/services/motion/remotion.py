"""Рендер графического слоя через Remotion (ТЗ §7.5).

Remotion рисует композицию в ProRes 4444 с альфа-каналом, FFmpeg накладывает её поверх
готового кадра одним проходом. Если Node или проект `motion/` недоступны, слой не рендерится
и пайплайн откатывается на прежние FFmpeg-оверлеи: рендер клипа не должен падать из-за графики.
"""

from __future__ import annotations

import base64
import json
import logging
import re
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

NUMBER_RE = re.compile(
    r"(\d[\d\s.,]*)\s*(%|процент\w*|доллар\w*|тысяч\w*|миллион\w*|млн|рубл\w*|₽|\$|дн\w*|час\w*|мин\w*|сек\w*)",
    re.IGNORECASE,
)
LIST_MARKERS = ("во-первых", "во-вторых", "в-третьих", "1.", "2.", "3.", "первое", "второе")
COMPARISON_MARKERS = ("было", "стало")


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


def clip_text(session, clip) -> str:
    """Текст транскрипта внутри границ клипа: источник данных для карточек."""
    if not getattr(clip, "transcript_id", None):
        return clip.title or ""
    from sqlalchemy import select

    from app.db.models.transcript import TranscriptSegment

    segments = session.scalars(
        select(TranscriptSegment)
        .where(
            TranscriptSegment.transcript_id == clip.transcript_id,
            TranscriptSegment.end_ms > clip.start_ms,
            TranscriptSegment.start_ms < clip.end_ms,
        )
        .order_by(TranscriptSegment.start_ms)
    )
    return " ".join(segment.text.strip() for segment in segments)


def build_cards(text: str, *, duration_frames: int, fps: int) -> list[OverlayCardSpec]:
    """Карточки §7.5 из содержания клипа: число, перечисление или сравнение."""
    cards: list[OverlayCardSpec] = []
    window = max(24, int(fps * 2.6))
    slot = max(1, duration_frames // 3)
    limit = duration_frames - 12

    match = NUMBER_RE.search(text)
    if match:
        before = text[max(0, match.start() - 48) : match.start()]
        label = before.split(".")[-1].strip()[-48:]
        cards.append(
            OverlayCardSpec(
                type="number",
                title=label or "Цифра из ролика",
                body=match.group(0).strip()[:24],
                from_frame=slot,
                to_frame=min(limit, slot + window),
            )
        )

    lowered = text.lower()
    if any(marker in lowered for marker in LIST_MARKERS):
        parts = [part.strip(" .;") for part in re.split(r"[.;\n]", text) if len(part.strip()) > 12]
        items = [part[:44] for part in parts[:3]]
        if len(items) >= 2:
            cards.append(
                OverlayCardSpec(
                    type="list",
                    title="Что важно",
                    body="\n".join(items),
                    from_frame=slot * 2,
                    to_frame=min(limit, slot * 2 + window),
                )
            )

    if all(marker in lowered for marker in COMPARISON_MARKERS):
        before, _, after = text.partition("стало")
        cards.append(
            OverlayCardSpec(
                type="comparison",
                title="",
                body=f"{before[-60:].strip()} | {after[:60].strip()}",
                from_frame=slot,
                to_frame=min(limit, slot + window),
            )
        )
    return cards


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
    text: str = "",
    cards: list[OverlayCardSpec] | None = None,
) -> OverlayRequest:
    """Собирает параметры композиции.

    Если `cards` переданы (их выбрала модель), эвристики не используются.
    """
    duration_frames = max(30, int(round(duration_ms / 1000 * fps)))
    clean_title = " ".join((title or "").split())
    built: list[OverlayCardSpec] = []

    if clean_title:
        start = int(duration_frames * 0.18)
        built.append(
            OverlayCardSpec(
                type="title",
                title=clean_title[:80],
                body="",
                from_frame=start,
                to_frame=min(duration_frames - 10, start + int(fps * 2.5)),
            )
        )
    if cards is None:
        built.extend(build_cards(text, duration_frames=duration_frames, fps=fps))
    else:
        built.extend(cards)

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
        cards=built,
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
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def temp_work_dir(prefix: str = "motion-") -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))


__all__ = [
    "MOTION_DIR",
    "OverlayCardSpec",
    "OverlayRequest",
    "available",
    "build_cards",
    "build_request",
    "clip_text",
    "logo_data_url",
    "node_binary",
    "render_overlay",
    "temp_work_dir",
]
