"""Акцентные моменты: валидация ответа модели и перенос в карточки."""

from __future__ import annotations

from app.services.motion.moments import detect_moments, moments_to_cards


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


def test_moments_become_cards_at_the_right_frames():
    moments = [
        {"time_ms": 3000, "kind": "number", "text": "8 тысяч долларов"},
        {"time_ms": 6000, "kind": "phrase", "text": "деньги не возвращаются"},
    ]
    cards = moments_to_cards(moments, duration_frames=300, duration_ms=10000, fps=30)
    assert len(cards) == 2
    # 3000 мс из 10000 при 300 кадрах = кадр 90 плюс сдвиг 0,3 с (9 кадров).
    assert cards[0].from_frame == 99
    assert cards[0].type == "number"
    assert cards[1].type == "quote"
    assert cards[0].to_frame > cards[0].from_frame
