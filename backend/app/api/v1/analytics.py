"""HTTP-контракт: события продукта и чек-лист публикации (ТЗ §15, §21)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, status
from pydantic import StringConstraints

from app.api.deps import CurrentUser, SessionDep
from app.schemas.base import APIModel
from app.services import analytics as analytics_service
from app.services.workspaces import get_workspace

router = APIRouter(tags=["analytics"])


class EventIn(APIModel):
    name: Annotated[str, StringConstraints(max_length=64)]
    project_id: str | None = None
    product_id: str | None = None
    properties: dict[str, Any] | None = None


class EventBatch(APIModel):
    workspace_id: str
    events: list[EventIn]


@router.post("/events", status_code=status.HTTP_202_ACCEPTED)
def record_events(payload: EventBatch, user: CurrentUser, session: SessionDep) -> dict[str, int]:
    workspace = get_workspace(session, user, payload.workspace_id)
    stored = 0
    for event in payload.events[:50]:
        created = analytics_service.track(
            session,
            workspace_id=workspace.id,
            name=event.name,
            user_id=user.id,
            project_id=event.project_id,
            product_id=event.product_id,
            properties=event.properties,
        )
        if created is not None:
            stored += 1
    return {"stored": stored}


@router.get("/analytics", summary="Сводка событий рабочего пространства")
def get_summary(workspace_id: str, user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    workspace = get_workspace(session, user, workspace_id)
    return analytics_service.summary(session, workspace.id)


@router.get(
    "/projects/{project_id}/publish-checklist",
    summary="Чек-лист перед публикацией",
)
def publish_checklist(project_id: str, user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    from app.services.clips import get_project_for_user

    project = get_project_for_user(session, user, project_id)
    return analytics_service.publish_checklist(session, project)
