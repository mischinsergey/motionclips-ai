"""Потоковая отдача файлов с поддержкой Range (ТЗ §9, §15.5).

Плееру нужен произвольный доступ по времени: без `206 Partial Content` браузер не даёт
перематывать видео и каждый seek тянет файл целиком. Поэтому диапазоны разбираются явно,
а неподдерживаемый диапазон возвращает `416` с корректным `Content-Range`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

CHUNK_SIZE = 256 * 1024
_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


class InvalidRange(Exception):
    """Диапазон синтаксически корректен, но выходит за пределы файла."""


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """Разбирает `Range: bytes=…`. None означает «отдать файл целиком»."""
    if not header:
        return None
    match = _RANGE_RE.match(header.strip())
    if not match:
        return None

    raw_start, raw_end = match.group(1), match.group(2)
    if raw_start == "" and raw_end == "":
        return None

    if raw_start == "":
        # bytes=-500 — последние 500 байт.
        suffix = int(raw_end)
        if suffix <= 0:
            raise InvalidRange()
        start = max(0, size - suffix)
        end = size - 1
    else:
        start = int(raw_start)
        end = int(raw_end) if raw_end else size - 1

    if start >= size or start > end:
        raise InvalidRange()
    return start, min(end, size - 1)


def iter_file_range(path: Path, start: int, end: int) -> Iterator[bytes]:
    """Читает [start, end] включительно порциями, не поднимая весь файл в память."""
    remaining = end - start + 1
    with path.open("rb") as handle:
        handle.seek(start)
        while remaining > 0:
            chunk = handle.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def iter_stream(readable, size: int) -> Iterator[bytes]:
    """Обёртка для драйверов без локального пути (например, S3)."""
    remaining = size
    while remaining > 0:
        chunk = readable.read(min(CHUNK_SIZE, remaining))
        if not chunk:
            break
        remaining -= len(chunk)
        yield chunk


def content_headers(size: int, mime_type: str, *, accept_ranges: bool = True) -> dict[str, str]:
    headers = {
        "Content-Type": mime_type or "application/octet-stream",
        "Cache-Control": "private, max-age=60",
    }
    if accept_ranges:
        headers["Accept-Ranges"] = "bytes"
    return headers


def range_headers(start: int, end: int, size: int) -> dict[str, str]:
    return {
        "Content-Range": f"bytes {start}-{end}/{size}",
        "Content-Length": str(end - start + 1),
    }
