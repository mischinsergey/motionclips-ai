"""Чтение и удаление ресурсов Media Library (ТЗ §4.4)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.storage.base import Storage
from app.core.errors import NotFoundError
from app.db.models.media import MediaAsset
from app.db.models.user import User
from app.services.access import require_workspace


def get_asset(session: Session, user: User, asset_id: str) -> MediaAsset:
    asset = session.get(MediaAsset, asset_id)
    if asset is None:
        raise NotFoundError("asset")
    require_workspace(session, user, asset.workspace_id)
    return asset


def list_assets(
    session: Session,
    user: User,
    workspace_id: str,
    *,
    project_id: str | None = None,
    asset_type: str | None = None,
    statuses: list[str] | None = None,
) -> list[MediaAsset]:
    require_workspace(session, user, workspace_id)
    stmt = select(MediaAsset).where(MediaAsset.workspace_id == workspace_id)
    if project_id is not None:
        stmt = stmt.where(MediaAsset.project_id == project_id)
    if asset_type is not None:
        stmt = stmt.where(MediaAsset.asset_type == asset_type)
    if statuses:
        stmt = stmt.where(MediaAsset.status.in_(statuses))
    stmt = stmt.order_by(MediaAsset.created_at.desc())
    return list(session.scalars(stmt))


def delete_asset(session: Session, user: User, asset_id: str, storage: Storage) -> None:
    """Удаляет объект из хранилища и строку ресурса (ТЗ §20.1: проект и файлы удаляемы)."""
    asset = get_asset(session, user, asset_id)
    storage.delete(asset.storage_key)
    session.delete(asset)
    session.commit()
