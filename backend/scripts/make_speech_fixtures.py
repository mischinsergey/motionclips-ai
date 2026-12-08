"""Генерирует аудиофикстуры с настоящей речью для проверки STT.

Использует системный синтезатор Windows (SAPI). Нужен для воспроизводимости: тест
локального Whisper должен проверяться на реальной речи, а не на синтетической синусоиде.

    python scripts/make_speech_fixtures.py

Файлы кладутся в tests/fixtures/. Требует Windows и установленных голосов
en-US и ru-RU; при отсутствии голоса соответствующий файл не создаётся.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"

TEXTS = {
    "speech_en.wav": (
        "en-US",
        "Hello world. This is a test of the speech recognition pipeline. "
        "Motion Clips AI turns long videos into short clips.",
    ),
    "speech_ru.wav": (
        "ru-RU",
        "Привет. Это проверка распознавания речи. "
        "Мы превращаем длинные видео в короткие ролики с субтитрами.",
    ),
}


def synthesize_windows(target: Path, culture: str, text: str) -> bool:
    """Вызывает PowerShell/SAPI: .NET-синтезатор доступен только на Windows."""
    if sys.platform != "win32":
        return False
    script = f"""
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = $synth.GetInstalledVoices()
$match = @($voices | Where-Object {{ $_.VoiceInfo.Culture.Name -eq '{culture}' }})
if ($match.Count -eq 0) {{ Write-Output 'NO_VOICE'; exit 3 }}
$synth.SelectVoice($match[0].VoiceInfo.Name)
$synth.SetOutputToWaveFile('{target}')
$synth.Speak('{text}')
$synth.Dispose()
Write-Output 'OK'
"""
    completed = subprocess.run(  # noqa: S603 - фиксированная команда
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )
    if "NO_VOICE" in completed.stdout:
        print(f"  no {culture} voice installed, skipping")
        return False
    if completed.returncode != 0:
        print(f"  synthesis failed: {completed.stderr.strip()[:200]}")
        return False
    return target.is_file() and target.stat().st_size > 0


def main() -> int:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    created = 0
    for filename, (culture, text) in TEXTS.items():
        target = FIXTURES / filename
        if target.is_file() and target.stat().st_size > 0:
            print(f"exists: {target.name} ({target.stat().st_size} bytes)")
            created += 1
            continue
        print(f"generating {filename} ({culture})")
        if synthesize_windows(target, culture, text):
            print(f"  ok: {target.stat().st_size} bytes")
            created += 1
    if shutil.which("ffprobe"):
        for target in FIXTURES.glob("speech_*.wav"):
            probe = subprocess.run(  # noqa: S603
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=nw=1:nk=1",
                    str(target),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            print(f"{target.name}: {probe.stdout.strip()}s")
    print(f"done, {created} fixture(s) available")
    return 0 if created else 1


if __name__ == "__main__":
    sys.exit(main())
