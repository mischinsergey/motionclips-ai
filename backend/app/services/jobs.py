"""Задания: постановка в очередь, чтение, отмена (ТЗ §10.3).

Никакой длительной работы в HTTP-запросе: эндпоинт создаёт задание и отдаёт его id,
дальше состояние читается через `GET /jobs/{id}` или поток событий.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError
from app.core.security import utcnow
from app.db.models.job import (
    JOB_CANCELLED,
    JOB_QUEUED,
    TERMINAL_JOB_STATUSES,
    Job,
)
from app.db.models.user import User
from app.db.models.workspace import Workspace
from app.services import usage as usage_service
from app.services.access import require_workspace


def enqueue(
    session: Session,
    *,
    workspace_id: str,
    task_type: str,
    payload: dict[str, Any] | None = None,
    project_id: str | None = None,
    idempotency_key: str | None = None,
    max_attempts: int | None = None,
) -> Job:
    """Создаёт задание. С ключом идемпотентности повторный вызов возвращает то же задание."""
    if idempotency_key:
        existing = session.scalar(
            select(Job).where(
                Job.workspace_id == workspace_id, Job.idempotency_key == idempotency_key
            )
        )
        if existing is not None:
            return existing

    now = utcnow()
    job = Job(
        workspace_id=workspace_id,
        project_id=project_id,
        task_type=task_type,
        status=JOB_QUEUED,
        progress=0,
        payload_json=payload or {},
        attempts=0,
        max_attempts=max_attempts or settings.job_max_attempts,
        idempotency_key=idempotency_key,
        available_at=now,
    )
    session.add(job)
    try:
        session.flush()
        # ТЗ §11.3: кредиты резервируются до запуска операции, а не после.
        workspace = session.get(Workspace, workspace_id)
        if workspace is not None and settings.usage_reserve_mode == "strict":
            usage_service.reserve(
                session,
                workspace=workspace,
                task_type=task_type,
                project_id=project_id,
                job_id=job.id,
            )
        session.commit()
    except IntegrityError:
        # Гонка двух одинаковых запросов: побеждает первый, второй получает его задание.
        session.rollback()
        existing = session.scalar(
            select(Job).where(
                Job.workspace_id == workspace_id, Job.idempotency_key == idempotency_key
            )
        )
        if existing is None:
            raise
        return existing
    session.refresh(job)
    return job


def get_job(session: Session, user: User, job_id: str) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise NotFoundError("job")
    require_workspace(session, user, job.workspace_id)
    return job


def list_jobs(
    session: Session,
    user: User,
    workspace_id: str,
    *,
    project_id: str | None = None,
    task_type: str | None = None,
    statuses: list[str] | None = None,
    limit: int = 50,
) -> list[Job]:
    require_workspace(session, user, workspace_id)
    stmt = select(Job).where(Job.workspace_id == workspace_id)
    if project_id is not None:
        stmt = stmt.where(Job.project_id == project_id)
    if task_type is not None:
        stmt = stmt.where(Job.task_type == task_type)
    if statuses:
        stmt = stmt.where(Job.status.in_(statuses))
    stmt = stmt.order_by(Job.created_at.desc()).limit(max(1, min(limit, 200)))
    return list(session.scalars(stmt))


def cancel_job(session: Session, user: User, job_id: str) -> Job:
    job = get_job(session, user, job_id)
    if job.status == JOB_CANCELLED:
        return job
    if job.status in TERMINAL_JOB_STATUSES:
        raise ConflictError(
            "This job has already finished and cannot be cancelled.", code="job_not_cancellable"
        )
    job.cancellation_requested = True
    job.updated_at = utcnow()
    if job.status == JOB_QUEUED:
        # Задание ещё никто не взял — снимаем сразу, worker не нужен.
        job.status = JOB_CANCELLED
        job.completed_at = utcnow()
        job.progress_message = "Cancelled"
    session.commit()
    session.refresh(job)
    return job


def job_is_terminal(job: Job) -> bool:
    return job.status in TERMINAL_JOB_STATUSES


def serialize_progress(job: Job) -> dict[str, Any]:
    """Компактный снимок для потока событий прогресса (ТЗ §17.2)."""
    return {
        "job_id": job.id,
        "task_type": job.task_type,
        "status": job.status,
        "progress": job.progress,
        "message": job.progress_message,
        "error_code": job.error_code,
        "error_message": job.user_safe_error_message,
        "updated_at": (job.updated_at or job.created_at).isoformat()
        if isinstance(job.updated_at or job.created_at, datetime)
        else None,
    }
