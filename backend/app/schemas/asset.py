"""Схемы Media Library и загрузки (ТЗ §4.4, §12.1)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from app.schemas.base import APIModel

AssetType = Literal["source_video", "audio", "image", "logo", "font", "output"]

Filename = Annotated[str, StringConstraints(min_length=1, max_length=255)]
MimeType = Annotated[str, StringConstraints(min_length=3, max_length=128)]


class UploadInitiate(APIModel):
    workspace_id: str
    project_id: str | None = None
    asset_type: AssetType
    filename: Filename
    mime_type: MimeType
    size_bytes: Annotated[int, Field(gt=0)]


class UploadPartTarget(APIModel):
    part_number: int
    method: str = "PUT"
    url: str


class UploadInitiateOut(APIModel):
    asset_id: str
    upload_id: str
    upload_mode: Literal["direct", "multipart"]
    part_size_bytes: int
    total_parts: int
    parts: list[UploadPartTarget]
    presigned_put_url: str | None = None
    expires_at: datetime


class UploadCompleteRequest(APIModel):
    upload_id: str


class AssetAccessOut(APIModel):
    """Ссылка на файл для плеера: содержимое пути уже включает подписанный токен."""

    url: str
    expires_at: str


class UploadPartOut(APIModel):
    part_number: int
    size_bytes: int
    etag: str


class AssetOut(APIModel):
    id: str
    workspace_id: str
    project_id: str | None
    asset_type: str
    status: str
    original_filename: str
    mime_type: str
    size_bytes: int
    duration_ms: int | None
    width: int | None
    height: int | None
    fps: float | None
    video_codec: str | None
    audio_codec: str | None
    audio_streams: int | None
    warnings: list[dict[str, Any]]
    failure_code: str | None
    failure_message: str | None
    created_at: datetime
    updated_at: datetime
