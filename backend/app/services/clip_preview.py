"""Превью смонтированного клипа (ТЗ §5.9, §7.5, §9.1).

Монтаж общий с экспортом (`clip_render`); превью отличается только размером и качеством.
"""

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
from app.db.models.clip import ClipCandidate
from app.db.models.media import ASSET_READY, ASSET_SOURCE_VIDEO, MediaAsset
from app.db.models.project import Project
from app.services.clip_render import render_edited_clip
from app.services.preview_render import (
    PreviewRenderError,
)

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

    source_path, source_temp = _materialize(storage, source_asset.storage_key)
    work_dir = Path(tempfile.mkdtemp(prefix="motionclips-preview-"))
    try:
        rendered = render_edited_clip(
            session,
            clip=clip,
            project=project,
            source_asset=source_asset,
            source_path=source_path,
            storage=storage,
            work_dir=work_dir,
            height=settings.preview_height,
            oversample=2.0,
            progress=report,
        )
        destination = rendered.path
        rendered_size = (rendered.width, rendered.height)
        plan = rendered.reframe
        frame_width, frame_height = rendered.frame_size
        preset = rendered.preset
        composition = rendered.composition
        safe_ok, text_box = rendered.safe_area_ok, rendered.text_box
        captions_on = rendered.captions
        lines = rendered.caption_lines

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
            "captions": captions_on,
            "caption_lines": lines,
        }
        clip.edit_json = {**(clip.edit_json or {}), "last": rendered.edit_summary()}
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
            "duration_ms": rendered.edit.duration_ms,
            "mode": plan.mode,
            "face_hits": plan.face_hits,
            "face_samples": plan.face_samples,
            "warnings": clip.reframe_json["warnings"],
            "motion_preset": preset.id,
            "captions": captions_on,
            "caption_lines": lines,
            "edit": {
                "duration_ms": rendered.edit.duration_ms,
                "removed_ms": rendered.edit.removed_ms,
                "cuts": rendered.edit.cut_count,
                "graphics": rendered.graphics,
            },
        }
    except Exception:
        clip.preview_status = PREVIEW_FAILED
        session.commit()
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        if source_temp is not None:
            shutil.rmtree(source_temp, ignore_errors=True)
