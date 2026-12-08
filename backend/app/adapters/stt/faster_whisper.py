"""Локальный Speech-to-Text на faster-whisper (без внешних API и оплаты).

Модель скачивается один раз и работает на CPU. Это дефолт для разработки и тестов:
никаких ключей, никакой оплаты за минуты, воспроизводимый результат.

Требования к качеству из ТЗ §5.2: язык определяется автоматически, слова приходят с
таймкодами (`word_timestamps=True`), confidence берётся из `avg_logprob`, если доступен.
"""

from __future__ import annotations

import logging
import wave
from pathlib import Path
from typing import Any

import numpy as np

from app.adapters.stt.base import ProgressCallback, SttError, SttResult, SttSegment, SttWord

logger = logging.getLogger(__name__)

TARGET_SAMPLE_RATE = 16_000


def load_samples(path: Path, sample_rate: int = TARGET_SAMPLE_RATE) -> np.ndarray:
    """Читает WAV как float32 mono 16 кГц.

    Аудио уже нормализовано FFmpeg на предыдущем шаге, поэтому декодировать его повторно
    через PyAV не нужно: это лишняя зависимость и лишняя точка отказа. Модель принимает
    массив сэмплов напрямую.
    """
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        source_rate = handle.getframerate()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())

    if width != 2:
        raise SttError(
            "stt_failed",
            "We could not read the audio track of this file.",
            internal=f"unsupported sample width: {width} bytes",
        )

    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)

    if source_rate != sample_rate:
        duration = samples.shape[0] / float(source_rate)
        target_length = int(round(duration * sample_rate))
        source_times = np.linspace(0.0, duration, num=samples.shape[0], endpoint=False)
        target_times = np.linspace(0.0, duration, num=target_length, endpoint=False)
        samples = np.interp(target_times, source_times, samples).astype(np.float32)
    return samples


class FasterWhisperStt:
    name = "faster_whisper"

    def __init__(
        self,
        model_size: str = "tiny",
        *,
        device: str = "cpu",
        compute_type: str = "int8",
        model_path: str = "",
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.model_path = model_path or model_size
        self.model = f"faster-whisper/{model_size}"
        self._instance: Any | None = None

    def _load(self) -> Any:
        if self._instance is not None:
            return self._instance
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:  # pragma: no cover - зависит от окружения
            raise SttError(
                "stt_unavailable",
                "Local speech recognition is not installed on this server.",
                internal="pip install faster-whisper",
            ) from exc
        try:
            logger.info(
                "loading faster-whisper model %s (device=%s, compute=%s)",
                self.model_path,
                self.device,
                self.compute_type,
            )
            self._instance = WhisperModel(
                self.model_path,
                device=self.device,
                compute_type=self.compute_type,
            )
        except Exception as exc:  # noqa: BLE001 - любые сбои загрузки весов
            raise SttError(
                "stt_unavailable",
                "The speech recognition model could not be loaded.",
                internal=str(exc)[:500],
            ) from exc
        return self._instance

    def transcribe(
        self,
        audio_path: Path,
        *,
        language: str | None = None,
        progress: ProgressCallback | None = None,
    ) -> SttResult:
        model = self._load()
        if progress is not None:
            progress(15, "Loading speech model")

        try:
            audio = load_samples(audio_path)
        except SttError:
            raise
        except (wave.Error, EOFError, OSError) as exc:
            raise SttError(
                "stt_failed",
                "We could not read the audio track of this file.",
                internal=str(exc)[:300],
            ) from exc

        try:
            segments_iter, info = model.transcribe(
                audio,
                language=language,
                word_timestamps=True,
                vad_filter=True,
                beam_size=1,
                condition_on_previous_text=False,
            )
        except Exception as exc:  # noqa: BLE001 - сбой декодирования
            raise SttError(
                "stt_failed",
                "We could not recognise speech in this file.",
                internal=str(exc)[:500],
            ) from exc

        total_duration = max(1, int(float(getattr(info, "duration", 0.0) or 0.0) * 1000))
        segments: list[SttSegment] = []
        for segment in segments_iter:
            words = [
                SttWord(
                    start_ms=int(word.start * 1000),
                    end_ms=int(word.end * 1000),
                    word=word.word,
                    confidence=round(float(getattr(word, "probability", 0.0)), 4) or None,
                )
                for word in (segment.words or [])
            ]
            segments.append(
                SttSegment(
                    start_ms=int(segment.start * 1000),
                    end_ms=int(segment.end * 1000),
                    text=segment.text.strip(),
                    confidence=round(float(getattr(segment, "avg_logprob", 0.0)), 4) or None,
                    words=words,
                )
            )
            if progress is not None:
                ratio = min(1.0, segment.end / max(0.001, info.duration or 1.0))
                progress(15 + int(ratio * 75), f"Transcribing {int(ratio * 100)}%")

        if not segments:
            raise SttError(
                "no_speech",
                "We could not find any speech in this audio. Check the audio track.",
            )

        detected_language = getattr(info, "language", None) or language or "unknown"
        if progress is not None:
            progress(95, "Writing transcript")
        return SttResult(
            language=detected_language,
            duration_ms=int(float(getattr(info, "duration", 0.0) or 0.0) * 1000) or total_duration,
            segments=segments,
            provider=self.name,
            model=self.model,
            raw={
                "language_probability": round(
                    float(getattr(info, "language_probability", 0.0) or 0.0), 4
                ),
                "duration": getattr(info, "duration", None),
                "segments": len(segments),
            },
        )
