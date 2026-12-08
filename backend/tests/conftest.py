"""Общие фикстуры тестов.

Окружение задаётся до импорта приложения, поэтому настройки читают уже
тестовые значения (SQLite во временном каталоге, дешёвый bcrypt, mock-провайдеры).
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

import pytest

TMP_DIR = Path(tempfile.mkdtemp(prefix="motionclips-test-"))


def find_binary(name: str) -> str | None:
    """Ищет утилиту в PATH, затем в пакетах winget (Windows ставит их вне PATH процесса)."""
    import shutil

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
    for candidate in packages.rglob(executable):
        return str(candidate)
    return None


os.environ.update(
    {
        "APP_ENV": "test",
        "APP_DEBUG": "false",
        "APP_SECRET_KEY": "test-secret-key-not-for-production-0123456789",
        "DATABASE_URL": f"sqlite+pysqlite:///{(TMP_DIR / 'test.db').as_posix()}",
        "DATABASE_ECHO": "false",
        "AUTH_BCRYPT_ROUNDS": "4",
        "AUTH_EMAIL_CONFIRMATION_REQUIRED": "false",
        "STORAGE_LOCAL_ROOT": (TMP_DIR / "storage").as_posix(),
        "PROVIDER_LIVE_MODE": "false",
        # Тесты никогда не обращаются к платным провайдерам: LLM подменён заглушкой,
        # даже если в backend/.env указан реальный ключ.
        "LLM_PROVIDER": "mock",
        # Детерминированная проба и маленькие лимиты: тесты не зависят от FFmpeg и сети.
        "MEDIA_PROBE_PROVIDER": "mock",
        # Транскрипция в тестах — на заглушке; реальный Whisper проверяется отдельными тестами.
        "STT_PROVIDER": "mock",
        "STT_SUPPORTED_LANGUAGES": "en,ru",
        "UPLOAD_PART_SIZE_MB": "1",
        "UPLOAD_MAX_SIZE_MB": "3",
        "UPLOAD_MAX_DURATION_MINUTES": "60",
        "FFMPEG_BINARY": find_binary("ffmpeg") or "ffmpeg",
        "FFPROBE_BINARY": find_binary("ffprobe") or "ffprobe",
        # Очередь: без пауз, чтобы тесты worker были быстрыми и детерминированными.
        "QUEUE_BACKEND": "database",
        "JOB_RETRY_BACKOFF_SECONDS": "0",
        "JOB_POLL_SECONDS": "0.01",
        "JOB_MAX_ATTEMPTS": "3",
    }
)

from fastapi.testclient import TestClient  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema() -> None:
    import app.db.models  # noqa: F401  (регистрирует таблицы)

    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def _clean_tables():
    """Каждый тест начинается с пустой БД."""
    yield
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def register_user(
    client: TestClient,
    email: str = "creator@example.com",
    password: str = "Sup3rSecret!",
    display_name: str = "Creator",
) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture(scope="session")
def sample_video_bytes() -> bytes:
    """Короткое настоящее видео с аудиодорожкой.

    Нужно там, где FFmpeg действительно работает с файлом (транскрипция). Если FFmpeg
    нет, тесты честно пропускаются, а не подменяют поведение заглушкой.
    """
    ffmpeg = find_binary("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg is required for media pipeline tests")
    target = TMP_DIR / "sample-speech.mp4"
    if not target.is_file():
        subprocess.run(  # noqa: S603 - фиксированный список аргументов
            [
                ffmpeg,
                "-y",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=320x240:rate=30",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:sample_rate=44100",
                "-t",
                "3",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                str(target),
            ],
            check=True,
            capture_output=True,
        )
    return target.read_bytes()


PART_SIZE_BYTES = 1024 * 1024


def initiate_upload(
    client: TestClient,
    headers: dict[str, str],
    workspace_id: str,
    *,
    filename: str = "podcast.mp4",
    mime_type: str = "video/mp4",
    size_bytes: int = PART_SIZE_BYTES,
    asset_type: str = "source_video",
    project_id: str | None = None,
):
    return client.post(
        "/api/v1/assets/upload/initiate",
        headers=headers,
        json={
            "workspace_id": workspace_id,
            "project_id": project_id,
            "asset_type": asset_type,
            "filename": filename,
            "mime_type": mime_type,
            "size_bytes": size_bytes,
        },
    )


def upload_asset(
    client: TestClient,
    headers: dict[str, str],
    workspace_id: str,
    *,
    filename: str = "podcast.mp4",
    mime_type: str = "video/mp4",
    data: bytes | None = None,
    asset_type: str = "source_video",
    project_id: str | None = None,
    complete: bool = True,
):
    """Полный цикл загрузки: initiate -> parts -> complete. Возвращает ответ complete."""
    if data is None:
        data = b"x" * PART_SIZE_BYTES
    initiated = initiate_upload(
        client,
        headers,
        workspace_id,
        filename=filename,
        mime_type=mime_type,
        size_bytes=len(data),
        asset_type=asset_type,
        project_id=project_id,
    )
    assert initiated.status_code == 201, initiated.text
    payload = initiated.json()

    chunk = payload["part_size_bytes"]
    for part in payload["parts"]:
        number = part["part_number"]
        body = data[(number - 1) * chunk : number * chunk]
        response = client.put(part["url"], headers=headers, content=body)
        assert response.status_code == 200, response.text

    if not complete:
        return payload
    return client.post(
        "/api/v1/assets/upload/complete",
        headers=headers,
        json={"upload_id": payload["upload_id"]},
    )


def drain_jobs(limit: int = 30) -> int:
    """Выполняет все готовые задания. Нужен, когда тест проверяет цепочку задач."""
    from app.worker.runner import run_once

    processed = 0
    while processed < limit and run_once():
        processed += 1
    return processed
