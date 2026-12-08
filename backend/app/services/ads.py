"""Рекламные концепции и storyboard с жёстким допуском только подтверждённых фактов.

Правило §14.4: любое фактическое утверждение в сценарии должно ссылаться на
подтверждённый claim. Здесь это не пожелание, а проверка на входе (`approved_claim_ids`)
и на выходе (`used_claim_ids` ⊆ usable claims).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.db.models.ad import AdBrief, AdConcept, Storyboard, StoryboardScene
from app.db.models.product import USABLE_CLAIM_STATUSES, Product, ProductClaim
from app.services import truth_guard

SCENE_TEMPLATES = [
    ("hook", "Hook", "Open with the problem the product solves.", "close_up"),
    ("context", "Context", "Show the situation where the product is used.", "lifestyle"),
    ("product", "Product", "Introduce the product with its real look.", "product_center"),
    ("benefits", "Benefits", "Show only confirmed features.", "feature_cards"),
    ("proof", "Proof", "Show real footage or the confirmed facts.", "product_detail"),
    ("cta", "Call to action", "Clear next step for the viewer.", "cta_card"),
]

CONCEPT_TYPES = ["product_showcase", "feature_highlights", "problem_solution"]


def _usable_claim_ids(claims: list[ProductClaim]) -> set[str]:
    return {claim.id for claim in claims if claim.status in USABLE_CLAIM_STATUSES}


def create_brief(
    session: Session,
    product: Product,
    *,
    platform: str,
    objective: str,
    target_audience: str = "",
    tone: str = "friendly",
    language: str = "en",
    market: str | None = None,
    duration_seconds: int = 30,
    cta: str = "",
    approved_claim_ids: list[str] | None = None,
) -> AdBrief:
    claims = list(
        session.scalars(select(ProductClaim).where(ProductClaim.product_id == product.id))
    )
    usable = _usable_claim_ids(claims)
    requested = list(approved_claim_ids or [])

    unknown = [claim_id for claim_id in requested if claim_id not in {claim.id for claim in claims}]
    if unknown:
        raise NotFoundError("claim")
    not_usable = [claim_id for claim_id in requested if claim_id not in usable]
    if not_usable:
        # Неподтверждённое утверждение нельзя даже положить в бриф.
        raise AppError(
            code="claim_not_confirmed",
            message=(
                "Some claims are not confirmed yet. Confirm them with a source before "
                "using them in an ad brief."
            ),
            status_code=409,
            details={"claim_ids": not_usable},
        )

    brief = AdBrief(
        product_id=product.id,
        platform=platform,
        objective=objective,
        target_audience=target_audience[:300],
        tone=tone,
        language=language,
        market=market,
        duration_seconds=max(5, min(180, duration_seconds)),
        cta=cta[:200],
        approved_claim_ids=requested or sorted(usable),
    )
    session.add(brief)
    session.commit()
    session.refresh(brief)
    return brief


def _claims_by_id(session: Session, product_id: str) -> dict[str, ProductClaim]:
    claims = session.scalars(select(ProductClaim).where(ProductClaim.product_id == product_id))
    return {claim.id: claim for claim in claims}


def generate_concepts(session: Session, brief: AdBrief, product: Product) -> list[AdConcept]:
    """Создаёт 3 концепции. В сценарий попадают только подтверждённые утверждения."""
    claims = _claims_by_id(session, product.id)
    approved = [claims[claim_id] for claim_id in brief.approved_claim_ids if claim_id in claims]
    usable = [claim for claim in approved if claim.status in USABLE_CLAIM_STATUSES]

    warnings: list[dict[str, Any]] = []
    if not usable:
        warnings.append(
            {
                "code": "no_confirmed_claims",
                "message": (
                    "No confirmed claims: the script avoids factual promises and uses "
                    "only framing and the call to action."
                ),
            }
        )

    created: list[AdConcept] = []
    for index, concept_type in enumerate(CONCEPT_TYPES):
        claim_slice = usable[index : index + 2] or []
        feature_lines = [claim.claim_text for claim in claim_slice]
        title = {
            "product_showcase": f"{product.name}: see it up close",
            "feature_highlights": f"{product.name}: what it actually does",
            "problem_solution": f"A calmer way with {product.name}",
        }[concept_type]

        hook = {
            "product_showcase": f"Meet {product.name}.",
            "feature_highlights": f"Three things about {product.name}.",
            "problem_solution": "Here is the situation everyone knows.",
        }[concept_type]

        script_parts = [hook]
        if concept_type == "problem_solution":
            script_parts.append(f"When that happens, {product.name} is the option to check.")
        else:
            script_parts.append(f"{product.name} — the product itself, without retouching.")
        for line in feature_lines:
            script_parts.append(f"Confirmed: {line}")
        if brief.cta:
            script_parts.append(brief.cta)
        script = "\n".join(script_parts)

        concept = AdConcept(
            ad_brief_id=brief.id,
            title=title,
            hook=hook[:400],
            script=script,
            concept_type=concept_type,
            status="proposed",
            used_claim_ids=[claim.id for claim in claim_slice],
            warnings=list(warnings),
        )
        session.add(concept)
        created.append(concept)

    session.commit()
    for concept in created:
        session.refresh(concept)
    return created


def generate_storyboard(
    session: Session, concept: AdConcept, brief: AdBrief, product: Product
) -> tuple[Storyboard, list[StoryboardScene]]:
    claims = _claims_by_id(session, product.id)
    usable = [
        claims[claim_id]
        for claim_id in concept.used_claim_ids
        if claim_id in claims and claims[claim_id].status in USABLE_CLAIM_STATUSES
    ]

    total_ms = brief.duration_seconds * 1000
    scene_count = min(len(SCENE_TEMPLATES), max(3, brief.duration_seconds // 5))
    templates = SCENE_TEMPLATES[:scene_count]
    base = total_ms // scene_count

    storyboard = Storyboard(ad_concept_id=concept.id, version=1, status="draft")
    session.add(storyboard)
    session.flush()

    scenes: list[StoryboardScene] = []
    for index, (kind, label, description, layout) in enumerate(templates):
        claim = usable[index % len(usable)] if usable else None
        voiceover = description
        on_screen = label
        if kind == "benefits" and claim is not None:
            voiceover = claim.claim_text
            on_screen = claim.claim_text[:120]
        elif kind == "cta":
            voiceover = brief.cta or "See the details on the product page."
            on_screen = brief.cta[:120] or "Learn more"
        elif kind == "hook":
            voiceover = concept.hook or description

        scene = StoryboardScene(
            storyboard_id=storyboard.id,
            scene_index=index,
            duration_ms=base,
            voiceover_text=voiceover[:800],
            on_screen_text=on_screen[:300],
            media_asset_ids=[],
            visual_layout=layout,
            motion_spec={"preset": "product_motion", "animation": "fade"},
            source_claim_ids=[claim.id] if claim is not None else [],
            warnings=[],
        )
        session.add(scene)
        scenes.append(scene)

    # Остаток длительности отдаём последней сцене, чтобы сумма совпадала с брифом.
    if scenes:
        scenes[-1].duration_ms = total_ms - base * (len(scenes) - 1)

    session.commit()
    session.refresh(storyboard)
    for scene in scenes:
        session.refresh(scene)
    return storyboard, scenes


def brief_for_product(session: Session, product_id: str, brief_id: str) -> AdBrief:
    brief = session.get(AdBrief, brief_id)
    if brief is None or brief.product_id != product_id:
        raise NotFoundError("ad brief")
    return brief


def concept_or_404(session: Session, concept_id: str) -> AdConcept:
    concept = session.get(AdConcept, concept_id)
    if concept is None:
        raise NotFoundError("ad concept")
    return concept


def storyboard_for_concept(session: Session, concept_id: str) -> Storyboard | None:
    return session.scalar(
        select(Storyboard)
        .where(Storyboard.ad_concept_id == concept_id)
        .order_by(Storyboard.version.desc())
        .limit(1)
    )


def guard_check(concept: AdConcept, claims: dict[str, ProductClaim]) -> dict[str, Any]:
    """Проверяет, что все использованные утверждения действительно подтверждены."""
    permitted = truth_guard.usable_claims(list(claims.values()))
    permitted_ids = {claim.id for claim in permitted}
    unconfirmed = [claim_id for claim_id in concept.used_claim_ids if claim_id not in permitted_ids]
    return {"ok": not unconfirmed, "unconfirmed_claim_ids": unconfirmed}


def update_concept(session: Session, concept: AdConcept, payload: dict) -> AdConcept:
    """Правка сценария пользователем (ТЗ §6.4): текст меняется, ссылки на факты — нет."""
    for field, limit in (("title", 200), ("hook", 400), ("script", 4000)):
        if field in payload and payload[field] is not None:
            setattr(concept, field, str(payload[field])[:limit])
    if "status" in payload and payload["status"] in {"proposed", "approved", "rejected"}:
        concept.status = payload["status"]
    session.commit()
    session.refresh(concept)
    return concept
