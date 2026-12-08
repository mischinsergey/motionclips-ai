"""Фоновая очередь: постановка, захват, повторы, отмена, прогресс, worker."""

from __future__ import annotations

import io

from app.adapters.queue import JobError
from app.db.models.job import (
    JOB_CANCELLED,
    JOB_FAILED,
    JOB_QUEUED,
    JOB_SUCCEEDED,
)
from app.db.models.media import MediaAsset
from app.db.session import SessionLocal
from app.services import jobs as jobs_service
from app.worker import handlers as handler_module
from app.worker.handlers import TASK_CLEANUP_UPLOADS, TASK_PROBE_ASSET
from app.worker.runner import run_once
from tests.conftest import auth_headers, register_user, upload_asset


def _setup(client, email: str = "queue@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    return data, headers, workspace


def _db():
    return SessionLocal()


# --- постановка и чтение ---------------------------------------------------


def test_enqueue_creates_queued_job_without_touching_http_thread(client):
    _, headers, workspace = _setup(client)
    db = _db()
    try:
        job = jobs_service.enqueue(
            db,
            workspace_id=workspace["id"],
            task_type=TASK_CLEANUP_UPLOADS,
            payload={},
        )
        assert job.status == JOB_QUEUED
        assert job.progress == 0
        assert job.attempts == 0
        assert job.max_attempts == 3
    finally:
        db.close()


def test_enqueue_is_idempotent_by_key(client):
    _, headers, workspace = _setup(client)
    db = _db()
    try:
        first = jobs_service.enqueue(
            db,
            workspace_id=workspace["id"],
            task_type=TASK_CLEANUP_UPLOADS,
            idempotency_key="cleanup-2026-12-08",
        )
        second = jobs_service.enqueue(
            db,
            workspace_id=workspace["id"],
            task_type=TASK_CLEANUP_UPLOADS,
            idempotency_key="cleanup-2026-12-08",
        )
        assert first.id == second.id
    finally:
        db.close()


def test_reprobe_endpoint_enqueues_job(client):
    _, headers, workspace = _setup(client)
    asset = upload_asset(client, headers, workspace["id"], data=b"a" * 100).json()

    response = client.post(f"/api/v1/assets/{asset['id']}/reprobe", headers=headers)
    assert response.status_code == 202
    job = response.json()
    assert job["task_type"] == TASK_PROBE_ASSET
    assert job["status"] == JOB_QUEUED
    assert job["progress"] == 0

    fetched = client.get(f"/api/v1/jobs/{job['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == job["id"]


def test_jobs_are_isolated_between_workspaces(client):
    _, headers, workspace = _setup(client, email="owner@example.com")
    asset = upload_asset(client, headers, workspace["id"], data=b"b" * 100).json()
    job = client.post(f"/api/v1/assets/{asset['id']}/reprobe", headers=headers).json()

    other = register_user(client, email="other@example.com")
    other_headers = auth_headers(other["tokens"])
    assert client.get(f"/api/v1/jobs/{job['id']}", headers=other_headers).status_code == 404
    assert (
        client.get(
            "/api/v1/jobs", params={"workspace_id": workspace["id"]}, headers=other_headers
        ).status_code
        == 404
    )
    assert client.post(f"/api/v1/jobs/{job['id']}/cancel", headers=other_headers).status_code == 404


def test_cancel_queued_job_sets_cancelled(client):
    _, headers, workspace = _setup(client)
    asset = upload_asset(client, headers, workspace["id"], data=b"c" * 100).json()
    job = client.post(f"/api/v1/assets/{asset['id']}/reprobe", headers=headers).json()

    cancelled = client.post(f"/api/v1/jobs/{job['id']}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == JOB_CANCELLED
    assert cancelled.json()["cancellation_requested"] is True

    # Отменённое задание worker не берёт.
    assert run_once() is False


def test_cancel_finished_job_conflicts(client):
    _, headers, workspace = _setup(client)
    asset = upload_asset(client, headers, workspace["id"], data=b"d" * 100).json()
    job = client.post(f"/api/v1/assets/{asset['id']}/reprobe", headers=headers).json()
    assert run_once() is True

    response = client.post(f"/api/v1/jobs/{job['id']}/cancel", headers=headers)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "job_not_cancellable"


# --- worker ---------------------------------------------------------------


def test_worker_processes_probe_job_end_to_end(client):
    _, headers, workspace = _setup(client)
    asset = upload_asset(client, headers, workspace["id"], data=b"e" * 100).json()
    job = client.post(f"/api/v1/assets/{asset['id']}/reprobe", headers=headers).json()

    assert run_once() is True

    result = client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()
    assert result["status"] == JOB_SUCCEEDED
    assert result["progress"] == 100
    assert result["attempts"] == 1
    assert result["completed_at"] is not None
    assert result["result"]["asset_id"] == asset["id"]
    assert result["result"]["duration_ms"] == 60000


def test_worker_reports_unknown_task_as_failure(client):
    _, headers, workspace = _setup(client)
    db = _db()
    try:
        job = jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type="no.such.task", payload={}
        )
        job_id = job.id
    finally:
        db.close()

    assert run_once() is True

    fetched = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
    assert fetched["status"] == JOB_FAILED
    assert fetched["error_code"] == "unknown_task"
    assert "not supported" in fetched["user_safe_error_message"]


def test_failed_job_is_retried_then_gives_up(client, monkeypatch):
    _, headers, workspace = _setup(client)

    calls = {"count": 0}

    def always_fails(ctx):
        calls["count"] += 1
        raise JobError("provider_error", "The provider is temporarily unavailable.")

    monkeypatch.setitem(handler_module._HANDLERS, "test.always_fails", always_fails)

    db = _db()
    try:
        job = jobs_service.enqueue(
            db,
            workspace_id=workspace["id"],
            task_type="test.always_fails",
            payload={},
            max_attempts=2,
        )
        job_id = job.id
    finally:
        db.close()

    assert run_once() is True
    first = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
    assert first["status"] == JOB_QUEUED
    assert first["attempts"] == 1
    assert first["error_code"] == "provider_error"

    assert run_once() is True
    second = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
    assert second["status"] == JOB_FAILED
    assert second["attempts"] == 2
    assert second["user_safe_error_message"] == "The provider is temporarily unavailable."
    assert calls["count"] == 2

    # Исчерпав попытки, задание больше не забирается.
    assert run_once() is False


def test_unexpected_exception_is_hidden_from_user(client, monkeypatch):
    _, headers, workspace = _setup(client)

    def crashes(_ctx):
        raise RuntimeError("secret internal detail: /var/lib/db password hunter2")

    monkeypatch.setitem(handler_module._HANDLERS, "test.crashes", crashes)

    db = _db()
    try:
        job = jobs_service.enqueue(
            db,
            workspace_id=workspace["id"],
            task_type="test.crashes",
            payload={},
            max_attempts=1,
        )
        job_id = job.id
    finally:
        db.close()

    assert run_once() is True
    fetched = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
    assert fetched["status"] == JOB_FAILED
    assert fetched["error_code"] == "internal_error"
    assert "hunter2" not in fetched["user_safe_error_message"]
    assert "password" not in fetched["user_safe_error_message"]


def test_probe_job_rejects_asset_without_audio(client):
    from app.adapters.storage import get_storage

    _, headers, workspace = _setup(client)
    asset = upload_asset(client, headers, workspace["id"], data=b"f" * 100).json()
    storage = get_storage()

    db = _db()
    try:
        row = db.get(MediaAsset, asset["id"])
        old_key = row.storage_key
        new_key = f"{old_key.rsplit('/', 1)[0]}/silent-noaudio.mp4"
        with storage.open_read(old_key) as handle:
            payload = handle.read()
        # Пишем через публичный контракт драйвера, а не в обход него.
        storage.write_part("up_test", 1, io.BytesIO(payload))
        storage.assemble("up_test", [1], new_key)
        storage.discard_upload("up_test")
        storage.delete(old_key)
        row.storage_key = new_key
        db.commit()
    finally:
        db.close()

    job = client.post(f"/api/v1/assets/{asset['id']}/reprobe", headers=headers).json()
    assert run_once() is True

    fetched = client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()
    assert fetched["status"] == JOB_FAILED
    assert fetched["error_code"] == "no_audio_stream"

    rejected = client.get(f"/api/v1/assets/{asset['id']}", headers=headers).json()
    assert rejected["status"] == "rejected"
    assert rejected["failure_code"] == "no_audio_stream"


def test_progress_stream_reports_terminal_state(client):
    _, headers, workspace = _setup(client)
    asset = upload_asset(client, headers, workspace["id"], data=b"g" * 100).json()
    job = client.post(f"/api/v1/assets/{asset['id']}/reprobe", headers=headers).json()
    assert run_once() is True

    with client.stream("GET", f"/api/v1/jobs/{job['id']}/events", headers=headers) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        body = "".join(response.iter_text())

    assert '"status": "succeeded"' in body
    assert '"progress": 100' in body
    assert "event: end" in body


def test_progress_stream_requires_ownership(client):
    _, headers, workspace = _setup(client, email="owner@example.com")
    asset = upload_asset(client, headers, workspace["id"], data=b"h" * 100).json()
    job = client.post(f"/api/v1/assets/{asset['id']}/reprobe", headers=headers).json()

    other = register_user(client, email="intruder@example.com")
    other_headers = auth_headers(other["tokens"])
    response = client.get(f"/api/v1/jobs/{job['id']}/events", headers=other_headers)
    assert response.status_code == 404
