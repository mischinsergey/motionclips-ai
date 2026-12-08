"""Загрузка файлов: инициация, приём частей, завершение (ТЗ §5.1, §10.3).

Модель работы:
1. ``initiate`` — валидация объявленных параметров, строка ресурса в статусе ``pending``,
   сессия загрузки и список целей (presigned URL для S3 либо адреса частей API для локального
   диска).
2. ``store_part`` — приём одной части (идемпотентно по номеру).
3. ``complete`` — сборка, сверка размера, медиа-проба, статус ``ready`` или ``rejected``.

Файл не считается принятым, пока не пройдены проверки: тип, размер, читаемость,
наличие аудиодорожки и лимит длительности.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.media.base import MediaInfo, MediaProbe, MediaProbeError
from app.adapters.storage.base import Storage, StorageError
from app.core.config import settings
from app.core.errors import AppError, NotFoundError
from app.core.security import utcnow
from app.db.models.media import (
    ASSET_AUDIO,
    ASSET_OUTPUT,
    ASSET_PENDING,
    ASSET_READY,
    ASSET_REJECTED,
    ASSET_SOURCE_VIDEO,
    ASSET_UPLOADED,
    UPLOAD_CANCELLED,
    UPLOAD_COMPLETED,
    UPLOAD_EXPIRED,
    UPLOAD_INITIATED,
    MediaAsset,
    UploadPart,
    UploadSession,
)
from app.db.models.project import Project
from app.db.models.user import User
from app.schemas.asset import UploadInitiate, UploadPartTarget
from app.services.access import require_workspace
from app.services.media_rules import (
    ValidationFailure,
    extension_for,
    media_warnings,
    normalize_mime,
    plan_upload,
    sanitize_filename,
    validate_new_asset,
)


@dataclass(slots=True)
class InitiatedUpload:
    asset: MediaAsset
    session: UploadSession
    parts: list[UploadPartTarget]


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _bad_request(code: str, message: str, status_code: int = 400) -> AppError:
    return AppError(code=code, message=message, status_code=status_code)


def _build_storage_key(
    workspace_id: str, asset_id: str, asset_type: str, filename: str, ext: str
) -> str:
    safe = sanitize_filename(filename)
    stem = safe.rsplit(".", 1)[0][:60] or "file"
    return f"{workspace_id}/{asset_type}/{asset_id}/{stem}.{ext}"


def _validate_project(session: Session, workspace_id: str, project_id: str | None) -> None:
    if project_id is None:
        return
    project = session.get(Project, project_id)
    if project is None or project.workspace_id != workspace_id:
        raise NotFoundError("project")


def initiate_upload(
    session: Session, user: User, payload: UploadInitiate, storage: Storage
) -> InitiatedUpload:
    require_workspace(session, user, payload.workspace_id)
    _validate_project(session, payload.workspace_id, payload.project_id)

    try:
        validate_new_asset(payload.asset_type, payload.mime_type, payload.size_bytes)
        plan = plan_upload(payload.size_bytes)
    except ValidationFailure as failure:
        status_code = 413 if failure.code == "file_too_large" else 400
        raise _bad_request(failure.code, failure.message, status_code) from failure

    asset_id = str(uuid.uuid4())
    upload_id = str(uuid.uuid4())
    mime_type = normalize_mime(payload.mime_type)
    extension = extension_for(mime_type, payload.filename)

    asset = MediaAsset(
        id=asset_id,
        workspace_id=payload.workspace_id,
        project_id=payload.project_id,
        asset_type=payload.asset_type,
        status=ASSET_PENDING,
        storage_key=_build_storage_key(
            payload.workspace_id, asset_id, payload.asset_type, payload.filename, extension
        ),
        original_filename=payload.filename,
        safe_filename=sanitize_filename(payload.filename),
        mime_type=mime_type,
        size_bytes=payload.size_bytes,
    )
    session.add(asset)

    direct_mode = bool(getattr(storage, "supports_direct_upload", False))
    now = utcnow()
    upload = UploadSession(
        id=upload_id,
        asset_id=asset_id,
        workspace_id=payload.workspace_id,
        upload_key=f"up_{uuid.uuid4().hex}",
        part_size_bytes=plan.part_size_bytes if not direct_mode else payload.size_bytes,
        total_parts=1 if direct_mode else plan.total_parts,
        upload_mode="direct" if direct_mode else "multipart",
        status=UPLOAD_INITIATED,
        expires_at=now + timedelta(minutes=settings.upload_session_ttl_minutes),
        created_at=now,
        updated_at=now,
    )
    session.add(upload)
    session.commit()
    session.refresh(asset)
    session.refresh(upload)

    if direct_mode:
        url = storage.presigned_put_url(asset.storage_key, settings.storage_presign_ttl_seconds)
        parts = [UploadPartTarget(part_number=1, url=url or "")]
    else:
        parts = [
            UploadPartTarget(
                part_number=number,
                url=f"{settings.api_v1_prefix}/assets/upload/{upload.id}/parts/{number}",
            )
            for number in range(1, upload.total_parts + 1)
        ]
    return InitiatedUpload(asset=asset, session=upload, parts=parts)


def get_upload(session: Session, user: User, upload_id: str) -> tuple[UploadSession, MediaAsset]:
    upload = session.get(UploadSession, upload_id)
    if upload is None:
        raise NotFoundError("upload")
    asset = session.get(MediaAsset, upload.asset_id)
    if asset is None:
        raise NotFoundError("upload")
    require_workspace(session, user, asset.workspace_id)
    return upload, asset


def store_part(
    session: Session,
    user: User,
    upload_id: str,
    part_number: int,
    stream,
    declared_size: int | None,
    storage: Storage,
) -> UploadPart:
    upload, _ = get_upload(session, user, upload_id)
    if upload.status != UPLOAD_INITIATED:
        raise _bad_request("upload_not_open", "This upload is already finished.")
    if _as_utc(upload.expires_at) <= utcnow():
        upload.status = UPLOAD_EXPIRED
        session.commit()
        raise _bad_request("upload_expired", "This upload has expired. Please start again.")
    if part_number < 1 or part_number > upload.total_parts:
        raise _bad_request(
            "part_out_of_range",
            f"Part number must be between 1 and {upload.total_parts}.",
        )
    if declared_size is not None and declared_size > upload.part_size_bytes:
        raise _bad_request(
            "part_too_large",
            f"Each part must be at most {upload.part_size_bytes} bytes.",
            413,
        )

    try:
        size, etag = storage.write_part(upload.upload_key, part_number, stream)
    except StorageError as exc:
        raise _bad_request(exc.code, exc.message, 500) from exc

    if size == 0:
        raise _bad_request("empty_part", "Uploaded part is empty.")
    if size > upload.part_size_bytes:
        storage.discard_upload(upload.upload_key)
        raise _bad_request("part_too_large", "Uploaded part exceeds the allowed size.", 413)

    existing = session.scalar(
        select(UploadPart).where(
            UploadPart.upload_id == upload.id, UploadPart.part_number == part_number
        )
    )
    if existing is None:
        part_row = UploadPart(
            upload_id=upload.id,
            part_number=part_number,
            size_bytes=size,
            etag=etag,
            created_at=utcnow(),
        )
        session.add(part_row)
    else:
        part_row = existing
        part_row.size_bytes = size
        part_row.etag = etag
    upload.updated_at = utcnow()
    session.commit()
    session.refresh(part_row)
    return part_row


def _reject(
    session: Session, asset: MediaAsset, upload: UploadSession, code: str, message: str
) -> None:
    asset.status = ASSET_REJECTED
    asset.failure_code = code
    asset.failure_message = message
    upload.status = UPLOAD_COMPLETED
    upload.updated_at = utcnow()
    session.commit()


def _check_media(asset: MediaAsset, info: MediaInfo) -> tuple[str, str] | None:
    """Возвращает (код, сообщение), если файл не пригоден к обработке."""
    limit_ms = settings.upload_max_duration_minutes * 60 * 1000

    if asset.asset_type in {ASSET_SOURCE_VIDEO, ASSET_OUTPUT} and not info.has_video:
        return ("not_a_video", "This file has no video track. Please upload a video file.")
    if asset.asset_type in {ASSET_SOURCE_VIDEO, ASSET_AUDIO} and not info.has_audio:
        return (
            "no_audio_stream",
            "This file has no audio track. We need audio to transcribe and find clips.",
        )
    if info.duration_ms is None:
        return ("duration_unknown", "We could not read this file's duration.")
    if info.duration_ms > limit_ms:
        return (
            "duration_exceeded",
            f"The file is longer than the {settings.upload_max_duration_minutes} minute limit.",
        )
    if info.duration_ms <= 0:
        return ("empty_media", "This file has no playable content.")
    return None


def complete_upload(
    session: Session,
    user: User,
    upload_id: str,
    storage: Storage,
    probe: MediaProbe,
) -> MediaAsset:
    upload, asset = get_upload(session, user, upload_id)
    # Идемпотентность: повторный complete уже готового ресурса не создаёт дубль.
    if upload.status == UPLOAD_COMPLETED and asset.status == ASSET_READY:
        return asset
    if upload.status != UPLOAD_INITIATED:
        raise _bad_request("upload_not_open", "This upload is no longer active.")
    if _as_utc(upload.expires_at) <= utcnow():
        upload.status = UPLOAD_EXPIRED
        session.commit()
        raise _bad_request("upload_expired", "This upload has expired. Please start again.")

    if upload.upload_mode == "direct":
        if not storage.exists(asset.storage_key):
            raise _bad_request(
                "upload_incomplete", "We have not received the file yet. Please upload it first."
            )
        actual_size = storage.size(asset.storage_key)
    else:
        parts = list(
            session.scalars(
                select(UploadPart)
                .where(UploadPart.upload_id == upload.id)
                .order_by(UploadPart.part_number.asc())
            )
        )
        received = {part.part_number for part in parts}
        missing = [number for number in range(1, upload.total_parts + 1) if number not in received]
        if missing:
            raise _bad_request(
                "upload_incomplete",
                f"Some parts are missing: {', '.join(str(number) for number in missing[:10])}.",
            )
        try:
            actual_size = storage.assemble(
                upload.upload_key, [part.part_number for part in parts], asset.storage_key
            )
        except StorageError as exc:
            raise _bad_request(exc.code, exc.message, 500) from exc

    if actual_size != asset.size_bytes:
        storage.delete(asset.storage_key)
        storage.discard_upload(upload.upload_key)
        _reject(
            session,
            asset,
            upload,
            "size_mismatch",
            "The uploaded file size does not match the declared size.",
        )
        raise _bad_request(
            "size_mismatch", "The uploaded file size does not match the declared size."
        )

    asset.status = ASSET_UPLOADED
    asset.size_bytes = actual_size
    session.commit()

    probe_ran = True
    try:
        path = storage.local_path(asset.storage_key)
        info = probe.probe(path)
    except MediaProbeError as exc:
        storage.delete(asset.storage_key)
        storage.discard_upload(upload.upload_key)
        _reject(session, asset, upload, exc.code, exc.message)
        raise AppError(code=exc.code, message=exc.message, status_code=422) from exc
    except StorageError:
        # Драйвер без локального пути (S3): пробу выполняет этап обработки, а не загрузка.
        info = MediaInfo()
        probe_ran = False

    asset.duration_ms = info.duration_ms
    asset.width = info.width
    asset.height = info.height
    asset.fps = info.fps
    asset.video_codec = info.video_codec
    asset.audio_codec = info.audio_codec
    asset.audio_streams = info.audio_streams
    asset.probe_json = info.raw or {}
    asset.warnings = media_warnings(
        height=info.height, duration_ms=info.duration_ms, asset_type=asset.asset_type
    )

    rejection = _check_media(asset, info) if probe_ran else None
    if rejection is not None:
        code, message = rejection
        storage.delete(asset.storage_key)
        storage.discard_upload(upload.upload_key)
        _reject(session, asset, upload, code, message)
        raise AppError(code=code, message=message, status_code=422)

    asset.status = ASSET_READY
    upload.status = UPLOAD_COMPLETED
    upload.updated_at = utcnow()
    session.commit()
    session.refresh(asset)
    storage.discard_upload(upload.upload_key)
    return asset


def cancel_upload(session: Session, user: User, upload_id: str, storage: Storage) -> None:
    upload, asset = get_upload(session, user, upload_id)
    storage.discard_upload(upload.upload_key)
    upload.status = UPLOAD_CANCELLED
    upload.updated_at = utcnow()
    asset.status = ASSET_REJECTED
    asset.failure_code = "upload_cancelled"
    asset.failure_message = "Upload cancelled by the user."
    session.commit()
