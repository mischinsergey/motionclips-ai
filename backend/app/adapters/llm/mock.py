"""Детерминированный LLM-провайдер для разработки и тестов.

Не обращается к сети и не требует ключей: разбирает входной payload промпта и собирает
кандидатов алгоритмически по границам сегментов транскрипта. Это позволяет проверять весь
пайплайн до рендера без платных вызовов (ТЗ §24) и служит эталоном формата ответа.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.adapters.llm.base import LlmError, TokenUsage

_STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "but",
    "if",
    "so",
    "that",
    "this",
    "these",
    "those",
    "is",
    "are",
    "was",
    "were",
    "be",
    "been",
    "to",
    "of",
    "in",
    "on",
    "for",
    "with",
    "it",
    "its",
    "as",
    "at",
    "by",
    "we",
    "you",
    "i",
    "they",
    "he",
    "she",
    "not",
    "no",
    "do",
    "does",
    "did",
    "can",
    "will",
    "just",
    "very",
    "really",
    "like",
    "about",
}

_TYPE_CYCLE = ["tip", "story", "opinion", "list", "fact", "comparison", "qa"]


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]


def _title_from(text: str, limit: int = 8) -> str:
    words = re.findall(r"[\w'’-]+", text, flags=re.UNICODE)
    meaningful = [word for word in words if word.lower() not in _STOPWORDS] or words
    title = " ".join(meaningful[:limit])
    return (title[:197].rstrip() + "…") if len(title) > 197 else title or "Untitled moment"


class MockLlmProvider:
    name = "mock"
    model = "mock-clip-analyzer-v1"

    def __init__(self) -> None:
        self.last_usage = TokenUsage()

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        max_tokens: int = 4000,
    ) -> dict[str, Any]:
        try:
            payload = json.loads(user_prompt)
        except json.JSONDecodeError as exc:  # pragma: no cover - промпт строим мы сами
            raise LlmError(
                "invalid_prompt",
                "The analysis request was malformed.",
                internal=str(exc),
                retryable=False,
            ) from exc

        segments: list[dict[str, Any]] = payload.get("segments") or []
        if not segments:
            raise LlmError(
                "empty_transcript",
                "The transcript is empty, so there is nothing to analyse.",
                retryable=False,
            )

        duration_range = payload.get("duration_range_ms") or {}
        min_ms = int(duration_range.get("min") or 15_000)
        max_ms = int(duration_range.get("max") or 60_000)
        max_candidates = int(payload.get("max_candidates") or 8)
        allowed = payload.get("allowed_clip_types") or _TYPE_CYCLE
        target = max(min_ms, (min_ms + max_ms) // 2)

        candidates: list[dict[str, Any]] = []
        index = 0
        while index < len(segments) and len(candidates) < max_candidates:
            window = self._collect(segments, index, target, max_ms)
            if window is None:
                index += 1
                continue
            block = segments[index : index + window]
            text = " ".join(str(segment.get("text", "")).strip() for segment in block).strip()
            if not text:
                index += window
                continue

            sentences = _sentences(text)
            hook = sentences[0] if sentences else text[:120]
            clip_type = allowed[len(candidates) % len(allowed)]
            score = self._score(block, min_ms, max_ms, len(candidates))
            window_ms = sum(
                int(segment.get("end_ms", 0)) - int(segment.get("start_ms", 0)) for segment in block
            )

            candidates.append(
                {
                    "title": _title_from(text),
                    "hook": hook[:400],
                    "description": text[:600],
                    "start_ms": int(block[0].get("start_ms", 0)),
                    "end_ms": int(block[-1].get("end_ms", 0)),
                    "transcript": text,
                    "clip_type": clip_type,
                    "editorial_score": score,
                    "score_explanation": (
                        f"Opens with a complete thought, stays self-contained, "
                        f"fits the {min_ms // 1000}-{max_ms // 1000}s target "
                        f"({window_ms // 1000}s)."
                    ),
                    "speaker_ids": sorted(
                        {
                            str(segment.get("speaker_id"))
                            for segment in block
                            if segment.get("speaker_id")
                        }
                    ),
                    "suggested_graphics": [],
                    "warnings": [],
                }
            )
            index += window

        return {"candidates": candidates}

    def _collect(
        self, segments: list[dict[str, Any]], start_index: int, target: int, max_ms: int
    ) -> int | None:
        """Подбирает количество сегментов, попадающее в целевой диапазон длительности."""
        first_start = int(segments[start_index].get("start_ms", 0))
        best: int | None = None
        for count in range(1, len(segments) - start_index + 1):
            end = int(segments[start_index + count - 1].get("end_ms", 0))
            duration = end - first_start
            if duration > max_ms + 2000:
                break
            best = count
            if duration >= target:
                break
        return best

    def _score(self, block: list[dict[str, Any]], min_ms: int, max_ms: int, rank: int) -> int:
        duration = sum(
            max(0, int(segment.get("end_ms", 0)) - int(segment.get("start_ms", 0)))
            for segment in block
        )
        if duration <= 0:
            return 10
        # Чем ближе к середине запрошенного диапазона, тем выше оценка.
        centre = (min_ms + max_ms) / 2
        fit = max(0.0, 1.0 - abs(duration - centre) / max(1.0, centre))
        words = sum(len(str(segment.get("text", "")).split()) for segment in block)
        density = min(1.0, words / max(1.0, duration / 1000 * 3))
        base = 55 + int(fit * 30) + int(density * 10) - min(10, rank * 2)
        return max(10, min(98, base))
