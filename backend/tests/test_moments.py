"""Акцентные моменты: валидация ответа модели."""

from __future__ import annotations

from app.services.motion.moments import detect_moments


class FakeLlm:
    name = "fake"
    model = "fake-moments"

    def __init__(self, payload):
        self.payload = payload
        self.last_usage = type("U", (), {"total_tokens": 240})()

    def complete_json(self, **_kwargs):
        return self.payload


def test_moments_are_filtered_and_sorted():
    llm = FakeLlm(
        {
            "moments": [
                {"time_ms": 8000, "kind": "phrase", "text": "деньги не возвращаются"},
                {"time_ms": 2000, "kind": "number", "text": "8 тысяч долларов"},
                {"time_ms": 99999, "kind": "number", "text": "вне клипа"},
                {"time_ms": 2500, "kind": "number", "text": "дубль в том же окне"},
                {"time_ms": 3000, "kind": "unknown", "text": "неизвестный тип"},
            ]
        }
    )
    moments, tokens = detect_moments(llm, text="речь", title="Клип", duration_ms=10000)
    assert tokens == 240
    assert [m["time_ms"] for m in moments] == [2000, 8000]
    assert moments[0]["kind"] == "number"


def test_moments_fail_soft():
    class Broken:
        name = "broken"
        model = "broken"

        def complete_json(self, **_kwargs):
            raise RuntimeError("provider down")

    moments, tokens = detect_moments(Broken(), text="речь", title="Клип", duration_ms=10000)
    assert moments == [] and tokens == 0


def test_list_moments_keep_their_items():
    llm = FakeLlm({"moments": [{"time_ms": 1000, "kind": "list", "text": "снимаем\nмонтируем"}]})
    moments, _ = detect_moments(llm, text="речь", title="Клип", duration_ms=10000)
    assert moments[0]["text"] == "снимаем\nмонтируем"
