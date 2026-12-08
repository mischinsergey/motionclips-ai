"""Рабочие пространства (ТЗ §3.3, §4.1)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import NotFoundError
from app.db.models.user import User
from app.db.models.workspace import ROLE_OWNER, Workspace, WorkspaceMember
from app.services.access import require_owner, require_workspace


def create_workspace(session: Session, user: User, name: str) -> Workspace:
    workspace = Workspace(
        owner_user_id=user.id,
        name=name.strip(),
        credit_balance=settings.credits_default_balance,
    )
    session.add(workspace)
    session.flush()
    session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role=ROLE_OWNER))
    session.commit()
    session.refresh(workspace)
    return workspace


def list_workspaces(session: Session, user: User) -> list[Workspace]:
    stmt = (
        select(Workspace)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user.id)
        .order_by(Workspace.created_at.asc())
    )
    return list(session.scalars(stmt))


def get_workspace(session: Session, user: User, workspace_id: str) -> Workspace:
    return require_workspace(session, user, workspace_id)


def rename_workspace(session: Session, user: User, workspace_id: str, name: str) -> Workspace:
    workspace = require_owner(session, user, workspace_id)
    workspace.name = name.strip()
    session.commit()
    session.refresh(workspace)
    return workspace


def delete_workspace(session: Session, user: User, workspace_id: str) -> None:
    workspace = require_owner(session, user, workspace_id)
    session.delete(workspace)
    session.commit()


def first_workspace_or_create(session: Session, user: User) -> Workspace:
    """При регистрации создаём личное рабочее пространство, чтобы UI не был пустым."""
    existing = list_workspaces(session, user)
    if existing:
        return existing[0]
    return create_workspace(session, user, name=f"{user.email.split('@')[0]}'s workspace")


def get_owned_workspace(session: Session, workspace_id: str) -> Workspace:
    workspace = session.get(Workspace, workspace_id)
    if workspace is None:
        raise NotFoundError("workspace")
    return workspace
