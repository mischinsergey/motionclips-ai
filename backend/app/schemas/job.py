"""Схемы фоновых заданий (ТЗ §10.3)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from app.schemas.base import APIModel

JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]


class JobOut(APIModel):
    id: str
    workspace_id: str
    project_id: str | None
    task_type: str
    status: str
    progress: int
    progress_message: str | None
    attempts: int
    max_attempts: int
    result: dict[str, Any]
    error_code: str | None
    user_safe_error_message: str | None
    cancellation_requested: bool
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class JobProgress(APIModel):
    """Компактный снимок для потока событий."""

    job_id: str
    task_type: str
    status: str
    progress: int
    message: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    updated_at: str | None = None


def job_to_out(job: Any) -> JobOut:
    """Единственное место превращения Job в ответ API."""
    return JobOut(
        id=job.id,
        workspace_id=job.workspace_id,
        project_id=job.project_id,
        task_type=job.task_type,
        status=job.status,
        progress=job.progress,
        progress_message=job.progress_message,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        result=job.result_json or {},
        error_code=job.error_code,
        user_safe_error_message=job.user_safe_error_message,
        cancellation_requested=job.cancellation_requested,
        created_at=job.created_at,
        updated_at=job.updated_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )
