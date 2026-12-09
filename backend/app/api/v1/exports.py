"""HTTP-контракт: рендер клипа и Export Center (ТЗ §4.7, §12.4)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import Field
from sqlalchemy import select

from app.adapters.storage.base import StorageError
from app.api.deps import CurrentUser, SessionDep, StorageDep
from app.core.config import settings
from app.core.errors import AppError, NotFoundError
from app.db.models.export import ExportAsset
from app.schemas.base import APIModel
from app.schemas.job import JobOut, job_to_out
from app.services import asset_access as asset_access_service
from app.services import asset_stream
from app.services import clips as clips_service
from app.services import exports as exports_service
from app.services import jobs as jobs_service
from app.services.clips import get_project_for_user
from app.worker.handlers import TASK_RENDER_EXPORT

router = APIRouter(tags=["exports"])


class ExportOut(APIModel):
    id: str
    # Рекламные ролики не привязаны к проекту: у них есть только product_id.
    project_id: str | None
    clip_id: str | None
    job_id: str | None
    title: str
    width: int
    height: int
    duration_ms: int
    codec: str
    file_size: int
    status: str
    motion_preset: str | None
    template_id: str | None
    template_version: int | None
    ad_concept_id: str | None = None
    tts: str | None = None
    render_settings: dict
    created_at: object


class ExportUrlOut(APIModel):
    url: str
    expires_at: str


class RenderRequest(APIModel):
    clip_ids: Annotated[list[str] | None, Field(default=None, max_length=50)] = None


def _to_out(export: ExportAsset) -> ExportOut:
    return ExportOut(
        id=export.id,
        project_id=export.project_id,
        clip_id=export.clip_id,
        job_id=export.job_id,
        title=export.title,
        width=export.width,
        height=export.height,
        duration_ms=export.duration_ms,
        codec=export.codec,
        file_size=export.file_size,
        status=export.status,
        motion_preset=export.motion_preset,
        template_id=export.template_id,
        template_version=export.template_version,
        ad_concept_id=export.ad_concept_id,
        tts=(export.render_settings or {}).get("tts"),
        render_settings=export.render_settings or {},
        created_at=export.created_at,
    )


@router.post(
    "/clip-candidates/{clip_id}/render",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Отрендерить финальное видео клипа",
)
def render_clip(clip_id: str, user: CurrentUser, session: SessionDep) -> JobOut:
    clip = clips_service.get_clip(session, user, clip_id)
    project = get_project_for_user(session, user, clip.project_id)
    job = jobs_service.enqueue(
        session,
        workspace_id=project.workspace_id,
        project_id=project.id,
        task_type=TASK_RENDER_EXPORT,
        payload={"clip_id": clip.id},
    )
    return job_to_out(job)


@router.post(
    "/projects/{project_id}/render",
    response_model=list[JobOut],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Пакетный рендер принятых клипов",
)
def render_project(
    project_id: str,
    user: CurrentUser,
    session: SessionDep,
    payload: RenderRequest | None = None,
) -> list[JobOut]:
    project = get_project_for_user(session, user, project_id)
    body = payload or RenderRequest()

    if body.clip_ids:
        clips = [clips_service.get_clip(session, user, clip_id) for clip_id in body.clip_ids]
        clips = [clip for clip in clips if clip.project_id == project.id]
    else:
        clips = exports_service.accepted_clips(session, project.id)

    if not clips:
        raise AppError(
            code="no_clips_to_render",
            message="Accept at least one clip before rendering the batch.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    jobs = [
        jobs_service.enqueue(
            session,
            workspace_id=project.workspace_id,
            project_id=project.id,
            task_type=TASK_RENDER_EXPORT,
            payload={"clip_id": clip.id},
        )
        for clip in clips
    ]
    return [job_to_out(job) for job in jobs]


@router.get(
    "/projects/{project_id}/exports",
    response_model=list[ExportOut],
    summary="Готовые экспорты проекта",
)
def list_exports(project_id: str, user: CurrentUser, session: SessionDep) -> list[ExportOut]:
    project = get_project_for_user(session, user, project_id)
    return [_to_out(export) for export in exports_service.list_exports(session, project.id)]


def _authorized_export(session, user, export_id: str) -> ExportAsset:
    export = exports_service.get_export(session, export_id)
    if export is None:
        raise NotFoundError("export")
    if export.project_id:
        get_project_for_user(session, user, export.project_id)
    elif export.product_id:
        # Рекламный ролик принадлежит товару, а не проекту.
        from app.services.products import get_product

        get_product(session, user, export.product_id)
    else:
        raise NotFoundError("export")
    return export


@router.post(
    "/exports/{export_id}/download-url",
    response_model=ExportUrlOut,
    summary="Ссылка на скачивание экспорта",
)
def download_url(export_id: str, user: CurrentUser, session: SessionDep) -> ExportUrlOut:
    export = _authorized_export(session, user, export_id)
    url, expires_at = asset_access_service.create_export_access_url(
        export.id, export.workspace_id, f"{settings.api_v1_prefix}/exports"
    )
    return ExportUrlOut(url=url, expires_at=expires_at)


@router.get(
    "/exports/{export_id}/content",
    summary="Поток файла экспорта (Range)",
    response_class=StreamingResponse,
)
def export_content(
    export_id: str,
    token: str,
    request: Request,
    session: SessionDep,
    storage: StorageDep,
) -> Response:
    export = asset_access_service.resolve_export_from_token(session, export_id, token)
    try:
        path = storage.local_path(export.storage_key)
        size = path.stat().st_size
    except StorageError as exc:
        raise NotFoundError("export file") from exc

    try:
        parsed = asset_stream.parse_range(request.headers.get("range"), size)
    except asset_stream.InvalidRange:
        return Response(
            status_code=416,
            headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"},
        )

    headers = {
        **asset_stream.content_headers(size, "video/mp4"),
        "Content-Disposition": f'attachment; filename="{export.id}.mp4"',
    }
    if parsed is None:
        return StreamingResponse(
            asset_stream.iter_file_range(path, 0, size - 1),
            media_type="video/mp4",
            headers={**headers, "Content-Length": str(size)},
        )
    start, end = parsed
    return StreamingResponse(
        asset_stream.iter_file_range(path, start, end),
        status_code=206,
        media_type="video/mp4",
        headers={**headers, **asset_stream.range_headers(start, end, size)},
    )


@router.delete(
    "/exports/{export_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить экспорт",
)
def delete_export(
    export_id: str, user: CurrentUser, session: SessionDep, storage: StorageDep
) -> Response:
    export = _authorized_export(session, user, export_id)
    exports_service.delete_export(session, export, storage)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/projects/{project_id}/exports/zip",
    response_model=ExportOut,
    status_code=status.HTTP_201_CREATED,
    summary="Собрать ZIP со всеми экспортами проекта",
)
def export_zip(
    project_id: str, user: CurrentUser, session: SessionDep, storage: StorageDep
) -> ExportOut:
    project = get_project_for_user(session, user, project_id)
    record = exports_service.build_project_zip(session, project=project, storage=storage)
    return _to_out(record)


@router.get(
    "/projects/{project_id}/export-queue",
    summary="Очередь экспорта: принятые клипы и статус их рендера",
)
def get_export_queue(project_id: str, user: CurrentUser, session: SessionDep) -> list[dict]:
    project = get_project_for_user(session, user, project_id)
    return exports_service.export_queue(session, project)


@router.get(
    "/products/{product_id}/exports",
    response_model=list[ExportOut],
    summary="Готовые рекламные ролики товара",
)
def list_product_exports(
    product_id: str, user: CurrentUser, session: SessionDep
) -> list[ExportOut]:
    from app.services import products as products_service

    product = products_service.get_product(session, user, product_id)
    rows = session.scalars(
        select(ExportAsset)
        .where(ExportAsset.product_id == product.id)
        .order_by(ExportAsset.created_at.desc())
    )
    return [_to_out(row) for row in rows]
