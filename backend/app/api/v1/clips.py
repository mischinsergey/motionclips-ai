"""HTTP-контракт: кандидаты клипов (ТЗ §5.7, §12.2)."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import StreamingResponse

from app.adapters.storage.base import StorageError
from app.api.deps import CurrentUser, SessionDep, StorageDep
from app.core.config import settings
from app.core.errors import AppError, NotFoundError
from app.db.models.clip import ClipCandidate
from app.db.models.project import Project
from app.schemas.clip import (
    ClipCreate,
    ClipLookBatch,
    ClipOut,
    ClipsAnalyzeRequest,
    ClipUpdate,
    PreviewRequest,
    PreviewUrlOut,
)
from app.schemas.job import JobOut, job_to_out
from app.services import asset_access as asset_access_service
from app.services import asset_stream
from app.services import clips as clips_service
from app.services import jobs as jobs_service
from app.services.clips import get_project_for_user
from app.services.motion import list_presets
from app.services.motion.edit_plan import EditSettings
from app.services.motion.look import CaptionLook
from app.services.transcripts import latest_transcript
from app.worker.handlers import TASK_CLIP_ANALYSIS, TASK_PREVIEW_RENDER

router = APIRouter(tags=["clips"])


def _edit_out(clip: ClipCandidate) -> dict:
    """Настройки монтажа и итог последнего плана (без внутреннего кэша моментов)."""
    data = clip.edit_json or {}
    moments = data.get("moments") or {}
    return {
        "settings": EditSettings.from_json(data.get("settings")).as_json(),
        "look": CaptionLook.from_json(data.get("look")).as_json(),
        "last": data.get("last") or {},
        "moments": len(moments.get("items") or []),
    }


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
        crop_mode=clip.crop_mode,
        crop_offset=clip.crop_offset,
        preview_status=clip.preview_status,
        preview_width=clip.preview_width,
        preview_height=clip.preview_height,
        preview_error=clip.preview_error,
        preview_rendered_at=clip.preview_rendered_at,
        reframe=clip.reframe_json or {},
        motion_preset=clip.motion_preset,
        captions_enabled=clip.captions_enabled,
        composition=clip.composition_json or {},
        edit=_edit_out(clip),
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


@router.patch(
    "/projects/{project_id}/clip-candidates/look",
    response_model=list[ClipOut],
    summary="Один стиль субтитров для выбранных или всех принятых клипов",
)
def update_clips_look(
    project_id: str, payload: ClipLookBatch, user: CurrentUser, session: SessionDep
) -> list[ClipOut]:
    clips = clips_service.apply_look_batch(
        session,
        user,
        project_id,
        clip_ids=payload.clip_ids,
        look=payload.look,
        reset=payload.reset,
        motion_preset=payload.motion_preset,
        captions=payload.captions,
    )
    return [_to_out(clip) for clip in clips]


@router.delete(
    "/clip-candidates/{clip_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить кандидата",
)
def delete_clip(clip_id: str, user: CurrentUser, session: SessionDep) -> Response:
    clips_service.delete_clip(session, user, clip_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Auto Reframe и превью (Stage 8) ---------------------------------------


def _project_for_clip(session, clip: ClipCandidate) -> Project:
    project = session.get(Project, clip.project_id)
    if project is None:
        raise NotFoundError("project")
    return project


@router.post(
    "/clip-candidates/{clip_id}/preview",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Отрендерить вертикальное превью клипа",
)
def request_preview(
    clip_id: str,
    user: CurrentUser,
    session: SessionDep,
    payload: PreviewRequest | None = None,
) -> JobOut:
    clip = clips_service.get_clip(session, user, clip_id)
    project = _project_for_clip(session, clip)

    body = payload or PreviewRequest()
    if body.crop_mode is not None:
        clip.crop_mode = body.crop_mode
    if body.crop_offset is not None:
        clip.crop_offset = body.crop_offset
    if body.motion_preset is not None:
        clip.motion_preset = body.motion_preset
    if body.captions is not None:
        clip.captions_enabled = body.captions
    if body.pace is not None or body.remove_fillers is not None or body.zooms is not None:
        current = EditSettings.from_json((clip.edit_json or {}).get("settings"))
        updated = EditSettings(
            pace=body.pace if body.pace is not None else current.pace,
            remove_fillers=(
                body.remove_fillers if body.remove_fillers is not None else current.remove_fillers
            ),
            zooms=body.zooms if body.zooms is not None else current.zooms,
        )
        clip.edit_json = {**(clip.edit_json or {}), "settings": updated.as_json()}
    if body.look is not None:
        current_look = CaptionLook.from_json((clip.edit_json or {}).get("look"))
        clip.edit_json = {
            **(clip.edit_json or {}),
            "look": current_look.merged(body.look).as_json(),
        }
    clip.preview_status = "rendering"
    clip.preview_error = None
    session.commit()

    job = jobs_service.enqueue(
        session,
        workspace_id=project.workspace_id,
        project_id=project.id,
        task_type=TASK_PREVIEW_RENDER,
        payload={"clip_id": clip.id},
    )
    return job_to_out(job)


@router.post(
    "/clip-candidates/{clip_id}/preview-url",
    response_model=PreviewUrlOut,
    summary="Ссылка на готовое превью",
)
def preview_url(clip_id: str, user: CurrentUser, session: SessionDep) -> PreviewUrlOut:
    clip = clips_service.get_clip(session, user, clip_id)
    project = _project_for_clip(session, clip)
    if clip.preview_status != "ready" or not clip.preview_storage_key:
        raise AppError(
            code="preview_not_ready",
            message="The preview is not ready yet. Render it first.",
            status_code=status.HTTP_409_CONFLICT,
        )
    url, expires_at = asset_access_service.create_preview_access_url(
        clip.id, project.workspace_id, f"{settings.api_v1_prefix}/clip-candidates"
    )
    return PreviewUrlOut(url=url, expires_at=expires_at)


@router.get(
    "/clip-candidates/{clip_id}/preview",
    summary="Поток превью (поддерживает Range)",
    response_class=StreamingResponse,
)
def stream_preview(
    clip_id: str,
    token: str,
    request: Request,
    session: SessionDep,
    storage: StorageDep,
) -> Response:
    clip = asset_access_service.resolve_clip_from_token(session, clip_id, token)
    if not clip.preview_storage_key:
        raise NotFoundError("preview")

    try:
        path = storage.local_path(clip.preview_storage_key)
        size = path.stat().st_size
    except StorageError as exc:
        raise NotFoundError("preview") from exc

    try:
        parsed = asset_stream.parse_range(request.headers.get("range"), size)
    except asset_stream.InvalidRange:
        return Response(
            status_code=416,
            headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"},
        )

    if parsed is None:
        return StreamingResponse(
            asset_stream.iter_file_range(path, 0, size - 1),
            media_type="video/mp4",
            headers={
                **asset_stream.content_headers(size, "video/mp4"),
                "Content-Length": str(size),
            },
        )

    start, end = parsed
    return StreamingResponse(
        asset_stream.iter_file_range(path, start, end),
        status_code=206,
        media_type="video/mp4",
        headers={
            **asset_stream.content_headers(size, "video/mp4"),
            **asset_stream.range_headers(start, end, size),
        },
    )


@router.get(
    "/motion/presets",
    summary="Доступные визуальные пресеты",
)
def motion_presets(user: CurrentUser) -> list[dict[str, object]]:
    """Пресеты — данные: интерфейс показывает их без хардкода палитры на клиенте."""
    return list_presets()
