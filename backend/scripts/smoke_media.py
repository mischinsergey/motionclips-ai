"""Сквозная проверка загрузки реального медиафайла через API.

Генерирует короткое видео с аудиодорожкой настоящим FFmpeg, загружает его частями
через HTTP и проверяет, что сервер вернул корректные метаданные из FFprobe.

Использование:
    python scripts/smoke_media.py --base-url http://127.0.0.1:8011

Требует установленный FFmpeg; при его отсутствии скрипт завершается с кодом 2.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import httpx


def find_binary(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    if not local_appdata:
        return None
    packages = Path(local_appdata) / "Microsoft" / "WinGet" / "Packages"
    if not packages.is_dir():
        return None
    executable = f"{name}.exe" if os.name == "nt" else name
    return next((str(path) for path in packages.rglob(executable)), None)


def absolute_url(base: str, url: str) -> str:
    # API отдаёт относительный путь для локального драйвера и полный presigned URL для S3.
    if url.startswith(("http://", "https://")):
        return url
    return base.rstrip("/") + url


def check(condition: bool, message: str) -> None:
    print(f"[{'OK  ' if condition else 'FAIL'}] {message}")
    if not condition:
        raise SystemExit(1)


def make_sample_video(ffmpeg: str, target: Path, seconds: int = 3) -> Path:
    command = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=1280x720:rate=30",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=44100",
        "-t",
        str(seconds),
        "-b:v",
        "4M",
        "-minrate",
        "4M",
        "-maxrate",
        "4M",
        "-bufsize",
        "8M",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(target),
    ]
    subprocess.run(command, check=True, capture_output=True)  # noqa: S603
    return target


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--seconds", type=int, default=3, help="Length of the generated sample video"
    )
    args = parser.parse_args()

    ffmpeg = find_binary("ffmpeg")
    if not ffmpeg:
        print("FFmpeg not found; skipping media smoke test.")
        return 2

    api = f"{args.base_url.rstrip('/')}/api/v1"
    workdir = Path(tempfile.mkdtemp(prefix="motionclips-media-"))
    video = make_sample_video(ffmpeg, workdir / "sample.mp4", seconds=args.seconds)
    size = video.stat().st_size
    print(f"Sample video: {video} ({size} bytes)")

    with httpx.Client(timeout=120.0) as client:
        email = f"media-{uuid.uuid4().hex[:10]}@example.com"
        register = client.post(
            f"{api}/auth/register",
            json={"email": email, "password": "SmokeTest123!", "display_name": "Media Smoke"},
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
                "size_bytes": size,
            },
        )
        check(initiated.status_code == 201, "POST /assets/upload/initiate")
        plan = initiated.json()
        print(f"Upload mode: {plan['upload_mode']}, parts: {plan['total_parts']}")

        data = video.read_bytes()
        chunk = plan["part_size_bytes"]
        for part in plan["parts"]:
            number = part["part_number"]
            body = data[(number - 1) * chunk : number * chunk]
            uploaded = client.put(
                absolute_url(args.base_url, part["url"]), headers=headers, content=body
            )
            check(uploaded.status_code == 200, f"PUT part {number} ({len(body)} bytes)")

        completed = client.post(
            f"{api}/assets/upload/complete",
            headers=headers,
            json={"upload_id": plan["upload_id"]},
        )
        check(completed.status_code == 200, "POST /assets/upload/complete")
        asset = completed.json()
        print(
            "Asset:",
            {
                key: asset[key]
                for key in ("status", "duration_ms", "width", "height", "fps", "audio_streams")
            },
        )
        check(asset["status"] == "ready", "asset status is ready")
        check(asset["width"] == 1280 and asset["height"] == 720, "resolution from FFprobe")
        check(asset["audio_streams"] == 1, "audio track detected")
        expected_ms = args.seconds * 1000
        check(
            asset["duration_ms"] is not None and abs(asset["duration_ms"] - expected_ms) <= 1000,
            f"duration from FFprobe matches the source (got {asset['duration_ms']} ms, "
            f"expected ~{expected_ms} ms)",
        )

        listed = client.get(f"{api}/assets", params={"workspace_id": workspace_id}, headers=headers)
        check(listed.status_code == 200 and len(listed.json()) == 1, "GET /assets")

        deleted = client.delete(f"{api}/assets/{asset['id']}", headers=headers)
        check(deleted.status_code == 204, "DELETE /assets/{id}")

    shutil.rmtree(workdir, ignore_errors=True)
    print("\nMedia smoke test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
