"""Загрузка файлов и Media Library: счастливый путь и все отказы."""

from __future__ import annotations

from tests.conftest import (
    PART_SIZE_BYTES,
    auth_headers,
    initiate_upload,
    register_user,
    upload_asset,
)


def _setup(client, email: str = "creator@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    return data, headers, workspace


def test_upload_happy_path_returns_ready_asset(client):
    _, headers, workspace = _setup(client)
    response = upload_asset(client, headers, workspace["id"], data=b"a" * PART_SIZE_BYTES)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ready"
    assert body["asset_type"] == "source_video"
    assert body["mime_type"] == "video/mp4"
    assert body["size_bytes"] == PART_SIZE_BYTES
    # Метаданные из пробы сохранены в структурированном виде (ТЗ §5.1).
    assert body["duration_ms"] == 60000
    assert body["width"] == 1080
    assert body["height"] == 1080 or body["height"] == 1920 or body["height"] == 1080
    assert body["audio_streams"] == 1
    assert body["warnings"] == []


def test_upload_splits_large_file_into_parts(client):
    _, headers, workspace = _setup(client)
    total = int(PART_SIZE_BYTES * 1.5)
    initiated = initiate_upload(
        client, headers, workspace["id"], size_bytes=total, filename="long.mp4"
    )
    assert initiated.status_code == 201
    payload = initiated.json()
    assert payload["upload_mode"] == "multipart"
    assert payload["total_parts"] == 2
    assert [part["part_number"] for part in payload["parts"]] == [1, 2]
    assert payload["part_size_bytes"] == PART_SIZE_BYTES

    data = b"b" * total
    for part in payload["parts"]:
        number = part["part_number"]
        chunk = data[(number - 1) * PART_SIZE_BYTES : number * PART_SIZE_BYTES]
        assert client.put(part["url"], headers=headers, content=chunk).status_code == 200

    completed = client.post(
        "/api/v1/assets/upload/complete",
        headers=headers,
        json={"upload_id": payload["upload_id"]},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["size_bytes"] == total
    assert completed.json()["status"] == "ready"


def test_unsupported_mime_type_is_rejected(client):
    _, headers, workspace = _setup(client)
    response = initiate_upload(
        client, headers, workspace["id"], filename="notes.txt", mime_type="text/plain"
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unsupported_mime_type"


def test_oversized_file_is_rejected_before_upload(client):
    _, headers, workspace = _setup(client)
    response = initiate_upload(client, headers, workspace["id"], size_bytes=4 * 1024 * 1024)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"


def test_video_without_audio_is_rejected(client):
    _, headers, workspace = _setup(client)
    response = upload_asset(
        client, headers, workspace["id"], filename="silent-noaudio.mp4", data=b"c" * 1000
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "no_audio_stream"

    assets = client.get(
        "/api/v1/assets", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert assets[0]["status"] == "rejected"
    assert assets[0]["failure_code"] == "no_audio_stream"


def test_low_resolution_only_warns(client):
    _, headers, workspace = _setup(client)
    response = upload_asset(
        client, headers, workspace["id"], filename="lowres.webm", data=b"d" * 1000
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["warnings"][0]["code"] == "low_resolution"


def test_missing_part_blocks_completion(client):
    _, headers, workspace = _setup(client)
    payload = initiate_upload(
        client, headers, workspace["id"], size_bytes=PART_SIZE_BYTES * 2
    ).json()
    first = payload["parts"][0]
    client.put(first["url"], headers=headers, content=b"e" * PART_SIZE_BYTES)

    response = client.post(
        "/api/v1/assets/upload/complete",
        headers=headers,
        json={"upload_id": payload["upload_id"]},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "upload_incomplete"


def test_size_mismatch_is_rejected(client):
    _, headers, workspace = _setup(client)
    payload = initiate_upload(client, headers, workspace["id"], size_bytes=PART_SIZE_BYTES).json()
    client.put(payload["parts"][0]["url"], headers=headers, content=b"f" * 1024)

    response = client.post(
        "/api/v1/assets/upload/complete",
        headers=headers,
        json={"upload_id": payload["upload_id"]},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "size_mismatch"


def test_part_number_out_of_range(client):
    _, headers, workspace = _setup(client)
    payload = initiate_upload(client, headers, workspace["id"]).json()
    response = client.put(
        f"/api/v1/assets/upload/{payload['upload_id']}/parts/7",
        headers=headers,
        content=b"x" * 10,
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "part_out_of_range"


def test_part_larger_than_part_size_is_rejected(client):
    _, headers, workspace = _setup(client)
    payload = initiate_upload(client, headers, workspace["id"]).json()
    oversized = b"g" * (PART_SIZE_BYTES + 10)
    response = client.put(payload["parts"][0]["url"], headers=headers, content=oversized)
    assert response.status_code == 413


def test_part_upload_is_idempotent(client):
    _, headers, workspace = _setup(client)
    payload = initiate_upload(client, headers, workspace["id"]).json()
    url = payload["parts"][0]["url"]
    first = client.put(url, headers=headers, content=b"h" * 100)
    second = client.put(url, headers=headers, content=b"h" * 100)
    assert first.status_code == second.status_code == 200
    assert first.json()["etag"] == second.json()["etag"]


def test_complete_is_idempotent(client):
    _, headers, workspace = _setup(client)
    response = upload_asset(client, headers, workspace["id"], data=b"i" * 100)
    assert response.status_code == 200

    upload_id = None
    assets = client.get(
        "/api/v1/assets", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert len(assets) == 1
    # Повторный complete по завершённой сессии не создаёт второй ресурс.
    from app.db.models.media import UploadSession
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        upload_id = db.query(UploadSession).first().id
    finally:
        db.close()

    again = client.post(
        "/api/v1/assets/upload/complete", headers=headers, json={"upload_id": upload_id}
    )
    assert again.status_code == 200
    assert again.json()["id"] == assets[0]["id"]


def test_expired_upload_cannot_accept_parts(client):
    from datetime import timedelta

    from app.core.security import utcnow
    from app.db.models.media import UploadSession
    from app.db.session import SessionLocal

    _, headers, workspace = _setup(client)
    payload = initiate_upload(client, headers, workspace["id"]).json()

    db = SessionLocal()
    try:
        session_row = db.get(UploadSession, payload["upload_id"])
        session_row.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()

    response = client.put(payload["parts"][0]["url"], headers=headers, content=b"j" * 10)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "upload_expired"


def test_cancel_upload_closes_session(client):
    _, headers, workspace = _setup(client)
    payload = initiate_upload(client, headers, workspace["id"]).json()
    assert (
        client.post(
            f"/api/v1/assets/upload/{payload['upload_id']}/cancel", headers=headers
        ).status_code
        == 204
    )
    response = client.post(
        "/api/v1/assets/upload/complete",
        headers=headers,
        json={"upload_id": payload["upload_id"]},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "upload_not_open"


def test_list_assets_filters_and_tenant_isolation(client):
    _, headers, workspace = _setup(client, email="owner@example.com")
    asset = upload_asset(client, headers, workspace["id"], data=b"k" * 100).json()

    listed = client.get(
        "/api/v1/assets",
        params={"workspace_id": workspace["id"], "asset_type": "source_video"},
        headers=headers,
    ).json()
    assert [item["id"] for item in listed] == [asset["id"]]

    no_match = client.get(
        "/api/v1/assets",
        params={"workspace_id": workspace["id"], "asset_type": "image"},
        headers=headers,
    ).json()
    assert no_match == []

    other = register_user(client, email="intruder@example.com")
    other_headers = auth_headers(other["tokens"])
    assert client.get(f"/api/v1/assets/{asset['id']}", headers=other_headers).status_code == 404
    assert client.delete(f"/api/v1/assets/{asset['id']}", headers=other_headers).status_code == 404
    assert (
        client.get(
            "/api/v1/assets", params={"workspace_id": workspace["id"]}, headers=other_headers
        ).status_code
        == 404
    )


def test_delete_asset_removes_stored_object(client):
    from app.adapters.storage import get_storage

    _, headers, workspace = _setup(client)
    asset = upload_asset(client, headers, workspace["id"], data=b"l" * 100).json()

    storage = get_storage()
    from app.db.models.media import MediaAsset
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        key = db.get(MediaAsset, asset["id"]).storage_key
    finally:
        db.close()
    assert storage.exists(key)

    assert client.delete(f"/api/v1/assets/{asset['id']}", headers=headers).status_code == 204
    assert not storage.exists(key)
    assert client.get(f"/api/v1/assets/{asset['id']}", headers=headers).status_code == 404


def test_asset_can_be_linked_to_project(client):
    _, headers, workspace = _setup(client)
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "workflow_type": "repurpose",
            "title": "Linked",
        },
    ).json()

    asset = upload_asset(
        client, headers, workspace["id"], data=b"m" * 100, project_id=project["id"]
    ).json()
    assert asset["project_id"] == project["id"]

    by_project = client.get(
        "/api/v1/assets",
        params={"workspace_id": workspace["id"], "project_id": project["id"]},
        headers=headers,
    ).json()
    assert [item["id"] for item in by_project] == [asset["id"]]


def test_asset_from_foreign_project_is_rejected(client):
    _, headers, workspace = _setup(client, email="a@example.com")
    _, other_headers, other_workspace = _setup(client, email="b@example.com")
    foreign_project = client.post(
        "/api/v1/projects",
        headers=other_headers,
        json={
            "workspace_id": other_workspace["id"],
            "workflow_type": "repurpose",
            "title": "Foreign",
        },
    ).json()

    response = initiate_upload(
        client,
        headers,
        workspace["id"],
        project_id=foreign_project["id"],
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
