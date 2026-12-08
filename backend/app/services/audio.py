"""Извлечение и нормализация аудио через FFmpeg (ТЗ §5.1, §10.1).

Аудио приводится к моно 16 кГц PCM — формат, который ожидают и Whisper, и облачные
STT-провайдеры. Это делает пайплайн независимым от исходного контейнера.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from app.core.config import settings

DEFAULT_SAMPLE_RATE = 16_000
TIMEOUT_SECONDS = 900


class AudioExtractionError(Exception):
    def __init__(self, code: str, message: str, internal: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.internal = internal


def ffmpeg_available() -> bool:
    return shutil.which(settings.ffmpeg_binary) is not None


def extract_audio(
    source: Path,
    destination: Path,
    *,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    channels: int = 1,
) -> Path:
    """Извлекает аудиодорожку в WAV. Бросает AudioExtractionError с безопасным текстом."""
    binary = shutil.which(settings.ffmpeg_binary)
    if binary is None:
        raise AudioExtractionError(
            "ffmpeg_unavailable",
            "Audio extraction is not available on this server.",
            internal=f"FFMPEG_BINARY={settings.ffmpeg_binary}",
        )
    if not source.is_file():
        raise AudioExtractionError("source_missing", "The source file is no longer available.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [
        binary,
        "-y",
        "-v",
        "error",
        "-i",
        str(source),
        "-vn",
        "-ac",
        str(channels),
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        str(destination),
    ]
    try:
        completed = subprocess.run(  # noqa: S603 - фиксированный список аргументов
            command,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AudioExtractionError(
            "audio_extraction_timeout",
            "Preparing the audio took too long. Please try a shorter file.",
            internal=str(exc),
        ) from exc
    except OSError as exc:
        raise AudioExtractionError(
            "ffmpeg_unavailable",
            "Audio extraction failed to start on this server.",
            internal=str(exc),
        ) from exc

    if completed.returncode != 0 or not destination.is_file():
        detail = completed.stderr.decode("utf-8", errors="replace")[:500]
        raise AudioExtractionError(
            "audio_extraction_failed",
            "We could not read the audio track of this file.",
            internal=detail,
        )
    if destination.stat().st_size == 0:
        raise AudioExtractionError(
            "no_audio_stream",
            "This file has no audio track. We need audio to transcribe and find clips.",
        )
    return destination
