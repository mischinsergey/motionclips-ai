"""LLM-провайдер с OpenAI-совместимым HTTP API.

Один адаптер покрывает OpenAI, OpenRouter, LM Studio и Ollama (`/v1`): они используют
одинаковый контракт `POST /chat/completions`. Ключ и базовый URL приходят из конфигурации,
в коде их нет (ТЗ §24).

Реальный вызов разрешён только при `PROVIDER_LIVE_MODE=true`: это предохранитель из ТЗ §24,
защищающий от случайных трат в тестах и разработке.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.adapters.llm.base import LlmError, TokenUsage


class OpenAiCompatibleLlm:
    name = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 90.0,
        live_mode: bool = False,
        max_cost_usd_per_job: float = 0.5,
    ) -> None:
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.live_mode = live_mode
        self.max_cost_usd_per_job = max_cost_usd_per_job
        self.last_usage = TokenUsage()

    # --- предохранители ---------------------------------------------------
    def _assert_callable(self) -> None:
        if not self.live_mode:
            raise LlmError(
                "provider_disabled",
                "Live AI providers are disabled in this environment.",
                internal="PROVIDER_LIVE_MODE=false",
                retryable=False,
            )
        if not self.base_url:
            raise LlmError(
                "provider_not_configured",
                "The AI provider is not configured on this server.",
                internal="LLM_BASE_URL is empty",
                retryable=False,
            )
        if not self.api_key:
            raise LlmError(
                "provider_not_configured",
                "The AI provider is not configured on this server.",
                internal="LLM_API_KEY is empty",
                retryable=False,
            )

    # --- контракт ---------------------------------------------------------
    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        max_tokens: int = 4000,
    ) -> dict[str, Any]:
        self._assert_callable()
        system = (
            f"{system_prompt}\n\nJSON Schema for the response:\n"
            f"{json.dumps(json_schema, ensure_ascii=False)}"
        )
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=self.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise LlmError(
                "provider_timeout",
                "The AI provider took too long to answer. The job will be retried.",
                internal=str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise LlmError(
                "provider_unreachable",
                "We could not reach the AI provider. The job will be retried.",
                internal=str(exc),
            ) from exc

        if response.status_code == 401 or response.status_code == 403:
            raise LlmError(
                "provider_auth_failed",
                "The AI provider rejected our credentials.",
                internal=f"HTTP {response.status_code}",
                retryable=False,
            )
        if response.status_code == 429:
            raise LlmError(
                "provider_rate_limited",
                "The AI provider is rate limiting us. The job will be retried.",
                internal=response.text[:300],
            )
        if response.status_code >= 500:
            raise LlmError(
                "provider_error",
                "The AI provider had a server error. The job will be retried.",
                internal=f"HTTP {response.status_code}: {response.text[:300]}",
            )
        if response.status_code >= 400:
            raise LlmError(
                "provider_bad_request",
                "The AI provider rejected the request.",
                internal=f"HTTP {response.status_code}: {response.text[:300]}",
                retryable=False,
            )

        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError) as exc:
            raise LlmError(
                "provider_bad_response",
                "The AI provider returned an unexpected response.",
                internal=str(exc)[:300],
            ) from exc

        # Провайдер возвращает фактический расход токенов — он нужен биллингу (ТЗ §11.3).
        usage = body.get("usage") or {}
        self.last_usage = TokenUsage(
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            total_tokens=int(
                usage.get("total_tokens")
                or (int(usage.get("prompt_tokens") or 0) + int(usage.get("completion_tokens") or 0))
            ),
        )

        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LlmError(
                "invalid_json",
                "The AI response was not valid JSON. The job will be retried.",
                internal=content[:300],
            ) from exc
        if not isinstance(parsed, dict):
            raise LlmError(
                "invalid_json",
                "The AI response was not a JSON object.",
                internal=content[:300],
            )
        return parsed
