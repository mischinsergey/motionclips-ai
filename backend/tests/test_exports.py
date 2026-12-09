"""Финальный экспорт: рендер 1080×1920, Export Center, скачивание."""

from __future__ import annotations

import pytest

from app.worker.runner import run_once
from tests.conftest import auth_headers, find_binary, register_user, upload_asset

needs_ffmpeg = pytest.mark.skipif(not find_binary("ffmpeg"), reason="FFmpeg is not available")


@pytest.fixture
def export_setup(client, sample_video_bytes):
    data = register_user(client, email="export@example.com")
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"workspace_id": workspace["id"], "workflow_type": "repurpose", "title": "Exports"},
    ).json()
    upload_asset(
        client, headers, workspace["id"], data=sample_video_bytes, project_id=project["id"]
    )
    clip = client.post(
        f"/api/v1/projects/{project['id']}/clip-candidates",
        headers=headers,
        json={"start_ms": 200, "end_ms": 1700, "title": "Ready clip"},
    ).json()
    return headers, workspace, project, clip


@needs_ffmpeg
def test_render_creates_full_size_export(client, export_setup):
    headers, _workspace, project, clip = export_setup

    started = client.post(f"/api/v1/clip-candidates/{clip['id']}/render", headers=headers)
    assert started.status_code == 202, started.text
    job = started.json()
    assert job["task_type"] == "clip.render_export"

    assert run_once() is True
    finished = client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()
    assert finished["status"] == "succeeded", finished
    assert finished["result"]["width"] == 1080
    assert finished["result"]["height"] == 1920
    assert finished["result"]["file_size"] > 1000

    exports = client.get(f"/api/v1/projects/{project['id']}/exports", headers=headers).json()
    assert len(exports) == 1
    export = exports[0]
    assert export["clip_id"] == clip["id"]
    assert export["width"] == 1080
    assert export["height"] == 1920
    assert export["duration_ms"] == 1500
    assert export["codec"] == "h264"
    assert export["template_id"].startswith("clip_")
    # Ручной клип не связан с транскриптом, поэтому субтитров у него нет.
    assert export["render_settings"]["captions"] is False


@needs_ffmpeg
def test_download_url_streams_file_with_range(client, export_setup):
    headers, _workspace, project, clip = export_setup
    client.post(f"/api/v1/clip-candidates/{clip['id']}/render", headers=headers)
    assert run_once() is True
    export = client.get(f"/api/v1/projects/{project['id']}/exports", headers=headers).json()[0]

    granted = client.post(f"/api/v1/exports/{export['id']}/download-url", headers=headers)
    assert granted.status_code == 200, granted.text
    url = granted.json()["url"]

    full = client.get(url)
    assert full.status_code == 200
    assert full.headers["content-type"] == "video/mp4"
    assert "attachment" in full.headers["content-disposition"]
    assert int(full.headers["content-length"]) == export["file_size"]

    partial = client.get(url, headers={"Range": "bytes=0-99"})
    assert partial.status_code == 206
    assert len(partial.content) == 100


def test_batch_render_requires_accepted_clips(client, export_setup):
    headers, _workspace, project, clip = export_setup

    # Ручной клип создаётся принятым; отклоняем его, чтобы набор стал пустым.
    client.patch(
        f"/api/v1/clip-candidates/{clip['id']}", headers=headers, json={"status": "rejected"}
    )
    empty = client.post(f"/api/v1/projects/{project['id']}/render", headers=headers)
    assert empty.status_code == 400
    assert empty.json()["error"]["code"] == "no_clips_to_render"

    client.patch(
        f"/api/v1/clip-candidates/{clip['id']}", headers=headers, json={"status": "accepted"}
    )
    started = client.post(f"/api/v1/projects/{project['id']}/render", headers=headers)
    assert started.status_code == 202, started.text
    jobs = started.json()
    assert len(jobs) == 1
    assert jobs[0]["task_type"] == "clip.render_export"


def test_exports_are_isolated_between_workspaces(client, export_setup):
    headers, _workspace, project, _clip = export_setup
    other = register_user(client, email="intruder@example.com")
    other_headers = auth_headers(other["tokens"])

    assert (
        client.get(f"/api/v1/projects/{project['id']}/exports", headers=other_headers).status_code
        == 404
    )


def test_unknown_export_is_not_found(client, export_setup):
    headers, _workspace, _project, _clip = export_setup
    assert client.post("/api/v1/exports/unknown/download-url", headers=headers).status_code == 404
    assert client.get("/api/v1/exports/unknown/content?token=x").status_code == 401


@needs_ffmpeg
def test_zip_archive_contains_rendered_clips(client, export_setup):
    headers, _workspace, project, clip = export_setup
    client.post(f"/api/v1/clip-candidates/{clip['id']}/render", headers=headers)
    assert run_once() is True

    archive = client.post(f"/api/v1/projects/{project['id']}/exports/zip", headers=headers)
    assert archive.status_code == 201, archive.text
    body = archive.json()
    assert body["codec"] == "zip"
    assert body["file_size"] > 0
    assert body["render_settings"]["items"] == 1

    granted = client.post(f"/api/v1/exports/{body['id']}/download-url", headers=headers)
    assert granted.status_code == 200
    downloaded = client.get(granted.json()["url"])
    assert downloaded.status_code == 200
    assert downloaded.content[:2] == b"PK", "скачивается настоящий ZIP"

    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(downloaded.content)) as handle:
        names = handle.namelist()
    assert len(names) == 1
    assert names[0].endswith(".mp4")


@needs_ffmpeg
def test_zip_requires_exports(client, export_setup):
    headers, _workspace, project, _clip = export_setup
    response = client.post(f"/api/v1/projects/{project['id']}/exports/zip", headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "no_exports"


def test_export_queue_lists_accepted_clips_and_render_state(client, export_setup):
    headers, _workspace, project, clip = export_setup

    queue = client.get(f"/api/v1/projects/{project['id']}/export-queue", headers=headers)
    assert queue.status_code == 200, queue.text
    items = queue.json()
    assert len(items) == 1
    assert items[0]["clip_id"] == clip["id"]
    assert items[0]["state"] == "idle", "принятие клипа не запускает рендер"
    assert items[0]["export_id"] is None

    client.post(f"/api/v1/clip-candidates/{clip['id']}/render", headers=headers)
    rendering = client.get(f"/api/v1/projects/{project['id']}/export-queue", headers=headers).json()
    assert rendering[0]["state"] == "rendering"
    assert rendering[0]["job_id"]

    assert run_once() is True
    ready = client.get(f"/api/v1/projects/{project['id']}/export-queue", headers=headers).json()
    assert ready[0]["state"] == "ready"
    assert ready[0]["export_id"]
    assert ready[0]["export_size"] > 0


def test_rejected_clip_leaves_the_export_queue(client, export_setup):
    headers, _workspace, project, clip = export_setup
    client.patch(
        f"/api/v1/clip-candidates/{clip['id']}", headers=headers, json={"status": "rejected"}
    )
    items = client.get(f"/api/v1/projects/{project['id']}/export-queue", headers=headers).json()
    assert items == []


def test_rerender_shows_progress_over_existing_export(client, export_setup):
    headers, _workspace, project, clip = export_setup
    client.post(f"/api/v1/clip-candidates/{clip['id']}/render", headers=headers)
    assert run_once() is True
    ready = client.get(f"/api/v1/projects/{project['id']}/export-queue", headers=headers).json()
    assert ready[0]["state"] == "ready"

    # Повторный рендер: файл уже есть, но статус обязан стать «рендерится».
    client.post(f"/api/v1/clip-candidates/{clip['id']}/render", headers=headers)
    again = client.get(f"/api/v1/projects/{project['id']}/export-queue", headers=headers).json()
    assert again[0]["state"] == "rendering"
    assert again[0]["progress"] >= 0
    assert again[0]["export_id"] == ready[0]["export_id"]

    assert run_once() is True
    done = client.get(f"/api/v1/projects/{project['id']}/export-queue", headers=headers).json()
    assert done[0]["state"] == "ready"
