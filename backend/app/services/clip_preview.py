"""Превью-рендер клипа: кадрирование, субтитры, композиция (ТЗ §5.9, §7.5, §9.1)."""

from __future__ import annotations

import contextlib
import shutil
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.storage.base import Storage, StorageError
from app.core.config import settings
from app.core.security import utcnow
from app.db.models.brand_kit import BrandKit
from app.db.models.clip import ClipCandidate
from app.db.models.media import ASSET_READY, ASSET_SOURCE_VIDEO, MediaAsset
from app.db.models.project import Project
from app.db.models.transcript import Transcript
from app.services.brand_logo import brand_logo_data_url
from app.services.motion.captions import CaptionWord, build_ass, caption_line_count
from app.services.motion.composition import build_clip_composition, check_safe_area
from app.services.motion.overlays import build_overlays
from app.services.motion.presets import get_preset, scaled
from app.services.motion.remotion import build_request, render_overlay
from app.services.preview_render import (
    PreviewRenderError,
    preview_size,
    read_frame_size,
    render_preview,
)
from app.services.reframe import plan_reframe

PREVIEW_NONE = "none"
PREVIEW_RENDERING = "rendering"
PREVIEW_READY = "ready"
PREVIEW_FAILED = "failed"


def _source_for_project(session: Session, project_id: str) -> MediaAsset | None:
    return session.scalar(
        select(MediaAsset)
        .where(
            MediaAsset.project_id == project_id,
            MediaAsset.asset_type == ASSET_SOURCE_VIDEO,
            MediaAsset.status == ASSET_READY,
        )
        .order_by(MediaAsset.created_at.desc())
        .limit(1)
    )


def _materialize(storage: Storage, key: str) -> tuple[Path, Path | None]:
    try:
        return storage.local_path(key), None
    except StorageError:
        pass
    directory = Path(tempfile.mkdtemp(prefix="motionclips-preview-src-"))
    target = directory / "source.bin"
    with storage.open_read(key) as source, target.open("wb") as destination:
        shutil.copyfileobj(source, destination, 1024 * 1024)
    return target, directory


def preview_storage_key(workspace_id: str, clip_id: str) -> str:
    return f"{workspace_id}/previews/{clip_id}/{int(utcnow().timestamp())}.mp4"


def _clip_caption_words(session: Session, clip: ClipCandidate) -> list[CaptionWord]:
    """Слова транскрипта внутри границ клипа, со временем от начала клипа."""
    if not clip.transcript_id:
        return []
    transcript = session.get(Transcript, clip.transcript_id)
    if transcript is None:
        return []
    words: list[CaptionWord] = []
    for segment in transcript.segments:
        for word in segment.words:
            if word.start_ms >= clip.start_ms and word.end_ms <= clip.end_ms:
                words.append(
                    CaptionWord(
                        start_ms=max(0, word.start_ms - clip.start_ms),
                        end_ms=max(1, word.end_ms - clip.start_ms),
                        text=word.word,
                    )
                )
    return sorted(words, key=lambda item: item.start_ms)


def _resolve_preset(session: Session, clip: ClipCandidate, project: Project):
    preset_id = clip.motion_preset
    if not preset_id and project.brand_kit_id:
        kit = session.get(BrandKit, project.brand_kit_id)
        preset_id = kit.motion_preset if kit else ""
    return scaled(get_preset(preset_id), settings.preview_height)


def render_clip_preview(
    session: Session,
    *,
    clip: ClipCandidate,
    storage: Storage,
    progress=None,
) -> dict[str, Any]:
    """Рендерит вертикальное превью клипа и обновляет его поля."""
    project = session.get(Project, clip.project_id)
    if project is None:
        raise PreviewRenderError("project_not_found", "This project no longer exists.")

    source_asset = _source_for_project(session, project.id)
    if source_asset is None:
        raise PreviewRenderError(
            "no_source_asset",
            "Upload a video for this project before rendering a preview.",
        )

    clip.preview_status = PREVIEW_RENDERING
    clip.preview_error = None
    session.commit()

    report = progress or (lambda *_args, **_kwargs: None)
    report(15, "Planning the crop window")

    source_path, source_temp = _materialize(storage, source_asset.storage_key)
    work_dir = Path(tempfile.mkdtemp(prefix="motionclips-preview-"))
    try:
        # Размер кадра берём из файла: запись ресурса могла быть создана другой пробой.
        actual_size = read_frame_size(source_path)
        frame_width = actual_size[0] if actual_size else (source_asset.width or 0)
        frame_height = actual_size[1] if actual_size else (source_asset.height or 0)
        if frame_width < 2 or frame_height < 2:
            raise PreviewRenderError(
                "unknown_frame_size", "We could not read the video frame size."
            )

        plan = plan_reframe(
            source=source_path,
            source_width=frame_width,
            source_height=frame_height,
            start_ms=clip.start_ms,
            end_ms=clip.end_ms,
            mode=clip.crop_mode,
            offset=clip.crop_offset,
        )
        report(30, f"Rendering {plan.mode.replace('_', ' ')} preview")

        preset = _resolve_preset(session, clip, project)
        target_w, target_h = preview_size()

        captions_file: Path | None = None
        lines = 0
        if clip.captions_enabled:
            words = _clip_caption_words(session, clip)
            if words:
                captions_file = work_dir / "captions.ass"
                captions_file.write_text(
                    build_ass(words=words, preset=preset, width=target_w, height=target_h),
                    encoding="utf-8",
                )
                lines = caption_line_count(words, preset=preset)

        safe_ok, text_box = check_safe_area(
            preset=preset, width=target_w, height=target_h, lines=max(1, lines)
        )
        composition = build_clip_composition(
            preset=preset,
            width=target_w,
            height=target_h,
            fps=int(round(source_asset.fps or 30)),
            duration_ms=clip.end_ms - clip.start_ms,
            caption_line_count=lines,
            brand_kit_id=project.brand_kit_id,
        )

        # Превью использует тот же графический слой, что и экспорт: логотип и карточки
        # должны быть видны до финального рендера.
        brand = session.get(BrandKit, project.brand_kit_id) if project.brand_kit_id else None
        overlay_request = build_request(
            preset=preset,
            title=clip.title or "",
            brand=brand.name if brand else None,
            width=target_w,
            height=target_h,
            fps=int(round(source_asset.fps or 30)),
            duration_ms=clip.end_ms - clip.start_ms,
            logo_data_url=brand_logo_data_url(session, storage, brand),
            text="",
        )
        overlay_video = render_overlay(overlay_request, work_dir)
        overlay_plan = (
            None
            if overlay_video is not None
            else build_overlays(
                preset=preset,
                width=target_w,
                height=target_h,
                title=clip.title or "",
                duration_ms=clip.end_ms - clip.start_ms,
                work_dir=work_dir,
            )
        )

        destination = work_dir / "preview.mp4"
        render_preview(
            source_path,
            destination,
            plan=plan,
            start_ms=clip.start_ms,
            end_ms=clip.end_ms,
            has_audio=bool(source_asset.audio_streams),
            captions_path=captions_file,
            overlay_filters=overlay_plan.filters if overlay_plan else None,
            overlay_video=overlay_video,
            work_dir=work_dir,
        )

        report(80, "Checking the result")
        # Проверяем по самому файлу: подменённая проба иначе «подтвердит» неверный размер.
        rendered_size = read_frame_size(destination)
        if rendered_size is None:
            raise PreviewRenderError(
                "render_unreadable", "The rendered clip could not be read back."
            )
        expected = preview_size()
        if rendered_size != expected:
            raise PreviewRenderError(
                "render_wrong_size",
                "The rendered clip has an unexpected size.",
                internal=f"{rendered_size} != {expected}",
            )

        key = preview_storage_key(project.workspace_id, clip.id)
        report(90, "Saving the preview")
        storage.put_file(destination, key)

        previous_key = clip.preview_storage_key
        clip.preview_storage_key = key
        clip.preview_width = rendered_size[0]
        clip.preview_height = rendered_size[1]
        clip.preview_status = PREVIEW_READY
        clip.preview_error = None
        clip.preview_rendered_at = utcnow()
        clip.motion_preset = preset.id
        clip.composition_json = composition.model_dump()
        clip.reframe_json = {
            "mode": plan.mode,
            "source": {"width": frame_width, "height": frame_height},
            "crop": {"width": plan.crop.width, "height": plan.crop.height, "y": plan.crop.y},
            "keyframes": len(plan.keyframes),
            "face_hits": plan.face_hits,
            "face_samples": plan.face_samples,
            "warnings": [*plan.warnings, *([] if safe_ok else ["outside_safe_area"])],
            "text_box": text_box,
            "motion_preset": preset.id,
            "captions": bool(captions_file),
            "caption_lines": lines,
        }
        session.commit()

        if previous_key and previous_key != key:
            # Старый файл могли уже удалить — это не повод валить задание.
            with contextlib.suppress(StorageError):
                storage.delete(previous_key)

        return {
            "clip_id": clip.id,
            "preview_key": key,
            "width": rendered_size[0],
            "height": rendered_size[1],
            "duration_ms": clip.end_ms - clip.start_ms,
            "mode": plan.mode,
            "face_hits": plan.face_hits,
            "face_samples": plan.face_samples,
            "warnings": clip.reframe_json["warnings"],
            "motion_preset": preset.id,
            "captions": bool(captions_file),
            "caption_lines": lines,
        }
    except Exception:
        clip.preview_status = PREVIEW_FAILED
        session.commit()
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        if source_temp is not None:
            shutil.rmtree(source_temp, ignore_errors=True)
