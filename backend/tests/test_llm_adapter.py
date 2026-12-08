"""LLM-адаптер и схема ответа: разбор, ошибки и предохранители."""

from __future__ import annotations

import json

import httpx
import pytest

from app.adapters.llm.base import LlmError
from app.adapters.llm.openai_compatible import OpenAiCompatibleLlm
from app.services.prompts.clip_analysis import LlmCandidateList, output_schema

BASE = {
    "base_url": "https://llm.example/v1",
    "api_key": "test-key",
    "model": "test-model",
    "live_mode": True,
}


def _response(status: int, payload: dict | str = "") -> httpx.Response:
    request = httpx.Request("POST", "https://llm.example/v1/chat/completions")
    if isinstance(payload, str):
        return httpx.Response(status, text=payload, request=request)
    return httpx.Response(status, json=payload, request=request)


def _completion(content: str) -> httpx.Response:
    return _response(200, {"choices": [{"message": {"content": content}}]})


def _adapter(**overrides) -> OpenAiCompatibleLlm:
    params = {**BASE, **overrides}
    return OpenAiCompatibleLlm(**params)


def test_live_mode_is_required(monkeypatch):
    called = {"value": False}

    def fake_post(*_args, **_kwargs):
        called["value"] = True
        return _completion("{}")

    monkeypatch.setattr("app.adapters.llm.openai_compatible.httpx.post", fake_post)
    adapter = _adapter(live_mode=False)

    with pytest.raises(LlmError) as error:
        adapter.complete_json(system_prompt="s", user_prompt="u", json_schema={})
    assert error.value.code == "provider_disabled"
    assert error.value.retryable is False
    assert called["value"] is False, "в выключенном режиме сетевой вызов не выполняется"


@pytest.mark.parametrize("field", ["base_url", "api_key"])
def test_missing_configuration_is_reported(field):
    adapter = _adapter(**{field: ""})
    with pytest.raises(LlmError) as error:
        adapter.complete_json(system_prompt="s", user_prompt="u", json_schema={})
    assert error.value.code == "provider_not_configured"
    assert error.value.retryable is False


def test_successful_completion_is_parsed(monkeypatch):
    captured: dict = {}

    def fake_post(url, *, headers, json, timeout):  # noqa: A002 - сигнатура httpx.post
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = json
        return _completion('{"candidates": []}')

    monkeypatch.setattr("app.adapters.llm.openai_compatible.httpx.post", fake_post)
    result = _adapter().complete_json(
        system_prompt="system text",
        user_prompt='{"task": "x"}',
        json_schema={"type": "object"},
        max_tokens=123,
    )

    assert result == {"candidates": []}
    assert captured["url"] == "https://llm.example/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    payload = captured["payload"]
    assert payload["model"] == "test-model"
    assert payload["max_tokens"] == 123
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["messages"][0]["role"] == "system"
    assert "JSON Schema" in payload["messages"][0]["content"]
    assert payload["messages"][1]["content"] == '{"task": "x"}'


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (401, "provider_auth_failed", False),
        (403, "provider_auth_failed", False),
        (429, "provider_rate_limited", True),
        (500, "provider_error", True),
        (400, "provider_bad_request", False),
    ],
)
def test_http_errors_are_mapped(monkeypatch, status, code, retryable):
    monkeypatch.setattr(
        "app.adapters.llm.openai_compatible.httpx.post",
        lambda *_args, **_kwargs: _response(status, "upstream says no"),
    )
    with pytest.raises(LlmError) as error:
        _adapter().complete_json(system_prompt="s", user_prompt="u", json_schema={})
    assert error.value.code == code
    assert error.value.retryable is retryable


def test_timeout_is_retryable(monkeypatch):
    def raise_timeout(*_args, **_kwargs):
        raise httpx.TimeoutException("too slow")

    monkeypatch.setattr("app.adapters.llm.openai_compatible.httpx.post", raise_timeout)
    with pytest.raises(LlmError) as error:
        _adapter().complete_json(system_prompt="s", user_prompt="u", json_schema={})
    assert error.value.code == "provider_timeout"
    assert error.value.retryable is True


def test_non_json_content_is_rejected(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.llm.openai_compatible.httpx.post",
        lambda *_args, **_kwargs: _completion("Sure! Here are your clips: ..."),
    )
    with pytest.raises(LlmError) as error:
        _adapter().complete_json(system_prompt="s", user_prompt="u", json_schema={})
    assert error.value.code == "invalid_json"


def test_json_array_instead_of_object_is_rejected(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.llm.openai_compatible.httpx.post",
        lambda *_args, **_kwargs: _completion("[1, 2, 3]"),
    )
    with pytest.raises(LlmError) as error:
        _adapter().complete_json(system_prompt="s", user_prompt="u", json_schema={})
    assert error.value.code == "invalid_json"


# --- схема результата ------------------------------------------------------


def test_output_schema_requires_candidates():
    schema = output_schema()
    assert schema["title"] == "LlmCandidateList"
    assert "candidates" in schema["properties"]
    assert json.dumps(schema)  # сериализуется целиком


def test_schema_rejects_unknown_fields():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        LlmCandidateList.model_validate({"candidates": [], "extra_field": True})


def test_schema_rejects_score_out_of_range():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        LlmCandidateList.model_validate(
            {
                "candidates": [
                    {
                        "title": "t",
                        "start_ms": 0,
                        "end_ms": 1000,
                        "editorial_score": 101,
                    }
                ]
            }
        )


def test_schema_accepts_documented_shape():
    payload = {
        "candidates": [
            {
                "title": "A moment",
                "hook": "First line",
                "description": "d",
                "start_ms": 0,
                "end_ms": 30_000,
                "transcript": "text",
                "clip_type": "tip",
                "editorial_score": 80,
                "score_explanation": "clear",
                "speaker_ids": ["s1"],
                "suggested_graphics": [{"kind": "title_card"}],
                "warnings": [{"code": "needs_context"}],
            }
        ]
    }
    parsed = LlmCandidateList.model_validate(payload)
    assert parsed.candidates[0].clip_type == "tip"
    assert parsed.candidates[0].editorial_score == 80
