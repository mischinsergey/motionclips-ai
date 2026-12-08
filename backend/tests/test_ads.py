"""Ad Brief, концепции и storyboard: допускаются только подтверждённые факты."""

from __future__ import annotations

from app.worker.runner import run_once
from tests.conftest import auth_headers, register_user

DESCRIPTION = (
    "Material: anodized aluminium. "
    "It keeps playing for 30 hours on a single charge. "
    "It fits in a coat pocket."
)


def _product(client, headers, workspace_id: str, email_suffix: str = ""):
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "workspace_id": workspace_id,
            "name": f"Aurora Speaker{email_suffix}",
            "brand": "Aurora",
            "description": DESCRIPTION,
        },
    ).json()
    client.post(f"/api/v1/products/{product['id']}/extract-facts", headers=headers)
    assert run_once() is True
    claims = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()[
        "claims"
    ]
    return product, claims


def _setup(client, email: str = "ads@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    product, claims = _product(client, headers, workspace["id"])
    return headers, workspace, product, claims


def _confirm(client, headers, product_id: str, claim_id: str) -> dict:
    first = client.post(
        f"/api/v1/products/{product_id}/claims/{claim_id}/confirm",
        headers=headers,
        json={"status": "user_confirmed"},
    )
    assert first.status_code == 200, first.text
    return first.json()


def test_brief_rejects_unconfirmed_claims(client):
    headers, _workspace, product, claims = _setup(client)
    response = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs",
        headers=headers,
        json={"approved_claim_ids": [claims[0]["id"]], "duration_seconds": 20},
    )
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "claim_not_confirmed"


def test_brief_accepts_confirmed_claims(client):
    headers, _workspace, product, claims = _setup(client)
    confirmed = _confirm(client, headers, product["id"], claims[0]["id"])

    brief = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs",
        headers=headers,
        json={
            "platform": "reels",
            "objective": "conversion",
            "target_audience": "commuters",
            "duration_seconds": 30,
            "cta": "Check the link",
            "approved_claim_ids": [confirmed["id"]],
        },
    )
    assert brief.status_code == 201, brief.text
    body = brief.json()
    assert body["approved_claim_ids"] == [confirmed["id"]]
    assert body["duration_seconds"] == 30
    assert body["platform"] == "reels"


def test_concepts_use_only_confirmed_claims(client):
    headers, _workspace, product, claims = _setup(client)
    confirmed = _confirm(client, headers, product["id"], claims[0]["id"])
    brief = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs",
        headers=headers,
        json={"approved_claim_ids": [confirmed["id"]], "cta": "Buy now"},
    ).json()

    concepts = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs/{brief['id']}/generate-concepts",
        headers=headers,
    )
    assert concepts.status_code == 200, concepts.text
    rows = concepts.json()
    assert len(rows) == 3
    allowed = {confirmed["id"]}
    for concept in rows:
        assert set(concept["used_claim_ids"]) <= allowed
        assert concept["status"] == "proposed"
        assert concept["hook"]
        assert "Buy now" in concept["script"]


def test_concepts_without_confirmed_claims_are_warned(client):
    headers, _workspace, product, _claims = _setup(client, email="noclaims@example.com")
    brief = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs",
        headers=headers,
        json={"approved_claim_ids": []},
    ).json()

    concepts = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs/{brief['id']}/generate-concepts",
        headers=headers,
    ).json()
    assert len(concepts) == 3
    assert all(concept["used_claim_ids"] == [] for concept in concepts)
    assert any(
        warning["code"] == "no_confirmed_claims"
        for concept in concepts
        for warning in concept["warnings"]
    )


def test_storyboard_matches_brief_duration(client):
    headers, _workspace, product, claims = _setup(client, email="story@example.com")
    confirmed = _confirm(client, headers, product["id"], claims[0]["id"])
    brief = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs",
        headers=headers,
        json={"approved_claim_ids": [confirmed["id"]], "duration_seconds": 20, "cta": "Try it"},
    ).json()
    concept = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs/{brief['id']}/generate-concepts",
        headers=headers,
    ).json()[0]

    storyboard = client.post(
        f"/api/v1/ad-concepts/{concept['id']}/generate-storyboard", headers=headers
    )
    assert storyboard.status_code == 200, storyboard.text
    body = storyboard.json()
    assert body["total_duration_ms"] == 20_000
    assert len(body["scenes"]) >= 3
    assert body["scenes"][0]["scene_index"] == 0
    assert all(scene["duration_ms"] > 0 for scene in body["scenes"])
    # Каждая сцена, ссылающаяся на факт, ссылается только на подтверждённый.
    for scene in body["scenes"]:
        assert set(scene["source_claim_ids"]) <= {confirmed["id"]}

    fetched = client.get(f"/api/v1/ad-concepts/{concept['id']}/storyboard", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["total_duration_ms"] == 20_000


def test_ads_are_isolated_between_workspaces(client):
    headers, _workspace, product, _claims = _setup(client, email="owner@example.com")
    brief = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs", headers=headers, json={}
    ).json()

    other = register_user(client, email="intruder@example.com")
    other_headers = auth_headers(other["tokens"])
    assert (
        client.post(
            f"/api/v1/products/{product['id']}/ad-briefs/{brief['id']}/generate-concepts",
            headers=other_headers,
        ).status_code
        == 404
    )


def test_concept_script_can_be_edited(client):
    headers, _workspace, product, claims = _setup(client, email="edit-ads@example.com")
    confirmed = _confirm(client, headers, product["id"], claims[0]["id"])
    brief = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs",
        headers=headers,
        json={"approved_claim_ids": [confirmed["id"]]},
    ).json()
    concept = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs/{brief['id']}/generate-concepts",
        headers=headers,
    ).json()[0]

    edited = client.patch(
        f"/api/v1/ad-concepts/{concept['id']}",
        headers=headers,
        json={"hook": "New opening line", "script": "Hook.\nConfirmed fact.\nCTA."},
    )
    assert edited.status_code == 200, edited.text
    body = edited.json()
    assert body["hook"] == "New opening line"
    assert body["script"].startswith("Hook.")
    # Ссылки на подтверждённые факты правка текста не меняет.
    assert body["used_claim_ids"] == concept["used_claim_ids"]


def test_concept_edit_is_isolated(client):
    headers, _workspace, product, _claims = _setup(client, email="edit-owner@example.com")
    brief = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs", headers=headers, json={}
    ).json()
    concept = client.post(
        f"/api/v1/products/{product['id']}/ad-briefs/{brief['id']}/generate-concepts",
        headers=headers,
    ).json()[0]

    other = register_user(client, email="edit-intruder@example.com")
    other_headers = auth_headers(other["tokens"])
    assert (
        client.patch(
            f"/api/v1/ad-concepts/{concept['id']}",
            headers=other_headers,
            json={"hook": "hijack"},
        ).status_code
        == 404
    )
