"""Brand Kit (§4.5).

Правило MVP: у рабочего пространства может быть несколько наборов, но ровно один
помечен как основной (``is_default``).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.db.models.brand_kit import BrandKit
from app.db.models.user import User
from app.schemas.brand_kit import BrandKitCreate, BrandKitUpdate
from app.services.access import require_workspace

DEFAULT_COLORS = {
    "primary": "#111827",
    "secondary": "#F9FAFB",
    "accent": "#F97316",
}
DEFAULT_FONT_CONFIG = {"family": "Inter", "weight": 700, "uppercase": False}
DEFAULT_CAPTION_CONFIG = {"style": "bold_creator", "highlight_color": "#F97316"}


def _clear_default_flag(session: Session, workspace_id: str, keep_id: str | None = None) -> None:
    stmt = select(BrandKit).where(
        BrandKit.workspace_id == workspace_id, BrandKit.is_default.is_(True)
    )
    for kit in session.scalars(stmt):
        if keep_id is None or kit.id != keep_id:
            kit.is_default = False


def create_brand_kit(
    session: Session, user: User, workspace_id: str, payload: BrandKitCreate
) -> BrandKit:
    require_workspace(session, user, workspace_id)
    existing = session.scalar(
        select(BrandKit).where(BrandKit.workspace_id == workspace_id).limit(1)
    )
    # Первый набор автоматически становится основным.
    is_default = payload.is_default or existing is None
    if is_default:
        _clear_default_flag(session, workspace_id)
    kit = BrandKit(
        workspace_id=workspace_id,
        name=payload.name.strip(),
        colors_json=payload.colors or DEFAULT_COLORS,
        font_config=payload.font_config or DEFAULT_FONT_CONFIG,
        caption_config=payload.caption_config or DEFAULT_CAPTION_CONFIG,
        motion_preset=payload.motion_preset,
        logo_position=payload.logo_position,
        cta_style=payload.cta_style,
        glossary=payload.glossary or [],
        is_default=is_default,
    )
    session.add(kit)
    session.commit()
    session.refresh(kit)
    return kit


def list_brand_kits(session: Session, user: User, workspace_id: str) -> list[BrandKit]:
    require_workspace(session, user, workspace_id)
    stmt = (
        select(BrandKit)
        .where(BrandKit.workspace_id == workspace_id)
        .order_by(BrandKit.created_at.asc())
    )
    return list(session.scalars(stmt))


def get_brand_kit(session: Session, user: User, brand_kit_id: str) -> BrandKit:
    kit = session.get(BrandKit, brand_kit_id)
    if kit is None:
        raise NotFoundError("brand kit")
    require_workspace(session, user, kit.workspace_id)
    return kit


def update_brand_kit(
    session: Session, user: User, brand_kit_id: str, payload: BrandKitUpdate
) -> BrandKit:
    kit = get_brand_kit(session, user, brand_kit_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("is_default"):
        _clear_default_flag(session, kit.workspace_id, keep_id=kit.id)
    mapping = {
        "name": "name",
        "colors": "colors_json",
        "font_config": "font_config",
        "caption_config": "caption_config",
        "motion_preset": "motion_preset",
        "logo_position": "logo_position",
        "cta_style": "cta_style",
        "glossary": "glossary",
        "is_default": "is_default",
    }
    for field, attribute in mapping.items():
        if field in data:
            setattr(kit, attribute, data[field])
    session.commit()
    session.refresh(kit)
    return kit


def ensure_default_brand_kit(session: Session, user: User, workspace_id: str) -> BrandKit:
    existing = list_brand_kits(session, user, workspace_id)
    if existing:
        return next((kit for kit in existing if kit.is_default), existing[0])
    return create_brand_kit(
        session,
        user,
        workspace_id,
        BrandKitCreate(workspace_id=workspace_id, name="Default brand"),
    )
