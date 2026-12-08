"""Короткоживущие ссылки на содержимое медиа (ТЗ §15.5: short-lived signed URLs).

Браузер не умеет отправлять заголовок Authorization при запросе `<video src>`, поэтому
доступ выдаётся подписанной ссылкой с ограниченным сроком и привязкой к конкретному файлу.
Это тот же принцип, что и presigned URL объектного хранилища, но работает и для локального
драйвера.
"""

from __future__ import annotations

import jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import create_token, decode_token
from app.db.models.media import MediaAsset
from app.db.models.user import User
from app.services.access import require_workspace


def create_asset_access_url(asset: MediaAsset, base_path: str) -> tuple[str, str]:
    """Возвращает (путь со токеном, iso-время истечения)."""
    from datetime import timedelta

    from app.core.security import utcnow

    ttl = timedelta(seconds=settings.asset_access_ttl_seconds)
    token = create_token(
        subject=asset.workspace_id,
        token_type="asset_access",
        ttl=ttl,
        extra_claims={"asset": asset.id},
    )
    expires_at = (utcnow() + ttl).isoformat()
    return f"{base_path}/{asset.id}/content?token={token}", expires_at


def resolve_asset_from_token(session: Session, asset_id: str, token: str) -> MediaAsset:
    """Проверяет подпись, срок и привязку ссылки к файлу."""
    try:
        payload = decode_token(token, expected_type="asset_access")
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("This media link has expired. Reopen the project.") from exc

    if payload.get("asset") != asset_id:
        raise ForbiddenError("This link was issued for another file.")

    asset = session.get(MediaAsset, asset_id)
    if asset is None:
        raise UnauthorizedError("This media link is no longer valid.")
    if asset.workspace_id != payload.get("sub"):
        # Файл перенесли в другое пространство — старая ссылка недействительна.
        raise ForbiddenError("This link was issued for another workspace.")
    return asset


def issue_for_user(
    session: Session, user: User, asset: MediaAsset, base_path: str
) -> tuple[str, str]:
    require_workspace(session, user, asset.workspace_id)
    return create_asset_access_url(asset, base_path)


def create_preview_access_url(clip_id: str, workspace_id: str, base_path: str) -> tuple[str, str]:
    """Ссылка на превью клипа: тоже короткоживущая и привязанная к объекту."""
    from datetime import timedelta

    from app.core.security import utcnow

    ttl = timedelta(seconds=settings.asset_access_ttl_seconds)
    token = create_token(
        subject=workspace_id,
        token_type="preview_access",
        ttl=ttl,
        extra_claims={"clip": clip_id},
    )
    expires_at = (utcnow() + ttl).isoformat()
    return f"{base_path}/{clip_id}/preview?token={token}", expires_at


def resolve_clip_from_token(session: Session, clip_id: str, token: str):
    """Проверяет ссылку на превью и возвращает клип."""
    from app.db.models.clip import ClipCandidate

    try:
        payload = decode_token(token, expected_type="preview_access")
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("This preview link has expired. Reopen the project.") from exc

    if payload.get("clip") != clip_id:
        raise ForbiddenError("This link was issued for another clip.")

    clip = session.get(ClipCandidate, clip_id)
    if clip is None:
        raise UnauthorizedError("This preview link is no longer valid.")

    from app.db.models.project import Project

    project = session.get(Project, clip.project_id)
    if project is None or project.workspace_id != payload.get("sub"):
        raise ForbiddenError("This link was issued for another workspace.")
    return clip


def create_export_access_url(export_id: str, workspace_id: str, base_path: str) -> tuple[str, str]:
    from datetime import timedelta

    from app.core.security import utcnow

    ttl = timedelta(seconds=settings.asset_access_ttl_seconds)
    token = create_token(
        subject=workspace_id,
        token_type="export_access",
        ttl=ttl,
        extra_claims={"export": export_id},
    )
    return (
        f"{base_path}/{export_id}/content?token={token}",
        (utcnow() + ttl).isoformat(),
    )


def resolve_export_from_token(session: Session, export_id: str, token: str):
    from app.db.models.export import ExportAsset

    try:
        payload = decode_token(token, expected_type="export_access")
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("This download link has expired. Reopen the project.") from exc
    if payload.get("export") != export_id:
        raise ForbiddenError("This link was issued for another file.")
    export = session.get(ExportAsset, export_id)
    if export is None:
        raise UnauthorizedError("This download link is no longer valid.")
    if export.workspace_id != payload.get("sub"):
        raise ForbiddenError("This link was issued for another workspace.")
    return export
