"""Схемы Brand Kit (§4.5)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import StringConstraints

from app.schemas.base import APIModel

Name = Annotated[str, StringConstraints(min_length=1, max_length=160)]


class BrandKitCreate(APIModel):
    workspace_id: str
    name: Name
    colors: dict[str, Any] | None = None
    font_config: dict[str, Any] | None = None
    caption_config: dict[str, Any] | None = None
    motion_preset: str = "bold_creator"
    cta_style: str = "pill"
    glossary: list[str] | None = None
    is_default: bool = False


class BrandKitUpdate(APIModel):
    name: Name | None = None
    colors: dict[str, Any] | None = None
    font_config: dict[str, Any] | None = None
    caption_config: dict[str, Any] | None = None
    motion_preset: str | None = None
    cta_style: str | None = None
    glossary: list[str] | None = None
    is_default: bool | None = None


class BrandKitOut(APIModel):
    id: str
    workspace_id: str
    name: str
    colors_json: dict[str, Any]
    font_config: dict[str, Any]
    caption_config: dict[str, Any]
    motion_preset: str
    cta_style: str
    glossary: list[str]
    is_default: bool
    created_at: datetime
    updated_at: datetime
