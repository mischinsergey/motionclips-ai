"""HTTP-контракт: баланс кредитов и журнал расхода (ТЗ §11.3, §16.3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.deps import CurrentUser, SessionDep
from app.services import usage as usage_service
from app.services.workspaces import get_workspace

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("", summary="Баланс, резерв и последние списания")
def get_usage(workspace_id: str, user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    workspace = get_workspace(session, user, workspace_id)
    return usage_service.workspace_usage(session, workspace)
