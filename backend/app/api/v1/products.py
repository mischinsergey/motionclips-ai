"""HTTP-контракт: Product Ad Studio — товар, факты и Truth Guard (ТЗ §12.3)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, status
from pydantic import Field, StringConstraints

from app.api.deps import CurrentUser, SessionDep
from app.db.models.product import Product, ProductAttribute, ProductClaim
from app.schemas.base import APIModel
from app.schemas.job import JobOut, job_to_out
from app.services import jobs as jobs_service
from app.services import products as products_service
from app.services import truth_guard
from app.worker.handlers import TASK_EXTRACT_FACTS

router = APIRouter(prefix="/products", tags=["products"])

Name = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class ProductCreate(APIModel):
    workspace_id: str
    name: Name
    brand: Annotated[str | None, StringConstraints(max_length=160)] = None
    category: Annotated[str | None, StringConstraints(max_length=120)] = None
    target_market: Annotated[str | None, StringConstraints(max_length=64)] = None
    language: Annotated[str, StringConstraints(max_length=8)] = "en"
    description: Annotated[str, StringConstraints(max_length=8000)] = ""
    price: float | None = Field(default=None, ge=0)
    currency: Annotated[str | None, StringConstraints(max_length=8)] = None


class ProductUpdate(APIModel):
    name: Name | None = None
    brand: str | None = None
    category: str | None = None
    target_market: str | None = None
    language: str | None = None
    description: Annotated[str | None, StringConstraints(max_length=8000)] = None
    price: float | None = Field(default=None, ge=0)
    currency: str | None = None


class ProductOut(APIModel):
    id: str
    workspace_id: str
    name: str
    brand: str | None
    category: str | None
    target_market: str | None
    language: str
    description: str
    price: float | None
    currency: str | None
    image_asset_ids: list[str]
    created_at: Any


class AttributeOut(APIModel):
    id: str
    attribute_name: str
    attribute_value: str
    source_type: str
    source_reference: str | None
    status: str


class ClaimOut(APIModel):
    id: str
    claim_text: str
    claim_type: str
    status: str
    evidence_reference: str | None
    supporting_attribute_ids: list[str]
    note: str | None


class ClaimUpdate(APIModel):
    status: Annotated[str, StringConstraints(max_length=16)]
    evidence: Annotated[str | None, StringConstraints(max_length=600)] = None
    note: Annotated[str | None, StringConstraints(max_length=2000)] = None


class TruthGuardOut(APIModel):
    summary: dict[str, Any]
    claims: list[ClaimOut]


def _product_out(product: Product) -> ProductOut:
    return ProductOut(
        id=product.id,
        workspace_id=product.workspace_id,
        name=product.name,
        brand=product.brand,
        category=product.category,
        target_market=product.target_market,
        language=product.language,
        description=product.description,
        price=product.price,
        currency=product.currency,
        image_asset_ids=product.image_asset_ids or [],
        created_at=product.created_at,
    )


def _claim_out(claim: ProductClaim) -> ClaimOut:
    return ClaimOut(
        id=claim.id,
        claim_text=claim.claim_text,
        claim_type=claim.claim_type,
        status=claim.status,
        evidence_reference=claim.evidence_reference,
        supporting_attribute_ids=claim.supporting_attribute_ids or [],
        note=claim.note,
    )


def _attribute_out(attribute: ProductAttribute) -> AttributeOut:
    return AttributeOut(
        id=attribute.id,
        attribute_name=attribute.attribute_name,
        attribute_value=attribute.attribute_value,
        source_type=attribute.source_type,
        source_reference=attribute.source_reference,
        status=attribute.status,
    )


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, user: CurrentUser, session: SessionDep) -> ProductOut:
    product = products_service.create_product(
        session,
        user,
        workspace_id=payload.workspace_id,
        name=payload.name,
        brand=payload.brand,
        category=payload.category,
        target_market=payload.target_market,
        language=payload.language,
        description=payload.description,
        price=payload.price,
        currency=payload.currency,
    )
    return _product_out(product)


@router.get("", response_model=list[ProductOut])
def list_products(workspace_id: str, user: CurrentUser, session: SessionDep) -> list[ProductOut]:
    return [
        _product_out(product)
        for product in products_service.list_products(session, user, workspace_id)
    ]


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: str, user: CurrentUser, session: SessionDep) -> ProductOut:
    return _product_out(products_service.get_product(session, user, product_id))


@router.patch("/{product_id}", response_model=ProductOut)
def update_product(
    product_id: str, payload: ProductUpdate, user: CurrentUser, session: SessionDep
) -> ProductOut:
    product = products_service.update_product(
        session, user, product_id, payload.model_dump(exclude_unset=True)
    )
    return _product_out(product)


@router.post(
    "/{product_id}/extract-facts",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Извлечь атрибуты и утверждения из описания",
)
def extract_facts(product_id: str, user: CurrentUser, session: SessionDep) -> JobOut:
    product = products_service.get_product(session, user, product_id)
    job = jobs_service.enqueue(
        session,
        workspace_id=product.workspace_id,
        task_type=TASK_EXTRACT_FACTS,
        payload={"product_id": product.id},
    )
    return job_to_out(job)


@router.get("/{product_id}/facts", response_model=list[AttributeOut])
def list_facts(product_id: str, user: CurrentUser, session: SessionDep) -> list[AttributeOut]:
    product = products_service.get_product(session, user, product_id)
    return [
        _attribute_out(attribute)
        for attribute in products_service.list_attributes(session, product.id)
    ]


@router.get("/{product_id}/claims", response_model=TruthGuardOut)
def list_claims(product_id: str, user: CurrentUser, session: SessionDep) -> TruthGuardOut:
    product = products_service.get_product(session, user, product_id)
    claims = products_service.list_claims(session, product.id)
    return TruthGuardOut(
        summary=truth_guard.guard_summary(claims),
        claims=[_claim_out(claim) for claim in claims],
    )


@router.post("/{product_id}/claims/{claim_id}/confirm", response_model=ClaimOut)
def confirm_claim(
    product_id: str,
    claim_id: str,
    payload: ClaimUpdate,
    user: CurrentUser,
    session: SessionDep,
) -> ClaimOut:
    product = products_service.get_product(session, user, product_id)
    claims = products_service.list_claims(session, product.id)
    claim = truth_guard.get_claim_or_404(claims, claim_id)
    truth_guard.apply_transition(
        claim, payload.status, evidence=payload.evidence, note=payload.note
    )
    session.commit()
    session.refresh(claim)
    return _claim_out(claim)


@router.post("/{product_id}/images", response_model=ProductOut, summary="Привязать фото товара")
def attach_image(
    product_id: str, asset_id: str, user: CurrentUser, session: SessionDep
) -> ProductOut:
    return _product_out(products_service.attach_image(session, user, product_id, asset_id))
