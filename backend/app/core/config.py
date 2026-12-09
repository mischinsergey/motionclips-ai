"""Конфигурация приложения.

Все значения читаются из переменных окружения (или ``backend/.env``).
Секреты никогда не хранятся в исходном коде — см. ТЗ §15.5 и §24.
Открытые вопросы ТЗ §25 закрыты здесь и в ``docs/DECISIONS.md``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent

DEFAULT_SECRET = "dev-insecure-secret-key-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Приложение ---
    app_name: str = "MotionClips AI"
    app_version: str = "0.1.0"
    app_env: Literal["dev", "test", "staging", "prod"] = "dev"
    app_debug: bool = False
    app_secret_key: str = DEFAULT_SECRET
    app_cors_origins: str = "http://localhost:3000"
    api_v1_prefix: str = "/api/v1"

    # --- База данных ---
    database_url: str = "sqlite+pysqlite:///./var/dev.db"
    database_echo: bool = False

    # --- Аутентификация ---
    auth_access_token_ttl_minutes: int = 30
    auth_refresh_token_ttl_days: int = 14
    auth_bcrypt_rounds: int = 12
    auth_email_confirmation_required: bool = False

    # --- Лимиты загрузки (ADR-001) ---
    upload_max_duration_minutes: int = 60
    upload_max_size_mb: int = 1024
    upload_min_height_warn: int = 720

    # --- Медиа и загрузка (этап 2) ---
    upload_part_size_mb: int = 8
    upload_max_parts: int = 512
    upload_session_ttl_minutes: int = 60
    storage_presign_ttl_seconds: int = 900
    # Срок жизни ссылки на содержимое медиа для плеера (ТЗ §15.5).
    asset_access_ttl_seconds: int = 900
    media_probe_provider: Literal["auto", "ffprobe", "mock"] = "auto"
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"

    # --- Хранилище (ADR-009) ---
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_root: str = "./var/storage"
    storage_s3_bucket: str = ""
    storage_s3_endpoint_url: str = ""
    storage_s3_region: str = "auto"
    storage_s3_access_key_id: str = ""
    storage_s3_secret_access_key: str = ""

    # --- Очередь (ADR-009, ADR-012) ---
    queue_backend: Literal["database", "redis"] = "database"
    redis_url: str = "redis://localhost:6379/0"
    job_max_attempts: int = 3
    job_retry_backoff_seconds: int = 15
    job_poll_seconds: float = 0.5
    job_lock_timeout_minutes: int = 30

    # --- Рендер (Stage 8) ---
    preview_height: int = 960
    preview_crf: int = 28
    preview_max_duration_seconds: int = 300
    # Финальный экспорт: 1080x1920 по ТЗ §9.1, качество выше превью.
    export_height: int = 1920
    export_crf: int = 20
    export_encoder_preset: str = "medium"
    export_max_duration_seconds: int = 300
    # Шаг ключевых кадров для плавного панорамирования и частота сэмплирования лиц.
    preview_keyframe_ms: int = 1000
    reframe_face_sample_ms: int = 500
    reframe_smoothing_window: int = 5

    # --- Провайдеры AI (ADR-004) ---
    llm_provider: str = "mock"
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_timeout_seconds: float = 90.0
    llm_max_output_tokens: int = 4000
    # mock | faster_whisper (локальная модель, без внешних ключей и оплаты)
    stt_provider: str = "mock"
    stt_model_size: str = "tiny"
    stt_device: str = "cpu"
    stt_compute_type: str = "int8"
    stt_model_path: str = ""
    stt_supported_languages: str = "en,ru"
    tts_provider: str = "mock"
    render_provider: str = "ffmpeg"
    provider_live_mode: bool = False
    provider_max_cost_usd_per_job: float = 0.50
    render_max_parallel_jobs: int = 2

    # --- Сроки хранения (ADR-005) ---
    retention_original_days: int = 30
    retention_export_days: int = 90
    retention_preview_days: int = 7

    # --- Биллинг (ADR-006) ---
    billing_provider: str = "none"
    # Путь к node для рендера графики Remotion; пусто — искать в PATH.
    node_binary: str = ""
    usage_reserve_mode: Literal["strict", "soft"] = "strict"
    # Стартовый баланс нового рабочего пространства (ТЗ §16.1: без unlimited-планов).
    credits_default_balance: int = 1000

    # --- Импорт карточки товара (ADR-007) ---
    product_url_import_enabled: bool = False

    # ------------------------------------------------------------------
    @field_validator("app_secret_key")
    @classmethod
    def _reject_default_secret_outside_dev(cls, value: str, info) -> str:
        env = (info.data or {}).get("app_env", "dev")
        if env in {"staging", "prod"} and value == DEFAULT_SECRET:
            raise ValueError("APP_SECRET_KEY must be set to a unique value outside dev/test")
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.app_cors_origins.split(",") if origin.strip()]

    @property
    def resolved_database_url(self) -> str:
        """Абсолютный путь для SQLite, чтобы запуск не зависел от текущего каталога."""
        return _absolutize_sqlite(self.database_url, BACKEND_DIR)

    @property
    def storage_root(self) -> Path:
        return _absolutize_path(self.storage_local_root, BACKEND_DIR)

    @property
    def max_upload_bytes(self) -> int:
        return self.upload_max_size_mb * 1024 * 1024

    @property
    def upload_part_size_bytes(self) -> int:
        return self.upload_part_size_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.app_env in {"staging", "prod"}


def _absolutize_sqlite(url: str, base: Path) -> str:
    prefix = "sqlite+pysqlite:///"
    if not url.startswith(prefix):
        return url
    raw_path = url[len(prefix) :]
    if raw_path in {"", ":memory:"}:
        return url
    path = Path(raw_path)
    if path.is_absolute():
        return url
    return f"{prefix}{(base / path).as_posix()}"


def _absolutize_path(raw: str, base: Path) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else (base / path).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
