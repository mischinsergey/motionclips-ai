"""HTTP-контракт: фоновые задания и прогресс (ТЗ §10.3, §12.1)."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, SessionDep
from app.core.config import settings
from app.db.models.job import Job
from app.db.session import SessionLocal
from app.schemas.job import JobOut, job_to_out
from app.services import jobs as jobs_service

router = APIRouter(prefix="/jobs", tags=["jobs"])

# Предельное время жизни одного потока событий, чтобы соединение не висело вечно.
MAX_STREAM_SECONDS = 300


@router.get("", response_model=list[JobOut], summary="Задания рабочего пространства")
def list_jobs(
    workspace_id: str,
    user: CurrentUser,
    session: SessionDep,
    project_id: str | None = Query(default=None),
    task_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[JobOut]:
    items = jobs_service.list_jobs(
        session,
        user,
        workspace_id,
        project_id=project_id,
        task_type=task_type,
        statuses=[status_filter] if status_filter else None,
        limit=limit,
    )
    return [job_to_out(job) for job in items]


@router.get("/{job_id}", response_model=JobOut, summary="Состояние задания")
def get_job(job_id: str, user: CurrentUser, session: SessionDep) -> JobOut:
    return job_to_out(jobs_service.get_job(session, user, job_id))


@router.post("/{job_id}/cancel", response_model=JobOut, summary="Отменить задание")
def cancel_job(job_id: str, user: CurrentUser, session: SessionDep) -> JobOut:
    return job_to_out(jobs_service.cancel_job(session, user, job_id))


@router.get(
    "/{job_id}/events",
    summary="Поток событий прогресса (Server-Sent Events)",
    response_class=StreamingResponse,
)
def job_events(job_id: str, user: CurrentUser, session: SessionDep) -> StreamingResponse:
    # Авторизация и проверка владельца выполняются до открытия потока.
    jobs_service.get_job(session, user, job_id)

    def event_stream() -> Iterator[str]:
        deadline = time.monotonic() + MAX_STREAM_SECONDS
        own_session = SessionLocal()
        last_payload: str | None = None
        try:
            while time.monotonic() < deadline:
                own_session.expire_all()
                job = own_session.get(Job, job_id)
                if job is None:
                    yield 'event: gone\ndata: {"status": "deleted"}\n\n'
                    return
                payload = json.dumps(jobs_service.serialize_progress(job), ensure_ascii=False)
                if payload != last_payload:
                    yield f"data: {payload}\n\n"
                    last_payload = payload
                if jobs_service.job_is_terminal(job):
                    yield "event: end\ndata: {}\n\n"
                    return
                time.sleep(max(0.05, settings.job_poll_seconds))
        finally:
            own_session.close()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
