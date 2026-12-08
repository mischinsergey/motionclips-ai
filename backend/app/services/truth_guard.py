"""Product Truth Guard: правила перехода статусов и допуск к сценарию (ТЗ §6.2).

Модуль намеренно не содержит «умной» логики: он лишь фиксирует, какие переходы
допустимы и какие утверждения можно использовать. Это ключевой защитный слой продукта:
AI не может сам объявить характеристику подтверждённой (ТЗ §14.3).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.core.errors import AppError, NotFoundError
from app.db.models.product import (
    CLAIM_CONFIRMED,
    CLAIM_REJECTED,
    CLAIM_UNSUPPORTED,
    CLAIM_USER_CONFIRMED,
    USABLE_CLAIM_STATUSES,
    VALID_CLAIM_STATUSES,
    ProductClaim,
)

#: Разрешённые переходы. Из unsupported нельзя прыгнуть в confirmed.
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    CLAIM_UNSUPPORTED: {CLAIM_USER_CONFIRMED, CLAIM_REJECTED},
    CLAIM_USER_CONFIRMED: {CLAIM_CONFIRMED, CLAIM_REJECTED},
    CLAIM_CONFIRMED: {CLAIM_REJECTED},
    CLAIM_REJECTED: {CLAIM_USER_CONFIRMED},
}

#: Для перевода в confirmed обязательна ссылка на источник (ТЗ §6.2).
EVIDENCE_REQUIRED_FOR = {CLAIM_CONFIRMED}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def validate_transition(claim: ProductClaim, target: str, evidence: str | None) -> None:
    if target not in VALID_CLAIM_STATUSES:
        raise AppError(
            code="invalid_claim_status",
            message=f"Status must be one of: {', '.join(sorted(VALID_CLAIM_STATUSES))}.",
            status_code=400,
        )
    if target == claim.status:
        return
    if target not in ALLOWED_TRANSITIONS.get(claim.status, set()):
        raise AppError(
            code="claim_transition_not_allowed",
            message=(
                "This status change is not allowed: a claim must be confirmed by the user "
                "before it can be marked as evidence-backed."
            ),
            status_code=409,
        )
    if target in EVIDENCE_REQUIRED_FOR and not (evidence or claim.evidence_reference):
        raise AppError(
            code="claim_evidence_required",
            message="Add a source for this claim before marking it as confirmed.",
            status_code=400,
        )


def apply_transition(
    claim: ProductClaim, target: str, *, evidence: str | None = None, note: str | None = None
) -> ProductClaim:
    validate_transition(claim, target, evidence)
    claim.status = target
    if evidence:
        claim.evidence_reference = evidence[:600]
    if note is not None:
        claim.note = note[:2000]
    claim.verified_at = _utcnow() if target in USABLE_CLAIM_STATUSES else None
    return claim


def usable_claims(claims: list[ProductClaim]) -> list[ProductClaim]:
    """Утверждения, которые можно класть в рекламный сценарий."""
    return [claim for claim in claims if claim.status in USABLE_CLAIM_STATUSES]


def blocked_claims(claims: list[ProductClaim]) -> list[ProductClaim]:
    """Утверждения, которые обязаны быть исключены или подтверждены пользователем."""
    return [claim for claim in claims if claim.status == CLAIM_UNSUPPORTED]


def guard_summary(claims: list[ProductClaim]) -> dict[str, Any]:
    usable = usable_claims(claims)
    return {
        "total": len(claims),
        "usable": len(usable),
        "usable_ids": [claim.id for claim in usable],
        "blocked": len(blocked_claims(claims)),
        "blocked_ids": [claim.id for claim in blocked_claims(claims)],
        "by_status": {
            status: sum(1 for c in claims if c.status == status) for status in VALID_CLAIM_STATUSES
        },
    }


def get_claim_or_404(claims: list[ProductClaim], claim_id: str) -> ProductClaim:
    for claim in claims:
        if claim.id == claim_id:
            return claim
    raise NotFoundError("claim")
