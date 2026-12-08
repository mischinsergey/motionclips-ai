"""Локальное хранилище для разработки и тестов.

Раскладка:
    <root>/<storage_key>                    итоговые объекты
    <root>/.uploads/<upload_key>/<part>     временные части

Все имена объектов приходят от сервера, но драйвер всё равно проверяет, что итоговый
путь лежит внутри корня: это последняя линия защиты от path traversal.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import BinaryIO

from app.adapters.storage.base import StorageError

CHUNK = 1024 * 1024


class LocalStorage:
    name = "local"
    supports_direct_upload = False

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.uploads_root = (self.root / ".uploads").resolve()
        self.uploads_root.mkdir(parents=True, exist_ok=True)

    # --- безопасные пути -------------------------------------------------
    def _resolve(self, key: str) -> Path:
        if not key or key.startswith(("/", "\\")) or ".." in Path(key).parts:
            raise StorageError("invalid_key", "Invalid storage key.")
        candidate = (self.root / key).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise StorageError("invalid_key", "Invalid storage key.")
        return candidate

    def _upload_dir(self, upload_key: str) -> Path:
        if not upload_key or ".." in Path(upload_key).parts:
            raise StorageError("invalid_key", "Invalid upload key.")
        directory = (self.uploads_root / upload_key).resolve()
        if self.uploads_root not in directory.parents:
            raise StorageError("invalid_key", "Invalid upload key.")
        return directory

    # --- контракт --------------------------------------------------------
    def write_part(self, upload_key: str, part_number: int, stream: BinaryIO) -> tuple[int, str]:
        directory = self._upload_dir(upload_key)
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{part_number:05d}.part"
        digest = hashlib.sha256()
        written = 0
        temporary = target.with_suffix(".tmp")
        with temporary.open("wb") as handle:
            while True:
                chunk = stream.read(CHUNK)
                if not chunk:
                    break
                digest.update(chunk)
                written += len(chunk)
                handle.write(chunk)
        temporary.replace(target)
        return written, digest.hexdigest()

    def has_part(self, upload_key: str, part_number: int) -> bool:
        return (self._upload_dir(upload_key) / f"{part_number:05d}.part").is_file()

    def assemble(self, upload_key: str, part_numbers: list[int], destination_key: str) -> int:
        directory = self._upload_dir(upload_key)
        target = self._resolve(destination_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        total = 0
        temporary = target.with_suffix(target.suffix + ".assembling")
        with temporary.open("wb") as out:
            for part_number in sorted(part_numbers):
                part_path = directory / f"{part_number:05d}.part"
                if not part_path.is_file():
                    raise StorageError("missing_part", f"Upload part {part_number} is missing.")
                with part_path.open("rb") as source:
                    shutil.copyfileobj(source, out, CHUNK)
                total += part_path.stat().st_size
        temporary.replace(target)
        return total

    def discard_upload(self, upload_key: str) -> None:
        directory = self._upload_dir(upload_key)
        shutil.rmtree(directory, ignore_errors=True)

    def exists(self, key: str) -> bool:
        return self._resolve(key).is_file()

    def size(self, key: str) -> int:
        path = self._resolve(key)
        if not path.is_file():
            raise StorageError("not_found", "Object not found in storage.")
        return path.stat().st_size

    def put_file(self, source: Path, key: str) -> int:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".uploading")
        shutil.copyfile(source, temporary)
        temporary.replace(target)
        return target.stat().st_size

    def delete(self, key: str) -> None:
        self._resolve(key).unlink(missing_ok=True)

    def open_read(self, key: str) -> BinaryIO:
        path = self._resolve(key)
        if not path.is_file():
            raise StorageError("not_found", "Object not found in storage.")
        return path.open("rb")

    def local_path(self, key: str) -> Path:
        path = self._resolve(key)
        if not path.is_file():
            raise StorageError("not_found", "Object not found in storage.")
        return path

    def presigned_put_url(self, key: str, expires_in: int) -> str | None:
        # Локальный драйвер не выдаёт внешних ссылок: части принимает сам API.
        return None
