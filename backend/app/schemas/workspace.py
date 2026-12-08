"""Схемы рабочих пространств."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import StringConstraints

from app.schemas.base import APIModel

WorkspaceName = Annotated[str, StringConstraints(min_length=1, max_length=160)]


class WorkspaceCreate(APIModel):
    name: WorkspaceName


class WorkspaceUpdate(APIModel):
    name: WorkspaceName


class WorkspaceOut(APIModel):
    id: str
    owner_user_id: str
    name: str
    created_at: datetime
    updated_at: datetime


class WorkspaceMemberOut(APIModel):
    id: str
    user_id: str
    role: str
