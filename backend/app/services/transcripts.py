"""Хранение и правка транскриптов (ТЗ §5.2, §13).

- Новая транскрипция всегда создаётся новой версией: старые не затираются.
- Пользовательская правка меняет `text`, оставляя `original_text` неизменным.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.stt.base import SttResult
from app.core.errors import NotFoundError
from app.db.models.project import Project
from app.db.models.transcript import (
    TRANSCRIPT_READY,
    Transcript,
    TranscriptSegment,
    TranscriptWord,
)
from app.db.models.user import User
from app.services.access import require_workspace


def save_transcript(
    session: Session,
    *,
    project_id: str,
    asset_id: str | None,
    result: SttResult,
) -> Transcript:
    previous = session.scalar(
        select(Transcript.version)
        .where(Transcript.project_id == project_id)
        .order_by(Transcript.version.desc())
        .limit(1)
    )
    transcript = Transcript(
        project_id=project_id,
        asset_id=asset_id,
        language=result.language,
        provider=result.provider,
        model_name=result.model,
        duration_ms=result.duration_ms,
        status=TRANSCRIPT_READY,
        version=(previous or 0) + 1,
        word_count=result.word_count,
        raw_json=result.raw or {},
    )
    session.add(transcript)
    session.flush()

    for index, segment in enumerate(result.segments):
        row = TranscriptSegment(
            transcript_id=transcript.id,
            segment_index=index,
            speaker_id=segment.speaker_id,
            start_ms=segment.start_ms,
            end_ms=segment.end_ms,
            text=segment.text,
            original_text=segment.text,
            confidence=segment.confidence,
        )
        session.add(row)
        session.flush()
        for word_index, word in enumerate(segment.words):
            session.add(
                TranscriptWord(
                    segment_id=row.id,
                    word_index=word_index,
                    start_ms=word.start_ms,
                    end_ms=word.end_ms,
                    word=word.word,
                    confidence=word.confidence,
                )
            )

    session.commit()
    session.refresh(transcript)
    return transcript


def latest_transcript(session: Session, project_id: str) -> Transcript | None:
    return session.scalar(
        select(Transcript)
        .where(Transcript.project_id == project_id)
        .order_by(Transcript.version.desc())
        .limit(1)
    )


def get_transcript_for_user(session: Session, user: User, project_id: str) -> Transcript:
    project = session.get(Project, project_id)
    if project is None:
        raise NotFoundError("project")
    require_workspace(session, user, project.workspace_id)
    transcript = latest_transcript(session, project_id)
    if transcript is None:
        raise NotFoundError("transcript")
    return transcript


def get_segment_for_user(session: Session, user: User, segment_id: str) -> TranscriptSegment:
    segment = session.get(TranscriptSegment, segment_id)
    if segment is None:
        raise NotFoundError("transcript segment")
    transcript = session.get(Transcript, segment.transcript_id)
    if transcript is None:
        raise NotFoundError("transcript segment")
    project = session.get(Project, transcript.project_id)
    if project is None:
        raise NotFoundError("transcript segment")
    require_workspace(session, user, project.workspace_id)
    return segment


def update_segment_text(
    session: Session, user: User, segment_id: str, text: str
) -> TranscriptSegment:
    segment = get_segment_for_user(session, user, segment_id)
    cleaned = " ".join(text.split())
    if not cleaned:
        raise ValueError("empty text")
    if segment.original_text == segment.text:
        # Первая правка: фиксируем исходный машинный текст как есть.
        segment.original_text = segment.text
    segment.text = cleaned
    segment.is_edited = cleaned != segment.original_text
    session.commit()
    session.refresh(segment)
    return segment
