"""Детерминированная медиа-проба для разработки и тестов.

Не читает файл: возвращает предсказуемые метаданные и умеет имитировать проблемные
случаи по имени файла. Нужна, чтобы тесты не зависели от FFmpeg (ТЗ §24: не вызывать
внешние инструменты в тестовом контуре без необходимости).
"""

from __future__ import annotations

from pathlib import Path

from app.adapters.media.base import MediaInfo


class MockMediaProbe:
    name = "mock"

    def probe(self, path: Path) -> MediaInfo:
        name = path.name.lower()
        audio_streams = 0 if "noaudio" in name else 1
        duration_ms = 7_200_000 if "toolong" in name else 60_000
        height = 480 if "lowres" in name else 1080
        return MediaInfo(
            duration_ms=duration_ms,
            width=1080,
            height=height,
            fps=30.0,
            video_codec="h264",
            audio_codec="aac" if audio_streams else None,
            audio_streams=audio_streams,
            video_streams=1,
            raw={"mock": True},
        )
