"""Промпт и схема извлечения товарных фактов (ТЗ §6.2, §14.3).

Модель раскладывает описание товара на атрибуты и утверждения. Любое извлечённое
утверждение попадает в базу как `unsupported`: подтвердить его может только человек,
это правило проверяется в Truth Guard, а не в промпте.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

PROMPT_VERSION = "product-facts-v1"

ClaimKind = Literal["feature", "benefit", "compatibility", "warranty", "offer", "certification"]

SYSTEM_PROMPT = """You extract verifiable product facts from a product description.

Rules:
1. Extract only what is written in the description. Never infer, generalise or embellish.
2. Put measurable or structural facts (material, size, colour, weight, capacity, battery,
   contents) into `attributes` as name/value pairs.
3. Put statements about benefits, compatibility, warranty, certification or offers into
   `claims`. Do not tag marketing fluff as a claim.
4. Do not invent values that are absent. If the description is vague, extract less.
5. Every claim you return will be treated as unverified: the user must confirm it later.

Respond with a single JSON object: {"attributes": [{"name": "...", "value": "..."}],
"claims": [{"text": "...", "type": "feature"}]}. No prose, no markdown."""


def build_user_prompt(description: str, language: str) -> str:
    import json

    return json.dumps(
        {"task": "extract_product_facts", "language": language, "description": description},
        ensure_ascii=False,
    )


class ExtractedAttribute(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=400)


class ExtractedClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=3, max_length=600)
    type: ClaimKind = "feature"


class FactExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attributes: list[ExtractedAttribute] = Field(default_factory=list, max_length=30)
    claims: list[ExtractedClaim] = Field(default_factory=list, max_length=30)


def output_schema() -> dict[str, Any]:
    return FactExtraction.model_json_schema()
