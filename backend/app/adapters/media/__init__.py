"""Выбор провайдера медиа-пробы (ТЗ §10.1)."""

from __future__ import annotations

import logging
from functools import lru_cache

from app.adapters.media.base import MediaInfo, MediaProbe, MediaProbeError
from app.adapters.media.ffprobe import FfprobeMediaProbe
from app.adapters.media.mock import MockMediaProbe
from app.core.config import settings

logger = logging.getLogger(__name__)


@lru_cache
def get_media_probe() -> MediaProbe:
    if settings.media_probe_provider == "mock":
        return MockMediaProbe()  # type: ignore[return-value]
    ffprobe = FfprobeMediaProbe(settings.ffprobe_binary)
    if settings.media_probe_provider == "ffprobe":
        return ffprobe  # type: ignore[return-value]
    # auto: реальный FFprobe, если он есть в системе, иначе mock с предупреждением.
    if ffprobe.resolve_binary() is not None:
        return ffprobe  # type: ignore[return-value]
    logger.warning(
        "ffprobe is not available; media probe falls back to the mock provider. "
        "Set FFPROBE_BINARY or MEDIA_PROBE_PROVIDER explicitly."
    )
    return MockMediaProbe()  # type: ignore[return-value]


def reset_media_probe_cache() -> None:
    get_media_probe.cache_clear()


__all__ = [
    "MediaInfo",
    "MediaProbe",
    "MediaProbeError",
    "get_media_probe",
    "reset_media_probe_cache",
]
