"""Превью-рендер клипа: фоновое задание, storage и статусы (ТЗ §5.9, §9.1)."""

from __future__ import annotations

import contextlib
import shutil
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.storage.base import Storage, StorageError
from app.core.security import utcnow
from app.db.models.clip import ClipCandidate
from app.db.models.media import ASSET_READY, ASSET_SOURCE_VIDEO, MediaAsset
from app.db.models.project import Project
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


def render_clip_preview(
    session: Session,
    *,
    clip: ClipCandidate,
    storage: Storage,
    probe,
    progress=None,
) -> dict[str, Any]:
    """Собирает превью клипа и обновляет его поля. Ошибки — PreviewRenderError."""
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

        destination = work_dir / "preview.mp4"
        render_preview(
            source_path,
            destination,
            plan=plan,
            start_ms=clip.start_ms,
            end_ms=clip.end_ms,
            has_audio=bool(source_asset.audio_streams),
        )

        report(80, "Checking the result")
        # Проверяем результат по самому файлу, а не по абстракции пробы: подменённая проба
        # (mock в тестах) иначе «подтвердит» неверный размер.
        rendered_size = read_frame_size(destination)
        if rendered_size is None:
            raise PreviewRenderError(
                "render_unreadable", "The rendered clip could not be read back."
            )

        expected_w, expected_h = preview_size()
        if rendered_size != (expected_w, expected_h):
            raise PreviewRenderError(
                "render_wrong_size",
                "The rendered clip has an unexpected size.",
                internal=f"{rendered_size} != {(expected_w, expected_h)}",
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
        clip.reframe_json = {
            "mode": plan.mode,
            "source": {"width": frame_width, "height": frame_height},
            "crop": {
                "width": plan.crop.width,
                "height": plan.crop.height,
                "y": plan.crop.y,
            },
            "keyframes": len(plan.keyframes),
            "face_hits": plan.face_hits,
            "face_samples": plan.face_samples,
            "warnings": plan.warnings,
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
            "warnings": plan.warnings,
        }
    except PreviewRenderError:
        clip.preview_status = PREVIEW_FAILED
        session.commit()
        raise
    except Exception:
        clip.preview_status = PREVIEW_FAILED
        session.commit()
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        if source_temp is not None:
            shutil.rmtree(source_temp, ignore_errors=True)
