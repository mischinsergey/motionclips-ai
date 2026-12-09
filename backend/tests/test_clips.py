"""Клипы: цепочка анализа, ручные кандидаты, правка и правила валидации §5.5."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.db.models.project import Project
from app.db.models.transcript import Transcript
from app.db.session import SessionLocal
from app.services.clip_analysis import analyze_transcript
from app.worker.runner import run_once
from tests.conftest import auth_headers, register_user, upload_asset

# Короткое видео в фикстуре (3 с), поэтому диапазон клипа задаём маленьким.
SHORT_RANGE = {"clip_length_min_ms": 1500, "clip_length_max_ms": 4000}


def _setup(client, email: str = "clips@example.com", settings: dict | None = None):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "workflow_type": "repurpose",
            "title": "Clips",
            "settings": settings or SHORT_RANGE,
        },
    ).json()
    return headers, workspace, project


@pytest.fixture
def clip_setup(client, sample_video_bytes):
    """Проект, видео, транскрипт и запущенный анализ клипов."""
    headers, workspace, project = _setup(client)
    asset = upload_asset(
        client, headers, workspace["id"], data=sample_video_bytes, project_id=project["id"]
    ).json()

    started = client.post(
        f"/api/v1/projects/{project['id']}/repurpose/analyze",
        headers=headers,
        json={"asset_id": asset["id"], "language": "en"},
    )
    assert started.status_code == 202, started.text
    transcribe_job = started.json()

    # Первое задание — транскрипция, второе (поставленное им же) — поиск клипов.
    assert run_once() is True
    assert run_once() is True

    transcript = client.get(f"/api/v1/projects/{project['id']}/transcript", headers=headers)
    assert transcript.status_code == 200, transcript.text
    return headers, project, transcript.json(), transcribe_job


class FakeLlm:
    name = "fake"
    model = "fake-v1"

    def __init__(self, candidates: list[dict]) -> None:
        self.candidates = candidates

    def complete_json(self, **_kwargs) -> dict:
        return {"candidates": self.candidates}


def _candidate(**overrides) -> dict:
    base = {
        "title": "A strong moment",
        "hook": "First sentence.",
        "description": "Description",
        "start_ms": 0,
        "end_ms": 2000,
        "transcript": "",
        "clip_type": "tip",
        "editorial_score": 70,
        "score_explanation": "Standalone and clear.",
        "speaker_ids": ["speaker_1"],
        "suggested_graphics": [],
        "warnings": [],
    }
    base.update(overrides)
    return base


def _transcript_row(project_id: str):
    from sqlalchemy import select

    from app.db.models.transcript import Transcript

    db = SessionLocal()
    try:
        return db.scalar(
            select(Transcript)
            .where(Transcript.project_id == project_id)
            .order_by(Transcript.version.desc())
        )
    finally:
        db.close()


# --- цепочка анализа -------------------------------------------------------


def test_analysis_creates_candidates_for_project(client, clip_setup):
    headers, project, _transcript, transcribe_job = clip_setup

    jobs = client.get(
        "/api/v1/jobs", params={"workspace_id": project["workspace_id"]}, headers=headers
    ).json()
    assert {job["task_type"] for job in jobs} == {"media.transcribe", "clip.analyze"}
    assert all(job["status"] == "succeeded" for job in jobs), jobs

    clips = client.get(f"/api/v1/projects/{project['id']}/clip-candidates", headers=headers).json()
    assert clips, "анализ должен предложить хотя бы один клип"
    first = clips[0]
    assert first["status"] == "proposed"
    assert first["is_manual"] is False
    assert first["prompt_version"] == "clip-analysis-v2"
    assert first["llm_provider"] == "mock"
    assert first["duration_ms"] == first["end_ms"] - first["start_ms"]
    assert 1500 <= first["duration_ms"] <= 4000 * 1.2
    assert 0 <= first["editorial_score"] <= 100
    assert first["transcript_snapshot"], "текст фрагмента сохраняется"
    assert first["explanation"], "объяснение оценки обязательно (ТЗ §5.4)"

    assert transcribe_job["task_type"] == "media.transcribe"


def test_candidates_are_ordered_by_score(client, clip_setup):
    headers, project, _transcript, _job = clip_setup
    clips = client.get(f"/api/v1/projects/{project['id']}/clip-candidates", headers=headers).json()
    scores = [clip["editorial_score"] for clip in clips]
    assert scores == sorted(scores, reverse=True)


# --- ручные кандидаты и правка --------------------------------------------


def test_manual_clip_creation(client, clip_setup):
    headers, project, _transcript, _job = clip_setup
    created = client.post(
        f"/api/v1/projects/{project['id']}/clip-candidates",
        headers=headers,
        json={
            "start_ms": 500,
            "end_ms": 2200,
            "title": "Manual cut",
            "hook": "My own hook",
            "clip_type": "story",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["is_manual"] is True
    assert body["status"] == "accepted"
    assert body["duration_ms"] == 1700


def test_manual_clip_rejects_bad_bounds(client, clip_setup):
    headers, project = clip_setup[0], clip_setup[1]
    response = client.post(
        f"/api/v1/projects/{project['id']}/clip-candidates",
        headers=headers,
        json={"start_ms": 2000, "end_ms": 2000, "title": "Bad"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_bounds"


def test_update_clip_bounds_and_status(client, clip_setup):
    headers, project, _transcript, _job = clip_setup
    clip = client.get(f"/api/v1/projects/{project['id']}/clip-candidates", headers=headers).json()[
        0
    ]

    updated = client.patch(
        f"/api/v1/clip-candidates/{clip['id']}",
        headers=headers,
        json={"start_ms": 200, "end_ms": 2600, "status": "accepted", "title": "Renamed"},
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["title"] == "Renamed"
    assert body["status"] == "accepted"
    assert body["duration_ms"] == 2400


def test_update_rejects_inverted_bounds_and_bad_status(client, clip_setup):
    headers, project, _transcript, _job = clip_setup
    clip = client.get(f"/api/v1/projects/{project['id']}/clip-candidates", headers=headers).json()[
        0
    ]

    inverted = client.patch(
        f"/api/v1/clip-candidates/{clip['id']}",
        headers=headers,
        json={"start_ms": 2000, "end_ms": 1000},
    )
    assert inverted.status_code == 400
    assert inverted.json()["error"]["code"] == "invalid_bounds"

    bad_status = client.patch(
        f"/api/v1/clip-candidates/{clip['id']}",
        headers=headers,
        json={"status": "maybe"},
    )
    assert bad_status.status_code == 400
    assert bad_status.json()["error"]["code"] == "invalid_status"


def test_delete_clip(client, clip_setup):
    headers, project, _transcript, _job = clip_setup
    clip = client.get(f"/api/v1/projects/{project['id']}/clip-candidates", headers=headers).json()[
        0
    ]
    assert (
        client.delete(f"/api/v1/clip-candidates/{clip['id']}", headers=headers).status_code == 204
    )
    remaining = client.get(
        f"/api/v1/projects/{project['id']}/clip-candidates", headers=headers
    ).json()
    assert all(item["id"] != clip["id"] for item in remaining)


def test_tenant_isolation_on_clips(client, clip_setup):
    headers, project, _transcript, _job = clip_setup
    clip = client.get(f"/api/v1/projects/{project['id']}/clip-candidates", headers=headers).json()[
        0
    ]

    other = register_user(client, email="intruder@example.com")
    other_headers = auth_headers(other["tokens"])
    assert (
        client.get(
            f"/api/v1/projects/{project['id']}/clip-candidates", headers=other_headers
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/clip-candidates/{clip['id']}",
            headers=other_headers,
            json={"title": "hijack"},
        ).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/clip-candidates/{clip['id']}", headers=other_headers).status_code
        == 404
    )


def test_reanalysis_replaces_ai_candidates_but_keeps_manual(client, clip_setup):
    headers, project, _transcript, _job = clip_setup
    client.post(
        f"/api/v1/projects/{project['id']}/clip-candidates",
        headers=headers,
        json={"start_ms": 100, "end_ms": 900, "title": "Keep me"},
    )

    rerun = client.post(
        f"/api/v1/projects/{project['id']}/clips/analyze",
        headers=headers,
        json={"instructions": "Find practical tips", "max_candidates": 3},
    )
    assert rerun.status_code == 202, rerun.text
    assert run_once() is True

    clips = client.get(f"/api/v1/projects/{project['id']}/clip-candidates", headers=headers).json()
    assert any(clip["title"] == "Keep me" for clip in clips), "ручной клип не удаляется"
    assert sum(1 for clip in clips if not clip["is_manual"]) >= 1


def test_clips_analyze_requires_transcript(client):
    headers, _workspace, project = _setup(client, email="notranscript@example.com")
    response = client.post(
        f"/api/v1/projects/{project['id']}/clips/analyze", headers=headers, json={}
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "no_transcript"


# --- правила валидации §5.5 ------------------------------------------------


def _analyze_with(project_id: str, fake: FakeLlm):
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        transcript = db.scalar(
            select(Transcript)
            .where(Transcript.project_id == project_id)
            .order_by(Transcript.version.desc())
            .limit(1)
        )
        return analyze_transcript(
            db, project=project, transcript=transcript, llm=fake, replace_existing=True
        )
    finally:
        db.close()


def test_out_of_range_duration_is_skipped(clip_setup):
    _headers, project, _transcript, _job = clip_setup
    outcome = _analyze_with(project["id"], FakeLlm([_candidate(start_ms=0, end_ms=600)]))
    assert outcome.created == []
    assert outcome.skipped[0]["reason"] == "duration_out_of_range"


def test_invented_transcript_is_skipped(clip_setup):
    _headers, project, _transcript, _job = clip_setup
    outcome = _analyze_with(
        project["id"],
        FakeLlm(
            [
                _candidate(
                    start_ms=0,
                    end_ms=2000,
                    transcript="buy now limited offer superb quality guaranteed",
                )
            ]
        ),
    )
    assert outcome.created == []
    assert outcome.skipped[0]["reason"] == "invented_transcript"


def test_model_text_is_replaced_by_transcript(clip_setup):
    _headers, project, _transcript, _job = clip_setup
    outcome = _analyze_with(
        project["id"],
        FakeLlm(
            [
                _candidate(
                    start_ms=0,
                    end_ms=2000,
                    transcript="Welcome back to the podcast",
                )
            ]
        ),
    )
    assert len(outcome.created) == 1
    clip = outcome.created[0]
    assert "Welcome back" in clip.transcript_snapshot
    assert any(w["code"] == "transcript_corrected" for w in clip.warnings)


def test_overlapping_duplicates_are_skipped(clip_setup):
    _headers, project, _transcript, _job = clip_setup
    outcome = _analyze_with(
        project["id"],
        FakeLlm(
            [
                _candidate(start_ms=0, end_ms=2000, title="First"),
                _candidate(start_ms=100, end_ms=2100, title="Overlapping"),
            ]
        ),
    )
    assert len(outcome.created) == 1
    assert outcome.skipped[0]["reason"] == "duplicate_overlap"


def test_bounds_snapped_to_words(clip_setup):
    _headers, project, transcript, _job = clip_setup
    meta = (transcript["duration_ms"], transcript["segments"][0]["start_ms"])
    # 20 мс не совпадает с границей слова: ближайшее начало — 0, ближайший конец — 2100.
    outcome = _analyze_with(project["id"], FakeLlm([_candidate(start_ms=20, end_ms=2080)]))
    assert len(outcome.created) == 1, meta
    clip = outcome.created[0]
    word_starts = {w["start_ms"] for s in transcript["segments"] for w in s["words"]}
    word_ends = {w["end_ms"] for s in transcript["segments"] for w in s["words"]}
    # ТЗ §5.5: границы должны совпадать с границами слов.
    assert clip.start_ms == 0, f"start={clip.start_ms}"
    assert clip.start_ms in word_starts
    assert clip.end_ms in word_ends, f"end={clip.end_ms}"
    assert 2000 <= clip.end_ms <= 2200
    assert clip.end_ms <= transcript["duration_ms"]


def test_invalid_model_output_raises_validation_error(clip_setup):
    from pydantic import ValidationError

    _headers, project, _transcript, _job = clip_setup
    with pytest.raises(ValidationError):
        _analyze_with(project["id"], FakeLlm([_candidate(editorial_score=150)]))


def test_weak_and_housekeeping_fragments_are_filtered():
    from app.services.clip_analysis import is_housekeeping, opening_penalty

    assert is_housekeeping("Не забудьте подписаться на канал и ставьте лайк")
    assert not is_housekeeping("Мы потеряли половину выручки за месяц")
    assert opening_penalty("И вот тогда мы поняли") > 0
    assert opening_penalty("Всем привет, сегодня поговорим") > 0
    assert opening_penalty("Иван потерял всё за один день") == 0
    assert opening_penalty("Мы потеряли половину выручки") == 0


def test_low_score_candidates_are_dropped_and_the_best_wins_overlap(clip_setup):
    _headers, project, _transcript, _job = clip_setup
    outcome = _analyze_with(
        project["id"],
        FakeLlm(
            [
                _candidate(start_ms=0, end_ms=2000, title="Weaker", editorial_score=72),
                _candidate(start_ms=100, end_ms=2100, title="Stronger", editorial_score=90),
                _candidate(start_ms=2100, end_ms=4000, title="Boring", editorial_score=30),
            ]
        ),
    )
    assert [clip.title for clip in outcome.created] == ["Stronger"]
    reasons = {item["title"]: item["reason"] for item in outcome.skipped}
    assert reasons["Weaker"] == "duplicate_overlap"
    assert reasons["Boring"] in {"low_score", "duration_out_of_range", "no_words_in_range"}


def test_clip_look_is_saved_per_clip_and_in_batch(client, clip_setup):
    headers, project, _transcript, _job = clip_setup
    base = f"/api/v1/projects/{project['id']}/clip-candidates"
    first = client.get(base, headers=headers).json()[0]
    created = client.post(
        base, headers=headers, json={"start_ms": 0, "end_ms": 1500, "title": "Manual"}
    )
    assert created.status_code == 201, created.text
    second = created.json()

    single = client.patch(
        f"/api/v1/clip-candidates/{first['id']}",
        headers=headers,
        json={
            "look": {"text_color": "#ffee00", "position": "top"},
            "motion_preset": "premium_editorial",
        },
    )
    assert single.status_code == 200, single.text
    assert single.json()["edit"]["look"]["text_color"] == "#FFEE00"
    assert single.json()["motion_preset"] == "premium_editorial"

    # Ничего не выбрано — стиль ложится на все принятые клипы.
    client.patch(
        f"/api/v1/clip-candidates/{second['id']}", headers=headers, json={"status": "accepted"}
    )
    batch = client.patch(
        f"{base}/look", headers=headers, json={"look": {"accent_color": "#22C55E"}}
    )
    assert batch.status_code == 200, batch.text
    assert [clip["id"] for clip in batch.json()] == [second["id"]]

    # Выбранные клипы и сброс: прежний цвет текста исчезает.
    picked = client.patch(
        f"{base}/look",
        headers=headers,
        json={"clip_ids": [first["id"]], "reset": True, "look": {"size": "l"}},
    )
    assert picked.status_code == 200, picked.text
    look = picked.json()[0]["edit"]["look"]
    assert look["text_color"] is None and look["size"] == "l" and look["position"] == "auto"

    # Стиль переживает перезагрузку списка.
    reloaded = {clip["id"]: clip for clip in client.get(base, headers=headers).json()}
    assert reloaded[second["id"]]["edit"]["look"]["accent_color"] == "#22C55E"
    assert reloaded[first["id"]]["edit"]["look"]["size"] == "l"

    unknown = client.patch(
        f"{base}/look", headers=headers, json={"clip_ids": ["missing"], "look": {"size": "s"}}
    )
    assert unknown.status_code == 404
