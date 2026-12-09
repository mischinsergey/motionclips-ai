"""Плашки-образы: валидация ответа модели. В плашках не должно быть слов."""

from __future__ import annotations

from app.services.motion.moments import clean_emoji, clean_value, detect_moments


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
                {"time_ms": 8000, "kind": "emoji", "emoji": "🔥 огонь"},
                {"time_ms": 2000, "kind": "number", "value": "8K $", "emoji": "💰"},
                {"time_ms": 99999, "kind": "number", "value": "5", "emoji": "💰"},
                {"time_ms": 2500, "kind": "number", "value": "9", "emoji": "💰"},
                {"time_ms": 5000, "kind": "phrase", "text": "старый тип со словами"},
                {"time_ms": 6000, "kind": "number", "value": "много денег"},
            ]
        }
    )
    moments, tokens = detect_moments(llm, text="речь", title="Клип", duration_ms=10000)
    assert tokens == 240
    assert [m["time_ms"] for m in moments] == [2000, 8000]
    assert moments[0] == {"time_ms": 2000, "kind": "number", "emoji": "💰", "value": "8K $"}
    assert moments[1]["emoji"] == "🔥"


def test_moments_fail_soft():
    class Broken:
        name = "broken"
        model = "broken"

        def complete_json(self, **_kwargs):
            raise RuntimeError("provider down")

    moments, tokens = detect_moments(Broken(), text="речь", title="Клип", duration_ms=10000)
    assert moments == [] and tokens == 0


def test_trend_and_compare_keep_only_numbers_and_emoji():
    llm = FakeLlm(
        {
            "moments": [
                {"time_ms": 1000, "kind": "trend", "direction": "down", "value": "−30% продаж"},
                {"time_ms": 5000, "kind": "compare", "from": "6 часов работы", "to": "5 мин"},
                {"time_ms": 9000, "kind": "compare", "from": "😩", "to": "😎"},
            ]
        }
    )
    moments, _ = detect_moments(llm, text="речь", title="Клип", duration_ms=10000)
    assert moments[0]["direction"] == "down" and moments[0]["value"] == "−30%"
    assert moments[1]["from"] == "6" and moments[1]["to"] == "5 мин"
    assert (moments[2]["from"], moments[2]["to"]) == ("😩", "😎")


def test_clean_helpers():
    assert clean_value("8 тысяч $") == "8 $"
    assert clean_value("x10") == "x10"
    assert clean_value("очень много") == ""
    assert clean_emoji("🧠 и 💡 и 🚀 и 🔥") == "🧠💡🚀"
    assert clean_emoji("👍🏽", limit=1) == "👍🏽"
    assert clean_emoji("❤️") == "❤️"
