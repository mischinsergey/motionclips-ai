"""События продукта и чек-лист публикации."""

from __future__ import annotations

from tests.conftest import auth_headers, register_user, upload_asset


def _setup(client, email: str = "events@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    return headers, workspace


def test_events_are_recorded_and_summarised(client):
    headers, workspace = _setup(client)
    response = client.post(
        "/api/v1/events",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "events": [
                {"name": "project.created", "properties": {"workflow": "repurpose"}},
                {"name": "analysis.started"},
                {"name": "not.allowed"},
            ],
        },
    )
    assert response.status_code == 202
    assert response.json()["stored"] == 2, "неизвестные события не попадают в журнал"

    summary = client.get(
        "/api/v1/analytics", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert summary["counts"]["project.created"] == 1
    assert summary["counts"]["analysis.started"] == 1
    assert "not.allowed" not in summary["counts"]


def test_events_are_isolated_between_workspaces(client):
    _headers, workspace = _setup(client, email="owner-e@example.com")
    other = register_user(client, email="intruder-e@example.com")
    other_headers = auth_headers(other["tokens"])

    denied = client.post(
        "/api/v1/events",
        headers=other_headers,
        json={"workspace_id": workspace["id"], "events": [{"name": "project.created"}]},
    )
    assert denied.status_code == 404
    assert (
        client.get(
            "/api/v1/analytics", params={"workspace_id": workspace["id"]}, headers=other_headers
        ).status_code
        == 404
    )


def test_publish_checklist_for_repurpose_project(client, sample_video_bytes):
    headers, workspace = _setup(client, email="check-rep@example.com")
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"workspace_id": workspace["id"], "workflow_type": "repurpose", "title": "Chk"},
    ).json()

    checklist = client.get(
        f"/api/v1/projects/{project['id']}/publish-checklist", headers=headers
    ).json()
    codes = {item["code"] for item in checklist["items"]}
    assert "clips_accepted" in codes
    assert "rendered_export" in codes
    assert "rights_confirmed" in codes
    assert "ai_disclosure" in codes
    assert "commercial_disclosure" not in codes, "обычный клип не реклама"
    assert checklist["ready"] is False
    assert checklist["items"][0]["ok"] is False
    assert "not a guarantee" in checklist["disclaimer"]

    # После принятого клипа пункт закрывается.
    upload_asset(
        client, headers, workspace["id"], data=sample_video_bytes, project_id=project["id"]
    )
    client.post(
        f"/api/v1/projects/{project['id']}/clip-candidates",
        headers=headers,
        json={"start_ms": 0, "end_ms": 1000, "title": "Manual"},
    )
    refreshed = client.get(
        f"/api/v1/projects/{project['id']}/publish-checklist", headers=headers
    ).json()
    accepted = next(item for item in refreshed["items"] if item["code"] == "clips_accepted")
    assert accepted["ok"] is True


def test_publish_checklist_for_product_ads_requires_commercial_disclosure(client):
    headers, workspace = _setup(client, email="check-ads@example.com")
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={"workspace_id": workspace["id"], "name": "Ad product"},
    ).json()
    assert product["id"]

    # Проект Product Ads создаётся без клипов: чек-лист должен требовать рекламные пункты.
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "workflow_type": "product_ads",
            "title": "Ad project",
        },
    ).json()
    checklist = client.get(
        f"/api/v1/projects/{project['id']}/publish-checklist", headers=headers
    ).json()
    codes = {item["code"] for item in checklist["items"]}
    assert "commercial_disclosure" in codes
    assert "product_claims" in codes
    assert checklist["ready"] is False
