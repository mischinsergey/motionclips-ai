"""HTTP-контракт: Ad Brief, концепции и storyboard (ТЗ §12.3)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, status
from pydantic import Field, StringConstraints

from app.api.deps import CurrentUser, SessionDep
from app.db.models.ad import AdBrief, AdConcept, StoryboardScene
from app.schemas.base import APIModel
from app.schemas.job import JobOut, job_to_out
from app.services import ads as ads_service
from app.services import jobs as jobs_service
from app.services import products as products_service
from app.worker.handlers import TASK_RENDER_AD

router = APIRouter(tags=["ads"])


class BriefCreate(APIModel):
    platform: Annotated[str, StringConstraints(max_length=32)] = "tiktok"
    objective: Annotated[str, StringConstraints(max_length=32)] = "conversion"
    target_audience: Annotated[str, StringConstraints(max_length=300)] = ""
    tone: Annotated[str, StringConstraints(max_length=32)] = "friendly"
    language: Annotated[str, StringConstraints(max_length=8)] = "en"
    market: Annotated[str | None, StringConstraints(max_length=64)] = None
    duration_seconds: int = Field(default=30, ge=5, le=180)
    cta: Annotated[str, StringConstraints(max_length=200)] = ""
    approved_claim_ids: list[str] | None = None


class BriefOut(APIModel):
    id: str
    product_id: str
    platform: str
    objective: str
    target_audience: str
    tone: str
    language: str
    market: str | None
    duration_seconds: int
    cta: str
    approved_claim_ids: list[str]


class ConceptOut(APIModel):
    id: str
    ad_brief_id: str
    title: str
    hook: str
    script: str
    concept_type: str
    status: str
    used_claim_ids: list[str]
    warnings: list[dict[str, Any]]


class ConceptUpdate(APIModel):
    title: Annotated[str | None, StringConstraints(max_length=200)] = None
    hook: Annotated[str | None, StringConstraints(max_length=400)] = None
    script: Annotated[str | None, StringConstraints(max_length=4000)] = None
    status: Annotated[str | None, StringConstraints(max_length=16)] = None


class SceneOut(APIModel):
    id: str
    scene_index: int
    duration_ms: int
    voiceover_text: str
    on_screen_text: str
    visual_layout: str
    source_claim_ids: list[str]
    warnings: list[dict[str, Any]]


class StoryboardOut(APIModel):
    id: str
    ad_concept_id: str
    version: int
    status: str
    total_duration_ms: int
    scenes: list[SceneOut]


def _brief_out(brief: AdBrief) -> BriefOut:
    return BriefOut(
        id=brief.id,
        product_id=brief.product_id,
        platform=brief.platform,
        objective=brief.objective,
        target_audience=brief.target_audience,
        tone=brief.tone,
        language=brief.language,
        market=brief.market,
        duration_seconds=brief.duration_seconds,
        cta=brief.cta,
        approved_claim_ids=brief.approved_claim_ids or [],
    )


def _concept_out(concept: AdConcept) -> ConceptOut:
    return ConceptOut(
        id=concept.id,
        ad_brief_id=concept.ad_brief_id,
        title=concept.title,
        hook=concept.hook,
        script=concept.script,
        concept_type=concept.concept_type,
        status=concept.status,
        used_claim_ids=concept.used_claim_ids or [],
        warnings=concept.warnings or [],
    )


def _scene_out(scene: StoryboardScene) -> SceneOut:
    return SceneOut(
        id=scene.id,
        scene_index=scene.scene_index,
        duration_ms=scene.duration_ms,
        voiceover_text=scene.voiceover_text,
        on_screen_text=scene.on_screen_text,
        visual_layout=scene.visual_layout,
        source_claim_ids=scene.source_claim_ids or [],
        warnings=scene.warnings or [],
    )


@router.post(
    "/products/{product_id}/ad-briefs",
    response_model=BriefOut,
    status_code=status.HTTP_201_CREATED,
)
def create_brief(
    product_id: str, payload: BriefCreate, user: CurrentUser, session: SessionDep
) -> BriefOut:
    product = products_service.get_product(session, user, product_id)
    brief = ads_service.create_brief(
        session,
        product,
        platform=payload.platform,
        objective=payload.objective,
        target_audience=payload.target_audience,
        tone=payload.tone,
        language=payload.language,
        market=payload.market,
        duration_seconds=payload.duration_seconds,
        cta=payload.cta,
        approved_claim_ids=payload.approved_claim_ids,
    )
    return _brief_out(brief)


def _brief_for_user(session, user, product_id: str, brief_id: str) -> tuple[Any, AdBrief]:
    product = products_service.get_product(session, user, product_id)
    brief = ads_service.brief_for_product(session, product.id, brief_id)
    return product, brief


@router.post(
    "/products/{product_id}/ad-briefs/{brief_id}/generate-concepts",
    response_model=list[ConceptOut],
)
def generate_concepts(
    product_id: str, brief_id: str, user: CurrentUser, session: SessionDep
) -> list[ConceptOut]:
    product, brief = _brief_for_user(session, user, product_id, brief_id)
    concepts = ads_service.generate_concepts(session, brief, product)
    return [_concept_out(concept) for concept in concepts]


@router.get(
    "/products/{product_id}/ad-briefs/{brief_id}/concepts",
    response_model=list[ConceptOut],
)
def list_concepts(
    product_id: str, brief_id: str, user: CurrentUser, session: SessionDep
) -> list[ConceptOut]:
    _product, brief = _brief_for_user(session, user, product_id, brief_id)
    from sqlalchemy import select

    rows = session.scalars(select(AdConcept).where(AdConcept.ad_brief_id == brief.id))
    return [_concept_out(concept) for concept in rows]


@router.post(
    "/ad-concepts/{concept_id}/generate-storyboard",
    response_model=StoryboardOut,
)
def generate_storyboard(concept_id: str, user: CurrentUser, session: SessionDep) -> StoryboardOut:
    concept = ads_service.concept_or_404(session, concept_id)
    brief = session.get(AdBrief, concept.ad_brief_id)
    product = products_service.get_product(session, user, brief.product_id)
    storyboard, scenes = ads_service.generate_storyboard(session, concept, brief, product)
    return StoryboardOut(
        id=storyboard.id,
        ad_concept_id=concept.id,
        version=storyboard.version,
        status=storyboard.status,
        total_duration_ms=sum(scene.duration_ms for scene in scenes),
        scenes=[_scene_out(scene) for scene in scenes],
    )


@router.get("/ad-concepts/{concept_id}/storyboard", response_model=StoryboardOut)
def get_storyboard(concept_id: str, user: CurrentUser, session: SessionDep) -> StoryboardOut:
    concept = ads_service.concept_or_404(session, concept_id)
    brief = session.get(AdBrief, concept.ad_brief_id)
    products_service.get_product(session, user, brief.product_id)
    storyboard = ads_service.storyboard_for_concept(session, concept.id)
    if storyboard is None:
        from app.core.errors import NotFoundError

        raise NotFoundError("storyboard")
    from sqlalchemy import select

    scenes = list(
        session.scalars(
            select(StoryboardScene)
            .where(StoryboardScene.storyboard_id == storyboard.id)
            .order_by(StoryboardScene.scene_index)
        )
    )
    return StoryboardOut(
        id=storyboard.id,
        ad_concept_id=concept.id,
        version=storyboard.version,
        status=storyboard.status,
        total_duration_ms=sum(scene.duration_ms for scene in scenes),
        scenes=[_scene_out(scene) for scene in scenes],
    )


@router.post(
    "/ad-concepts/{concept_id}/render",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Отрендерить рекламный ролик из storyboard",
)
def render_ad(concept_id: str, user: CurrentUser, session: SessionDep) -> JobOut:
    concept = ads_service.concept_or_404(session, concept_id)
    brief = session.get(AdBrief, concept.ad_brief_id)
    product = products_service.get_product(session, user, brief.product_id)
    job = jobs_service.enqueue(
        session,
        workspace_id=product.workspace_id,
        task_type=TASK_RENDER_AD,
        payload={"concept_id": concept.id},
    )
    return job_to_out(job)


@router.get(
    "/products/{product_id}/exports",
    summary="Готовые рекламные ролики товара",
)
def list_product_exports(product_id: str, user: CurrentUser, session: SessionDep) -> list[dict]:
    from sqlalchemy import select

    from app.db.models.export import ExportAsset

    product = products_service.get_product(session, user, product_id)
    rows = session.scalars(
        select(ExportAsset)
        .where(ExportAsset.product_id == product.id)
        .order_by(ExportAsset.created_at.desc())
    )
    return [
        {
            "id": export.id,
            "ad_concept_id": export.ad_concept_id,
            "title": export.title,
            "width": export.width,
            "height": export.height,
            "duration_ms": export.duration_ms,
            "file_size": export.file_size,
            "status": export.status,
            "tts": (export.render_settings or {}).get("tts"),
            "created_at": export.created_at.isoformat() if export.created_at else None,
        }
        for export in rows
    ]


@router.patch("/ad-concepts/{concept_id}", response_model=ConceptOut, summary="Изменить сценарий")
def update_concept(
    concept_id: str, payload: ConceptUpdate, user: CurrentUser, session: SessionDep
) -> ConceptOut:
    concept = ads_service.concept_or_404(session, concept_id)
    brief = session.get(AdBrief, concept.ad_brief_id)
    products_service.get_product(session, user, brief.product_id)
    updated = ads_service.update_concept(session, concept, payload.model_dump(exclude_unset=True))
    return _concept_out(updated)
