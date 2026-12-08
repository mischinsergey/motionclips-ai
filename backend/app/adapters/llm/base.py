"""Интерфейс текстовых LLM-провайдеров (ТЗ §10.1, §14.1).

Провайдер обязан возвращать структурированный JSON: все outputs LLM валидируются по схеме,
а версия промпта и модели сохраняются вместе с результатом для воспроизводимости.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


class LlmError(Exception):
    """Ошибка провайдера: код для задания и безопасное сообщение для пользователя."""

    def __init__(
        self, code: str, message: str, internal: str | None = None, retryable: bool = True
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.internal = internal
        self.retryable = retryable


@runtime_checkable
class LlmProvider(Protocol):
    name: str
    model: str

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        max_tokens: int = 4000,
    ) -> dict[str, Any]:
        """Возвращает разобранный JSON-ответ модели."""
        ...


@dataclass(slots=True)
class TokenUsage:
    """Фактический расход токенов по одному вызову провайдера."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    @property
    def billable(self) -> bool:
        return self.total_tokens > 0
