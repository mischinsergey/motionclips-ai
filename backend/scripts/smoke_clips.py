"""Сквозная проверка поиска клипов: реальная речь → транскрипт → кандидаты.

Требует запущенных API и worker (`STT_PROVIDER=faster_whisper`, `LLM_PROVIDER=mock`).
Диапазон длительности задаётся маленьким, потому что фикстура короткая.

    python scripts/smoke_clips.py --base-url http://127.0.0.1:8015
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
SHORT_RANGE = {"clip_length_min_ms": 4000, "clip_length_max_ms": 12000}


def check(condition: bool, message: str) -> None:
    print(f"[{'OK  ' if condition else 'FAIL'}] {message}")
    if not condition:
        raise SystemExit(1)


def wait_for_jobs(client: httpx.Client, api: str, headers: dict, workspace_id: str) -> list[dict]:
    deadline = time.monotonic() + JOB_TIMEOUT_SECONDS
    seen: set[str] = set()
    while time.monotonic() < deadline:
        jobs = client.get(
            f"{api}/jobs", params={"workspace_id": workspace_id}, headers=headers
        ).json()
        for job in jobs:
            if job["id"] not in seen:
                seen.add(job["id"])
                print(f"  job {job['task_type']}: {job['status']}")
        if jobs and all(job["status"] in {"succeeded", "failed", "cancelled"} for job in jobs):
            return jobs
        time.sleep(1.0)
    raise SystemExit("jobs did not finish in time")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--fixture", default="speech_en.wav")
    args = parser.parse_args()

    sample = FIXTURES / args.fixture
    if not sample.is_file():
        print(f"Fixture {sample} is missing; run scripts/make_speech_fixtures.py")
        return 2
    data = sample.read_bytes()

    api = f"{args.base_url.rstrip('/')}/api/v1"
    with httpx.Client(timeout=120.0) as client:
        email = f"clips-{uuid.uuid4().hex[:10]}@example.com"
        register = client.post(
            f"{api}/auth/register",
            json={"email": email, "password": "SmokeTest123!", "display_name": "Clips Smoke"},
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
                "title": "Clips smoke",
                "settings": SHORT_RANGE,
            },
        ).json()

        plan = client.post(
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
        ).json()
        chunk = plan["part_size_bytes"]
        for part in plan["parts"]:
            number = part["part_number"]
            body = data[(number - 1) * chunk : number * chunk]
            response = client.put(
                absolute_url(args.base_url, part["url"]), headers=headers, content=body
            )
            check(response.status_code == 200, f"PUT part {number}")

        asset = client.post(
            f"{api}/assets/upload/complete",
            headers=headers,
            json={"upload_id": plan["upload_id"]},
        )
        check(asset.status_code == 200, "POST /assets/upload/complete")
        asset_body = asset.json()

        started = client.post(
            f"{api}/projects/{project['id']}/repurpose/analyze",
            headers=headers,
            json={"asset_id": asset_body["id"], "language": "en"},
        )
        check(started.status_code == 202, "POST /projects/{id}/repurpose/analyze")
        print("Waiting for transcription and clip analysis...")
        jobs = wait_for_jobs(client, api, headers, workspace_id)

        check(len(jobs) == 2, f"two chained jobs created (got {len(jobs)})")
        check(
            {job["task_type"] for job in jobs} == {"media.transcribe", "clip.analyze"},
            "tasks are media.transcribe and clip.analyze",
        )
        failed = [job for job in jobs if job["status"] != "succeeded"]
        check(not failed, f"all jobs succeeded: {[j.get('error_code') for j in failed]}")

        clips_response = client.get(
            f"{api}/projects/{project['id']}/clip-candidates", headers=headers
        )
        check(clips_response.status_code == 200, "GET /projects/{id}/clip-candidates")
        clips = clips_response.json()
        check(bool(clips), f"candidates suggested: {len(clips)}")
        for clip in clips:
            print(
                f"  [{clip['start_ms']:>6}-{clip['end_ms']:>6}] score={clip['editorial_score']:>3} "
                f"{clip['clip_type']:<10} {clip['title'][:60]}"
            )

        first = clips[0]
        check(first["status"] == "proposed", "status proposed")
        check(first["prompt_version"] == "clip-analysis-v1", "prompt version recorded")
        check(bool(first["transcript_snapshot"]), "fragment text stored")
        check(bool(first["explanation"]), "score explanation present")
        # Живая модель не обязана попадать в диапазон байт-в-байт: сервис допускает
        # отклонение в 20%, поэтому smoke проверяет тот же допуск.
        lower = int(SHORT_RANGE["clip_length_min_ms"] * 0.8)
        upper = int(SHORT_RANGE["clip_length_max_ms"] * 1.2)
        check(
            lower <= first["duration_ms"] <= upper,
            f"duration {first['duration_ms']} ms within the tolerated range {lower}-{upper}",
        )

        accepted = client.patch(
            f"{api}/clip-candidates/{first['id']}",
            headers=headers,
            json={"status": "accepted", "title": "Accepted by smoke test"},
        )
        check(accepted.status_code == 200, "PATCH /clip-candidates/{id}")
        check(accepted.json()["status"] == "accepted", "status updated")
        check(accepted.json()["title"] == "Accepted by smoke test", "title updated")

        manual = client.post(
            f"{api}/projects/{project['id']}/clip-candidates",
            headers=headers,
            json={"start_ms": 1000, "end_ms": 4000, "title": "Manual cut"},
        )
        check(manual.status_code == 201, "POST /projects/{id}/clip-candidates (manual)")
        check(manual.json()["is_manual"] is True, "manual candidate flagged")

        rerun = client.post(
            f"{api}/projects/{project['id']}/clips/analyze",
            headers=headers,
            json={"instructions": "Only practical tips", "max_candidates": 3},
        )
        check(rerun.status_code == 202, "POST /projects/{id}/clips/analyze")
        wait_for_jobs(client, api, headers, workspace_id)
        after = client.get(
            f"{api}/projects/{project['id']}/clip-candidates", headers=headers
        ).json()
        check(
            any(clip["is_manual"] for clip in after),
            "manual candidate survives re-analysis",
        )

    print("\nClips smoke test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
