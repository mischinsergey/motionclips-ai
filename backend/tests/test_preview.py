"""Auto Reframe и превью-рендер: расчёт окна, путь лица, вертикальный MP4."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import settings
from app.services.preview_render import (
    PreviewRenderError,
    build_crop_expression,
    preview_size,
    render_preview,
)
from app.services.reframe import (
    center_x,
    crop_box,
    manual_x,
    plan_reframe,
    smooth_track,
)
from app.worker.runner import run_once
from tests.conftest import auth_headers, find_binary, register_user, upload_asset

FFMPEG = find_binary("ffmpeg")
FFPROBE = find_binary("ffprobe")
needs_ffmpeg = pytest.mark.skipif(
    not FFMPEG or not FFPROBE, reason="FFmpeg/FFprobe are not available"
)


# --- расчёт окна -----------------------------------------------------------


def test_crop_box_fits_vertical_window_into_landscape():
    width, height = crop_box(1280, 720)
    assert (width, height) == (404, 718)
    assert width % 2 == 0 and height % 2 == 0
    assert width / height == pytest.approx(9 / 16, abs=0.004)


def test_crop_box_keeps_vertical_source_untouched():
    # Для вертикального исходника 9:16 окно совпадает с кадром.
    width, height = crop_box(1080, 1920)
    assert width == 1080 and height == 1920


def test_center_and_manual_positions():
    width, _height = crop_box(1280, 720)
    assert center_x(1280, width) == (1280 - width) // 2
    assert manual_x(1280, width, 0.0) == 0
    assert manual_x(1280, width, 1.0) == 1280 - width
    assert manual_x(1280, width, 0.5) == center_x(1280, width)
    # Значения вне диапазона зажимаются, а не падают.
    assert manual_x(1280, width, -3) == 0
    assert manual_x(1280, width, 42) == 1280 - width


def test_plan_center_is_static():
    plan = plan_reframe(
        source=Path("unused.mp4"),
        source_width=1280,
        source_height=720,
        start_ms=0,
        end_ms=10_000,
        mode="center",
    )
    assert plan.mode == "center"
    assert plan.is_static
    assert plan.keyframes == [(0, center_x(1280, plan.crop.width))]
    assert plan.crop.y == 0


def test_plan_manual_uses_offset():
    plan = plan_reframe(
        source=Path("unused.mp4"),
        source_width=1280,
        source_height=720,
        start_ms=0,
        end_ms=10_000,
        mode="manual",
        offset=1.0,
    )
    assert plan.crop.x == 1280 - plan.crop.width
    assert plan.keyframes == [(0, plan.crop.x)]


def test_smooth_track_fills_gaps_and_limits_step():
    samples = [(0, 100), (250, None), (500, 400), (750, None), (1000, 900)]
    keyframes, hits = smooth_track(
        samples, source_width=1280, crop_width=404, window=3, max_step_px=48
    )
    assert hits == 3
    assert len(keyframes) == 5
    xs = [x for _, x in keyframes]
    assert all(0 <= x <= 1280 - 404 for x in xs)
    # Резкий скачок 100 → 400 ограничен допустимым шагом за сэмпл.
    assert abs(xs[1] - xs[0]) <= 48
    assert abs(xs[2] - xs[1]) <= 48


def test_smooth_track_without_faces_falls_back_to_center():
    keyframes, hits = smooth_track(
        [(0, None), (500, None)], source_width=1280, crop_width=404, window=3
    )
    assert hits == 0
    assert keyframes == [(0, center_x(1280, 404))]


def test_face_follow_without_faces_warns_and_centers():
    plan = plan_reframe(
        source=Path("does-not-exist.mp4"),
        source_width=1280,
        source_height=720,
        start_ms=0,
        end_ms=5_000,
        mode="face_follow",
    )
    assert plan.mode == "face_follow"
    assert plan.is_static
    assert "no_face_detected" in plan.warnings
    assert plan.keyframes == [(0, center_x(1280, plan.crop.width))]


# --- выражение для FFmpeg --------------------------------------------------


def test_crop_expression_is_constant_for_static_plan():
    assert build_crop_expression([(0, 438), (1000, 438)]) == "438"


def test_crop_expression_interpolates_between_keyframes():
    expression = build_crop_expression([(0, 0), (1000, 100), (2000, 0)])
    assert expression.startswith("if(lt(t,1.000),(0+(100)*(t-0.000)/1.000),")
    assert expression.count("if(lt(") == 2
    # Скобки сбалансированы, иначе FFmpeg не разберёт фильтр.
    assert expression.count("(") == expression.count(")")


def test_preview_size_is_vertical_and_even():
    width, height = preview_size()
    assert (width, height) == (540, settings.preview_height)
    assert width % 2 == 0 and height % 2 == 0


# --- реальный рендер ------------------------------------------------------


@needs_ffmpeg
def test_render_preview_produces_vertical_mp4(tmp_path, sample_video_bytes):
    source = tmp_path / "source.mp4"
    source.write_bytes(sample_video_bytes)

    plan = plan_reframe(
        source=source,
        source_width=320,
        source_height=240,
        start_ms=500,
        end_ms=2500,
        mode="center",
    )
    destination = tmp_path / "preview.mp4"
    render_preview(
        source,
        destination,
        plan=plan,
        start_ms=500,
        end_ms=2500,
        has_audio=True,
    )

    assert destination.is_file() and destination.stat().st_size > 0

    import subprocess

    probe = subprocess.run(  # noqa: S603
        [
            FFPROBE,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(destination),
        ],
        capture_output=True,
        check=True,
    )
    import json

    payload = json.loads(probe.stdout)
    streams = payload["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    audio = [s for s in streams if s["codec_type"] == "audio"]
    assert (video["width"], video["height"]) == preview_size()
    assert video["codec_name"] == "h264"
    assert audio, "звук исходника переносится в превью"
    duration = float(payload["format"]["duration"])
    assert 1.5 <= duration <= 2.6


@needs_ffmpeg
def test_render_rejects_invalid_bounds(tmp_path, sample_video_bytes):
    source = tmp_path / "source.mp4"
    source.write_bytes(sample_video_bytes)
    plan = plan_reframe(
        source=source,
        source_width=320,
        source_height=240,
        start_ms=0,
        end_ms=1000,
    )
    with pytest.raises(PreviewRenderError) as error:
        render_preview(
            source,
            tmp_path / "out.mp4",
            plan=plan,
            start_ms=2000,
            end_ms=1000,
            has_audio=False,
        )
    assert error.value.code == "invalid_bounds"


# --- API и worker ---------------------------------------------------------


@pytest.fixture
def preview_setup(client, sample_video_bytes):
    data = register_user(client, email="preview@example.com")
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "workflow_type": "repurpose",
            "title": "Preview",
        },
    ).json()
    upload_asset(
        client, headers, workspace["id"], data=sample_video_bytes, project_id=project["id"]
    )
    clip = client.post(
        f"/api/v1/projects/{project['id']}/clip-candidates",
        headers=headers,
        json={"start_ms": 300, "end_ms": 2300, "title": "Preview clip"},
    ).json()
    return headers, workspace, project, clip


@needs_ffmpeg
def test_preview_endpoint_renders_and_streams(client, preview_setup):
    headers, _workspace, _project, clip = preview_setup

    requested = client.post(
        f"/api/v1/clip-candidates/{clip['id']}/preview",
        headers=headers,
        json={"crop_mode": "center"},
    )
    assert requested.status_code == 202, requested.text
    job = requested.json()
    assert job["task_type"] == "clip.preview_render"

    assert run_once() is True
    finished = client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()
    assert finished["status"] == "succeeded", finished
    assert finished["result"]["width"] == 540
    assert finished["result"]["height"] == 960
    assert finished["result"]["mode"] == "center"

    clips = client.get(
        f"/api/v1/projects/{clip['project_id']}/clip-candidates", headers=headers
    ).json()
    assert clips[0]["preview_status"] == "ready"
    assert clips[0]["preview_width"] == 540
    assert clips[0]["reframe"]["mode"] == "center"

    url_response = client.post(f"/api/v1/clip-candidates/{clip['id']}/preview-url", headers=headers)
    assert url_response.status_code == 200, url_response.text
    url = url_response.json()["url"]

    streamed = client.get(url)
    assert streamed.status_code == 200
    assert streamed.headers["content-type"] == "video/mp4"
    assert int(streamed.headers["content-length"]) > 0

    partial = client.get(url, headers={"Range": "bytes=0-99"})
    assert partial.status_code == 206
    assert len(partial.content) == 100


@needs_ffmpeg
def test_preview_url_requires_rendered_preview(client, preview_setup):
    headers, _workspace, _project, clip = preview_setup

    response = client.post(f"/api/v1/clip-candidates/{clip['id']}/preview-url", headers=headers)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "preview_not_ready"

    # Токен для другого клипа не подходит.
    other = client.post(
        f"/api/v1/projects/{clip['project_id']}/clip-candidates",
        headers=headers,
        json={"start_ms": 0, "end_ms": 1000, "title": "Other"},
    ).json()
    stolen = client.get(f"/api/v1/clip-candidates/{other['id']}/preview?token=bad-token")
    assert stolen.status_code == 401


@needs_ffmpeg
def test_face_follow_falls_back_and_still_renders(client, preview_setup):
    headers, _workspace, _project, clip = preview_setup

    requested = client.post(
        f"/api/v1/clip-candidates/{clip['id']}/preview",
        headers=headers,
        json={"crop_mode": "face_follow"},
    )
    assert requested.status_code == 202
    assert run_once() is True

    clips = client.get(
        f"/api/v1/projects/{clip['project_id']}/clip-candidates", headers=headers
    ).json()
    assert clips[0]["preview_status"] == "ready"
    assert clips[0]["crop_mode"] == "face_follow"
    assert "no_face_detected" in clips[0]["reframe"]["warnings"]


def test_preview_requires_source_file(client):
    data = register_user(client, email="nosource@example.com")
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "workflow_type": "repurpose",
            "title": "Empty",
        },
    ).json()
    clip = client.post(
        f"/api/v1/projects/{project['id']}/clip-candidates",
        headers=headers,
        json={"start_ms": 0, "end_ms": 1000, "title": "No source"},
    ).json()

    requested = client.post(
        f"/api/v1/clip-candidates/{clip['id']}/preview", headers=headers, json={}
    )
    assert requested.status_code == 202
    assert run_once() is True

    finished = client.get(f"/api/v1/jobs/{requested.json()['id']}", headers=headers).json()
    assert finished["status"] == "failed"
    assert finished["error_code"] == "no_source_asset"
    assert "Upload a video" in finished["user_safe_error_message"]
