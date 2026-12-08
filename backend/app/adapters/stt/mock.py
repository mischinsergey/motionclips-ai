"""Детерминированный STT-провайдер для разработки и тестов.

Не требует модели: выдаёт правдоподобный транскрипт, распределённый по длительности
файла (для WAV длительность читается из заголовка). Нужен, чтобы тесты пайплайна были
быстрыми и не зависели от загрузки весов (ТЗ §24).
"""

from __future__ import annotations

import wave
from pathlib import Path

from app.adapters.stt.base import ProgressCallback, SttResult, SttSegment, SttWord

SCRIPT: list[str] = [
    "Welcome back to the show. Today we talk about turning long videos into short clips.",
    "The first step is to find a moment that stands on its own without extra context.",
    "Most creators start with the hook, then add captions and a simple motion graphic.",
    "If you publish three clips a day, you need a repeatable process, not inspiration.",
]

DEFAULT_DURATION_MS = 60_000


def _wav_duration_ms(path: Path) -> int | None:
    try:
        with wave.open(str(path), "rb") as handle:
            frames = handle.getnframes()
            rate = handle.getframerate()
            if rate <= 0:
                return None
            return int(frames / rate * 1000)
    except (wave.Error, EOFError, OSError):
        return None


class MockSttProvider:
    name = "mock"
    model = "mock-v1"

    def __init__(self, language: str = "en") -> None:
        self.default_language = language

    def transcribe(
        self,
        audio_path: Path,
        *,
        language: str | None = None,
        progress: ProgressCallback | None = None,
    ) -> SttResult:
        duration_ms = _wav_duration_ms(audio_path) or DEFAULT_DURATION_MS
        if progress is not None:
            progress(20, "Recognising speech")

        segments: list[SttSegment] = []
        total = len(SCRIPT)
        step = max(1, duration_ms // total)
        for index, sentence in enumerate(SCRIPT):
            start = index * step
            end = min(duration_ms, start + step)
            words = sentence.split()
            per_word = max(1, (end - start) // max(1, len(words)))
            timed_words = [
                SttWord(
                    start_ms=start + position * per_word,
                    end_ms=min(end, start + (position + 1) * per_word),
                    word=word,
                    confidence=0.95,
                )
                for position, word in enumerate(words)
            ]
            segments.append(
                SttSegment(
                    start_ms=start,
                    end_ms=end,
                    text=sentence,
                    confidence=0.95,
                    speaker_id="speaker_1",
                    words=timed_words,
                )
            )

        if progress is not None:
            progress(90, "Writing transcript")
        return SttResult(
            language=language or self.default_language,
            duration_ms=duration_ms,
            segments=segments,
            provider=self.name,
            model=self.model,
            raw={"mock": True, "segments": total},
        )
