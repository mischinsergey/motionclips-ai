"""Проекты (ТЗ §4.2, §4.3).

Каждый проект принадлежит рабочему пространству. Доступ проверяется через
членство пользователя в этом пространстве.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.security import utcnow
from app.db.models.brand_kit import BrandKit
from app.db.models.project import STATUS_ARCHIVED, STATUS_DRAFT, Project
from app.db.models.user import User
from app.schemas.project import ProjectCreate, ProjectUpdate
from app.services.access import require_workspace


def _validate_brand_kit(session: Session, workspace_id: str, brand_kit_id: str | None) -> None:
    if brand_kit_id is None:
        return
    kit = session.get(BrandKit, brand_kit_id)
    if kit is None or kit.workspace_id != workspace_id:
        raise NotFoundError("brand kit")


def create_project(session: Session, user: User, payload: ProjectCreate) -> Project:
    require_workspace(session, user, payload.workspace_id)
    _validate_brand_kit(session, payload.workspace_id, payload.brand_kit_id)
    project = Project(
        workspace_id=payload.workspace_id,
        workflow_type=payload.workflow_type,
        title=payload.title.strip(),
        description=payload.description,
        brand_kit_id=payload.brand_kit_id,
        status=STATUS_DRAFT,
        settings=payload.settings or {},
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


def list_projects(
    session: Session,
    user: User,
    workspace_id: str,
    *,
    workflow_type: str | None = None,
    statuses: list[str] | None = None,
    include_archived: bool = False,
) -> list[Project]:
    require_workspace(session, user, workspace_id)
    stmt = select(Project).where(Project.workspace_id == workspace_id)
    if workflow_type is not None:
        stmt = stmt.where(Project.workflow_type == workflow_type)
    if statuses:
        stmt = stmt.where(Project.status.in_(statuses))
    if not include_archived:
        stmt = stmt.where(Project.status != STATUS_ARCHIVED)
    stmt = stmt.order_by(Project.created_at.desc())
    return list(session.scalars(stmt))


def get_project(session: Session, user: User, project_id: str) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise NotFoundError("project")
    require_workspace(session, user, project.workspace_id)
    return project


def update_project(
    session: Session, user: User, project_id: str, payload: ProjectUpdate
) -> Project:
    project = get_project(session, user, project_id)
    data = payload.model_dump(exclude_unset=True)
    if "brand_kit_id" in data:
        _validate_brand_kit(session, project.workspace_id, data["brand_kit_id"])
        project.brand_kit_id = data["brand_kit_id"]
    if "title" in data and data["title"] is not None:
        project.title = data["title"].strip()
    if "description" in data:
        project.description = data["description"]
    if "settings" in data and data["settings"] is not None:
        project.settings = data["settings"]
    if "status" in data and data["status"] is not None:
        project.status = data["status"]
        project.archived_at = utcnow() if data["status"] == STATUS_ARCHIVED else None
    session.commit()
    session.refresh(project)
    return project


def archive_project(session: Session, user: User, project_id: str) -> Project:
    project = get_project(session, user, project_id)
    project.status = STATUS_ARCHIVED
    project.archived_at = utcnow()
    session.commit()
    session.refresh(project)
    return project


def delete_project(session: Session, user: User, project_id: str) -> None:
    """Удаление проекта; связанные ресурсы удаляются каскадом (ТЗ §20.1)."""
    project = get_project(session, user, project_id)
    session.delete(project)
    session.commit()
