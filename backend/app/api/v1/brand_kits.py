"""HTTP-контракт: Brand Kit (ТЗ §12.1)."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.brand_kit import BrandKitCreate, BrandKitOut, BrandKitUpdate
from app.services import brand_kits as brand_kit_service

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
