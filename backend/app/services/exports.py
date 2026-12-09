"""Финальный экспорт смонтированного клипа: 1080×1920, метаданные (ТЗ §9.1, §9.3)."""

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
from app.core.errors import AppError
from app.core.security import utcnow
from app.db.models.clip import CLIP_ACCEPTED, ClipCandidate
from app.db.models.export import EXPORT_READY, ExportAsset
from app.db.models.project import Project
from app.services.clip_preview import _materialize, _source_for_project
from app.services.clip_render import render_edited_clip
from app.services.preview_render import (
    PreviewRenderError,
)


def export_storage_key(workspace_id: str, project_id: str, clip_id: str) -> str:
    return f"{workspace_id}/exports/{project_id}/{clip_id}-{int(utcnow().timestamp())}.mp4"


def render_clip_export(
    session: Session,
    *,
    clip: ClipCandidate,
    storage: Storage,
    job_id: str | None = None,
    progress=None,
) -> dict[str, Any]:
    """Рендерит полноразмерный вертикальный MP4 и создаёт запись экспорта."""
    report = progress or (lambda *_args, **_kwargs: None)
    project = session.get(Project, clip.project_id)
    if project is None:
        raise PreviewRenderError("project_not_found", "This project no longer exists.")

    source_asset = _source_for_project(session, project.id)
    if source_asset is None:
        raise PreviewRenderError(
            "no_source_asset", "Upload a video for this project before exporting."
        )

    report(10, "Preparing the source")
    source_path, source_temp = _materialize(storage, source_asset.storage_key)
    work_dir = Path(tempfile.mkdtemp(prefix="motionclips-export-"))
    try:
        rendered = render_edited_clip(
            session,
            clip=clip,
            project=project,
            source_asset=source_asset,
            source_path=source_path,
            storage=storage,
            work_dir=work_dir,
            height=settings.export_height,
            crf=settings.export_crf,
            encoder_preset=settings.export_encoder_preset,
            max_duration_ms=settings.export_max_duration_seconds * 1000,
            oversample=1.5,
            progress=report,
        )
        destination = rendered.path

        key = export_storage_key(project.workspace_id, project.id, clip.id)
        report(92, "Saving the export")
        storage.put_file(destination, key)

        edit_summary = rendered.edit_summary()
        export = ExportAsset(
            project_id=project.id,
            clip_id=clip.id,
            job_id=job_id,
            workspace_id=project.workspace_id,
            storage_key=key,
            file_size=destination.stat().st_size,
            duration_ms=rendered.edit.duration_ms,
            width=rendered.width,
            height=rendered.height,
            codec="h264",
            status=EXPORT_READY,
            title=clip.title,
            template_id=rendered.composition.template_id,
            template_version=rendered.composition.template_version,
            motion_preset=rendered.preset.id,
            render_settings={
                "crf": settings.export_crf,
                "preset": settings.export_encoder_preset,
                "fps": rendered.fps,
                "audio": bool(source_asset.audio_streams),
                "captions": rendered.captions,
                "crop_mode": clip.crop_mode,
                "edit": {key_: value for key_, value in edit_summary.items() if key_ != "shots"},
            },
            composition_json=rendered.composition.model_dump(),
            ai_disclosure_required=False,
            commercial_disclosure_required=False,
        )
        session.add(export)
        clip.edit_json = {**(clip.edit_json or {}), "last": edit_summary}
        session.commit()
        session.refresh(export)

        return {
            "export_id": export.id,
            "clip_id": clip.id,
            "width": export.width,
            "height": export.height,
            "duration_ms": export.duration_ms,
            "source_duration_ms": clip.end_ms - clip.start_ms,
            "removed_ms": rendered.edit.removed_ms,
            "cuts": rendered.edit.cut_count,
            "file_size": export.file_size,
            "motion_preset": rendered.preset.id,
            "captions": rendered.captions,
            "caption_lines": rendered.caption_lines,
            "graphics": rendered.graphics,
            "safe_area_ok": rendered.safe_area_ok,
            "text_box": rendered.text_box,
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        if source_temp is not None:
            shutil.rmtree(source_temp, ignore_errors=True)


def list_exports(session: Session, project_id: str) -> list[ExportAsset]:
    return list(
        session.scalars(
            select(ExportAsset)
            .where(ExportAsset.project_id == project_id)
            .order_by(ExportAsset.created_at.desc())
        )
    )


def get_export(session: Session, export_id: str) -> ExportAsset | None:
    return session.get(ExportAsset, export_id)


def accepted_clips(session: Session, project_id: str) -> list[ClipCandidate]:
    return list(
        session.scalars(
            select(ClipCandidate).where(
                ClipCandidate.project_id == project_id,
                ClipCandidate.status == CLIP_ACCEPTED,
            )
        )
    )


def delete_export(session: Session, export: ExportAsset, storage: Storage) -> None:
    # Файл могли удалить раньше — это не повод не удалять запись.
    with contextlib.suppress(StorageError):
        storage.delete(export.storage_key)
    session.delete(export)
    session.commit()


def build_project_zip(
    session: Session,
    *,
    project: Project,
    storage: Storage,
) -> ExportAsset:
    """Собирает ZIP со всеми готовыми экспортами проекта (ТЗ §4.7).

    Архив регистрируется как обычный экспорт, поэтому скачивание и Range работают
    через уже существующие эндпоинты Export Center.
    """
    import zipfile

    exports = [item for item in list_exports(session, project.id) if item.storage_key]
    if not exports:
        raise AppError(
            code="no_exports",
            message="Render at least one clip before downloading the archive.",
            status_code=422,
        )

    work_dir = Path(tempfile.mkdtemp(prefix="motionclips-zip-"))
    try:
        archive = work_dir / "exports.zip"
        included = 0
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as handle:
            for index, export in enumerate(exports, start=1):
                try:
                    path = storage.local_path(export.storage_key)
                except StorageError:
                    continue
                safe_title = (
                    "".join(
                        char if char.isalnum() or char in " -_" else "_"
                        for char in (export.title or "clip")
                    )[:60].strip()
                    or "clip"
                )
                handle.write(path, arcname=f"{index:02d}_{safe_title}.mp4")
                included += 1

        if included == 0:
            raise AppError(
                code="no_exports",
                message="The export files are no longer available.",
                status_code=422,
            )

        key = f"{project.workspace_id}/exports/{project.id}/archive-{int(utcnow().timestamp())}.zip"
        storage.put_file(archive, key)

        record = ExportAsset(
            project_id=project.id,
            workspace_id=project.workspace_id,
            storage_key=key,
            file_size=archive.stat().st_size,
            duration_ms=sum(item.duration_ms for item in exports),
            width=exports[0].width,
            height=exports[0].height,
            codec="zip",
            status=EXPORT_READY,
            title=f"{project.title} — {included} clip(s)",
            template_id="project_archive",
            template_version=1,
            render_settings={"items": included, "format": "zip"},
            composition_json={},
        )
        session.add(record)
        session.commit()
        session.refresh(record)
        return record
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def export_queue(session: Session, project) -> list[dict]:
    """Очередь экспорта: принятые клипы с их статусом рендера (ТЗ §9.3).

    Клип попадает сюда сразу после принятия: «Принять» не рендерит, а только ставит в очередь.
    Статус берётся из последнего задания рендера по этому клипу.
    """
    from app.db.models.job import Job

    clips = accepted_clips(session, project.id)
    exports = {
        row.clip_id: row
        for row in session.scalars(
            select(ExportAsset).where(
                ExportAsset.project_id == project.id, ExportAsset.codec != "zip"
            )
        )
    }
    jobs = list(
        session.scalars(
            select(Job)
            .where(Job.project_id == project.id, Job.task_type == "clip.render_export")
            .order_by(Job.created_at.desc())
        )
    )
    latest: dict[str, Job] = {}
    for job in jobs:
        clip_id = (job.payload_json or {}).get("clip_id")
        if clip_id and clip_id not in latest:
            latest[clip_id] = job

    items = []
    for clip in clips:
        job = latest.get(clip.id)
        export = exports.get(clip.id)
        # Новый рендер важнее старого файла: иначе «Перерендерить» не показывает прогресс.
        if job is not None and job.status in {"queued", "running"}:
            state = "rendering"
        elif export is not None:
            state = "ready"
        elif job is not None and job.status == "failed":
            state = "failed"
        else:
            state = "idle"
        items.append(
            {
                "clip_id": clip.id,
                "title": clip.title or "",
                "start_ms": clip.start_ms,
                "end_ms": clip.end_ms,
                "duration_ms": clip.end_ms - clip.start_ms,
                "state": state,
                "progress": int(job.progress) if job is not None and state == "rendering" else 0,
                "job_id": job.id if job is not None else None,
                "error": job.error_code if state == "failed" and job else None,
                "export_id": export.id if export is not None else None,
                "export_size": export.file_size if export is not None else 0,
            }
        )
    return items
