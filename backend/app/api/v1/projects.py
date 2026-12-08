"""HTTP-контракт: проекты (ТЗ §12.1)."""

from __future__ import annotations

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.project import ProjectCreate, ProjectOut, ProjectUpdate
from app.services import projects as projects_service

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, user: CurrentUser, session: SessionDep) -> ProjectOut:
    return ProjectOut.model_validate(projects_service.create_project(session, user, payload))


@router.get("", response_model=list[ProjectOut])
def list_projects(
    workspace_id: str,
    user: CurrentUser,
    session: SessionDep,
    workflow_type: str | None = Query(default=None, pattern="^(repurpose|product_ads)$"),
    status_filter: str | None = Query(default=None, alias="status"),
    include_archived: bool = Query(default=False),
) -> list[ProjectOut]:
    statuses = [status_filter] if status_filter else None
    items = projects_service.list_projects(
        session,
        user,
        workspace_id,
        workflow_type=workflow_type,
        statuses=statuses,
        include_archived=include_archived,
    )
    return [ProjectOut.model_validate(item) for item in items]


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, user: CurrentUser, session: SessionDep) -> ProjectOut:
    return ProjectOut.model_validate(projects_service.get_project(session, user, project_id))


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: str, payload: ProjectUpdate, user: CurrentUser, session: SessionDep
) -> ProjectOut:
    return ProjectOut.model_validate(
        projects_service.update_project(session, user, project_id, payload)
    )


@router.post("/{project_id}/archive", response_model=ProjectOut)
def archive_project(project_id: str, user: CurrentUser, session: SessionDep) -> ProjectOut:
    return ProjectOut.model_validate(projects_service.archive_project(session, user, project_id))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, user: CurrentUser, session: SessionDep) -> Response:
    projects_service.delete_project(session, user, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
