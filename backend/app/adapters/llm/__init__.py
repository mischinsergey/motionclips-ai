"""Выбор LLM-провайдера по конфигурации (ТЗ §10.1, §11.1)."""

from __future__ import annotations

from functools import lru_cache

from app.adapters.llm.base import LlmError, LlmProvider
from app.adapters.llm.mock import MockLlmProvider
from app.adapters.llm.openai_compatible import OpenAiCompatibleLlm
from app.core.config import settings


@lru_cache
def get_llm_provider() -> LlmProvider:
    if settings.llm_provider == "openai_compatible":
        return OpenAiCompatibleLlm(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            live_mode=settings.provider_live_mode,
            max_cost_usd_per_job=settings.provider_max_cost_usd_per_job,
        )  # type: ignore[return-value]
    return MockLlmProvider()  # type: ignore[return-value]


def reset_llm_cache() -> None:
    get_llm_provider.cache_clear()


__all__ = ["LlmError", "LlmProvider", "get_llm_provider", "reset_llm_cache"]
