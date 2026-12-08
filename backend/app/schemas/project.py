"""Схемы проектов."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import StringConstraints, field_validator

from app.db.models.project import VALID_WORKFLOWS
from app.schemas.base import APIModel

ProjectTitle = Annotated[str, StringConstraints(min_length=1, max_length=200)]

WorkflowType = Literal["repurpose", "product_ads"]
ProjectStatus = Literal["draft", "processing", "ready", "failed", "archived"]


class ProjectCreate(APIModel):
    workspace_id: str
    workflow_type: WorkflowType
    title: ProjectTitle
    description: Annotated[str | None, StringConstraints(max_length=4000)] = None
    brand_kit_id: str | None = None
    settings: dict[str, Any] | None = None

    @field_validator("workflow_type")
    @classmethod
    def _known_workflow(cls, value: str) -> str:
        if value not in VALID_WORKFLOWS:
            raise ValueError(f"workflow_type must be one of {sorted(VALID_WORKFLOWS)}")
        return value


class ProjectUpdate(APIModel):
    title: ProjectTitle | None = None
    description: Annotated[str | None, StringConstraints(max_length=4000)] = None
    brand_kit_id: str | None = None
    status: ProjectStatus | None = None
    settings: dict[str, Any] | None = None


class ProjectOut(APIModel):
    id: str
    workspace_id: str
    workflow_type: str
    title: str
    description: str | None
    status: str
    brand_kit_id: str | None
    settings: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
