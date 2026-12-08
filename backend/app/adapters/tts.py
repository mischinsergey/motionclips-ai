"""TTS-адаптеры: локальная озвучка без внешних ключей (ТЗ §6.6, §10.1).

Два провайдера: детерминированный `mock` (тишина нужной длительности) для тестов и
`windows_sapi` — системный синтезатор Windows. Оба пишут WAV 16 кГц/моно, поэтому
дальше по пайплайну разницы нет.
"""

from __future__ import annotations

import subprocess
import wave
from pathlib import Path
from typing import Protocol, runtime_checkable

WORDS_PER_MINUTE = 150


class TtsError(Exception):
    def __init__(self, code: str, message: str, internal: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.internal = internal


@runtime_checkable
class TtsProvider(Protocol):
    name: str

    def synthesize(self, text: str, destination: Path, *, language: str = "en") -> Path: ...


def estimate_duration_ms(text: str) -> int:
    words = max(1, len(text.split()))
    return max(800, int(words / WORDS_PER_MINUTE * 60_000))


def _write_silence(destination: Path, duration_ms: int, sample_rate: int = 16_000) -> Path:
    frames = int(sample_rate * duration_ms / 1000)
    with wave.open(str(destination), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(b"\x00\x00" * frames)
    return destination


class MockTts:
    name = "mock"

    def synthesize(self, text: str, destination: Path, *, language: str = "en") -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        return _write_silence(destination, estimate_duration_ms(text))


class WindowsSapiTts:
    """Системный синтезатор Windows через System.Speech (без сети и ключей)."""

    name = "windows_sapi"

    def synthesize(self, text: str, destination: Path, *, language: str = "en") -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        culture = {"ru": "ru-RU", "en": "en-US"}.get(language[:2], "en-US")
        safe_text = text.replace("'", "''")
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -eq "
            f"'{culture}' }} | Select-Object -First 1; "
            "if (-not $v) { exit 3 }; "
            "$s.SelectVoice($v.VoiceInfo.Name); "
            f"$s.SetOutputToWaveFile('{destination}'); "
            f"$s.Speak('{safe_text}'); "
            "$s.Dispose()"
        )
        try:
            completed = subprocess.run(  # noqa: S603 - фиксированная команда
                ["powershell", "-NoProfile", "-Command", script],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise TtsError("tts_failed", "Voice synthesis failed.", internal=str(exc)) from exc
        if completed.returncode != 0 or not destination.is_file():
            raise TtsError(
                "tts_unavailable",
                "Voice synthesis is not available on this server.",
                internal=completed.stderr[:300],
            )
        return destination


def get_tts_provider(name: str) -> TtsProvider:
    if name == "windows_sapi":
        return WindowsSapiTts()
    return MockTts()
