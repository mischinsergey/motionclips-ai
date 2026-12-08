"""Транскрипция: запуск анализа, чтение транскрипта, ручная правка."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

from app.adapters.stt import SttError
from app.adapters.stt.faster_whisper import FasterWhisperStt
from app.adapters.stt.mock import SCRIPT
from app.worker import handlers as handler_module
from app.worker.runner import run_once
from tests.conftest import auth_headers, drain_jobs, register_user, upload_asset


def _setup(client, email: str = "stt@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "workflow_type": "repurpose",
            "title": "Podcast",
        },
    ).json()
    return headers, workspace, project


@pytest.fixture
def stt_setup(client, sample_video_bytes):
    """Проект с загруженным настоящим видео: FFmpeg сможет извлечь аудио."""
    headers, workspace, project = _setup(client)
    response = upload_asset(
        client,
        headers,
        workspace["id"],
        data=sample_video_bytes,
        project_id=project["id"],
    )
    assert response.status_code == 200, response.text
    return headers, workspace, project, response.json()


def test_analyze_requires_source_asset(client):
    headers, workspace, project = _setup(client)
    response = client.post(f"/api/v1/projects/{project['id']}/repurpose/analyze", headers=headers)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "no_source_asset"


def test_analyze_rejects_product_ads_project(client):
    headers, workspace, _ = _setup(client)
    product_project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "workflow_type": "product_ads",
            "title": "Ad",
        },
    ).json()
    response = client.post(
        f"/api/v1/projects/{product_project['id']}/repurpose/analyze", headers=headers
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "wrong_workflow"


def test_analyze_transcribes_and_exposes_words(client, stt_setup):
    headers, _workspace, project, asset = stt_setup

    response = client.post(f"/api/v1/projects/{project['id']}/repurpose/analyze", headers=headers)
    assert response.status_code == 202, response.text
    job = response.json()
    assert job["task_type"] == "media.transcribe"

    assert run_once() is True
    finished = client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()
    assert finished["status"] == "succeeded", finished
    assert finished["result"]["segments"] == len(SCRIPT)

    transcript = client.get(f"/api/v1/projects/{project['id']}/transcript", headers=headers)
    assert transcript.status_code == 200
    body = transcript.json()
    assert body["status"] == "ready"
    assert body["language"] == "en"
    assert body["provider"] == "mock"
    assert body["version"] == 1
    assert body["asset_id"] == asset["id"]
    assert len(body["segments"]) == len(SCRIPT)

    first = body["segments"][0]
    assert first["text"] == SCRIPT[0]
    assert first["original_text"] == SCRIPT[0]
    assert first["is_edited"] is False
    assert first["words"], "слова должны приходить с таймкодами"
    assert first["words"][0]["start_ms"] <= first["words"][0]["end_ms"]
    assert first["start_ms"] < first["end_ms"]


def test_transcript_requires_existing_project_and_ownership(client, stt_setup):
    headers, _workspace, project, _asset = stt_setup

    missing = client.get("/api/v1/projects/unknown/transcript", headers=headers)
    assert missing.status_code == 404

    intruder = register_user(client, email="intruder@example.com")
    other_headers = auth_headers(intruder["tokens"])
    assert (
        client.get(
            f"/api/v1/projects/{project['id']}/transcript", headers=other_headers
        ).status_code
        == 404
    )


def test_second_analysis_creates_new_version(client, stt_setup):
    headers, _workspace, project, _asset = stt_setup

    for _ in range(2):
        client.post(f"/api/v1/projects/{project['id']}/repurpose/analyze", headers=headers)
        # Каждый анализ порождает транскрипцию и следующее за ней задание поиска клипов.
        assert drain_jobs() >= 2

    transcript = client.get(f"/api/v1/projects/{project['id']}/transcript", headers=headers).json()
    assert transcript["version"] == 2


def test_manual_correction_keeps_original_text(client, stt_setup):
    headers, _workspace, project, _asset = stt_setup
    client.post(f"/api/v1/projects/{project['id']}/repurpose/analyze", headers=headers)
    assert run_once() is True

    segment_id = client.get(f"/api/v1/projects/{project['id']}/transcript", headers=headers).json()[
        "segments"
    ][0]["id"]

    corrected = client.patch(
        f"/api/v1/transcript/segments/{segment_id}",
        headers=headers,
        json={"text": "  Welcome back to the show!  "},
    )
    assert corrected.status_code == 200, corrected.text
    body = corrected.json()
    assert body["text"] == "Welcome back to the show!"
    assert body["original_text"] == SCRIPT[0]
    assert body["is_edited"] is True

    # Повторная правка не перезаписывает исходный машинный текст.
    again = client.patch(
        f"/api/v1/transcript/segments/{segment_id}",
        headers=headers,
        json={"text": "Welcome back."},
    )
    assert again.json()["original_text"] == SCRIPT[0]


def test_empty_correction_is_rejected(client, stt_setup):
    headers, _workspace, project, _asset = stt_setup
    client.post(f"/api/v1/projects/{project['id']}/repurpose/analyze", headers=headers)
    assert run_once() is True
    segment_id = client.get(f"/api/v1/projects/{project['id']}/transcript", headers=headers).json()[
        "segments"
    ][0]["id"]

    response = client.patch(
        f"/api/v1/transcript/segments/{segment_id}", headers=headers, json={"text": "   "}
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "empty_text"


def test_segment_of_other_workspace_is_hidden(client, stt_setup):
    headers, _workspace, project, _asset = stt_setup
    client.post(f"/api/v1/projects/{project['id']}/repurpose/analyze", headers=headers)
    assert run_once() is True
    segment_id = client.get(f"/api/v1/projects/{project['id']}/transcript", headers=headers).json()[
        "segments"
    ][0]["id"]

    other = register_user(client, email="b@example.com")
    other_headers = auth_headers(other["tokens"])
    assert (
        client.patch(
            f"/api/v1/transcript/segments/{segment_id}",
            headers=other_headers,
            json={"text": "hijack"},
        ).status_code
        == 404
    )


def test_unsupported_language_is_rejected(client, stt_setup):
    headers, _workspace, project, _asset = stt_setup
    response = client.post(
        f"/api/v1/projects/{project['id']}/repurpose/analyze",
        headers=headers,
        json={"language": "de"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unsupported_language"


def test_supported_language_is_passed_to_job(client, stt_setup):
    headers, _workspace, project, _asset = stt_setup
    response = client.post(
        f"/api/v1/projects/{project['id']}/repurpose/analyze",
        headers=headers,
        json={"language": "ru"},
    )
    assert response.status_code == 202
    assert run_once() is True
    transcript = client.get(f"/api/v1/projects/{project['id']}/transcript", headers=headers).json()
    assert transcript["language"] == "ru"


def test_stt_failure_is_reported_without_leaking_details(client, stt_setup, monkeypatch):
    headers, _workspace, project, _asset = stt_setup

    class BrokenProvider:
        name = "broken"
        model = "broken-v1"

        def transcribe(self, *_args, **_kwargs):
            raise SttError(
                "stt_failed",
                "We could not recognise speech in this file.",
                internal="CUDA out of memory at 0xdeadbeef",
            )

    monkeypatch.setattr(handler_module, "get_stt_provider", lambda: BrokenProvider())

    job = client.post(f"/api/v1/projects/{project['id']}/repurpose/analyze", headers=headers).json()
    assert run_once() is True

    fetched = client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()
    assert fetched["status"] == "failed"
    assert fetched["error_code"] == "stt_failed"
    assert "CUDA" not in fetched["user_safe_error_message"]
    assert "recognise" in fetched["user_safe_error_message"]

    # Транскрипта нет — эндпоинт честно отвечает 404.
    assert (
        client.get(f"/api/v1/projects/{project['id']}/transcript", headers=headers).status_code
        == 404
    )


WHISPER_AVAILABLE = importlib.util.find_spec("faster_whisper") is not None
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.skipif(not WHISPER_AVAILABLE, reason="faster-whisper is not installed")
@pytest.mark.parametrize(
    ("filename", "language", "expected_words"),
    [
        ("speech_en.wav", "en", ("hello", "test", "speech")),
        ("speech_ru.wav", "ru", None),
    ],
)
def test_local_whisper_recognises_speech(filename, language, expected_words):
    """Реальная проверка локальной модели Whisper на записанной речи."""
    fixture = FIXTURES / filename
    if not fixture.is_file():
        pytest.skip(f"{filename} is missing; run scripts/make_speech_fixtures.py")

    result = FasterWhisperStt("tiny").transcribe(fixture, language=language)

    assert result.provider == "faster_whisper"
    assert result.segments, "должны быть распознанные сегменты"
    assert result.word_count > 3
    assert result.duration_ms and result.duration_ms > 1000

    text = result.text.lower()
    if expected_words is not None:
        assert any(word in text for word in expected_words), text
    else:
        # ТЗ §15.6: корректная работа с кириллицей.
        assert re.search(r"[а-яё]", text), text

    first = result.segments[0]
    assert first.words, "слова должны иметь таймкоды"
    assert first.words[0].start_ms <= first.words[0].end_ms
    assert all(segment.end_ms >= segment.start_ms for segment in result.segments)


@pytest.mark.skipif(not WHISPER_AVAILABLE, reason="faster-whisper is not installed")
def test_local_whisper_detects_language_automatically():
    fixture = FIXTURES / "speech_ru.wav"
    if not fixture.is_file():
        pytest.skip("speech_ru.wav is missing; run scripts/make_speech_fixtures.py")

    result = FasterWhisperStt("tiny").transcribe(fixture)
    assert result.language in {"ru", "en"}
    if result.language == "ru":
        assert re.search(r"[а-яё]", result.text.lower())
