"""Товары: CRUD и извлечение фактов (ТЗ §6.1, §14.3)."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.db.models.product import (
    ATTRIBUTE_UNVERIFIED,
    CLAIM_UNSUPPORTED,
    Product,
    ProductAttribute,
    ProductClaim,
)
from app.db.models.user import User
from app.services.access import require_workspace

#: Подсказки, по которым строка описания считается атрибутом, а не утверждением.
ATTRIBUTE_HINTS = (
    "material",
    "colour",
    "color",
    "size",
    "weight",
    "capacity",
    "battery",
    "dimensions",
    "material",
    "материал",
    "цвет",
    "размер",
    "вес",
    "объём",
    "объем",
    "батарея",
)

_SENTENCE_RE = re.compile(r"[^.!?\n]+")


def create_product(
    session: Session,
    user: User,
    *,
    workspace_id: str,
    name: str,
    brand: str | None = None,
    category: str | None = None,
    target_market: str | None = None,
    language: str = "en",
    description: str = "",
    price: float | None = None,
    currency: str | None = None,
) -> Product:
    require_workspace(session, user, workspace_id)
    product = Product(
        workspace_id=workspace_id,
        name=name.strip()[:200],
        brand=(brand or None),
        category=(category or None),
        target_market=(target_market or None),
        language=language,
        description=description or "",
        price=price,
        currency=currency,
    )
    session.add(product)
    session.commit()
    session.refresh(product)
    return product


def list_products(session: Session, user: User, workspace_id: str) -> list[Product]:
    require_workspace(session, user, workspace_id)
    return list(
        session.scalars(
            select(Product)
            .where(Product.workspace_id == workspace_id)
            .order_by(Product.created_at.desc())
        )
    )


def get_product(session: Session, user: User, product_id: str) -> Product:
    product = session.get(Product, product_id)
    if product is None:
        raise NotFoundError("product")
    require_workspace(session, user, product.workspace_id)
    return product


def update_product(
    session: Session, user: User, product_id: str, payload: dict[str, Any]
) -> Product:
    product = get_product(session, user, product_id)
    for field in ("name", "brand", "category", "target_market", "language", "description"):
        if field in payload and payload[field] is not None:
            value = str(payload[field])
            setattr(product, field, value[:200] if field == "name" else value)
    for field in ("price", "currency"):
        if field in payload:
            setattr(product, field, payload[field])
    session.commit()
    session.refresh(product)
    return product


def list_attributes(session: Session, product_id: str) -> list[ProductAttribute]:
    return list(
        session.scalars(
            select(ProductAttribute)
            .where(ProductAttribute.product_id == product_id)
            .order_by(ProductAttribute.attribute_name)
        )
    )


def list_claims(session: Session, product_id: str) -> list[ProductClaim]:
    return list(
        session.scalars(
            select(ProductClaim)
            .where(ProductClaim.product_id == product_id)
            .order_by(ProductClaim.created_at)
        )
    )


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_RE.findall(text) if part.strip()]


def _looks_like_attribute(sentence: str) -> bool:
    lowered = sentence.lower()
    if ":" in sentence:
        return True
    return any(hint in lowered for hint in ATTRIBUTE_HINTS)


def _extract_deterministic(session: Session, product: Product) -> dict[str, int]:
    """Раскладывает описание на атрибуты и утверждения.

    Ничего не подтверждает: извлечённое всегда попадает со статусом `unsupported`
    или `unverified` (ТЗ §14.3 — AI не может сам подтвердить характеристику).
    """
    existing_attributes = {
        (attribute.attribute_name.lower(), attribute.attribute_value.lower())
        for attribute in list_attributes(session, product.id)
    }
    existing_claims = {claim.claim_text.lower() for claim in list_claims(session, product.id)}

    attributes_created = 0
    claims_created = 0

    for sentence in _sentences(product.description):
        cleaned = " ".join(sentence.split())
        if len(cleaned) < 3:
            continue

        if _looks_like_attribute(cleaned):
            if ":" in cleaned:
                name, _, value = cleaned.partition(":")
            else:
                name, _, value = cleaned, "", ""
            name = (name.strip() or "feature")[:120]
            value = (value.strip() or cleaned)[:400]
            key = (name.lower(), value.lower())
            if key in existing_attributes:
                continue
            session.add(
                ProductAttribute(
                    product_id=product.id,
                    attribute_name=name,
                    attribute_value=value,
                    source_type="extracted",
                    source_reference="product.description",
                    status=ATTRIBUTE_UNVERIFIED,
                )
            )
            existing_attributes.add(key)
            attributes_created += 1
            continue

        if cleaned.lower() in existing_claims:
            continue
        session.add(
            ProductClaim(
                product_id=product.id,
                claim_text=cleaned[:600],
                claim_type="feature",
                supporting_attribute_ids=[],
                status=CLAIM_UNSUPPORTED,
                note="Extracted from the description; needs user confirmation.",
            )
        )
        existing_claims.add(cleaned.lower())
        claims_created += 1

    session.commit()
    return {"attributes_created": attributes_created, "claims_created": claims_created}


def attach_image(session: Session, user: User, product_id: str, asset_id: str) -> Product:
    """Привязывает оригинальное изображение товара (ТЗ §6.2: защищённый слой)."""
    from app.db.models.media import MediaAsset

    product = get_product(session, user, product_id)
    asset = session.get(MediaAsset, asset_id)
    if asset is None or asset.workspace_id != product.workspace_id:
        raise NotFoundError("asset")
    if asset.asset_type not in {"image", "logo"}:
        raise AppError(
            code="unsupported_asset_type",
            message="Attach an image of the product, not another file type.",
            status_code=400,
        )
    ids = list(product.image_asset_ids or [])
    if asset.id not in ids:
        ids.append(asset.id)
    product.image_asset_ids = ids
    session.commit()
    session.refresh(product)
    return product


def _persist_extracted(session: Session, product: Product, parsed) -> dict[str, int]:
    """Сохраняет факты от модели. Статусы всегда недоверенные (ТЗ §14.3)."""

    existing_attributes = {
        (attribute.attribute_name.lower(), attribute.attribute_value.lower())
        for attribute in list_attributes(session, product.id)
    }
    existing_claims = {claim.claim_text.lower() for claim in list_claims(session, product.id)}
    attributes_created = 0
    claims_created = 0

    for attribute in parsed.attributes:
        key = (attribute.name.strip().lower(), attribute.value.strip().lower())
        if not key[0] or not key[1] or key in existing_attributes:
            continue
        session.add(
            ProductAttribute(
                product_id=product.id,
                attribute_name=attribute.name.strip()[:120],
                attribute_value=attribute.value.strip()[:400],
                source_type="extracted",
                source_reference="product.description",
                status=ATTRIBUTE_UNVERIFIED,
            )
        )
        existing_attributes.add(key)
        attributes_created += 1

    for claim in parsed.claims:
        key = claim.text.strip().lower()
        if not key or key in existing_claims:
            continue
        session.add(
            ProductClaim(
                product_id=product.id,
                claim_text=claim.text.strip()[:600],
                claim_type=claim.type,
                supporting_attribute_ids=[],
                status=CLAIM_UNSUPPORTED,
                note="Extracted from the description; needs user confirmation.",
            )
        )
        existing_claims.add(key)
        claims_created += 1

    session.commit()
    return {
        "attributes_created": attributes_created,
        "claims_created": claims_created,
        "extractor": "llm",
    }


def extract_facts(session: Session, product: Product, llm=None) -> dict[str, int]:
    """Извлекает факты: сначала модель, при любой проблеме — детерминированный разбор."""
    from app.services.prompts.product_facts import (
        SYSTEM_PROMPT,
        FactExtraction,
        build_user_prompt,
        output_schema,
    )

    if llm is not None and product.description.strip():
        try:
            raw = llm.complete_json(
                system_prompt=SYSTEM_PROMPT,
                user_prompt=build_user_prompt(product.description, product.language),
                json_schema=output_schema(),
                max_tokens=1500,
            )
            parsed = FactExtraction.model_validate(raw)
        except Exception:  # noqa: BLE001 - любой сбой провайдера не должен ломать задание
            parsed = None
        if parsed is not None and (parsed.attributes or parsed.claims):
            return _persist_extracted(session, product, parsed)

    result = _extract_deterministic(session, product)
    result["extractor"] = "deterministic"
    return result
