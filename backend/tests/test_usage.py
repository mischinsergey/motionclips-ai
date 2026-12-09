"""Кредиты: оценка, резерв при постановке, списание и возврат."""

from __future__ import annotations

from app.core.errors import AppError
from app.db.models.usage import LEDGER_CHARGED, LEDGER_REFUNDED, LEDGER_RESERVED
from app.db.session import SessionLocal
from app.services import usage as usage_service
from app.worker.runner import run_once
from tests.conftest import auth_headers, register_user


def _setup(client, email: str = "credits@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    return headers, workspace


def test_estimate_table_covers_known_operations():
    assert usage_service.estimate_credits("media.transcribe") == 10
    assert usage_service.estimate_credits("clip.render_export") == 12
    assert usage_service.estimate_credits("media.probe_asset") == 0
    assert usage_service.estimate_credits("unknown.task") == 1


def test_enqueue_reserves_credits(client):
    headers, workspace = _setup(client)
    before = client.get(
        "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert before["balance"] == 1000
    assert before["reserved"] == 0

    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"workspace_id": workspace["id"], "workflow_type": "repurpose", "title": "C"},
    ).json()
    from app.db.session import SessionLocal as Local
    from app.services import jobs as jobs_service

    db = Local()
    try:
        jobs_service.enqueue(
            db, workspace_id=workspace["id"], project_id=project["id"], task_type="clip.analyze"
        )
    finally:
        db.close()

    after = client.get(
        "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert after["reserved"] == 6
    assert after["available"] == 994
    assert after["recent"][0]["status"] == LEDGER_RESERVED
    assert after["recent"][0]["operation"] == "clip.analyze"


def test_successful_job_is_charged(client, monkeypatch):
    from app.services import jobs as jobs_service
    from app.worker import handlers

    headers, workspace = _setup(client, email="charged@example.com")
    # Обработчик-заглушка: важен только биллинг успешного задания, а не сама работа.
    monkeypatch.setitem(handlers._HANDLERS, "clip.analyze", lambda _ctx: {"created": 0})
    db = SessionLocal()
    try:
        job_id = jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type="clip.analyze", payload={}
        ).id
    finally:
        db.close()

    assert run_once() is True
    finished = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
    assert finished["status"] == "succeeded"

    usage = client.get(
        "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert usage["reserved"] == 0
    assert usage["charged_total"] == 6
    entry = next(item for item in usage["recent"] if item["job_id"] == job_id)
    assert entry["status"] == LEDGER_CHARGED
    assert entry["charged"] == 6


def test_failed_job_is_refunded(client):
    headers, workspace = _setup(client, email="refund@example.com")

    db = SessionLocal()
    try:
        from app.services import jobs as jobs_service

        job = jobs_service.enqueue(
            db,
            workspace_id=workspace["id"],
            task_type="clip.render_export",
            payload={},
            max_attempts=1,
        )
        job_id = job.id
    finally:
        db.close()

    assert run_once() is True

    usage = client.get(
        "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert usage["reserved"] == 0
    assert usage["charged_total"] == 0
    entry = next(item for item in usage["recent"] if item["job_id"] == job_id)
    assert entry["status"] == LEDGER_REFUNDED
    assert entry["reserved"] == 12


def test_insufficient_credits_block_the_job(client):
    headers, workspace = _setup(client, email="broke@example.com")

    db = SessionLocal()
    try:
        from app.db.models.workspace import Workspace

        row = db.get(Workspace, workspace["id"])
        row.credit_balance = 3
        db.commit()

        from app.services import jobs as jobs_service

        try:
            jobs_service.enqueue(db, workspace_id=workspace["id"], task_type="clip.render_export")
        except AppError as error:
            assert error.code == "insufficient_credits"
            assert error.status_code == 402
        else:  # pragma: no cover - не должно случиться
            raise AssertionError("job should have been rejected")
    finally:
        db.close()

    usage = client.get(
        "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert usage["reserved"] == 0


def test_usage_is_isolated_between_workspaces(client):
    _headers, workspace = _setup(client, email="owner-u@example.com")
    other = register_user(client, email="intruder-u@example.com")
    other_headers = auth_headers(other["tokens"])
    assert (
        client.get(
            "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=other_headers
        ).status_code
        == 404
    )


def test_credits_are_computed_from_tokens():
    assert usage_service.credits_for_tokens(0) == 0
    assert usage_service.credits_for_tokens(61) == 1
    assert usage_service.credits_for_tokens(1000) == 1
    assert usage_service.credits_for_tokens(1001) == 2
    assert usage_service.credits_for_tokens(24_000) == 24


def test_actual_charge_below_reservation_refunds_the_difference(client):
    headers, workspace = _setup(client, email="tokens@example.com")

    db = SessionLocal()
    try:
        from app.services import jobs as jobs_service

        job = jobs_service.enqueue(
            db,
            workspace_id=workspace["id"],
            task_type="clip.analyze",
            payload={},
            max_attempts=1,
        )
        reserved = usage_service.find_reservation(db, job.id)
        assert reserved is not None and reserved.credits_reserved == 6

        # Провайдер вернул мало токенов: фактический расход 1 кредит вместо 6.
        usage_service.charge(db, reserved, actual=usage_service.credits_for_tokens(800))
        db.refresh(reserved)
        assert reserved.credits_charged == 1
    finally:
        db.close()

    usage = client.get(
        "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert usage["charged_total"] == 1
    assert usage["reserved"] == 0
    assert usage["available"] == 999


def test_actual_charge_above_reservation_is_not_capped(client):
    headers, workspace = _setup(client, email="bigtokens@example.com")

    db = SessionLocal()
    try:
        from app.services import jobs as jobs_service

        job = jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type="clip.analyze", payload={}, max_attempts=1
        )
        reserved = usage_service.find_reservation(db, job.id)
        usage_service.charge(db, reserved, actual=usage_service.credits_for_tokens(41_000))
        db.refresh(reserved)
        assert reserved.credits_charged == 41
    finally:
        db.close()

    usage = client.get(
        "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert usage["charged_total"] == 41
    assert usage["balance"] == 1000 - 41


def test_settle_job_charges_by_tokens_when_present(client):
    headers, workspace = _setup(client, email="settle@example.com")

    db = SessionLocal()
    try:
        from app.services import jobs as jobs_service

        job = jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type="clip.analyze", payload={}
        )
        # Имитируем завершённое задание: провайдер вернул 2400 токенов.
        job.result_json = {"tokens": 2400, "created": 1}
        db.commit()
        usage_service.settle_job(db, job)
        db.refresh(job)
    finally:
        db.close()

    usage = client.get(
        "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert usage["charged_total"] == 3, "2400 токенов = 3 кредита (округление вверх)"
    assert usage["reserved"] == 0
    assert usage["available"] == 997


def test_settle_job_falls_back_to_reservation_without_tokens(client):
    headers, workspace = _setup(client, email="settle-fallback@example.com")

    db = SessionLocal()
    try:
        from app.services import jobs as jobs_service

        job = jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type="clip.analyze", payload={}
        )
        job.result_json = {"created": 0}
        db.commit()
        usage_service.settle_job(db, job)
    finally:
        db.close()

    usage = client.get(
        "/api/v1/usage", params={"workspace_id": workspace["id"]}, headers=headers
    ).json()
    assert usage["charged_total"] == 6
    assert usage["reserved"] == 0
