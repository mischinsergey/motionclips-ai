"""Финальный экспорт клипа: 1080×1920, субтитры, метаданные (ТЗ §9.1, §9.3)."""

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
from app.db.models.brand_kit import BrandKit
from app.db.models.clip import CLIP_ACCEPTED, ClipCandidate
from app.db.models.export import EXPORT_READY, ExportAsset
from app.db.models.project import Project
from app.services.clip_preview import (
    _clip_caption_words,
    _materialize,
    _resolve_preset,
    _source_for_project,
)
from app.services.motion.captions import build_ass, caption_line_count
from app.services.motion.composition import build_clip_composition, check_safe_area
from app.services.motion.overlays import build_overlays
from app.services.motion.remotion import (
    build_request,
    logo_data_url,
    render_overlay,
)
from app.services.preview_render import (
    PreviewRenderError,
    preview_size,
    read_frame_size,
    render_preview,
)
from app.services.reframe import plan_reframe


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
        actual = read_frame_size(source_path)
        frame_width = actual[0] if actual else (source_asset.width or 0)
        frame_height = actual[1] if actual else (source_asset.height or 0)
        if frame_width < 2 or frame_height < 2:
            raise PreviewRenderError("unknown_frame_size", "We could not read the frame size.")

        plan = plan_reframe(
            source=source_path,
            source_width=frame_width,
            source_height=frame_height,
            start_ms=clip.start_ms,
            end_ms=clip.end_ms,
            mode=clip.crop_mode,
            offset=clip.crop_offset,
        )
        preset = _resolve_preset(session, clip, project)
        target_w, target_h = preview_size(settings.export_height)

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

        # Графика Remotion: прозрачный слой рендерится Node-скриптом в отдельном процессе.
        # Если Node или проект motion/ недоступны, остаётся прежний FFmpeg-слой.
        brand = session.get(BrandKit, project.brand_kit_id) if project.brand_kit_id else None
        overlay_request = build_request(
            preset=preset,
            title=clip.title or "",
            brand=brand.name if brand else None,
            width=target_w,
            height=target_h,
            fps=int(round(source_asset.fps or 30)),
            duration_ms=clip.end_ms - clip.start_ms,
            logo_data_url=_brand_logo_data_url(session, storage, brand),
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

        report(35, "Rendering the export")
        destination = work_dir / "export.mp4"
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
            height=settings.export_height,
            crf=settings.export_crf,
            encoder_preset=settings.export_encoder_preset,
            max_duration_ms=settings.export_max_duration_seconds * 1000,
        )

        report(85, "Checking the result")
        rendered = read_frame_size(destination)
        if rendered != (target_w, target_h):
            raise PreviewRenderError(
                "export_wrong_size",
                "The exported video has an unexpected size.",
                internal=str(rendered),
            )

        key = export_storage_key(project.workspace_id, project.id, clip.id)
        report(92, "Saving the export")
        storage.put_file(destination, key)

        export = ExportAsset(
            project_id=project.id,
            clip_id=clip.id,
            job_id=job_id,
            workspace_id=project.workspace_id,
            storage_key=key,
            file_size=destination.stat().st_size,
            duration_ms=clip.end_ms - clip.start_ms,
            width=target_w,
            height=target_h,
            codec="h264",
            status=EXPORT_READY,
            title=clip.title,
            template_id=composition.template_id,
            template_version=composition.template_version,
            motion_preset=preset.id,
            render_settings={
                "crf": settings.export_crf,
                "preset": settings.export_encoder_preset,
                "fps": int(round(source_asset.fps or 30)),
                "audio": bool(source_asset.audio_streams),
                "captions": bool(captions_file),
                "crop_mode": clip.crop_mode,
            },
            composition_json=composition.model_dump(),
            ai_disclosure_required=False,
            commercial_disclosure_required=False,
        )
        session.add(export)
        session.commit()
        session.refresh(export)

        return {
            "export_id": export.id,
            "clip_id": clip.id,
            "width": export.width,
            "height": export.height,
            "duration_ms": export.duration_ms,
            "file_size": export.file_size,
            "motion_preset": preset.id,
            "captions": bool(captions_file),
            "caption_lines": lines,
            "safe_area_ok": safe_ok,
            "text_box": text_box,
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


def _brand_logo_data_url(session: Session, storage: Storage, brand: BrandKit | None) -> str | None:
    """Логотип бренда как data URL: Remotion не требует копировать файл в public/."""
    from app.db.models.media import MediaAsset

    if brand is None or not brand.logo_asset_id:
        return None
    asset = session.get(MediaAsset, brand.logo_asset_id)
    if asset is None:
        return None
    try:
        path = storage.local_path(asset.storage_key)
    except Exception:  # noqa: BLE001 - отсутствующий логотип не должен ломать рендер
        return None
    return logo_data_url(path)
