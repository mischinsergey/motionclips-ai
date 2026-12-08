"""Рекламный ролик из storyboard: TTS, рендер 1080×1920 и скачивание."""

from __future__ import annotations

import pytest

from app.adapters.tts import MockTts, estimate_duration_ms, get_tts_provider
from app.worker.runner import run_once
from tests.conftest import auth_headers, find_binary, register_user

needs_ffmpeg = pytest.mark.skipif(not find_binary("ffmpeg"), reason="FFmpeg is not available")

DESCRIPTION = (
    "Material: anodized aluminium. "
    "It keeps playing for 30 hours on a single charge. "
    "It fits in a coat pocket."
)


def test_mock_tts_duration_is_deterministic():
    text = "one two three four five"
    assert estimate_duration_ms(text) == 2000
    provider = get_tts_provider("mock")
    assert isinstance(provider, MockTts)


@needs_ffmpeg
def test_ad_render_produces_vertical_video_and_export(client, tmp_path):
    data = register_user(client, email="adrender@example.com")
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]

    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={"workspace_id": workspace["id"], "name": "Aurora", "description": DESCRIPTION},
    ).json()
    client.post(f"/api/v1/products/{product['id']}/extract-facts", headers=headers)
    assert run_once() is True
    claims = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()[
        "claims"
    ]
    claim = client.post(
        f"/api/v1/products/{product['id']}/claims/{claims[0]['id']}/confirm",
        headers=headers,
        json={"status": "user_confirmed"},
    )
    assert claim.status_code == 200
    claim_id = claim.json()["id"]

    brief = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs",
        headers=headers,
        json={"approved_claim_ids": [claim_id], "duration_seconds": 15, "cta": "Try it"},
    ).json()
    concept = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs/{brief['id']}/generate-concepts",
        headers=headers,
    ).json()[0]
    storyboard = client.post(
        f"/api/v1/ad-concepts/{concept['id']}/generate-storyboard", headers=headers
    ).json()
    assert storyboard["total_duration_ms"] == 15_000

    started = client.post(f"/api/v1/ad-concepts/{concept['id']}/render", headers=headers)
    assert started.status_code == 202, started.text
    assert started.json()["task_type"] == "ad.render"

    assert run_once() is True
    finished = client.get(f"/api/v1/jobs/{started.json()['id']}", headers=headers).json()
    assert finished["status"] == "succeeded", finished
    assert finished["result"]["width"] == 1080
    assert finished["result"]["height"] == 1920
    assert finished["result"]["duration_ms"] >= 15_000
    assert finished["result"]["file_size"] > 1000

    exports = client.get(f"/api/v1/products/{product['id']}/exports", headers=headers).json()
    assert len(exports) == 1
    export = exports[0]
    assert export["ad_concept_id"] == concept["id"]
    assert export["width"] == 1080 and export["height"] == 1920
    assert export["tts"] == "mock"

    granted = client.post(f"/api/v1/exports/{export['id']}/download-url", headers=headers)
    assert granted.status_code == 200, granted.text
    url = granted.json()["url"]
    streamed = client.get(url)
    assert streamed.status_code == 200
    assert int(streamed.headers["content-length"]) == export["file_size"]
    partial = client.get(url, headers={"Range": "bytes=0-99"})
    assert partial.status_code == 206


def test_render_requires_storyboard(client):
    data = register_user(client, email="nostory@example.com")
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={"workspace_id": workspace["id"], "name": "No story"},
    ).json()
    brief = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs", headers=headers, json={}
    ).json()
    concept = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs/{brief['id']}/generate-concepts",
        headers=headers,
    ).json()[0]

    started = client.post(f"/api/v1/ad-concepts/{concept['id']}/render", headers=headers)
    assert started.status_code == 202
    assert run_once() is True
    finished = client.get(f"/api/v1/jobs/{started.json()['id']}", headers=headers).json()
    assert finished["status"] == "failed"
    assert finished["error_code"] == "storyboard_missing"


def test_ad_exports_are_isolated(client):
    data = register_user(client, email="owner-ad@example.com")
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={"workspace_id": workspace["id"], "name": "Private"},
    ).json()

    other = register_user(client, email="intruder-ad@example.com")
    other_headers = auth_headers(other["tokens"])
    assert (
        client.get(f"/api/v1/products/{product['id']}/exports", headers=other_headers).status_code
        == 404
    )
