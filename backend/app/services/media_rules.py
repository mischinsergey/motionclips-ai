"""Правила валидации пользовательских ресурсов (ТЗ §4.4, §5.1).

Один модуль на все проверки: MIME, размер, безопасное имя, лимиты. Здесь же
сопоставление MIME → расширение, чтобы имя объекта в хранилище не зависело
от пользовательской строки.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass

from app.core.config import settings
from app.db.models.media import (
    ASSET_AUDIO,
    ASSET_IMAGE,
    ASSET_LOGO,
    ASSET_OUTPUT,
    ASSET_SOURCE_VIDEO,
)

ALLOWED_MIME: dict[str, set[str]] = {
    ASSET_SOURCE_VIDEO: {"video/mp4", "video/quicktime", "video/webm"},
    ASSET_AUDIO: {
        "audio/mpeg",
        "audio/wav",
        "audio/x-wav",
        "audio/wave",
        "audio/mp4",
        "audio/x-m4a",
        "audio/aac",
    },
    ASSET_IMAGE: {"image/jpeg", "image/png", "image/webp"},
    ASSET_LOGO: {"image/svg+xml", "image/png", "image/webp"},
    "font": {"font/ttf", "font/otf", "font/woff", "font/woff2", "application/font-woff"},
    "output": {"video/mp4"},
}

EXTENSION_BY_MIME: dict[str, str] = {
    "video/mp4": "mp4",
    "video/quicktime": "mov",
    "video/webm": "webm",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/aac": "aac",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/svg+xml": "svg",
    "font/ttf": "ttf",
    "font/otf": "otf",
    "font/woff": "woff",
    "font/woff2": "woff2",
    "application/font-woff": "woff",
}

_SAFE_PATTERN = re.compile(r"[^\w.\- ]+", re.UNICODE)
_DOTS = re.compile(r"\.{2,}")


class ValidationFailure(Exception):
    """Нарушение правила валидации: код для API + безопасное сообщение."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class UploadPlan:
    part_size_bytes: int
    total_parts: int


def is_supported_mime(asset_type: str, mime_type: str) -> bool:
    return mime_type.lower().split(";")[0].strip() in ALLOWED_MIME.get(asset_type, set())


def normalize_mime(mime_type: str) -> str:
    return mime_type.lower().split(";")[0].strip()


def sanitize_filename(filename: str) -> str:
    """Убирает пути, управляющие символы и опасные последовательности.

    Результат используется только для отображения и как хвост ключа объекта;
    путь в хранилище всё равно строится сервером.
    """
    base = filename.replace("\\", "/").split("/")[-1].strip()
    base = unicodedata.normalize("NFKC", base)
    base = "".join(char for char in base if char.isprintable())
    base = _SAFE_PATTERN.sub("_", base)
    base = _DOTS.sub(".", base).strip(" .")
    if not base:
        base = "file"
    return base[:120]


def extension_for(mime_type: str, filename: str = "") -> str:
    normalized = normalize_mime(mime_type)
    if normalized in EXTENSION_BY_MIME:
        return EXTENSION_BY_MIME[normalized]
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix.isalnum() and len(suffix) <= 5:
        return suffix
    return "bin"


def plan_upload(size_bytes: int) -> UploadPlan:
    part_size = settings.upload_part_size_bytes
    total_parts = max(1, math.ceil(size_bytes / part_size))
    if total_parts > settings.upload_max_parts:
        raise ValidationFailure(
            "upload_too_many_parts",
            "This file needs more upload parts than we support. Please use a smaller file.",
        )
    return UploadPlan(part_size_bytes=part_size, total_parts=total_parts)


def validate_new_asset(asset_type: str, mime_type: str, size_bytes: int) -> None:
    if not is_supported_mime(asset_type, mime_type):
        allowed = ", ".join(sorted(ALLOWED_MIME.get(asset_type, set())))
        raise ValidationFailure(
            "unsupported_mime_type",
            f"This file type is not supported for {asset_type}. Allowed: {allowed}.",
        )
    if size_bytes > settings.max_upload_bytes:
        raise ValidationFailure(
            "file_too_large",
            f"The file is larger than the {settings.upload_max_size_mb} MB limit.",
        )
    if size_bytes <= 0:
        raise ValidationFailure("empty_file", "The file is empty.")


def media_warnings(
    *, height: int | None, duration_ms: int | None, asset_type: str
) -> list[dict[str, object]]:
    warnings: list[dict[str, object]] = []
    if asset_type == ASSET_SOURCE_VIDEO and height and height < settings.upload_min_height_warn:
        warnings.append(
            {
                "code": "low_resolution",
                "message": (
                    f"Resolution {height}p is below the recommended "
                    f"{settings.upload_min_height_warn}p. Cropping quality may suffer."
                ),
            }
        )
    limit_ms = settings.upload_max_duration_minutes * 60 * 1000
    if duration_ms and duration_ms > limit_ms:
        warnings.append(
            {
                "code": "long_duration",
                "message": (
                    f"Duration exceeds the {settings.upload_max_duration_minutes} minute limit."
                ),
            }
        )
    return warnings


def check_media(asset_type: str, info) -> tuple[str, str] | None:
    """Решает, пригоден ли файл к обработке. Одна проверка для загрузки и для worker.

    Возвращает (код, безопасное сообщение) или None, если файл годен.
    """
    limit_ms = settings.upload_max_duration_minutes * 60 * 1000

    if asset_type in {ASSET_SOURCE_VIDEO, ASSET_OUTPUT} and not info.has_video:
        return ("not_a_video", "This file has no video track. Please upload a video file.")
    if asset_type in {ASSET_SOURCE_VIDEO, ASSET_AUDIO} and not info.has_audio:
        return (
            "no_audio_stream",
            "This file has no audio track. We need audio to transcribe and find clips.",
        )
    if info.duration_ms is None:
        return ("duration_unknown", "We could not read this file's duration.")
    if info.duration_ms <= 0:
        return ("empty_media", "This file has no playable content.")
    if info.duration_ms > limit_ms:
        return (
            "duration_exceeded",
            f"The file is longer than the {settings.upload_max_duration_minutes} minute limit.",
        )
    return None
