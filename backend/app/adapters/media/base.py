"""Интерфейс медиа-пробы: метаданные файла до обработки (ТЗ §5.1).

Отдельный адаптер нужен, чтобы бизнес-логика не зависела от FFprobe и чтобы тесты
могли работать без внешних утилит.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


class MediaProbeError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class MediaInfo:
    """Нормализованные метаданные, одинаковые для любого провайдера."""

    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    audio_streams: int = 0
    video_streams: int = 0
    warnings: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def has_audio(self) -> bool:
        return self.audio_streams > 0

    @property
    def has_video(self) -> bool:
        return self.video_streams > 0


@runtime_checkable
class MediaProbe(Protocol):
    name: str

    def probe(self, path: Path) -> MediaInfo: ...
