"""HTTP-контракт: Brand Kit (ТЗ §12.1)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, status
from pydantic import StringConstraints

from app.adapters.llm import get_llm_provider
from app.api.deps import CurrentUser, SessionDep, StorageDep
from app.schemas.base import APIModel
from app.schemas.brand_kit import BrandKitCreate, BrandKitOut, BrandKitUpdate
from app.services import brand_kits as brand_kit_service
from app.services import brand_logo

router = APIRouter(prefix="/brand-kits", tags=["brand-kits"])


@router.post("", response_model=BrandKitOut, status_code=status.HTTP_201_CREATED)
def create_brand_kit(
    payload: BrandKitCreate, user: CurrentUser, session: SessionDep
) -> BrandKitOut:
    kit = brand_kit_service.create_brand_kit(session, user, payload.workspace_id, payload)
    return BrandKitOut.model_validate(kit)


@router.get("", response_model=list[BrandKitOut])
def list_brand_kits(workspace_id: str, user: CurrentUser, session: SessionDep) -> list[BrandKitOut]:
    return [
        BrandKitOut.model_validate(kit)
        for kit in brand_kit_service.list_brand_kits(session, user, workspace_id)
    ]


@router.get("/{brand_kit_id}", response_model=BrandKitOut)
def get_brand_kit(brand_kit_id: str, user: CurrentUser, session: SessionDep) -> BrandKitOut:
    return BrandKitOut.model_validate(brand_kit_service.get_brand_kit(session, user, brand_kit_id))


@router.patch("/{brand_kit_id}", response_model=BrandKitOut)
def update_brand_kit(
    brand_kit_id: str, payload: BrandKitUpdate, user: CurrentUser, session: SessionDep
) -> BrandKitOut:
    return BrandKitOut.model_validate(
        brand_kit_service.update_brand_kit(session, user, brand_kit_id, payload)
    )


class LogoRequest(APIModel):
    brand_name: Annotated[str, StringConstraints(min_length=1, max_length=120)] | None = None
    style: Annotated[str, StringConstraints(max_length=16)] = "minimal"
    accent: Annotated[str, StringConstraints(max_length=9)] = "#F97316"


class LogoOut(APIModel):
    brand_kit_id: str
    asset_id: str
    provider: str
    preview: str


@router.post(
    "/{brand_kit_id}/logo/generate",
    response_model=LogoOut,
    summary="Сгенерировать SVG-логотип и привязать к бренд-киту",
)
def generate_logo(
    brand_kit_id: str,
    payload: LogoRequest,
    user: CurrentUser,
    session: SessionDep,
    storage: StorageDep,
) -> LogoOut:
    kit = brand_kit_service.get_brand_kit(session, user, brand_kit_id)
    name = payload.brand_name or kit.name
    result = brand_logo.generate_svg(
        name,
        accent=payload.accent or kit.primary_color or "#F97316",
        style=payload.style,
        llm=get_llm_provider(),
    )
    kit, asset = brand_logo.store_logo(
        session, user, brand_kit_id=brand_kit_id, result=result, storage=storage
    )
    return LogoOut(
        brand_kit_id=kit.id,
        asset_id=asset.id,
        provider=result.provider,
        preview=brand_logo.svg_data_url(result.svg),
    )


class LogoUpload(APIModel):
    data_url: Annotated[str, StringConstraints(max_length=3_000_000)]
    position: Annotated[str, StringConstraints(max_length=32)] = "bottom_right"


@router.post(
    "/{brand_kit_id}/logo/upload",
    response_model=LogoOut,
    summary="Загрузить свой логотип (PNG, JPEG, WebP или SVG)",
)
def upload_logo(
    brand_kit_id: str,
    payload: LogoUpload,
    user: CurrentUser,
    session: SessionDep,
    storage: StorageDep,
) -> LogoOut:
    kit = brand_kit_service.get_brand_kit(session, user, brand_kit_id)
    result = brand_logo.decode_upload(payload.data_url)
    kit, asset = brand_logo.store_logo(
        session,
        user,
        brand_kit_id=kit.id,
        result=result,
        storage=storage,
        position=payload.position,
    )
    return LogoOut(
        brand_kit_id=kit.id,
        asset_id=asset.id,
        provider=result.provider,
        preview=brand_logo.svg_data_url(result.svg)
        if result.svg.startswith(b"<svg")
        else payload.data_url,
    )
