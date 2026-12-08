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
