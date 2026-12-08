"""Проекты: создание, фильтры, изменение, архив, удаление, изоляция арендаторов."""

from __future__ import annotations

from tests.conftest import auth_headers, register_user


def _setup(client, email: str = "creator@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    kit = client.get(
        "/api/v1/brand-kits", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()[0]
    return data, headers, workspace, kit


def _create_project(client, headers, workspace_id, title="Podcast clipping", **extra):
    payload = {
        "workspace_id": workspace_id,
        "workflow_type": "repurpose",
        "title": title,
        **extra,
    }
    return client.post("/api/v1/projects", headers=headers, json=payload)


def test_create_project_defaults_to_draft(client):
    _, headers, workspace, kit = _setup(client)
    response = _create_project(client, headers, workspace["id"], brand_kit_id=kit["id"])
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "draft"
    assert body["workflow_type"] == "repurpose"
    assert body["brand_kit_id"] == kit["id"]
    assert body["settings"] == {}


def test_create_project_stores_settings(client):
    _, headers, workspace, _ = _setup(client)
    response = _create_project(
        client,
        headers,
        workspace["id"],
        settings={"language": "ru", "clip_length": "30-45", "style": "bold_creator"},
    )
    assert response.status_code == 201
    assert response.json()["settings"]["language"] == "ru"


def test_invalid_workflow_is_rejected(client):
    _, headers, workspace, _ = _setup(client)
    response = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"workspace_id": workspace["id"], "workflow_type": "podcast", "title": "X"},
    )
    assert response.status_code == 422


def test_list_projects_filters_by_workflow_and_status(client):
    _, headers, workspace, _ = _setup(client)
    _create_project(client, headers, workspace["id"], title="A")
    _create_project(client, headers, workspace["id"], title="B", workflow_type="product_ads")

    all_projects = client.get(
        "/api/v1/projects", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert len(all_projects) == 2

    repurpose = client.get(
        "/api/v1/projects",
        params={"workspace_id": workspace["id"], "workflow_type": "repurpose"},
        headers=headers,
    ).json()
    assert [project["title"] for project in repurpose] == ["A"]

    drafts = client.get(
        "/api/v1/projects",
        params={"workspace_id": workspace["id"], "status": "draft"},
        headers=headers,
    ).json()
    assert len(drafts) == 2


def test_update_project_title_and_settings(client):
    _, headers, workspace, _ = _setup(client)
    project_id = _create_project(client, headers, workspace["id"]).json()["id"]
    response = client.patch(
        f"/api/v1/projects/{project_id}",
        headers=headers,
        json={"title": "Renamed", "settings": {"clip_length": "60-90"}},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Renamed"
    assert response.json()["settings"]["clip_length"] == "60-90"


def test_archive_hides_project_from_default_list(client):
    _, headers, workspace, _ = _setup(client)
    project_id = _create_project(client, headers, workspace["id"]).json()["id"]
    assert client.post(f"/api/v1/projects/{project_id}/archive", headers=headers).status_code == 200
    visible = client.get(
        "/api/v1/projects", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert visible == []
    archived = client.get(
        "/api/v1/projects",
        params={"workspace_id": workspace["id"], "include_archived": True},
        headers=headers,
    ).json()
    assert len(archived) == 1
    assert archived[0]["status"] == "archived"


def test_delete_project(client):
    _, headers, workspace, _ = _setup(client)
    project_id = _create_project(client, headers, workspace["id"]).json()["id"]
    assert client.delete(f"/api/v1/projects/{project_id}", headers=headers).status_code == 204
    assert client.get(f"/api/v1/projects/{project_id}", headers=headers).status_code == 404


def test_other_user_cannot_see_or_touch_project(client):
    _, owner_headers, workspace, _ = _setup(client, email="owner@example.com")
    project_id = _create_project(client, owner_headers, workspace["id"]).json()["id"]

    other = register_user(client, email="other@example.com")
    other_headers = auth_headers(other["tokens"])

    assert client.get(f"/api/v1/projects/{project_id}", headers=other_headers).status_code == 404
    assert (
        client.patch(
            f"/api/v1/projects/{project_id}", headers=other_headers, json={"title": "Hijack"}
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/projects/{project_id}", headers=other_headers).status_code == 404
    # Чужое пространство тоже не видно — 404, а не 403.
    assert (
        client.get(
            "/api/v1/projects", params={"workspace_id": workspace["id"]}, headers=other_headers
        ).status_code
        == 404
    )


def test_brand_kit_from_another_workspace_is_rejected(client):
    _, headers_a, workspace_a, _ = _setup(client, email="a@example.com")
    _, headers_b, workspace_b, kit_b = _setup(client, email="b@example.com")
    response = _create_project(client, headers_a, workspace_a["id"], brand_kit_id=kit_b["id"])
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
