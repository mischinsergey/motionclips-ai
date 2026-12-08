"""HTTP-контракт: Media Library и загрузка файлов (ТЗ §4.4, §12.1)."""

from __future__ import annotations

import io

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import StreamingResponse

from app.adapters.storage.base import StorageError
from app.api.deps import CurrentUser, MediaProbeDep, SessionDep, StorageDep
from app.core.config import settings
from app.core.errors import AppError, NotFoundError
from app.db.models.media import MediaAsset
from app.schemas.asset import (
    AssetAccessOut,
    AssetOut,
    UploadCompleteRequest,
    UploadInitiate,
    UploadInitiateOut,
    UploadPartOut,
)
from app.schemas.job import JobOut, job_to_out
from app.services import asset_access as asset_access_service
from app.services import asset_stream
from app.services import assets as assets_service
from app.services import jobs as jobs_service
from app.services import uploads as uploads_service
from app.worker.handlers import TASK_PROBE_ASSET

router = APIRouter(prefix="/assets", tags=["assets"])


def _to_out(asset: MediaAsset) -> AssetOut:
    return AssetOut.model_validate(asset)


@router.post(
    "/upload/initiate",
    response_model=UploadInitiateOut,
    status_code=status.HTTP_201_CREATED,
    summary="Начать загрузку файла",
)
def initiate_upload(
    payload: UploadInitiate,
    user: CurrentUser,
    session: SessionDep,
    storage: StorageDep,
) -> UploadInitiateOut:
    initiated = uploads_service.initiate_upload(session, user, payload, storage)
    return UploadInitiateOut(
        asset_id=initiated.asset.id,
        upload_id=initiated.session.id,
        upload_mode="direct" if initiated.session.upload_mode == "direct" else "multipart",
        part_size_bytes=initiated.session.part_size_bytes,
        total_parts=initiated.session.total_parts,
        parts=initiated.parts,
        presigned_put_url=next(
            (part.url for part in initiated.parts if initiated.session.upload_mode == "direct"),
            None,
        ),
        expires_at=initiated.session.expires_at,
    )


@router.put(
    "/upload/{upload_id}/parts/{part_number}",
    response_model=UploadPartOut,
    summary="Передать одну часть файла",
)
async def put_part(
    upload_id: str,
    part_number: int,
    request: Request,
    user: CurrentUser,
    session: SessionDep,
    storage: StorageDep,
) -> UploadPartOut:
    declared_header = request.headers.get("content-length", "")
    declared_size = int(declared_header) if declared_header.isdigit() else None
    if declared_size is not None and declared_size > settings.max_upload_bytes:
        raise AppError(
            code="file_too_large",
            message=f"The file is larger than the {settings.upload_max_size_mb} MB limit.",
            status_code=413,
        )

    buffer = io.BytesIO()
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > settings.max_upload_bytes:
            raise AppError(
                code="file_too_large",
                message=f"The file is larger than the {settings.upload_max_size_mb} MB limit.",
                status_code=413,
            )
        buffer.write(chunk)
    buffer.seek(0)

    part = uploads_service.store_part(
        session,
        user,
        upload_id,
        part_number,
        buffer,
        declared_size if declared_size is not None else received,
        storage,
    )
    return UploadPartOut(part_number=part.part_number, size_bytes=part.size_bytes, etag=part.etag)


@router.post(
    "/upload/complete",
    response_model=AssetOut,
    summary="Завершить загрузку и проверить файл",
)
def complete_upload(
    payload: UploadCompleteRequest,
    user: CurrentUser,
    session: SessionDep,
    storage: StorageDep,
    probe: MediaProbeDep,
) -> AssetOut:
    asset = uploads_service.complete_upload(session, user, payload.upload_id, storage, probe)
    return _to_out(asset)


@router.post(
    "/upload/{upload_id}/cancel",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Отменить загрузку",
)
def cancel_upload(
    upload_id: str, user: CurrentUser, session: SessionDep, storage: StorageDep
) -> Response:
    uploads_service.cancel_upload(session, user, upload_id, storage)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("", response_model=list[AssetOut], summary="Список ресурсов")
def list_assets(
    workspace_id: str,
    user: CurrentUser,
    session: SessionDep,
    project_id: str | None = Query(default=None),
    asset_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
) -> list[AssetOut]:
    items = assets_service.list_assets(
        session,
        user,
        workspace_id,
        project_id=project_id,
        asset_type=asset_type,
        statuses=[status_filter] if status_filter else None,
    )
    return [_to_out(asset) for asset in items]


@router.get("/{asset_id}", response_model=AssetOut, summary="Один ресурс")
def get_asset(asset_id: str, user: CurrentUser, session: SessionDep) -> AssetOut:
    return _to_out(assets_service.get_asset(session, user, asset_id))


@router.post(
    "/{asset_id}/reprobe",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Перечитать метаданные файла в фоне",
)
def reprobe_asset(asset_id: str, user: CurrentUser, session: SessionDep) -> JobOut:
    """Полезно после прямой загрузки в S3, когда файла ещё нет на диске сервера."""
    asset = assets_service.get_asset(session, user, asset_id)
    job = jobs_service.enqueue(
        session,
        workspace_id=asset.workspace_id,
        project_id=asset.project_id,
        task_type=TASK_PROBE_ASSET,
        payload={"asset_id": asset.id},
    )
    return job_to_out(job)


@router.post(
    "/{asset_id}/access-url",
    response_model=AssetAccessOut,
    summary="Короткоживущая ссылка на файл для плеера",
)
def create_access_url(asset_id: str, user: CurrentUser, session: SessionDep) -> AssetAccessOut:
    asset = assets_service.get_asset(session, user, asset_id)
    url, expires_at = asset_access_service.issue_for_user(
        session, user, asset, f"{settings.api_v1_prefix}/assets"
    )
    return AssetAccessOut(url=url, expires_at=expires_at)


@router.get(
    "/{asset_id}/content",
    summary="Содержимое файла (поддерживает Range)",
    response_class=StreamingResponse,
)
def get_asset_content(
    asset_id: str,
    token: str,
    request: Request,
    session: SessionDep,
    storage: StorageDep,
) -> Response:
    asset = asset_access_service.resolve_asset_from_token(session, asset_id, token)

    try:
        path = storage.local_path(asset.storage_key)
        size = path.stat().st_size
    except StorageError as exc:
        if exc.code == "storage_unsupported":
            # Драйвер без локального пути: отдаём объект целиком, без Range.
            readable = storage.open_read(asset.storage_key)
            size = storage.size(asset.storage_key)
            return StreamingResponse(
                asset_stream.iter_stream(readable, size),
                media_type=asset.mime_type,
                headers={
                    **asset_stream.content_headers(size, asset.mime_type),
                    "Content-Length": str(size),
                },
            )
        raise NotFoundError("asset file") from exc

    try:
        parsed = asset_stream.parse_range(request.headers.get("range"), size)
    except asset_stream.InvalidRange:
        return Response(
            status_code=416,
            headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"},
        )

    if parsed is None:
        return StreamingResponse(
            asset_stream.iter_file_range(path, 0, size - 1),
            media_type=asset.mime_type,
            headers={
                **asset_stream.content_headers(size, asset.mime_type),
                "Content-Length": str(size),
            },
        )

    start, end = parsed
    return StreamingResponse(
        asset_stream.iter_file_range(path, start, end),
        status_code=206,
        media_type=asset.mime_type,
        headers={
            **asset_stream.content_headers(size, asset.mime_type),
            **asset_stream.range_headers(start, end, size),
        },
    )


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Удалить ресурс")
def delete_asset(
    asset_id: str, user: CurrentUser, session: SessionDep, storage: StorageDep
) -> Response:
    assets_service.delete_asset(session, user, asset_id, storage)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
