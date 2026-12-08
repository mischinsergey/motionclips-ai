"""HTTP-контракт: рабочие пространства."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.workspace import WorkspaceCreate, WorkspaceOut, WorkspaceUpdate
from app.services import workspaces as workspaces_service

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate, user: CurrentUser, session: SessionDep
) -> WorkspaceOut:
    return WorkspaceOut.model_validate(
        workspaces_service.create_workspace(session, user, payload.name)
    )


@router.get("", response_model=list[WorkspaceOut])
def list_workspaces(user: CurrentUser, session: SessionDep) -> list[WorkspaceOut]:
    return [
        WorkspaceOut.model_validate(item)
        for item in workspaces_service.list_workspaces(session, user)
    ]


@router.get("/{workspace_id}", response_model=WorkspaceOut)
def get_workspace(workspace_id: str, user: CurrentUser, session: SessionDep) -> WorkspaceOut:
    return WorkspaceOut.model_validate(
        workspaces_service.get_workspace(session, user, workspace_id)
    )


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
def rename_workspace(
    workspace_id: str, payload: WorkspaceUpdate, user: CurrentUser, session: SessionDep
) -> WorkspaceOut:
    return WorkspaceOut.model_validate(
        workspaces_service.rename_workspace(session, user, workspace_id, payload.name)
    )


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(workspace_id: str, user: CurrentUser, session: SessionDep) -> Response:
    workspaces_service.delete_workspace(session, user, workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
