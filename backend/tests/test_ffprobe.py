"""Интеграционная проверка реального FFprobe на сгенерированном файле.

Тест пропускается, если FFmpeg/FFprobe недоступны: остальная часть набора работает
на детерминированной mock-пробе.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.adapters.media.ffprobe import FfprobeMediaProbe
from tests.conftest import find_binary

FFMPEG = find_binary("ffmpeg")
FFPROBE = find_binary("ffprobe")

pytestmark = pytest.mark.skipif(
    not FFMPEG or not FFPROBE, reason="FFmpeg/FFprobe are not available on this machine"
)


def _make_video(path: Path, *, with_audio: bool = True) -> Path:
    command = [
        FFMPEG,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=320x240:rate=30",
    ]
    if with_audio:
        command += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100"]
    command += ["-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if with_audio:
        command += ["-c:a", "aac", "-shortest"]
    command.append(str(path))
    subprocess.run(command, capture_output=True, check=True)  # noqa: S603
    return path


def test_probe_reads_real_video_metadata(tmp_path):
    video = _make_video(tmp_path / "sample.mp4")
    info = FfprobeMediaProbe(FFPROBE).probe(video)

    assert info.has_video and info.has_audio
    assert info.width == 320
    assert info.height == 240
    assert info.fps == pytest.approx(30.0, abs=0.1)
    assert info.video_codec == "h264"
    assert info.audio_codec == "aac"
    assert info.audio_streams == 1
    assert info.duration_ms is not None and 900 <= info.duration_ms <= 1500


def test_probe_detects_missing_audio(tmp_path):
    video = _make_video(tmp_path / "silent.mp4", with_audio=False)
    info = FfprobeMediaProbe(FFPROBE).probe(video)
    assert info.has_video
    assert info.audio_streams == 0


def test_probe_rejects_non_media_file(tmp_path):
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"not a video at all")

    from app.adapters.media.base import MediaProbeError

    with pytest.raises(MediaProbeError):
        FfprobeMediaProbe(FFPROBE).probe(junk)
