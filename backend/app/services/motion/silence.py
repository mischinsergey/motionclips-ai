"""Поиск тишины в аудио исходника через FFmpeg `silencedetect`.

Таймкоды слов из Whisper неточны на краях: слово часто «растягивается» на паузу после него.
Энергия звука надёжнее, поэтому паузы для вырезки уточняются по самому аудио.
Порог берётся относительно средней громкости фрагмента: тихая запись и громкий подкаст
получают одинаково разумный результат.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)

_START = re.compile(r"silence_start:\s*(-?[\d.]+)")
_END = re.compile(r"silence_end:\s*(-?[\d.]+)")
_MEAN = re.compile(r"mean_volume:\s*(-?[\d.]+)\s*dB")

#: Насколько тише средней громкости должен быть звук, чтобы считаться тишиной.
RELATIVE_THRESHOLD_DB = 18.0
FLOOR_DB = -50.0
CEILING_DB = -28.0


def _run(args: list[str], timeout: int = 180) -> str | None:
    binary = shutil.which(settings.ffmpeg_binary)
    if binary is None:
        return None
    try:
        completed = subprocess.run(  # noqa: S603 - фиксированный список аргументов
            [binary, "-hide_banner", "-nostats", *args],
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.info("silence detection skipped: %s", exc)
        return None
    return completed.stderr.decode("utf-8", errors="replace")


def mean_volume_db(source: Path, start_ms: int, end_ms: int) -> float | None:
    output = _run(
        [
            "-ss",
            f"{start_ms / 1000:.3f}",
            "-t",
            f"{(end_ms - start_ms) / 1000:.3f}",
            "-i",
            str(source),
            "-vn",
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ]
    )
    if not output:
        return None
    match = _MEAN.search(output)
    return float(match.group(1)) if match else None


def parse_silences(output: str, offset_ms: int, end_ms: int) -> list[tuple[int, int]]:
    """Разбирает вывод silencedetect в абсолютные интервалы исходника."""
    silences: list[tuple[int, int]] = []
    pending: int | None = None
    for line in output.splitlines():
        start = _START.search(line)
        if start:
            pending = offset_ms + max(0, int(round(float(start.group(1)) * 1000)))
            continue
        end = _END.search(line)
        if end and pending is not None:
            stop = offset_ms + int(round(float(end.group(1)) * 1000))
            silences.append((pending, min(stop, end_ms)))
            pending = None
    if pending is not None:
        silences.append((pending, end_ms))
    return [(start, stop) for start, stop in silences if stop > start]


def detect_silences(
    source: Path, start_ms: int, end_ms: int, *, min_duration_ms: int = 300
) -> list[tuple[int, int]]:
    """Интервалы тишины внутри [start_ms, end_ms]. Пустой список, если FFmpeg недоступен."""
    if end_ms <= start_ms or not source.is_file():
        return []
    mean = mean_volume_db(source, start_ms, end_ms)
    threshold = CEILING_DB if mean is None else mean - RELATIVE_THRESHOLD_DB
    threshold = max(FLOOR_DB, min(CEILING_DB, threshold))
    output = _run(
        [
            "-ss",
            f"{start_ms / 1000:.3f}",
            "-t",
            f"{(end_ms - start_ms) / 1000:.3f}",
            "-i",
            str(source),
            "-vn",
            "-af",
            f"silencedetect=noise={threshold:.1f}dB:d={min_duration_ms / 1000:.3f}",
            "-f",
            "null",
            "-",
        ]
    )
    if not output:
        return []
    return parse_silences(output, start_ms, end_ms)


__all__ = ["detect_silences", "mean_volume_db", "parse_silences"]
