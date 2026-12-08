"""HTTP-контракт: транскрипция проекта (ТЗ §12.2)."""

from __future__ import annotations

from fastapi import APIRouter, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.stt import supported_languages
from app.api.deps import CurrentUser, SessionDep
from app.core.errors import AppError, ConflictError, NotFoundError
from app.db.models.media import ASSET_READY, ASSET_SOURCE_VIDEO, MediaAsset
from app.db.models.project import WORKFLOW_REPURPOSE, Project
from app.db.models.transcript import TranscriptSegment
from app.schemas.job import JobOut, job_to_out
from app.schemas.transcript import (
    AnalyzeRequest,
    SegmentOut,
    SegmentUpdate,
    TranscriptOut,
    WordOut,
)
from app.services import assets as assets_service
from app.services import jobs as jobs_service
from app.services import projects as projects_service
from app.services import transcripts as transcripts_service
from app.worker.handlers import TASK_TRANSCRIBE

router = APIRouter(tags=["transcription"])


def _word_out(word) -> WordOut:
    return WordOut(
        id=word.id,
        word_index=word.word_index,
        start_ms=word.start_ms,
        end_ms=word.end_ms,
        word=word.word,
        confidence=word.confidence,
    )


def _segment_out(segment: TranscriptSegment) -> SegmentOut:
    return SegmentOut(
        id=segment.id,
        segment_index=segment.segment_index,
        speaker_id=segment.speaker_id,
        start_ms=segment.start_ms,
        end_ms=segment.end_ms,
        text=segment.text,
        original_text=segment.original_text,
        is_edited=segment.is_edited,
        confidence=segment.confidence,
        words=[_word_out(word) for word in segment.words],
    )


def _transcript_out(transcript) -> TranscriptOut:
    return TranscriptOut(
        id=transcript.id,
        project_id=transcript.project_id,
        asset_id=transcript.asset_id,
        language=transcript.language,
        provider=transcript.provider,
        model_name=transcript.model_name,
        duration_ms=transcript.duration_ms,
        status=transcript.status,
        version=transcript.version,
        word_count=transcript.word_count,
        created_at=transcript.created_at,
        segments=[_segment_out(segment) for segment in transcript.segments],
    )


def _resolve_source_asset(
    session: Session, project: Project, asset_id: str | None, user
) -> MediaAsset:
    if asset_id is not None:
        asset = assets_service.get_asset(session, user, asset_id)
    else:
        asset = session.scalar(
            select(MediaAsset)
            .where(
                MediaAsset.project_id == project.id,
                MediaAsset.asset_type == ASSET_SOURCE_VIDEO,
                MediaAsset.status == ASSET_READY,
            )
            .order_by(MediaAsset.created_at.desc())
            .limit(1)
        )
        if asset is None:
            raise AppError(
                code="no_source_asset",
                message="Upload a video for this project before running the analysis.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    if asset.workspace_id != project.workspace_id:
        raise NotFoundError("asset")
    if asset.status != ASSET_READY:
        raise AppError(
            code="asset_not_ready",
            message="This file is not ready yet. Wait for the upload to finish.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if asset.asset_type not in {ASSET_SOURCE_VIDEO, "audio"}:
        raise AppError(
            code="unsupported_asset_type",
            message="Only video or audio files can be transcribed.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return asset


@router.post(
    "/projects/{project_id}/repurpose/analyze",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Запустить анализ видео: транскрипция и поиск клипов",
)
def analyze_project(
    project_id: str,
    user: CurrentUser,
    session: SessionDep,
    payload: AnalyzeRequest | None = None,
) -> JobOut:
    """На этом этапе запускает транскрипцию; поиск клипов добавляется следующим этапом."""
    project = projects_service.get_project(session, user, project_id)
    if project.workflow_type != WORKFLOW_REPURPOSE:
        raise ConflictError(
            "Analysis is available for Repurpose Studio projects only.",
            code="wrong_workflow",
        )

    body = payload or AnalyzeRequest()
    asset = _resolve_source_asset(session, project, body.asset_id, user)

    language = (body.language or "").lower() or None
    if language is not None and language not in supported_languages():
        raise AppError(
            code="unsupported_language",
            message=(
                f"This language is not enabled yet. Supported: {', '.join(supported_languages())}."
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    job = jobs_service.enqueue(
        session,
        workspace_id=project.workspace_id,
        project_id=project.id,
        task_type=TASK_TRANSCRIBE,
        payload={"project_id": project.id, "asset_id": asset.id, "language": language},
    )
    return job_to_out(job)


@router.get(
    "/projects/{project_id}/transcript",
    response_model=TranscriptOut,
    summary="Последняя транскрипция проекта",
)
def get_transcript(project_id: str, user: CurrentUser, session: SessionDep) -> TranscriptOut:
    transcript = transcripts_service.get_transcript_for_user(session, user, project_id)
    return _transcript_out(transcript)


@router.patch(
    "/transcript/segments/{segment_id}",
    response_model=SegmentOut,
    summary="Исправить текст сегмента",
)
def update_segment(
    segment_id: str, payload: SegmentUpdate, user: CurrentUser, session: SessionDep
) -> SegmentOut:
    text = payload.text.strip()
    if not text:
        raise AppError(
            code="empty_text",
            message="The corrected text cannot be empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    segment = transcripts_service.update_segment_text(session, user, segment_id, text)
    return _segment_out(segment)
