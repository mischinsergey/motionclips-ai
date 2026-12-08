"""Доступ к содержимому медиа: signed URL и Range-запросы для плеера."""

from __future__ import annotations

from datetime import timedelta

from app.core.security import create_token
from tests.conftest import auth_headers, register_user, upload_asset

PAYLOAD = bytes(range(256)) * 40  # 10 240 байт, содержимое важно для проверки срезов


def _setup(client, email: str = "player@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    asset = upload_asset(
        client, headers, workspace["id"], data=PAYLOAD, filename="sample.mp4"
    ).json()
    return headers, workspace, asset


def test_access_url_is_issued_with_expiry(client):
    headers, _workspace, asset = _setup(client)
    response = client.post(f"/api/v1/assets/{asset['id']}/access-url", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["url"].startswith(f"/api/v1/assets/{asset['id']}/content?token=")
    assert body["expires_at"]


def test_content_returns_whole_file(client):
    headers, _workspace, asset = _setup(client)
    url = client.post(f"/api/v1/assets/{asset['id']}/access-url", headers=headers).json()["url"]

    response = client.get(url)  # без заголовка Authorization: доступ по токену в ссылке
    assert response.status_code == 200
    assert response.content == PAYLOAD
    assert response.headers["content-type"].startswith("video/mp4")
    assert response.headers["accept-ranges"] == "bytes"
    assert int(response.headers["content-length"]) == len(PAYLOAD)


def test_range_request_returns_partial_content(client):
    headers, _workspace, asset = _setup(client)
    url = client.post(f"/api/v1/assets/{asset['id']}/access-url", headers=headers).json()["url"]

    response = client.get(url, headers={"Range": "bytes=0-99"})
    assert response.status_code == 206
    assert response.content == PAYLOAD[:100]
    assert response.headers["content-range"] == f"bytes 0-99/{len(PAYLOAD)}"
    assert response.headers["content-length"] == "100"


def test_open_ended_and_suffix_ranges(client):
    headers, _workspace, asset = _setup(client)
    url = client.post(f"/api/v1/assets/{asset['id']}/access-url", headers=headers).json()["url"]

    tail = client.get(url, headers={"Range": "bytes=10200-"})
    assert tail.status_code == 206
    assert tail.content == PAYLOAD[10200:]

    suffix = client.get(url, headers={"Range": "bytes=-16"})
    assert suffix.status_code == 206
    assert suffix.content == PAYLOAD[-16:]


def test_unsatisfiable_range_is_416(client):
    headers, _workspace, asset = _setup(client)
    url = client.post(f"/api/v1/assets/{asset['id']}/access-url", headers=headers).json()["url"]

    response = client.get(url, headers={"Range": f"bytes={len(PAYLOAD) + 10}-"})
    assert response.status_code == 416
    assert response.headers["content-range"] == f"bytes */{len(PAYLOAD)}"


def test_token_is_bound_to_one_asset(client):
    headers, _workspace, asset = _setup(client)
    other = upload_asset(
        client, headers, _workspace["id"], data=PAYLOAD, filename="second.mp4"
    ).json()
    url = client.post(f"/api/v1/assets/{asset['id']}/access-url", headers=headers).json()["url"]
    token = url.split("token=", 1)[1]

    stolen = client.get(f"/api/v1/assets/{other['id']}/content?token={token}")
    assert stolen.status_code == 403


def test_garbage_token_is_rejected(client):
    headers, _workspace, asset = _setup(client)
    response = client.get(f"/api/v1/assets/{asset['id']}/content?token=not-a-token")
    assert response.status_code == 401


def test_expired_token_is_rejected(client):
    headers, workspace, asset = _setup(client)
    expired = create_token(
        subject=workspace["id"],
        token_type="asset_access",
        ttl=timedelta(seconds=-60),
        extra_claims={"asset": asset["id"]},
    )
    response = client.get(f"/api/v1/assets/{asset['id']}/content?token={expired}")
    assert response.status_code == 401


def test_access_token_of_another_type_is_rejected(client):
    data = register_user(client, email="types@example.com")
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    asset = upload_asset(client, headers, workspace["id"], data=PAYLOAD).json()

    response = client.get(
        f"/api/v1/assets/{asset['id']}/content?token={data['tokens']['access_token']}"
    )
    assert response.status_code == 401


def test_foreign_user_cannot_issue_access_url(client):
    headers, _workspace, asset = _setup(client, email="owner@example.com")
    other = register_user(client, email="intruder@example.com")
    other_headers = auth_headers(other["tokens"])

    response = client.post(f"/api/v1/assets/{asset['id']}/access-url", headers=other_headers)
    assert response.status_code == 404
