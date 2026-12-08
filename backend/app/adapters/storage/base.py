"""Интерфейс объектного хранилища.

Реализации: локальный диск (разработка) и S3-совместимое хранилище (R2/S3).
Ключи объектов всегда формируются сервером и не содержат пользовательских путей
(ТЗ §15.5: защита от path traversal и небезопасных media filenames).
"""

from __future__ import annotations

from pathlib import Path
from typing import BinaryIO, Protocol, runtime_checkable


class StorageError(Exception):
    """Ошибка хранилища с кодом, пригодным для журнала и для пользователя."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@runtime_checkable
class Storage(Protocol):
    """Минимальный контракт хранилища для загрузки, выдачи и удаления файлов."""

    name: str
    #: Поддерживает ли драйвер прямую загрузку по подписанной ссылке (ТЗ §5.1).
    supports_direct_upload: bool

    def write_part(self, upload_key: str, part_number: int, stream: BinaryIO) -> tuple[int, str]:
        """Сохраняет одну часть загрузки. Возвращает (размер, etag). Идемпотентно."""
        ...

    def has_part(self, upload_key: str, part_number: int) -> bool: ...

    def assemble(self, upload_key: str, part_numbers: list[int], destination_key: str) -> int:
        """Склеивает части в итоговый объект. Возвращает размер в байтах."""
        ...

    def discard_upload(self, upload_key: str) -> None:
        """Удаляет временные части (после успеха или при отмене)."""
        ...

    def exists(self, key: str) -> bool: ...

    def size(self, key: str) -> int: ...

    def put_file(self, source: Path, key: str) -> int:
        """Загружает готовый файл (например, результат рендера). Возвращает размер."""
        ...

    def delete(self, key: str) -> None: ...

    def open_read(self, key: str) -> BinaryIO: ...

    def local_path(self, key: str) -> Path:
        """Путь на диске, если провайдер локальный. Иначе StorageError."""
        ...

    def presigned_put_url(self, key: str, expires_in: int) -> str | None:
        """Прямая ссылка на загрузку, если провайдер это поддерживает."""
        ...
