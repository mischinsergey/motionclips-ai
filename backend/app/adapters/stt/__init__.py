"""Выбор STT-провайдера по конфигурации (ТЗ §10.1, §11.1)."""

from __future__ import annotations

from functools import lru_cache

from app.adapters.stt.base import SttError, SttProvider, SttResult, SttSegment, SttWord
from app.adapters.stt.faster_whisper import FasterWhisperStt
from app.adapters.stt.mock import MockSttProvider
from app.core.config import settings


@lru_cache
def get_stt_provider() -> SttProvider:
    if settings.stt_provider == "faster_whisper":
        return FasterWhisperStt(
            settings.stt_model_size,
            device=settings.stt_device,
            compute_type=settings.stt_compute_type,
            model_path=settings.stt_model_path,
        )  # type: ignore[return-value]
    return MockSttProvider()  # type: ignore[return-value]


def reset_stt_cache() -> None:
    get_stt_provider.cache_clear()


def supported_languages() -> list[str]:
    return [code.strip() for code in settings.stt_supported_languages.split(",") if code.strip()]


__all__ = [
    "SttError",
    "SttProvider",
    "SttResult",
    "SttSegment",
    "SttWord",
    "get_stt_provider",
    "reset_stt_cache",
    "supported_languages",
]
