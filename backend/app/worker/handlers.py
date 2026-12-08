"""Обработчики фоновых заданий.

Обработчик — обычная функция от ``JobContext``: читает payload, отчитывается о прогрессе,
возвращает результат для сохранения в задании. Ожидаемые ошибки поднимают ``JobError``
с безопасным текстом для пользователя; всё остальное считается внутренней ошибкой.
"""

from __future__ import annotations

import logging
import shutil
import tempfile
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.llm import LlmError, get_llm_provider
from app.adapters.media.base import MediaProbe, MediaProbeError
from app.adapters.queue.base import JobError, Queue
from app.adapters.storage.base import Storage, StorageError
from app.adapters.stt import SttError, get_stt_provider
from app.adapters.tts import get_tts_provider
from app.core.config import settings
from app.core.security import utcnow
from app.db.models.ad import AdBrief, AdConcept, StoryboardScene
from app.db.models.clip import ClipCandidate
from app.db.models.job import Job
from app.db.models.media import (
    ASSET_READY,
    ASSET_REJECTED,
    UPLOAD_EXPIRED,
    UPLOAD_INITIATED,
    MediaAsset,
    UploadSession,
)
from app.db.models.product import Product
from app.db.models.project import Project
from app.db.models.transcript import Transcript
from app.services import usage as usage_service
from app.services.ad_render import ad_storage_key, render_ad
from app.services.ads import storyboard_for_concept
from app.services.audio import AudioExtractionError, extract_audio
from app.services.clip_analysis import analyze_transcript
from app.services.clip_preview import render_clip_preview
from app.services.exports import render_clip_export
from app.services.jobs import enqueue
from app.services.media_rules import check_media, media_warnings
from app.services.preview_render import PreviewRenderError
from app.services.products import extract_facts
from app.services.transcripts import save_transcript

logger = logging.getLogger(__name__)

TASK_PROBE_ASSET = "media.probe_asset"
TASK_CLEANUP_UPLOADS = "uploads.cleanup_expired"
TASK_TRANSCRIBE = "media.transcribe"
TASK_CLIP_ANALYSIS = "clip.analyze"
TASK_PREVIEW_RENDER = "clip.preview_render"
TASK_RENDER_EXPORT = "clip.render_export"
TASK_EXTRACT_FACTS = "product.extract_facts"
TASK_RENDER_AD = "ad.render"


@dataclass(slots=True)
class JobContext:
    job: Job
    session: Session
    queue: Queue
    storage: Storage
    probe: MediaProbe

    @property
    def payload(self) -> dict[str, Any]:
        return self.job.payload_json or {}

    def report(self, percent: int, message: str | None = None) -> None:
        self.queue.report_progress(self.session, self.job, percent, message)


Handler = Callable[[JobContext], dict[str, Any]]

_HANDLERS: dict[str, Handler] = {}


def task(name: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        _HANDLERS[name] = handler
        return handler

    return register


def get_handler(task_type: str) -> Handler | None:
    return _HANDLERS.get(task_type)


def registered_tasks() -> list[str]:
    return sorted(_HANDLERS)


def _materialize(storage: Storage, key: str) -> tuple[Path, Path | None]:
    """Возвращает локальный путь к объекту и временный каталог, если он создан."""
    try:
        return storage.local_path(key), None
    except StorageError:
        pass
    temp_dir = Path(tempfile.mkdtemp(prefix="motionclips-job-"))
    suffix = Path(key).suffix or ".bin"
    target = temp_dir / f"object{suffix}"
    with storage.open_read(key) as source, target.open("wb") as destination:
        shutil.copyfileobj(source, destination, 1024 * 1024)
    return target, temp_dir


@task(TASK_PROBE_ASSET)
def probe_asset(ctx: JobContext) -> dict[str, Any]:
    """Перечитывает метаданные существующего ресурса (нужно после прямой загрузки в S3)."""
    asset_id = ctx.payload.get("asset_id")
    if not asset_id:
        raise JobError(
            "invalid_payload",
            "This job is missing the asset to inspect.",
            retryable=False,
        )

    asset = ctx.session.get(MediaAsset, asset_id)
    if asset is None:
        raise JobError("asset_not_found", "The media file no longer exists.", retryable=False)
    if asset.workspace_id != ctx.job.workspace_id:
        raise JobError("asset_not_found", "The media file no longer exists.", retryable=False)

    ctx.report(10, "Reading media metadata")
    path, temp_dir = _materialize(ctx.storage, asset.storage_key)
    try:
        try:
            info = ctx.probe.probe(path)
        except MediaProbeError as exc:
            asset.status = ASSET_REJECTED
            asset.failure_code = exc.code
            asset.failure_message = exc.message
            ctx.session.commit()
            raise JobError(exc.code, exc.message, retryable=False) from exc
    finally:
        if temp_dir is not None:
            shutil.rmtree(temp_dir, ignore_errors=True)

    ctx.report(70, "Saving metadata")
    asset.duration_ms = info.duration_ms
    asset.width = info.width
    asset.height = info.height
    asset.fps = info.fps
    asset.video_codec = info.video_codec
    asset.audio_codec = info.audio_codec
    asset.audio_streams = info.audio_streams
    asset.probe_json = info.raw or {}
    asset.warnings = media_warnings(
        height=info.height, duration_ms=info.duration_ms, asset_type=asset.asset_type
    )

    rejection = check_media(asset.asset_type, info)
    if rejection is not None:
        code, message = rejection
        asset.status = ASSET_REJECTED
        asset.failure_code = code
        asset.failure_message = message
        ctx.session.commit()
        raise JobError(code, message, retryable=False)

    asset.status = ASSET_READY
    asset.failure_code = None
    asset.failure_message = None
    ctx.session.commit()
    ctx.report(100, "Metadata updated")
    return {
        "asset_id": asset.id,
        "duration_ms": asset.duration_ms,
        "width": asset.width,
        "height": asset.height,
        "fps": asset.fps,
        "audio_streams": asset.audio_streams,
    }


@task(TASK_CLEANUP_UPLOADS)
def cleanup_expired_uploads(ctx: JobContext) -> dict[str, Any]:
    """Освобождает временные части незавершённых загрузок (ТЗ §11.4: контроль storage)."""
    now = utcnow()
    sessions = list(
        ctx.session.scalars(select(UploadSession).where(UploadSession.status == UPLOAD_INITIATED))
    )
    expired = 0
    removed_parts = 0
    for index, upload in enumerate(sessions, start=1):
        expires_at = upload.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=now.tzinfo)
        if expires_at > now:
            continue
        ctx.storage.discard_upload(upload.upload_key)
        upload.status = UPLOAD_EXPIRED
        upload.updated_at = now
        expired += 1
        removed_parts += 1
        ctx.report(int(index / max(1, len(sessions)) * 100), "Removing expired uploads")
    ctx.session.commit()
    return {"expired_uploads": expired, "cleaned": removed_parts}


def describe_failure(exc: BaseException) -> tuple[str, str, str, bool]:
    """Разделяет безопасное сообщение, внутренние подробности и признак повтора."""
    if isinstance(exc, JobError):
        return exc.code, exc.user_message, exc.internal or "", exc.retryable
    return (
        "internal_error",
        "Something went wrong while processing this job. It will be retried.",
        traceback.format_exc()[:4000],
        True,
    )


@task(TASK_TRANSCRIBE)
def transcribe_asset(ctx: JobContext) -> dict[str, Any]:
    """Извлекает аудио и распознаёт речь с таймкодами (ТЗ §5.1, §5.2)."""
    project_id = ctx.payload.get("project_id")
    asset_id = ctx.payload.get("asset_id")
    language = ctx.payload.get("language")
    if not project_id or not asset_id:
        raise JobError(
            "invalid_payload",
            "This job is missing the project or the source file.",
            retryable=False,
        )

    project = ctx.session.get(Project, project_id)
    if project is None or project.workspace_id != ctx.job.workspace_id:
        raise JobError("project_not_found", "This project no longer exists.", retryable=False)

    asset = ctx.session.get(MediaAsset, asset_id)
    if asset is None or asset.workspace_id != ctx.job.workspace_id:
        raise JobError("asset_not_found", "The source file no longer exists.", retryable=False)

    ctx.report(5, "Preparing audio")
    source_path, source_temp = _materialize(ctx.storage, asset.storage_key)
    work_dir = Path(tempfile.mkdtemp(prefix="motionclips-stt-"))
    try:
        audio_path = extract_audio(source_path, work_dir / "audio.wav")
        ctx.report(20, "Audio ready")

        provider = get_stt_provider()
        try:
            result = provider.transcribe(audio_path, language=language, progress=ctx.report)
        except SttError as exc:
            # Сбой загрузки модели может быть временным; нечитаемый файл — нет.
            raise JobError(
                exc.code,
                exc.message,
                exc.internal,
                retryable=exc.code == "stt_unavailable",
            ) from exc
        except AudioExtractionError as exc:
            raise JobError(exc.code, exc.message, exc.internal, retryable=False) from exc
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        if source_temp is not None:
            shutil.rmtree(source_temp, ignore_errors=True)

    ctx.report(96, "Saving transcript")
    transcript = save_transcript(
        ctx.session, project_id=project.id, asset_id=asset.id, result=result
    )
    ctx.report(98, "Transcript ready")

    # ТЗ §12.2: анализ проекта = транскрипция + поиск клипов. Второе задание ставится
    # отдельно, чтобы у него были собственные повторы и прогресс в интерфейсе.
    clip_job = enqueue(
        ctx.session,
        workspace_id=project.workspace_id,
        project_id=project.id,
        task_type=TASK_CLIP_ANALYSIS,
        payload={
            "project_id": project.id,
            "transcript_id": transcript.id,
            "instructions": ctx.payload.get("instructions"),
            "max_candidates": ctx.payload.get("max_candidates"),
        },
        idempotency_key=f"clips:{transcript.id}",
    )
    return {
        "clip_job_id": clip_job.id,
        "transcript_id": transcript.id,
        "version": transcript.version,
        "language": transcript.language,
        "provider": transcript.provider,
        "segments": len(result.segments),
        "words": transcript.word_count,
        "duration_ms": transcript.duration_ms,
    }


@task(TASK_CLIP_ANALYSIS)
def analyze_clips(ctx: JobContext) -> dict[str, Any]:
    """Ищет короткие фрагменты в готовом транскрипте (ТЗ §5.3–§5.5)."""
    project_id = ctx.payload.get("project_id")
    transcript_id = ctx.payload.get("transcript_id")
    instructions = ctx.payload.get("instructions")
    if not project_id or not transcript_id:
        raise JobError(
            "invalid_payload",
            "This job is missing the project or the transcript.",
            retryable=False,
        )

    project = ctx.session.get(Project, project_id)
    if project is None or project.workspace_id != ctx.job.workspace_id:
        raise JobError("project_not_found", "This project no longer exists.", retryable=False)

    transcript = ctx.session.get(Transcript, transcript_id)
    if transcript is None or transcript.project_id != project.id:
        raise JobError("transcript_not_found", "The transcript no longer exists.", retryable=False)

    ctx.report(15, "Asking the editor model for moments")
    try:
        outcome = analyze_transcript(
            ctx.session,
            project=project,
            transcript=transcript,
            llm=get_llm_provider(),
            instructions=instructions,
            max_candidates=int(ctx.payload.get("max_candidates") or 8),
            # Повторный анализ заменяет прежние предложения AI, ручные клипы не трогаем.
            replace_existing=True,
        )
    except LlmError as exc:
        raise JobError(exc.code, exc.message, exc.internal, retryable=exc.retryable) from exc
    except ValidationError as exc:
        raise JobError(
            "invalid_model_output",
            "The AI returned a result we could not use. The job will be retried.",
            internal=str(exc)[:1000],
        ) from exc

    ctx.report(96, "Charging actual token usage")
    # ТЗ §11.3: списываем фактический расход, а не оценку. Резерв уже сделан при постановке;
    # разница между резервом и фактом возвращается на баланс внутри usage.charge.
    actual_credits = usage_service.credits_for_tokens(outcome.tokens)
    if actual_credits > 0:
        usage_service.charge(
            ctx.session,
            usage_service.find_reservation(ctx.session, ctx.job.id),
            actual=actual_credits,
        )

    ctx.report(100, "Clips ready")
    return {
        "project_id": project.id,
        "transcript_id": transcript.id,
        "created": len(outcome.created),
        "skipped": outcome.skipped[:10],
        "llm_provider": outcome.llm_provider,
        "llm_model": outcome.llm_model,
        "prompt_version": outcome.prompt_version,
        "tokens": outcome.tokens,
        "credits_charged": actual_credits,
    }


@task(TASK_PREVIEW_RENDER)
def render_clip_preview_task(ctx: JobContext) -> dict[str, Any]:
    """Рендерит вертикальное превью клипа (ТЗ §5.9, §9.1)."""
    clip_id = ctx.payload.get("clip_id")
    if not clip_id:
        raise JobError(
            "invalid_payload", "This job is missing the clip to render.", retryable=False
        )

    clip = ctx.session.get(ClipCandidate, clip_id)
    if clip is None:
        raise JobError("clip_not_found", "This clip no longer exists.", retryable=False)

    project = ctx.session.get(Project, clip.project_id)
    if project is None or project.workspace_id != ctx.job.workspace_id:
        raise JobError("clip_not_found", "This clip no longer exists.", retryable=False)

    try:
        return render_clip_preview(
            ctx.session,
            clip=clip,
            storage=ctx.storage,
            progress=ctx.report,
        )
    except PreviewRenderError as exc:
        clip.preview_status = "failed"
        clip.preview_error = exc.message[:500]
        ctx.session.commit()
        # Повторять бессмысленно: причина либо в файле, либо в настройках клипа.
        raise JobError(exc.code, exc.message, exc.internal, retryable=False) from exc


@task(TASK_RENDER_EXPORT)
def render_export_task(ctx: JobContext) -> dict[str, Any]:
    """Финальный рендер клипа 1080×1920 (ТЗ §9.1)."""
    clip_id = ctx.payload.get("clip_id")
    if not clip_id:
        raise JobError("invalid_payload", "This job is missing the clip.", retryable=False)

    clip = ctx.session.get(ClipCandidate, clip_id)
    if clip is None:
        raise JobError("clip_not_found", "This clip no longer exists.", retryable=False)
    project = ctx.session.get(Project, clip.project_id)
    if project is None or project.workspace_id != ctx.job.workspace_id:
        raise JobError("clip_not_found", "This clip no longer exists.", retryable=False)

    try:
        return render_clip_export(
            ctx.session,
            clip=clip,
            storage=ctx.storage,
            job_id=ctx.job.id,
            progress=ctx.report,
        )
    except PreviewRenderError as exc:
        raise JobError(exc.code, exc.message, exc.internal, retryable=False) from exc


@task(TASK_EXTRACT_FACTS)
def extract_product_facts(ctx: JobContext) -> dict[str, Any]:
    """Извлекает атрибуты и утверждения из описания товара (ТЗ §14.3)."""
    product_id = ctx.payload.get("product_id")
    if not product_id:
        raise JobError("invalid_payload", "This job is missing the product.", retryable=False)
    product = ctx.session.get(Product, product_id)
    if product is None or product.workspace_id != ctx.job.workspace_id:
        raise JobError("product_not_found", "This product no longer exists.", retryable=False)

    ctx.report(20, "Reading the product card")
    result = extract_facts(ctx.session, product, llm=get_llm_provider())
    ctx.report(100, "Facts extracted")
    return {"product_id": product.id, **result}


@task(TASK_RENDER_AD)
def render_ad_task(ctx: JobContext) -> dict[str, Any]:
    """Рендерит рекламный ролик из storyboard (ТЗ §6.6)."""
    concept_id = ctx.payload.get("concept_id")
    if not concept_id:
        raise JobError("invalid_payload", "This job is missing the concept.", retryable=False)

    concept = ctx.session.get(AdConcept, concept_id)
    if concept is None:
        raise JobError("concept_not_found", "This ad concept no longer exists.", retryable=False)
    brief = ctx.session.get(AdBrief, concept.ad_brief_id)
    product = ctx.session.get(Product, brief.product_id) if brief else None
    if brief is None or product is None or product.workspace_id != ctx.job.workspace_id:
        raise JobError("concept_not_found", "This ad concept no longer exists.", retryable=False)

    storyboard = storyboard_for_concept(ctx.session, concept.id)
    if storyboard is None:
        raise JobError(
            "storyboard_missing",
            "Generate a storyboard before rendering this concept.",
            retryable=False,
        )
    scenes = list(
        ctx.session.scalars(
            select(StoryboardScene)
            .where(StoryboardScene.storyboard_id == storyboard.id)
            .order_by(StoryboardScene.scene_index)
        )
    )

    try:
        result = render_ad(
            concept=concept,
            brief=brief,
            storyboard=storyboard,
            scenes=scenes,
            tts=get_tts_provider(settings.tts_provider),
            storage=ctx.storage,
            storage_key=ad_storage_key(product.workspace_id, concept.id),
            progress=ctx.report,
        )
    except PreviewRenderError as exc:
        raise JobError(exc.code, exc.message, exc.internal, retryable=False) from exc

    export = result["export"]
    ctx.session.add(export)
    ctx.session.commit()
    ctx.session.refresh(export)
    return {
        "export_id": export.id,
        "concept_id": concept.id,
        "width": export.width,
        "height": export.height,
        "duration_ms": export.duration_ms,
        "file_size": export.file_size,
        "tts": settings.tts_provider,
    }
