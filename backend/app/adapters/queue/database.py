"""Очередь на таблице jobs: атомарный захват задания через UPDATE ... RETURNING.

Работает одинаково на SQLite (3.35+) и PostgreSQL, не требует внешнего брокера.
Задание помечается running в том же операторе, которым выбирается, поэтому два worker
не возьмут одно и то же.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.adapters.queue.base import JobCancelled
from app.core.config import settings
from app.core.security import utcnow
from app.db.models.job import (
    JOB_CANCELLED,
    JOB_FAILED,
    JOB_QUEUED,
    JOB_RUNNING,
    JOB_SUCCEEDED,
    Job,
)

_CLAIM_SQL = text(
    """
    UPDATE jobs
       SET status = :running,
           started_at = :now,
           attempts = attempts + 1,
           worker_id = :worker_id,
           progress = 0,
           progress_message = NULL,
           updated_at = :now
     WHERE id = (
           SELECT id FROM jobs
            WHERE status = :queued
              AND available_at <= :now
              AND cancellation_requested = :false_value
            ORDER BY available_at ASC, created_at ASC
            LIMIT 1
     )
    RETURNING id
    """
)


class DatabaseQueue:
    name = "database"

    def claim(self, session: Session, worker_id: str) -> Job | None:
        now = utcnow()
        row = session.execute(
            _CLAIM_SQL,
            {
                "running": JOB_RUNNING,
                "queued": JOB_QUEUED,
                "now": now,
                "worker_id": worker_id,
                "false_value": False,
            },
        ).first()
        if row is None:
            session.rollback()
            return None
        session.commit()
        job = session.get(Job, row[0])
        if job is not None:
            session.refresh(job)
        return job

    def report_progress(
        self, session: Session, job: Job, percent: int, message: str | None = None
    ) -> None:
        session.refresh(job)
        if job.cancellation_requested:
            job.status = JOB_CANCELLED
            job.completed_at = utcnow()
            job.progress_message = "Cancelled"
            session.commit()
            raise JobCancelled()
        job.progress = max(0, min(100, int(percent)))
        if message is not None:
            job.progress_message = message[:200]
        job.updated_at = utcnow()
        session.commit()

    def complete(self, session: Session, job: Job, result: dict[str, Any]) -> Job:
        job.status = JOB_SUCCEEDED
        job.progress = 100
        job.progress_message = "Done"
        job.result_json = result
        job.completed_at = utcnow()
        job.updated_at = utcnow()
        job.error_code = None
        job.user_safe_error_message = None
        job.internal_error_details = None
        session.commit()
        return job

    def fail(
        self,
        session: Session,
        job: Job,
        code: str,
        user_message: str,
        internal: str | None = None,
        retryable: bool = True,
    ) -> Job:
        now = utcnow()
        job.error_code = code
        job.user_safe_error_message = user_message
        job.internal_error_details = (internal or "")[:4000] or None
        job.updated_at = now
        job.worker_id = None

        if job.cancellation_requested:
            job.status = JOB_CANCELLED
            job.completed_at = now
            job.progress_message = "Cancelled"
            session.commit()
            return job

        if retryable and job.attempts < job.max_attempts:
            # Повтор с ростом паузы: 15с, 30с, 60с на значениях по умолчанию.
            delay = settings.job_retry_backoff_seconds * (2 ** max(0, job.attempts - 1))
            job.status = JOB_QUEUED
            job.available_at = now + timedelta(seconds=delay)
            job.progress = 0
            job.progress_message = f"Retry {job.attempts + 1} of {job.max_attempts}"
        else:
            job.status = JOB_FAILED
            job.completed_at = now
            job.progress_message = "Failed"
        session.commit()
        return job

    def requeue_stale(self, session: Session, older_than_minutes: int) -> int:
        cutoff = utcnow() - timedelta(minutes=older_than_minutes)
        stale = (
            session.query(Job)
            .filter(Job.status == JOB_RUNNING, Job.started_at.is_not(None), Job.started_at < cutoff)
            .all()
        )
        for job in stale:
            job.status = JOB_QUEUED
            job.worker_id = None
            job.available_at = utcnow()
            job.progress = 0
            job.progress_message = "Requeued after a stalled worker"
            job.updated_at = utcnow()
        session.commit()
        return len(stale)
