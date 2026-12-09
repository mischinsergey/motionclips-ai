"""Монтаж и рендер клипа: общий путь для превью и финального экспорта.

Шаги:
1. окно 9:16 (Auto Reframe);
2. план монтажа: вырезка пауз и заминок по словам транскрипта и тишине в аудио;
3. акцентные моменты: модель (или эвристика) находит числа, рост/падение, было → стало и
   яркие образы; они дают плашки-образы без слов и более сильный панч-зум на этих кусках;
4. раскладка: лица в кадре → место для субтитров и плашек, чтобы не закрывать говорящего;
5. графический слой Remotion на шкале уже смонтированного клипа: субтитры по словам в стиле,
   который выбрал пользователь, плашки, прогресс-бар;
6. один проход FFmpeg: склейки, зумы, наложение графики, выравнивание громкости.

Превью и экспорт отличаются только размером кадра и качеством кодирования, поэтому
пользователь видит в превью ровно тот монтаж, который получит в файле.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.adapters.storage.base import Storage
from app.core.config import settings
from app.db.models.brand_kit import BrandKit
from app.db.models.clip import ClipCandidate
from app.db.models.media import MediaAsset
from app.db.models.project import Project
from app.db.models.transcript import Transcript
from app.services.motion.captions import CaptionWord, build_ass
from app.services.motion.composition import Composition, build_clip_composition, check_safe_area
from app.services.motion.edit_plan import (
    EditPlan,
    EditSettings,
    SourceWord,
    ZoomStyle,
    build_plan,
    scale_zoom,
)
from app.services.motion.layout import Layout, choose_layout, detect_face_bands
from app.services.motion.look import CaptionLook
from app.services.motion.moments import MOMENTS_PROMPT_VERSION, detect_moments, heuristic_moments
from app.services.motion.overlays import build_overlays
from app.services.motion.presets import MotionPreset, get_preset, scaled
from app.services.motion.remotion import build_request, caption_lines, render_overlay
from app.services.motion.silence import detect_silences
from app.services.preview_render import PreviewRenderError, preview_size, read_frame_size
from app.services.preview_render import render_edit as ffmpeg_render_edit
from app.services.reframe import ReframePlan, plan_reframe

logger = logging.getLogger(__name__)

#: Версия логики монтажа: попадает в метаданные экспорта, чтобы результат был воспроизводим.
EDIT_VERSION = "edit-v2"


@dataclass(slots=True)
class RenderedClip:
    path: Path
    width: int
    height: int
    fps: int
    preset: MotionPreset
    edit: EditPlan
    reframe: ReframePlan
    composition: Composition
    frame_size: tuple[int, int]
    captions: bool
    caption_lines: int
    graphics: str
    callouts: int
    safe_area_ok: bool
    text_box: dict[str, int]
    layout: Layout | None = None
    warnings: list[str] = field(default_factory=list)

    def edit_summary(self) -> dict[str, Any]:
        summary = self.edit.summary()
        summary.update(
            {
                "version": EDIT_VERSION,
                "graphics": self.graphics,
                "callouts": self.callouts,
                "caption_lines": self.caption_lines,
                "layout": self.layout.as_json() if self.layout else None,
            }
        )
        return summary


def resolve_preset(session: Session, clip: ClipCandidate, project: Project, height: int):
    preset_id = clip.motion_preset
    if not preset_id and project.brand_kit_id:
        kit = session.get(BrandKit, project.brand_kit_id)
        preset_id = kit.motion_preset if kit else ""
    return scaled(get_preset(preset_id), height)


def edit_settings(clip: ClipCandidate) -> EditSettings:
    return EditSettings.from_json((clip.edit_json or {}).get("settings"))


def caption_look(clip: ClipCandidate) -> CaptionLook:
    return CaptionLook.from_json((clip.edit_json or {}).get("look"))


def clip_layout(
    clip: ClipCandidate,
    *,
    source_path: Path,
    reframe: ReframePlan,
    preset: MotionPreset,
    look: CaptionLook,
    zoom: ZoomStyle,
) -> Layout:
    """Место субтитров и плашек. Полосы лиц кэшируются в клипе по границам и кадрированию."""
    crop = reframe.crop
    xs = [x for _, x in reframe.keyframes] or [crop.x]
    left, right = min(xs), max(xs) + crop.width
    key = f"{clip.start_ms}-{clip.end_ms}-{left}-{right}-{zoom.punch:.2f}"
    cached = (clip.edit_json or {}).get("faces")
    if isinstance(cached, dict) and cached.get("key") == key:
        bands = [tuple(band) for band in cached.get("bands") or []]
    else:
        try:
            bands = detect_face_bands(
                source_path,
                start_ms=clip.start_ms,
                end_ms=clip.end_ms,
                crop_x=left,
                crop_width=right - left,
                crop_height=crop.height,
                zoom=max(1.0, zoom.punch),
                focus_y=zoom.focus_y,
            )
        except Exception as exc:  # noqa: BLE001 - без раскладки остаются позиции пресета
            logger.info("face layout skipped: %s", exc)
            bands = []
        data = dict(clip.edit_json or {})
        data["faces"] = {"key": key, "bands": [list(band) for band in bands]}
        clip.edit_json = data
    return choose_layout(bands, position=look.position, default_caption_y=preset.caption_y)


def source_words(session: Session, clip: ClipCandidate) -> list[SourceWord]:
    """Слова транскрипта вокруг границ клипа в абсолютном времени исходника."""
    if not clip.transcript_id:
        return []
    transcript = session.get(Transcript, clip.transcript_id)
    if transcript is None:
        return []
    words: list[SourceWord] = []
    for segment in transcript.segments:
        if segment.end_ms < clip.start_ms or segment.start_ms > clip.end_ms:
            continue
        for word in segment.words:
            if word.end_ms > clip.start_ms and word.start_ms < clip.end_ms:
                words.append(SourceWord(word.start_ms, word.end_ms, word.word))
    return merge_word_pieces(sorted(words, key=lambda item: item.start_ms))


def merge_word_pieces(words: list[SourceWord]) -> list[SourceWord]:
    """Склеивает куски одного слова: Whisper режет «кто-то» на «кто» и «-то»."""
    merged: list[SourceWord] = []
    for word in words:
        text = word.text.strip()
        if not text:
            continue
        glue = text.startswith("-") or not any(char.isalnum() for char in text)
        if merged and glue and word.start_ms - merged[-1].end_ms < 300:
            last = merged[-1]
            merged[-1] = SourceWord(last.start_ms, max(last.end_ms, word.end_ms), last.text + text)
        else:
            merged.append(SourceWord(word.start_ms, word.end_ms, text))
    return merged


def _moments_key(clip: ClipCandidate, words: list[SourceWord]) -> str:
    text = " ".join(word.text for word in words)
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]  # noqa: S324 - не для защиты
    return f"{MOMENTS_PROMPT_VERSION}-{clip.start_ms}-{clip.end_ms}-{digest}"


def clip_moments(
    session: Session, clip: ClipCandidate, words: list[SourceWord], *, llm=None
) -> list[dict[str, Any]]:
    """Акцентные моменты клипа (время от начала клипа). Кэшируются в клипе.

    Модель вызывается один раз на одни и те же границы и текст: повторный рендер превью
    и экспорт не тратят токены.
    """
    key = _moments_key(clip, words)
    cached = (clip.edit_json or {}).get("moments")
    if isinstance(cached, dict) and cached.get("key") == key:
        return list(cached.get("items") or [])

    duration = clip.end_ms - clip.start_ms
    relative = [
        CaptionWord(max(0, word.start_ms - clip.start_ms), word.end_ms - clip.start_ms, word.text)
        for word in words
    ]
    moments: list[dict[str, Any]] = []
    source = "none"
    if llm is not None and relative:
        moments, _tokens = detect_moments(
            llm,
            text=" ".join(word.text for word in relative),
            title=clip.title or "",
            duration_ms=duration,
        )
        source = "llm" if moments else source
    if not moments:
        moments = heuristic_moments(relative, duration_ms=duration)
        source = "heuristic" if moments else source

    data = dict(clip.edit_json or {})
    data["moments"] = {"key": key, "items": moments, "source": source}
    clip.edit_json = data
    return moments


def _default_llm():
    try:
        from app.adapters.llm import get_llm_provider

        return get_llm_provider()
    except Exception as exc:  # noqa: BLE001 - без модели клип всё равно монтируется
        logger.info("moments llm unavailable: %s", exc)
        return None


def render_edited_clip(
    session: Session,
    *,
    clip: ClipCandidate,
    project: Project,
    source_asset: MediaAsset,
    source_path: Path,
    storage: Storage,
    work_dir: Path,
    height: int,
    crf: int | None = None,
    encoder_preset: str = "veryfast",
    max_duration_ms: int | None = None,
    oversample: float = 2.0,
    progress=None,
    llm: Any = "default",
) -> RenderedClip:
    """Монтирует клип и рендерит MP4 в `work_dir`. Ничего не сохраняет в хранилище."""
    report = progress or (lambda *_args, **_kwargs: None)

    actual = read_frame_size(source_path)
    frame_width = actual[0] if actual else (source_asset.width or 0)
    frame_height = actual[1] if actual else (source_asset.height or 0)
    if frame_width < 2 or frame_height < 2:
        raise PreviewRenderError("unknown_frame_size", "We could not read the video frame size.")
    if clip.end_ms <= clip.start_ms:
        raise PreviewRenderError("invalid_bounds", "The clip bounds are invalid.")

    report(12, "Planning the crop window")
    reframe = plan_reframe(
        source=source_path,
        source_width=frame_width,
        source_height=frame_height,
        start_ms=clip.start_ms,
        end_ms=clip.end_ms,
        mode=clip.crop_mode,
        offset=clip.crop_offset,
    )

    preset = resolve_preset(session, clip, project, height)
    target_w, target_h = preview_size(height)
    fps = max(24, min(60, int(round(source_asset.fps or 30))))
    has_audio = bool(source_asset.audio_streams)

    report(20, "Cutting pauses")
    settings_ = edit_settings(clip)
    words = source_words(session, clip)
    silences = (
        detect_silences(source_path, clip.start_ms, clip.end_ms)
        if has_audio and settings_.pace != "off"
        else []
    )

    report(28, "Finding key moments")
    moments = clip_moments(session, clip, words, llm=_default_llm() if llm == "default" else llm)
    zoom = scale_zoom(ZoomStyle(), preset.zoom_strength)
    edit = build_plan(
        words,
        clip_start_ms=clip.start_ms,
        clip_end_ms=clip.end_ms,
        settings=settings_,
        silences=silences,
        zoom=zoom,
        emphasis_ms=[clip.start_ms + int(moment["time_ms"]) for moment in moments],
    )
    if not clip.captions_enabled:
        edit.words = []

    report(32, "Keeping captions off faces")
    look = caption_look(clip)
    layout = clip_layout(
        clip, source_path=source_path, reframe=reframe, preset=preset, look=look, zoom=zoom
    )

    report(36, "Rendering motion graphics")
    overlay_request = build_request(
        plan=edit,
        preset=preset,
        width=target_w,
        height=target_h,
        fps=fps,
        clip_start_ms=clip.start_ms,
        hook_text=clip.title or "",
        moments=moments,
        captions=clip.captions_enabled,
        look=look,
        layout=layout,
    )
    overlay_video = render_overlay(overlay_request, work_dir)

    captions_file: Path | None = None
    overlay_filters: list[str] | None = None
    line_count = len(overlay_request.captions)
    graphics = "remotion" if overlay_video is not None else "ffmpeg"
    if overlay_video is None:
        # Запасной путь без Node: ASS-субтитры по смонтированным словам и FFmpeg-плашка.
        if edit.words:
            captions_file = work_dir / "captions.ass"
            captions_file.write_text(
                build_ass(words=edit.words, preset=preset, width=target_w, height=target_h),
                encoding="utf-8",
            )
            line_count = len(caption_lines(edit, preset))
        fallback = build_overlays(
            preset=preset,
            width=target_w,
            height=target_h,
            title=clip.title or "",
            duration_ms=edit.duration_ms,
            work_dir=work_dir,
        )
        overlay_filters = fallback.filters if fallback else None

    safe_ok, text_box = check_safe_area(preset=preset, width=target_w, height=target_h, lines=1)
    composition = build_clip_composition(
        preset=preset,
        width=target_w,
        height=target_h,
        fps=fps,
        duration_ms=edit.duration_ms,
        caption_line_count=line_count,
        brand_kit_id=project.brand_kit_id,
    )

    report(55, "Editing the clip")
    destination = work_dir / "clip.mp4"
    ffmpeg_render_edit(
        source_path,
        destination,
        edit=edit,
        plan=reframe,
        clip_start_ms=clip.start_ms,
        has_audio=has_audio,
        fps=fps,
        captions_path=captions_file,
        overlay_filters=overlay_filters,
        overlay_video=overlay_video,
        work_dir=work_dir,
        height=height,
        crf=crf,
        encoder_preset=encoder_preset,
        max_duration_ms=max_duration_ms or settings.preview_max_duration_seconds * 1000,
        oversample=oversample,
    )

    report(85, "Checking the result")
    rendered = read_frame_size(destination)
    if rendered is None:
        raise PreviewRenderError("render_unreadable", "The rendered clip could not be read back.")
    if rendered != (target_w, target_h):
        raise PreviewRenderError(
            "render_wrong_size",
            "The rendered clip has an unexpected size.",
            internal=f"{rendered} != {(target_w, target_h)}",
        )

    return RenderedClip(
        path=destination,
        width=target_w,
        height=target_h,
        fps=fps,
        preset=preset,
        edit=edit,
        reframe=reframe,
        composition=composition,
        frame_size=(frame_width, frame_height),
        captions=bool(edit.words),
        caption_lines=line_count,
        graphics=graphics,
        callouts=len(overlay_request.callouts),
        safe_area_ok=safe_ok,
        text_box=text_box,
        layout=layout,
        warnings=list(reframe.warnings),
    )


__all__ = [
    "EDIT_VERSION",
    "RenderedClip",
    "caption_look",
    "clip_layout",
    "clip_moments",
    "edit_settings",
    "merge_word_pieces",
    "render_edited_clip",
    "resolve_preset",
    "source_words",
]
