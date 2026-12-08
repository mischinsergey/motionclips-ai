"""HTTP-контракт: кандидаты клипов (ТЗ §5.7, §12.2)."""

from __future__ import annotations

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.core.errors import AppError
from app.db.models.clip import ClipCandidate
from app.schemas.clip import ClipCreate, ClipOut, ClipsAnalyzeRequest, ClipUpdate
from app.schemas.job import JobOut, job_to_out
from app.services import clips as clips_service
from app.services import jobs as jobs_service
from app.services.clips import get_project_for_user
from app.services.transcripts import latest_transcript
from app.worker.handlers import TASK_CLIP_ANALYSIS

router = APIRouter(tags=["clips"])


def _to_out(clip: ClipCandidate) -> ClipOut:
    return ClipOut(
        id=clip.id,
        project_id=clip.project_id,
        transcript_id=clip.transcript_id,
        start_ms=clip.start_ms,
        end_ms=clip.end_ms,
        duration_ms=max(0, clip.end_ms - clip.start_ms),
        title=clip.title,
        hook=clip.hook,
        description=clip.description,
        clip_type=clip.clip_type,
        editorial_score=clip.editorial_score,
        explanation=clip.explanation,
        transcript_snapshot=clip.transcript_snapshot,
        edited_transcript=clip.edited_transcript,
        speaker_ids=clip.speaker_ids or [],
        suggested_graphics=clip.suggested_graphics or [],
        warnings=clip.warnings or [],
        status=clip.status,
        is_manual=clip.is_manual,
        prompt_version=clip.prompt_version,
        llm_provider=clip.llm_provider,
        llm_model=clip.llm_model,
        created_at=clip.created_at,
    )


@router.get(
    "/projects/{project_id}/clip-candidates",
    response_model=list[ClipOut],
    summary="Кандидаты клипов проекта",
)
def list_clips(
    project_id: str,
    user: CurrentUser,
    session: SessionDep,
    status_filter: str | None = Query(default=None, alias="status"),
) -> list[ClipOut]:
    items = clips_service.list_clips(
        session, user, project_id, statuses=[status_filter] if status_filter else None
    )
    return [_to_out(clip) for clip in items]


@router.post(
    "/projects/{project_id}/clip-candidates",
    response_model=ClipOut,
    status_code=status.HTTP_201_CREATED,
    summary="Создать кандидата вручную",
)
def create_clip(
    project_id: str, payload: ClipCreate, user: CurrentUser, session: SessionDep
) -> ClipOut:
    clip = clips_service.create_manual_clip(
        session,
        user,
        project_id,
        start_ms=payload.start_ms,
        end_ms=payload.end_ms,
        title=payload.title,
        hook=payload.hook,
        description=payload.description,
        clip_type=payload.clip_type,
    )
    return _to_out(clip)


@router.post(
    "/projects/{project_id}/clips/analyze",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Повторно найти клипы по готовому транскрипту",
)
def analyze_clips(
    project_id: str,
    user: CurrentUser,
    session: SessionDep,
    payload: ClipsAnalyzeRequest | None = None,
) -> JobOut:
    project = get_project_for_user(session, user, project_id)
    transcript = latest_transcript(session, project.id)
    if transcript is None:
        raise AppError(
            code="no_transcript",
            message="Run the analysis first: there is no transcript for this project yet.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    body = payload or ClipsAnalyzeRequest()
    job = jobs_service.enqueue(
        session,
        workspace_id=project.workspace_id,
        project_id=project.id,
        task_type=TASK_CLIP_ANALYSIS,
        payload={
            "project_id": project.id,
            "transcript_id": transcript.id,
            "instructions": body.instructions,
            "max_candidates": body.max_candidates,
        },
    )
    return job_to_out(job)


@router.patch("/clip-candidates/{clip_id}", response_model=ClipOut, summary="Изменить кандидата")
def update_clip(
    clip_id: str, payload: ClipUpdate, user: CurrentUser, session: SessionDep
) -> ClipOut:
    clip = clips_service.update_clip(session, user, clip_id, payload.model_dump(exclude_unset=True))
    return _to_out(clip)


@router.delete(
    "/clip-candidates/{clip_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить кандидата",
)
def delete_clip(clip_id: str, user: CurrentUser, session: SessionDep) -> Response:
    clips_service.delete_clip(session, user, clip_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
