"""Рабочие пространства и Brand Kit."""

from __future__ import annotations

from tests.conftest import auth_headers, register_user


def test_create_and_rename_workspace(client):
    data = register_user(client)
    headers = auth_headers(data["tokens"])
    created = client.post("/api/v1/workspaces", headers=headers, json={"name": "Agency"})
    assert created.status_code == 201
    workspace_id = created.json()["id"]

    renamed = client.patch(
        f"/api/v1/workspaces/{workspace_id}", headers=headers, json={"name": "Agency HQ"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Agency HQ"


def test_delete_workspace_cascades_projects(client):
    data = register_user(client)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "workflow_type": "repurpose",
            "title": "Temp",
        },
    ).json()

    assert (
        client.delete(f"/api/v1/workspaces/{workspace['id']}", headers=headers).status_code == 204
    )
    assert client.get(f"/api/v1/projects/{project['id']}", headers=headers).status_code == 404


def test_foreign_workspace_is_not_found(client):
    register_user(client, email="a@example.com")
    other = register_user(client, email="b@example.com")
    other_headers = auth_headers(other["tokens"])
    foreign_workspace_id = client.get(
        "/api/v1/workspaces",
        headers=auth_headers(register_user(client, email="c@example.com")["tokens"]),
    ).json()[0]["id"]

    assert (
        client.get(f"/api/v1/workspaces/{foreign_workspace_id}", headers=other_headers).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/workspaces/{foreign_workspace_id}",
            headers=other_headers,
            json={"name": "Nope"},
        ).status_code
        == 404
    )


def test_second_brand_kit_can_become_default(client):
    data = register_user(client)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]

    second = client.post(
        "/api/v1/brand-kits",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "name": "Client B",
            "colors": {"primary": "#000000", "accent": "#00FF00"},
            "is_default": True,
        },
    )
    assert second.status_code == 201

    kits = client.get(
        "/api/v1/brand-kits", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    defaults = [kit for kit in kits if kit["is_default"]]
    assert len(defaults) == 1
    assert defaults[0]["name"] == "Client B"
    assert len(kits) == 2


def test_brand_kit_update_fields(client):
    data = register_user(client)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    kit = client.get(
        "/api/v1/brand-kits", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()[0]

    updated = client.patch(
        f"/api/v1/brand-kits/{kit['id']}",
        headers=headers,
        json={"motion_preset": "premium_editorial", "glossary": ["MotionClips AI"]},
    )
    assert updated.status_code == 200
    assert updated.json()["motion_preset"] == "premium_editorial"
    assert updated.json()["glossary"] == ["MotionClips AI"]


def test_brand_kit_of_other_workspace_is_hidden(client):
    first = register_user(client, email="first@example.com")
    first_headers = auth_headers(first["tokens"])
    first_ws = client.get("/api/v1/workspaces", headers=first_headers).json()[0]
    first_kit = client.get(
        "/api/v1/brand-kits", params={"workspace_id": first_ws["id"]}, headers=first_headers
    ).json()[0]

    second = register_user(client, email="second@example.com")
    second_headers = auth_headers(second["tokens"])
    assert (
        client.get(f"/api/v1/brand-kits/{first_kit['id']}", headers=second_headers).status_code
        == 404
    )
    assert (
        client.get(
            "/api/v1/brand-kits",
            params={"workspace_id": first_ws["id"]},
            headers=second_headers,
        ).status_code
        == 404
    )
