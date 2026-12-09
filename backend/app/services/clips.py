"""Чтение и редактирование кандидатов клипа (ТЗ §5.7, §12.2)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.db.models.clip import CLIP_ACCEPTED, VALID_CLIP_STATUSES, ClipCandidate
from app.db.models.project import Project
from app.db.models.user import User
from app.services.access import require_workspace
from app.services.motion.look import CaptionLook


def get_project_for_user(session: Session, user: User, project_id: str) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise NotFoundError("project")
    require_workspace(session, user, project.workspace_id)
    return project


def list_clips(
    session: Session,
    user: User,
    project_id: str,
    *,
    statuses: list[str] | None = None,
) -> list[ClipCandidate]:
    project = get_project_for_user(session, user, project_id)
    stmt = select(ClipCandidate).where(ClipCandidate.project_id == project.id)
    if statuses:
        stmt = stmt.where(ClipCandidate.status.in_(statuses))
    stmt = stmt.order_by(ClipCandidate.editorial_score.desc(), ClipCandidate.start_ms.asc())
    return list(session.scalars(stmt))


def get_clip(session: Session, user: User, clip_id: str) -> ClipCandidate:
    clip = session.get(ClipCandidate, clip_id)
    if clip is None:
        raise NotFoundError("clip")
    project = session.get(Project, clip.project_id)
    if project is None:
        raise NotFoundError("clip")
    require_workspace(session, user, project.workspace_id)
    return clip


def create_manual_clip(
    session: Session,
    user: User,
    project_id: str,
    *,
    start_ms: int,
    end_ms: int,
    title: str,
    hook: str = "",
    description: str = "",
    clip_type: str = "story",
) -> ClipCandidate:
    """Ручной кандидат: пользователь сам выделил фрагмент (ТЗ §5.8: правка границ)."""
    project = get_project_for_user(session, user, project_id)
    if end_ms <= start_ms:
        raise AppError(
            code="invalid_bounds",
            message="The clip end must be after its start.",
            status_code=400,
        )
    clip = ClipCandidate(
        project_id=project.id,
        start_ms=start_ms,
        end_ms=end_ms,
        title=title.strip()[:200] or "Manual clip",
        hook=hook.strip()[:400],
        description=description.strip(),
        clip_type=clip_type,
        editorial_score=0,
        explanation="Created manually by the user.",
        transcript_snapshot="",
        status=CLIP_ACCEPTED,
        is_manual=True,
    )
    session.add(clip)
    session.commit()
    session.refresh(clip)
    return clip


def update_clip(session: Session, user: User, clip_id: str, payload: dict) -> ClipCandidate:
    clip = get_clip(session, user, clip_id)

    start_ms = int(payload.get("start_ms", clip.start_ms))
    end_ms = int(payload.get("end_ms", clip.end_ms))
    if end_ms <= start_ms:
        raise AppError(
            code="invalid_bounds",
            message="The clip end must be after its start.",
            status_code=400,
        )
    if start_ms < 0:
        raise AppError(
            code="invalid_bounds", message="The clip start cannot be negative.", status_code=400
        )

    status = payload.get("status")
    if status is not None and status not in VALID_CLIP_STATUSES:
        raise AppError(
            code="invalid_status",
            message=f"Status must be one of: {', '.join(sorted(VALID_CLIP_STATUSES))}.",
            status_code=400,
        )

    clip.start_ms = start_ms
    clip.end_ms = end_ms
    for field, max_length in (
        ("title", 200),
        ("hook", 400),
        ("description", 4000),
        ("clip_type", 24),
        ("explanation", 4000),
        ("edited_transcript", 8000),
    ):
        if field in payload and payload[field] is not None:
            setattr(clip, field, str(payload[field])[:max_length])
    apply_look(
        clip,
        look=payload.get("look"),
        motion_preset=payload.get("motion_preset"),
        captions=payload.get("captions"),
    )
    if status is not None:
        clip.status = status
    elif clip.is_manual is False and start_ms != clip.start_ms:
        # Пользователь изменил границы — это уже его выбор, а не предложение AI.
        clip.status = CLIP_ACCEPTED

    session.commit()
    session.refresh(clip)
    return clip


def apply_look(
    clip: ClipCandidate,
    *,
    look: dict | None = None,
    reset: bool = False,
    motion_preset: str | None = None,
    captions: bool | None = None,
) -> None:
    """Вид субтитров клипа: стиль-пресет, включение субтитров и правки `CaptionLook`."""
    if motion_preset is not None:
        clip.motion_preset = motion_preset
    if captions is not None:
        clip.captions_enabled = captions
    if look is None and not reset:
        return
    current = CaptionLook() if reset else CaptionLook.from_json((clip.edit_json or {}).get("look"))
    merged = current.merged(look or {})
    clip.edit_json = {**(clip.edit_json or {}), "look": merged.as_json()}


def apply_look_batch(
    session: Session,
    user: User,
    project_id: str,
    *,
    clip_ids: list[str],
    look: dict | None,
    reset: bool = False,
    motion_preset: str | None = None,
    captions: bool | None = None,
) -> list[ClipCandidate]:
    """Один вид для выбранных клипов или, если список пуст, для всех принятых."""
    get_project_for_user(session, user, project_id)
    query = select(ClipCandidate).where(ClipCandidate.project_id == project_id)
    if clip_ids:
        query = query.where(ClipCandidate.id.in_(clip_ids))
    else:
        query = query.where(ClipCandidate.status == CLIP_ACCEPTED)
    clips = list(session.scalars(query.order_by(ClipCandidate.start_ms)))
    if clip_ids and len(clips) != len(set(clip_ids)):
        # Чужой или удалённый клип: ничего не меняем, чтобы не применить стиль частично.
        raise NotFoundError("clip")
    for clip in clips:
        apply_look(clip, look=look, reset=reset, motion_preset=motion_preset, captions=captions)
    session.commit()
    for clip in clips:
        session.refresh(clip)
    return clips


def delete_clip(session: Session, user: User, clip_id: str) -> None:
    clip = get_clip(session, user, clip_id)
    session.delete(clip)
    session.commit()
