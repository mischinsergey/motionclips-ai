"""S3-совместимое хранилище (Cloudflare R2, AWS S3, MinIO).

Рассчитано на прямую загрузку по короткоживущей подписанной ссылке (ТЗ §5.1, §15.5).
Серверная сборка из частей для S3 не реализуется: там используется нативный multipart
на стороне клиента при интеграции реального бакета.

boto3 импортируется лениво: без установленного SDK и настроенных ключей приложение
работает на локальном драйвере и не падает при импорте.
"""

from __future__ import annotations

from pathlib import Path
from typing import BinaryIO

from app.adapters.storage.base import StorageError

DIRECT_UPLOAD_MAX_BYTES = 5 * 1024 * 1024 * 1024  # предел одного PUT в S3


class S3Storage:
    name = "s3"
    supports_direct_upload = True

    def __init__(
        self,
        bucket: str,
        *,
        endpoint_url: str = "",
        region: str = "auto",
        access_key_id: str = "",
        secret_access_key: str = "",
    ) -> None:
        if not bucket:
            raise StorageError("storage_not_configured", "STORAGE_S3_BUCKET is not configured.")
        self.bucket = bucket
        self.endpoint_url = endpoint_url or None
        self.region = region
        self._access_key_id = access_key_id
        self._secret_access_key = secret_access_key
        self._client = None

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            import boto3
        except ImportError as exc:  # pragma: no cover - зависит от окружения
            raise StorageError(
                "storage_unavailable",
                "S3 storage requires the boto3 package. Install it to enable S3.",
            ) from exc
        self._client = boto3.client(
            "s3",
            endpoint_url=self.endpoint_url,
            region_name=self.region,
            aws_access_key_id=self._access_key_id or None,
            aws_secret_access_key=self._secret_access_key or None,
        )
        return self._client

    # --- прямая загрузка --------------------------------------------------
    def presigned_put_url(self, key: str, expires_in: int) -> str | None:
        client = self._get_client()
        return client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    def presigned_get_url(self, key: str, expires_in: int) -> str | None:
        client = self._get_client()
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    # --- серверная сборка не поддерживается -------------------------------
    def write_part(self, upload_key: str, part_number: int, stream: BinaryIO) -> tuple[int, str]:
        raise StorageError(
            "storage_unsupported",
            "S3 driver does not accept proxied parts; use the presigned upload URL.",
        )

    def has_part(self, upload_key: str, part_number: int) -> bool:
        return False

    def assemble(self, upload_key: str, part_numbers: list[int], destination_key: str) -> int:
        raise StorageError(
            "storage_unsupported",
            "S3 driver does not assemble proxied parts; use the presigned upload URL.",
        )

    def discard_upload(self, upload_key: str) -> None:
        return None

    # --- чтение и удаление -----------------------------------------------
    def exists(self, key: str) -> bool:
        client = self._get_client()
        try:
            client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:  # noqa: BLE001 - SDK-специфичные коды ошибок
            return False

    def size(self, key: str) -> int:
        client = self._get_client()
        head = client.head_object(Bucket=self.bucket, Key=key)
        return int(head.get("ContentLength", 0))

    def put_file(self, source: Path, key: str) -> int:
        client = self._get_client()
        client.upload_file(str(source), self.bucket, key)
        return source.stat().st_size

    def delete(self, key: str) -> None:
        self._get_client().delete_object(Bucket=self.bucket, Key=key)

    def open_read(self, key: str) -> BinaryIO:
        client = self._get_client()
        return client.get_object(Bucket=self.bucket, Key=key)["Body"]

    def local_path(self, key: str) -> Path:
        raise StorageError("storage_unsupported", "S3 objects have no local filesystem path.")
