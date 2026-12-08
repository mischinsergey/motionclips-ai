"""Аналитика событий и чек-лист публикации (ТЗ §15.2, §15.3, §21).

Чек-лист — это напоминания, а не гарантия соответствия правилам платформ: ТЗ прямо требует
не утверждать, что экспорт сам обеспечивает соблюдение правил (§15.2).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.analytics import AnalyticsEvent
from app.db.models.clip import CLIP_ACCEPTED, ClipCandidate
from app.db.models.export import ExportAsset
from app.db.models.product import USABLE_CLAIM_STATUSES, ProductClaim
from app.db.models.project import WORKFLOW_PRODUCT_ADS, Project

ALLOWED_EVENTS = {
    "project.created",
    "upload.completed",
    "analysis.started",
    "analysis.completed",
    "clip.accepted",
    "clip.rejected",
    "clip.rendered",
    "export.downloaded",
    "product.created",
    "ad.concept_generated",
    "ad.rendered",
}


def track(
    session: Session,
    *,
    workspace_id: str,
    name: str,
    user_id: str | None = None,
    project_id: str | None = None,
    product_id: str | None = None,
    properties: dict[str, Any] | None = None,
) -> AnalyticsEvent | None:
    """Записывает событие. Неизвестные имена игнорируются, чтобы не мусорить журнал."""
    if name not in ALLOWED_EVENTS:
        return None
    event = AnalyticsEvent(
        workspace_id=workspace_id,
        user_id=user_id,
        project_id=project_id,
        product_id=product_id,
        name=name,
        properties=properties or {},
    )
    session.add(event)
    session.commit()
    return event


def summary(session: Session, workspace_id: str) -> dict[str, Any]:
    rows = session.execute(
        select(AnalyticsEvent.name, func.count())
        .where(AnalyticsEvent.workspace_id == workspace_id)
        .group_by(AnalyticsEvent.name)
    ).all()
    counts = {name: int(count) for name, count in rows}

    accepted = session.scalar(
        select(func.count()).where(
            ClipCandidate.status == CLIP_ACCEPTED,
            ClipCandidate.project_id.in_(
                select(Project.id).where(Project.workspace_id == workspace_id)
            ),
        )
    )
    exports = session.scalar(select(func.count()).where(ExportAsset.workspace_id == workspace_id))
    return {
        "counts": counts,
        "clips_accepted": int(accepted or 0),
        "exports": int(exports or 0),
        "acceptance_rate": (
            round(
                int(accepted or 0) / max(1, counts.get("clip.rejected", 0) + int(accepted or 0)), 3
            )
        ),
    }


def publish_checklist(session: Session, project: Project) -> dict[str, Any]:
    """Чек-лист перед публикацией: что проверить и что система уже знает."""
    items: list[dict[str, Any]] = []

    clips = list(
        session.scalars(select(ClipCandidate).where(ClipCandidate.project_id == project.id))
    )
    accepted = [clip for clip in clips if clip.status == CLIP_ACCEPTED]
    items.append(
        {
            "code": "clips_accepted",
            "required": True,
            "ok": bool(accepted),
            "message": "Accept at least one clip before publishing."
            if not accepted
            else f"{len(accepted)} clip(s) accepted.",
        }
    )

    exports = list(session.scalars(select(ExportAsset).where(ExportAsset.project_id == project.id)))
    items.append(
        {
            "code": "rendered_export",
            "required": True,
            "ok": bool(exports),
            "message": "Render the clip to MP4." if not exports else "Rendered file available.",
        }
    )

    items.append(
        {
            "code": "rights_confirmed",
            "required": True,
            "ok": False,
            "message": (
                "Confirm you have rights to the footage, voice and likeness before publishing."
            ),
        }
    )

    if project.workflow_type == WORKFLOW_PRODUCT_ADS:
        claims = list(
            session.scalars(
                select(ProductClaim).where(
                    ProductClaim.id.in_(
                        [claim_id for clip in clips for claim_id in (clip.speaker_ids or [])]
                    )
                )
            )
        )
        confirmed = sum(1 for claim in claims if claim.status in USABLE_CLAIM_STATUSES)
        items.append(
            {
                "code": "product_claims",
                "required": True,
                "ok": True,
                "message": (f"Only confirmed claims may be used ({confirmed} confirmed)."),
            }
        )
        items.append(
            {
                "code": "commercial_disclosure",
                "required": True,
                "ok": False,
                "message": (
                    "Turn on Commercial Content Disclosure when publishing this ad on TikTok "
                    "and the equivalent label on other platforms."
                ),
            }
        )

    items.append(
        {
            "code": "ai_disclosure",
            "required": False,
            "ok": False,
            "message": (
                "If the video contains a synthetic person, synthetic voice or a substantial AI "
                "alteration of real footage, mark it as AI-generated."
            ),
        }
    )

    required = [item for item in items if item["required"]]
    return {
        "project_id": project.id,
        "workflow_type": project.workflow_type,
        "ready": all(item["ok"] for item in required),
        "items": items,
        "disclaimer": (
            "This checklist is a reminder, not a guarantee: you are responsible for the final "
            "publication and for the platform rules that apply to it."
        ),
    }
