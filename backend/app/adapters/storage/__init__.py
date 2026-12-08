"""Выбор драйвера хранилища по конфигурации (ТЗ §10.1)."""

from __future__ import annotations

from functools import lru_cache

from app.adapters.storage.base import Storage, StorageError
from app.adapters.storage.local import LocalStorage
from app.adapters.storage.s3 import S3Storage
from app.core.config import settings


@lru_cache
def get_storage() -> Storage:
    if settings.storage_backend == "s3":
        return S3Storage(
            settings.storage_s3_bucket,
            endpoint_url=settings.storage_s3_endpoint_url,
            region=settings.storage_s3_region,
            access_key_id=settings.storage_s3_access_key_id,
            secret_access_key=settings.storage_s3_secret_access_key,
        )  # type: ignore[return-value]
    return LocalStorage(settings.storage_root)  # type: ignore[return-value]


def reset_storage_cache() -> None:
    get_storage.cache_clear()


__all__ = ["Storage", "StorageError", "get_storage", "reset_storage_cache"]
