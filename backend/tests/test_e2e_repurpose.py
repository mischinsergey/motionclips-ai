"""Сквозной тест основного пути: загрузка → анализ → рендер клипа → экспорт → ZIP.

Один тест на весь pipeline Repurpose Studio. Он не заменяет модульные тесты, но ловит
поломки на стыках: если поменяется контракт между загрузкой, анализом и рендером,
модульные тесты могут остаться зелёными, а этот упадёт.
"""

from __future__ import annotations

import pytest

from tests.conftest import drain_jobs, auth_headers, find_binary, register_user, upload_asset

needs_ffmpeg = pytest.mark.skipif(
    not find_binary("ffmpeg"), reason="FFmpeg is not available"
)


@needs_ffmpeg
def test_repurpose_pipeline_end_to_end(client, sample_video_bytes):
    data = register_user(client, email="e2e@example.com")
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]

    # Короткий диапазон под длину фикстуры.
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "workflow_type": "repurpose",
            "title": "E2E",
            "settings": {"clip_length_min_ms": 1500, "clip_length_max_ms": 4000},
        },
    ).json()

    asset = upload_asset(
        client, headers, workspace["id"], data=sample_video_bytes, project_id=project["id"]
    )
    assert asset.status_code == 200, asset.text
    assert asset.json()["status"] == "ready"
    asset_id = asset.json()["id"]

    started = client.post(
        f"/api/v1/projects/{project['id']}/repurpose/analyze",
        headers=headers,
        json={"asset_id": asset_id, "language": "en"},
    )
    assert started.status_code == 202, started.text
    # Транскрипция и следующий за ней поиск клипов.
    assert drain_jobs(limit=6) >= 2

    transcript = client.get(f"/api/v1/projects/{project['id']}/transcript", headers=headers)
    assert transcript.status_code == 200
    assert transcript.json()["segments"], "транскрипт должен содержать сегменты"

    clips = client.get(
        f"/api/v1/projects/{project['id']}/clip-candidates", headers=headers
    ).json()
    assert clips, "анализ должен предложить хотя бы одного кандидата"
    clip = clips[0]

    accepted = client.patch(
        f"/api/v1/clip-candidates/{clip['id']}", headers=headers, json={"status": "accepted"}
    )
    assert accepted.status_code == 200

    render = client.post(f"/api/v1/clip-candidates/{clip['id']}/render", headers=headers)
    assert render.status_code == 202, render.text
    assert drain_jobs(limit=2) >= 1

    job = client.get(f"/api/v1/jobs/{render.json()['id']}", headers=headers).json()
    assert job["status"] == "succeeded", job
    assert job["result"]["width"] == 1080
    assert job["result"]["height"] == 1920

    exports = client.get(f"/api/v1/projects/{project['id']}/exports", headers=headers).json()
    assert len(exports) == 1
    export = exports[0]

    url = client.post(f"/api/v1/exports/{export['id']}/download-url", headers=headers).json()["url"]
    file = client.get(url)
    assert file.status_code == 200
    assert int(file.headers["content-length"]) == export["file_size"]

    archive = client.post(f"/api/v1/projects/{project['id']}/exports/zip", headers=headers)
    assert archive.status_code == 201, archive.text
    assert archive.json()["render_settings"]["items"] == 1

    usage = client.get(
        "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert usage["charged_total"] > 0, "успешные задания должны списывать кредиты"
    assert usage["reserved"] == 0, "резервов не должно остаться"
