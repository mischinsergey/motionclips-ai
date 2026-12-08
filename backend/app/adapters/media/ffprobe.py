"""FFprobe-адаптер: длительность, разрешение, FPS, кодеки, число аудиодорожек."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from app.adapters.media.base import MediaInfo, MediaProbeError

TIMEOUT_SECONDS = 60


def _parse_fps(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    if "/" in value:
        numerator, _, denominator = value.partition("/")
        try:
            denominator_value = float(denominator)
            if denominator_value == 0:
                return None
            return round(float(numerator) / denominator_value, 3)
        except ValueError:
            return None
    try:
        return round(float(value), 3)
    except ValueError:
        return None


class FfprobeMediaProbe:
    name = "ffprobe"

    def __init__(self, binary: str = "ffprobe") -> None:
        self.binary = binary

    def resolve_binary(self) -> str | None:
        return shutil.which(self.binary)

    def probe(self, path: Path) -> MediaInfo:
        binary = self.resolve_binary()
        if binary is None:
            raise MediaProbeError(
                "probe_unavailable",
                "Media inspection tool (ffprobe) is not available on this server.",
            )
        command = [
            binary,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
        try:
            completed = subprocess.run(  # noqa: S603 - фиксированный список аргументов
                command,
                capture_output=True,
                timeout=TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise MediaProbeError(
                "probe_failed", "We could not read this media file. Is it a valid video?"
            ) from exc

        if completed.returncode != 0:
            raise MediaProbeError("probe_failed", "This file is not a readable media file.")

        try:
            payload = json.loads(completed.stdout.decode("utf-8", errors="replace") or "{}")
        except json.JSONDecodeError as exc:
            raise MediaProbeError("probe_failed", "Media metadata is unreadable.") from exc

        streams = payload.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
        audio = audio_streams[0] if audio_streams else None
        fmt = payload.get("format", {})

        duration_ms: int | None = None
        for raw_duration in (fmt.get("duration"), (video or {}).get("duration")):
            try:
                if raw_duration is not None:
                    duration_ms = int(round(float(raw_duration) * 1000))
                    break
            except (TypeError, ValueError):
                continue

        frame_rate = (video or {}).get("avg_frame_rate") or (video or {}).get("r_frame_rate")
        return MediaInfo(
            duration_ms=duration_ms,
            width=int(video["width"]) if video and video.get("width") else None,
            height=int(video["height"]) if video and video.get("height") else None,
            fps=_parse_fps(frame_rate),
            video_codec=(video or {}).get("codec_name"),
            audio_codec=(audio or {}).get("codec_name"),
            audio_streams=len(audio_streams),
            video_streams=1 if video else 0,
            raw={"format": fmt, "streams_count": len(streams)},
        )
