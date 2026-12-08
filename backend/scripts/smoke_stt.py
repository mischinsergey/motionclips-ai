"""Сквозная проверка транскрипции через API и worker с реальной локальной моделью.

Требует запущенных API и worker с `STT_PROVIDER=faster_whisper`, а также FFmpeg.
Использует записанную речь из tests/fixtures (Windows SAPI, файл в репозитории).

    python scripts/smoke_stt.py --base-url http://127.0.0.1:8014
"""

from __future__ import annotations

import argparse
import sys
import time
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from smoke_media import absolute_url  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
JOB_TIMEOUT_SECONDS = 300


def check(condition: bool, message: str) -> None:
    print(f"[{'OK  ' if condition else 'FAIL'}] {message}")
    if not condition:
        raise SystemExit(1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--fixture", default="speech_en.wav")
    parser.add_argument("--language", default="en")
    args = parser.parse_args()

    sample = FIXTURES / args.fixture
    if not sample.is_file():
        print(f"Fixture {sample} is missing; run scripts/make_speech_fixtures.py")
        return 2
    data = sample.read_bytes()
    print(f"Speech fixture: {sample.name} ({len(data)} bytes)")

    api = f"{args.base_url.rstrip('/')}/api/v1"
    with httpx.Client(timeout=120.0) as client:
        email = f"stt-{uuid.uuid4().hex[:10]}@example.com"
        register = client.post(
            f"{api}/auth/register",
            json={"email": email, "password": "SmokeTest123!", "display_name": "STT Smoke"},
        )
        check(register.status_code == 201, "POST /auth/register")
        headers = {"Authorization": f"Bearer {register.json()['tokens']['access_token']}"}
        workspace_id = client.get(f"{api}/workspaces", headers=headers).json()[0]["id"]
        project = client.post(
            f"{api}/projects",
            headers=headers,
            json={
                "workspace_id": workspace_id,
                "workflow_type": "repurpose",
                "title": "STT smoke",
            },
        ).json()

        initiated = client.post(
            f"{api}/assets/upload/initiate",
            headers=headers,
            json={
                "workspace_id": workspace_id,
                "project_id": project["id"],
                "asset_type": "audio",
                "filename": args.fixture,
                "mime_type": "audio/wav",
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
        asset = client.post(
            f"{api}/assets/upload/complete",
            headers=headers,
            json={"upload_id": plan["upload_id"]},
        )
        check(asset.status_code == 200, "POST /assets/upload/complete -> ready audio asset")
        asset_body = asset.json()
        check(
            asset_body["status"] == "ready",
            f"asset ready (duration {asset_body['duration_ms']} ms)",
        )

        started = client.post(
            f"{api}/projects/{project['id']}/repurpose/analyze",
            headers=headers,
            json={"asset_id": asset_body["id"], "language": args.language},
        )
        check(started.status_code == 202, "POST /projects/{id}/repurpose/analyze -> 202")
        job = started.json()
        print(f"Job {job['id']} ({job['task_type']}); waiting for the worker...")

        deadline = time.monotonic() + JOB_TIMEOUT_SECONDS
        status = job["status"]
        while time.monotonic() < deadline:
            snapshot = client.get(f"{api}/jobs/{job['id']}", headers=headers).json()
            if snapshot["status"] != status:
                status = snapshot["status"]
                print(f"  status={status} progress={snapshot['progress']}%")
            if status in {"succeeded", "failed", "cancelled"}:
                break
            time.sleep(1.0)

        final = client.get(f"{api}/jobs/{job['id']}", headers=headers).json()
        check(
            final["status"] == "succeeded",
            f"job succeeded (got {final['status']}: {final.get('user_safe_error_message')})",
        )
        print(f"  worker result: {final['result']}")

        transcript = client.get(f"{api}/projects/{project['id']}/transcript", headers=headers)
        check(transcript.status_code == 200, "GET /projects/{id}/transcript")
        body = transcript.json()
        check(body["provider"] == "faster_whisper", f"provider={body['provider']}")
        check(body["language"] == args.language, f"language={body['language']}")
        check(
            len(body["segments"]) > 0,
            f"segments={len(body['segments'])}, words={body['word_count']}",
        )

        text = " ".join(segment["text"] for segment in body["segments"])
        print(f"  recognised: {text[:160]}")
        lowered = text.lower()
        expected = (
            ("hello", "test", "speech", "video")
            if args.language == "en"
            else ("привет", "речи", "видео")
        )
        check(
            any(word in lowered for word in expected),
            f"recognised text contains one of {expected}",
        )

        first = body["segments"][0]
        check(bool(first["words"]), "words carry timings (ТЗ §5.2)")
        check(
            first["words"][0]["start_ms"] <= first["words"][0]["end_ms"],
            "word start <= end",
        )

        corrected = client.patch(
            f"{api}/transcript/segments/{first['id']}",
            headers=headers,
            json={"text": "Corrected by the user."},
        )
        check(corrected.status_code == 200, "PATCH /transcript/segments/{id}")
        check(
            corrected.json()["original_text"] == first["text"],
            "original machine text preserved after correction",
        )

    print("\nSTT smoke test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
