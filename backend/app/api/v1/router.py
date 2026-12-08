"""Сборка роутеров версии v1."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    ads,
    analytics,
    assets,
    auth,
    brand_kits,
    clips,
    exports,
    health,
    jobs,
    products,
    projects,
    transcripts,
    usage,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(projects.router)
api_router.include_router(brand_kits.router)
api_router.include_router(assets.router)
api_router.include_router(jobs.router)
api_router.include_router(transcripts.router)
api_router.include_router(clips.router)
api_router.include_router(exports.router)
api_router.include_router(products.router)
api_router.include_router(ads.router)
api_router.include_router(usage.router)
api_router.include_router(analytics.router)
