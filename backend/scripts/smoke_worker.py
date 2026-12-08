"""Сквозная проверка фоновой очереди против запущенных API и worker.

Требует:
    python -m uvicorn app.main:app --port 8013
    python -m app.worker

Скрипт загружает настоящее видео, ставит задание перечитать метаданные и слушает поток
событий прогресса, пока worker его не выполнит.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from smoke_media import absolute_url, find_binary, make_sample_video  # noqa: E402

STREAM_TIMEOUT_SECONDS = 90


def check(condition: bool, message: str) -> None:
    print(f"[{'OK  ' if condition else 'FAIL'}] {message}")
    if not condition:
        raise SystemExit(1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--seconds", type=int, default=3)
    args = parser.parse_args()

    ffmpeg = find_binary("ffmpeg")
    if not ffmpeg:
        print("FFmpeg not found; skipping worker smoke test.")
        return 2

    api = f"{args.base_url.rstrip('/')}/api/v1"
    workdir = Path(tempfile.mkdtemp(prefix="motionclips-worker-"))
    video = make_sample_video(ffmpeg, workdir / "sample.mp4", seconds=args.seconds)
    data = video.read_bytes()

    with httpx.Client(timeout=60.0) as client:
        email = f"worker-{uuid.uuid4().hex[:10]}@example.com"
        register = client.post(
            f"{api}/auth/register",
            json={"email": email, "password": "SmokeTest123!", "display_name": "Worker Smoke"},
        )
        check(register.status_code == 201, "POST /auth/register")
        headers = {"Authorization": f"Bearer {register.json()['tokens']['access_token']}"}
        workspace_id = client.get(f"{api}/workspaces", headers=headers).json()[0]["id"]

        initiated = client.post(
            f"{api}/assets/upload/initiate",
            headers=headers,
            json={
                "workspace_id": workspace_id,
                "asset_type": "source_video",
                "filename": "sample.mp4",
                "mime_type": "video/mp4",
                "size_bytes": len(data),
            },
        )
        check(initiated.status_code == 201, "POST /assets/upload/initiate")
        plan = initiated.json()
        chunk = plan["part_size_bytes"]
        for part in plan["parts"]:
            number = part["part_number"]
            body = data[(number - 1) * chunk : number * chunk]
            uploaded = client.put(
                absolute_url(args.base_url, part["url"]), headers=headers, content=body
            )
            check(uploaded.status_code == 200, f"PUT part {number}")

        completed = client.post(
            f"{api}/assets/upload/complete",
            headers=headers,
            json={"upload_id": plan["upload_id"]},
        )
        check(completed.status_code == 200, "POST /assets/upload/complete")
        asset = completed.json()

        enqueued = client.post(f"{api}/assets/{asset['id']}/reprobe", headers=headers)
        check(enqueued.status_code == 202, "POST /assets/{id}/reprobe -> 202")
        job = enqueued.json()
        check(job["status"] == "queued", "job is queued")
        print(f"Job {job['id']} ({job['task_type']})")

        # Читаем поток событий, пока worker не закончит задание.
        final_status = None
        events = 0
        started = time.monotonic()
        with client.stream("GET", f"{api}/jobs/{job['id']}/events", headers=headers) as stream:
            check(stream.status_code == 200, "GET /jobs/{id}/events")
            for line in stream.iter_lines():
                if time.monotonic() - started > STREAM_TIMEOUT_SECONDS:
                    break
                if not line.startswith("data: "):
                    continue
                payload = json.loads(line[6:])
                if "status" not in payload:
                    continue
                events += 1
                print(
                    f"  progress {payload['progress']:>3}% {payload['status']:<10} "
                    f"{payload.get('message') or ''}"
                )
                if payload["status"] in {"succeeded", "failed", "cancelled"}:
                    final_status = payload["status"]
                    break

        check(events > 0, "progress stream delivered events")
        check(final_status == "succeeded", f"job finished as succeeded (got {final_status})")

        detail = client.get(f"{api}/jobs/{job['id']}", headers=headers).json()
        check(detail["progress"] == 100, "progress is 100")
        check(detail["attempts"] == 1, "job was attempted exactly once")
        check(
            detail["result"].get("duration_ms") is not None,
            f"worker returned metadata: {detail['result']}",
        )
        check(
            detail["user_safe_error_message"] is None,
            "no user-facing error on success",
        )

    shutil.rmtree(workdir, ignore_errors=True)
    print("\nWorker smoke test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
