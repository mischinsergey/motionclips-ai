"""Media Library: ресурс, сессия загрузки, часть загрузки (ТЗ §4.4, §13)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

# Типы ресурсов из ТЗ §13 (asset_type)
ASSET_SOURCE_VIDEO = "source_video"
ASSET_AUDIO = "audio"
ASSET_IMAGE = "image"
ASSET_LOGO = "logo"
ASSET_FONT = "font"
ASSET_OUTPUT = "output"
VALID_ASSET_TYPES = {
    ASSET_SOURCE_VIDEO,
    ASSET_AUDIO,
    ASSET_IMAGE,
    ASSET_LOGO,
    ASSET_FONT,
    ASSET_OUTPUT,
}

# pending → файл ещё не пришёл; uploaded → части собраны, метаданные не проверены;
# ready → проверен и пригоден к обработке; rejected → отклонён валидацией.
ASSET_PENDING = "pending"
ASSET_UPLOADED = "uploaded"
ASSET_READY = "ready"
ASSET_REJECTED = "rejected"
VALID_ASSET_STATUSES = {ASSET_PENDING, ASSET_UPLOADED, ASSET_READY, ASSET_REJECTED}

UPLOAD_INITIATED = "initiated"
UPLOAD_COMPLETED = "completed"
UPLOAD_CANCELLED = "cancelled"
UPLOAD_EXPIRED = "expired"


class MediaAsset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "media_assets"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    asset_type: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=ASSET_PENDING, nullable=False)

    # Ключ формируется сервером: только безопасные символы, без пользовательских путей.
    storage_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    safe_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    # Метаданные медиа (ТЗ §5.1)
    duration_ms: Mapped[int | None] = mapped_column(BigInteger)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    fps: Mapped[float | None] = mapped_column(Float)
    video_codec: Mapped[str | None] = mapped_column(String(32))
    audio_codec: Mapped[str | None] = mapped_column(String(32))
    audio_streams: Mapped[int | None] = mapped_column(Integer)
    probe_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)

    failure_code: Mapped[str | None] = mapped_column(String(64))
    failure_message: Mapped[str | None] = mapped_column(Text)
    rights_confirmation_id: Mapped[str | None] = mapped_column(String(36))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def __repr__(self) -> str:
        return f"<MediaAsset {self.id} {self.asset_type} {self.status}>"


class UploadSession(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "upload_sessions"

    asset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_assets.id", ondelete="CASCADE"), index=True, nullable=False
    )
    workspace_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    upload_key: Mapped[str] = mapped_column(String(255), nullable=False)
    part_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    total_parts: Mapped[int] = mapped_column(Integer, nullable=False)
    # "direct" — прямая ссылка в объектное хранилище, "multipart" — части через API.
    upload_mode: Mapped[str] = mapped_column(String(16), default="multipart", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=UPLOAD_INITIATED, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UploadPart(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "upload_parts"
    __table_args__ = (UniqueConstraint("upload_id", "part_number", name="uq_upload_part"),)

    upload_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("upload_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    part_number: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    etag: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
