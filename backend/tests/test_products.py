"""Product Ad Studio: товар, извлечение фактов и Product Truth Guard."""

from __future__ import annotations

from app.worker.runner import run_once
from tests.conftest import auth_headers, register_user

DESCRIPTION = (
    "Material: anodized aluminium. Colour: matte black. "
    "Battery lasts 30 hours on a single charge. "
    "Waterproof to 50 metres."
)


def _setup(client, email: str = "product@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "workspace_id": workspace["id"],
            "name": "Aurora Speaker",
            "brand": "Aurora",
            "category": "Audio",
            "description": DESCRIPTION,
        },
    )
    assert product.status_code == 201, product.text
    return headers, workspace, product.json()


def test_create_and_update_product(client):
    headers, _workspace, product = _setup(client)
    assert product["name"] == "Aurora Speaker"
    assert product["language"] == "en"

    updated = client.patch(
        f"/api/v1/products/{product['id']}",
        headers=headers,
        json={"price": 129.0, "currency": "EUR"},
    )
    assert updated.status_code == 200
    assert updated.json()["price"] == 129.0
    assert updated.json()["currency"] == "EUR"


def test_extract_facts_never_confirms_anything(client, _workspace=None):
    headers, _workspace, product = _setup(client)
    started = client.post(f"/api/v1/products/{product['id']}/extract-facts", headers=headers)
    assert started.status_code == 202, started.text
    assert started.json()["task_type"] == "product.extract_facts"

    assert run_once() is True
    job = client.get(f"/api/v1/jobs/{started.json()['id']}", headers=headers).json()
    assert job["status"] == "succeeded", job
    assert job["result"]["attributes_created"] >= 2
    assert job["result"]["claims_created"] >= 1

    facts = client.get(f"/api/v1/products/{product['id']}/facts", headers=headers).json()
    assert facts and all(item["status"] == "unverified" for item in facts)

    guard = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()
    assert guard["claims"]
    assert all(claim["status"] == "unsupported" for claim in guard["claims"])
    assert guard["summary"]["usable"] == 0
    assert guard["summary"]["blocked"] == len(guard["claims"])


def test_truth_guard_blocks_direct_confirmation(client):
    headers, _workspace, product = _setup(client)
    client.post(f"/api/v1/products/{product['id']}/extract-facts", headers=headers)
    assert run_once() is True
    claim = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()[
        "claims"
    ][0]

    # Нельзя перескочить из unsupported сразу в confirmed.
    blocked = client.post(
        f"/api/v1/products/{product['id']}/claims/{claim['id']}/confirm",
        headers=headers,
        json={"status": "confirmed", "evidence": "https://example.com/spec"},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "claim_transition_not_allowed"

    # Пользователь подтверждает — только тогда утверждение становится пригодным.
    confirmed = client.post(
        f"/api/v1/products/{product['id']}/claims/{claim['id']}/confirm",
        headers=headers,
        json={"status": "user_confirmed"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "user_confirmed"

    guard = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()
    assert guard["summary"]["usable"] == 1


def test_evidence_is_required_for_confirmed_status(client):
    headers, _workspace, product = _setup(client)
    client.post(f"/api/v1/products/{product['id']}/extract-facts", headers=headers)
    assert run_once() is True
    claim = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()[
        "claims"
    ][0]
    client.post(
        f"/api/v1/products/{product['id']}/claims/{claim['id']}/confirm",
        headers=headers,
        json={"status": "user_confirmed"},
    )

    no_evidence = client.post(
        f"/api/v1/products/{product['id']}/claims/{claim['id']}/confirm",
        headers=headers,
        json={"status": "confirmed"},
    )
    assert no_evidence.status_code == 400
    assert no_evidence.json()["error"]["code"] == "claim_evidence_required"

    with_evidence = client.post(
        f"/api/v1/products/{product['id']}/claims/{claim['id']}/confirm",
        headers=headers,
        json={"status": "confirmed", "evidence": "https://example.com/spec"},
    )
    assert with_evidence.status_code == 200
    assert with_evidence.json()["status"] == "confirmed"
    assert with_evidence.json()["evidence_reference"] == "https://example.com/spec"


def test_rejected_claim_is_not_usable(client):
    headers, _workspace, product = _setup(client)
    client.post(f"/api/v1/products/{product['id']}/extract-facts", headers=headers)
    assert run_once() is True
    claim = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()[
        "claims"
    ][0]

    rejected = client.post(
        f"/api/v1/products/{product['id']}/claims/{claim['id']}/confirm",
        headers=headers,
        json={"status": "rejected"},
    )
    assert rejected.status_code == 200
    guard = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()
    assert guard["summary"]["usable"] == 0


def test_extraction_is_idempotent(client):
    headers, _workspace, product = _setup(client)
    client.post(f"/api/v1/products/{product['id']}/extract-facts", headers=headers)
    assert run_once() is True
    first = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()

    client.post(f"/api/v1/products/{product['id']}/extract-facts", headers=headers)
    assert run_once() is True
    second = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()
    assert len(second["claims"]) == len(first["claims"])


def test_products_are_isolated_between_workspaces(client):
    headers, _workspace, product = _setup(client, email="owner@example.com")
    other = register_user(client, email="intruder@example.com")
    other_headers = auth_headers(other["tokens"])

    assert client.get(f"/api/v1/products/{product['id']}", headers=other_headers).status_code == 404
    assert (
        client.get(f"/api/v1/products/{product['id']}/claims", headers=other_headers).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/products/{product['id']}/extract-facts", headers=other_headers
        ).status_code
        == 404
    )


def test_llm_extraction_keeps_facts_unverified(client):
    headers, _workspace, product = _setup(client, email="llm-facts@example.com")

    class FakeLlm:
        name = "fake"
        model = "fake-facts"

        def complete_json(self, **_kwargs):
            return {
                "attributes": [{"name": "Battery", "value": "30 hours"}],
                "claims": [{"text": "Runs 30 hours on one charge", "type": "feature"}],
            }

    from app.db.models.product import Product as ProductModel
    from app.db.session import SessionLocal
    from app.services.products import extract_facts

    db = SessionLocal()
    try:
        row = db.get(ProductModel, product["id"])
        result = extract_facts(db, row, llm=FakeLlm())
    finally:
        db.close()

    assert result["extractor"] == "llm"
    assert result["attributes_created"] >= 1
    assert result["claims_created"] >= 1

    facts = client.get(f"/api/v1/products/{product['id']}/facts", headers=headers).json()
    claims = client.get(f"/api/v1/products/{product['id']}/claims", headers=headers).json()
    assert any(item["attribute_name"] == "Battery" for item in facts)
    assert all(item["status"] == "unverified" for item in facts)
    assert all(claim["status"] == "unsupported" for claim in claims["claims"])
    assert claims["summary"]["usable"] == 0


def test_llm_failure_falls_back_to_deterministic(client):
    headers, _workspace, product = _setup(client, email="llm-fail@example.com")

    class BrokenLlm:
        name = "broken"
        model = "broken"

        def complete_json(self, **_kwargs):
            raise RuntimeError("provider is down")

    from app.db.models.product import Product as ProductModel
    from app.db.session import SessionLocal
    from app.services.products import extract_facts

    db = SessionLocal()
    try:
        row = db.get(ProductModel, product["id"])
        result = extract_facts(db, row, llm=BrokenLlm())
    finally:
        db.close()

    assert result["extractor"] == "deterministic"
    facts = client.get(f"/api/v1/products/{product['id']}/facts", headers=headers).json()
    assert facts, "детерминированный разбор должен дать факты"
