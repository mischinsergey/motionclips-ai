"""Поведение очереди и обработчиков на уровне сервиса."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.adapters.queue import JobCancelled, get_queue
from app.core.security import utcnow
from app.db.models.job import JOB_CANCELLED, JOB_QUEUED, JOB_RUNNING, JOB_SUCCEEDED, Job
from app.db.models.media import UPLOAD_EXPIRED, UPLOAD_INITIATED
from app.db.session import SessionLocal
from app.services import jobs as jobs_service
from app.worker.handlers import TASK_CLEANUP_UPLOADS
from app.worker.runner import run_once
from tests.conftest import auth_headers, initiate_upload, register_user


def _workspace(client, email="queue2@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    return headers, workspace


def test_claim_is_exclusive_between_workers(client):
    _, workspace = _workspace(client)
    db = SessionLocal()
    try:
        job = jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type=TASK_CLEANUP_UPLOADS, payload={}
        )
        queue = get_queue()
        first = queue.claim(db, "worker-a")
        second = queue.claim(db, "worker-b")
        assert first is not None and first.id == job.id
        assert first.status == JOB_RUNNING
        assert first.attempts == 1
        assert second is None
    finally:
        db.close()


def test_claim_skips_jobs_scheduled_in_the_future(client):
    _, workspace = _workspace(client)
    db = SessionLocal()
    try:
        job = jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type=TASK_CLEANUP_UPLOADS, payload={}
        )
        job.available_at = utcnow() + timedelta(minutes=5)
        db.commit()
        assert get_queue().claim(db, "worker-a") is None
    finally:
        db.close()


def test_complete_marks_job_and_stores_result(client):
    _, workspace = _workspace(client)
    db = SessionLocal()
    try:
        job = jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type=TASK_CLEANUP_UPLOADS, payload={}
        )
        queue = get_queue()
        claimed = queue.claim(db, "worker-a")
        queue.complete(db, claimed, {"ok": True})
        refreshed = jobs_service.get_job(db, _user(db, workspace["id"]), job.id)
        assert refreshed.status == JOB_SUCCEEDED
        assert refreshed.progress == 100
        assert refreshed.result_json == {"ok": True}
    finally:
        db.close()


def test_report_progress_stops_when_cancellation_requested(client):
    _, workspace = _workspace(client)
    db = SessionLocal()
    try:
        jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type=TASK_CLEANUP_UPLOADS, payload={}
        )
        queue = get_queue()
        claimed = queue.claim(db, "worker-a")
        claimed.cancellation_requested = True
        db.commit()

        with pytest.raises(JobCancelled):
            queue.report_progress(db, claimed, 50, "halfway")

        db.refresh(claimed)
        assert claimed.status == JOB_CANCELLED
    finally:
        db.close()


def test_stalled_job_is_requeued(client):
    _, workspace = _workspace(client)
    db = SessionLocal()
    try:
        jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type=TASK_CLEANUP_UPLOADS, payload={}
        )
        queue = get_queue()
        claimed = queue.claim(db, "worker-a")
        claimed.started_at = utcnow() - timedelta(hours=2)
        claimed.status = JOB_RUNNING
        db.commit()

        requeued = queue.requeue_stale(db, older_than_minutes=30)
        assert requeued == 1
        db.refresh(claimed)
        assert claimed.status == JOB_QUEUED
        assert claimed.worker_id is None
    finally:
        db.close()


def test_cleanup_handler_expires_old_upload_sessions(client):
    headers, workspace = _workspace(client, email="cleanup@example.com")
    payload = initiate_upload(client, headers, workspace["id"]).json()

    db = SessionLocal()
    try:
        from app.db.models.media import UploadSession

        row = db.get(UploadSession, payload["upload_id"])
        row.expires_at = utcnow() - timedelta(minutes=5)
        db.commit()
        job = jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type=TASK_CLEANUP_UPLOADS, payload={}
        )
        job_id = job.id
    finally:
        db.close()

    assert run_once() is True

    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        assert job.status == JOB_SUCCEEDED
        assert job.result_json["expired_uploads"] == 1
        from app.db.models.media import UploadSession

        upload = db.get(UploadSession, payload["upload_id"])
        assert upload.status == UPLOAD_EXPIRED
    finally:
        db.close()


def test_only_initiated_uploads_are_cleaned(client):
    headers, workspace = _workspace(client, email="cleanup2@example.com")
    payload = initiate_upload(client, headers, workspace["id"]).json()

    db = SessionLocal()
    try:
        from app.db.models.media import UploadSession

        upload = db.get(UploadSession, payload["upload_id"])
        assert upload.status == UPLOAD_INITIATED
        jobs_service.enqueue(
            db, workspace_id=workspace["id"], task_type=TASK_CLEANUP_UPLOADS, payload={}
        )
    finally:
        db.close()

    assert run_once() is True

    db = SessionLocal()
    try:
        from app.db.models.media import UploadSession

        upload = db.get(UploadSession, payload["upload_id"])
        # Сессия ещё не истекла — её не трогаем.
        assert upload.status == UPLOAD_INITIATED
    finally:
        db.close()


def _user(db, workspace_id):
    from app.db.models.user import User
    from app.db.models.workspace import Workspace

    workspace = db.get(Workspace, workspace_id)
    return db.get(User, workspace.owner_user_id)
