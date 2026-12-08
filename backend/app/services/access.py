"""Проверки доступа к рабочим пространствам (tenant isolation).

Инвариант из ARCHITECTURE.md: чужой ресурс отдаётся как ``404``, а не ``403``,
чтобы не подтверждать его существование.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ForbiddenError, NotFoundError
from app.db.models.user import User
from app.db.models.workspace import Workspace, WorkspaceMember


def get_membership(session: Session, user: User, workspace_id: str) -> WorkspaceMember:
    membership = session.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if membership is None:
        raise NotFoundError("workspace")
    return membership


def require_workspace(session: Session, user: User, workspace_id: str) -> Workspace:
    membership = get_membership(session, user, workspace_id)
    workspace = session.get(Workspace, membership.workspace_id)
    if workspace is None:
        raise NotFoundError("workspace")
    return workspace


def require_owner(session: Session, user: User, workspace_id: str) -> Workspace:
    workspace = require_workspace(session, user, workspace_id)
    if workspace.owner_user_id != user.id:
        raise ForbiddenError("Only the workspace owner can perform this action.")
    return workspace
