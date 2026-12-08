"""Интерфейс Speech-to-Text (ТЗ §5.2, §10.1).

Провайдер возвращает нормализованный результат: сегменты и слова с таймкодами.
Внутренний формат не зависит от конкретного движка, поэтому mock, локальный Whisper
и облачные API взаимозаменяемы.

ТЗ §5.2 требует сохранять исходную транскрипцию отдельно от исправленной — это
обеспечивается слоем хранения (`TranscriptSegment.original_text`), а не провайдером.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

ProgressCallback = Callable[[int, str], None]


class SttError(Exception):
    """Ошибка распознавания: код для API и безопасное сообщение для пользователя."""

    def __init__(self, code: str, message: str, internal: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.internal = internal


@dataclass(slots=True)
class SttWord:
    start_ms: int
    end_ms: int
    word: str
    confidence: float | None = None


@dataclass(slots=True)
class SttSegment:
    start_ms: int
    end_ms: int
    text: str
    confidence: float | None = None
    speaker_id: str | None = None
    words: list[SttWord] = field(default_factory=list)


@dataclass(slots=True)
class SttResult:
    language: str
    duration_ms: int
    segments: list[SttSegment]
    provider: str
    model: str
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return " ".join(segment.text.strip() for segment in self.segments).strip()

    @property
    def word_count(self) -> int:
        return sum(len(segment.words) for segment in self.segments)


@runtime_checkable
class SttProvider(Protocol):
    name: str
    model: str

    def transcribe(
        self,
        audio_path: Path,
        *,
        language: str | None = None,
        progress: ProgressCallback | None = None,
    ) -> SttResult: ...
