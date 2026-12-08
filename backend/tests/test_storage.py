"""Локальное хранилище: контракт, сборка частей и защита от path traversal."""

from __future__ import annotations

import io

import pytest

from app.adapters.storage.base import StorageError
from app.adapters.storage.local import LocalStorage
from app.adapters.storage.s3 import S3Storage


@pytest.fixture
def storage(tmp_path):
    return LocalStorage(tmp_path / "storage")


def test_write_assemble_read_delete(storage):
    first = storage.write_part("up_1", 1, io.BytesIO(b"hello "))
    second = storage.write_part("up_1", 2, io.BytesIO(b"world"))

    assert first[0] == 6 and second[0] == 5
    assert len(first[1]) == 64  # sha256 hex

    size = storage.assemble("up_1", [1, 2], "ws/source_video/a/clip.mp4")
    assert size == 11
    assert storage.exists("ws/source_video/a/clip.mp4")
    assert storage.size("ws/source_video/a/clip.mp4") == 11
    with storage.open_read("ws/source_video/a/clip.mp4") as handle:
        assert handle.read() == b"hello world"

    storage.discard_upload("up_1")
    assert not storage.has_part("up_1", 1)

    storage.delete("ws/source_video/a/clip.mp4")
    assert not storage.exists("ws/source_video/a/clip.mp4")


def test_assemble_requires_all_parts(storage):
    storage.write_part("up_2", 1, io.BytesIO(b"only"))
    with pytest.raises(StorageError) as error:
        storage.assemble("up_2", [1, 2], "ws/x.mp4")
    assert error.value.code == "missing_part"


@pytest.mark.parametrize(
    "key",
    ["../escape.mp4", "..\\escape.mp4", "/absolute.mp4", "a/../../b.mp4", ""],
)
def test_traversal_keys_are_refused(storage, key):
    with pytest.raises(StorageError) as error:
        storage.delete(key)
    assert error.value.code == "invalid_key"


def test_missing_object_reports_not_found(storage):
    with pytest.raises(StorageError) as error:
        storage.size("ws/none.mp4")
    assert error.value.code == "not_found"


def test_local_driver_has_no_direct_upload(storage):
    assert storage.supports_direct_upload is False
    assert storage.presigned_put_url("ws/a.mp4", 60) is None


def test_s3_driver_requires_bucket():
    with pytest.raises(StorageError) as error:
        S3Storage("")
    assert error.value.code == "storage_not_configured"


def test_s3_driver_refuses_proxied_parts():
    driver = S3Storage("bucket", region="auto")
    with pytest.raises(StorageError) as error:
        driver.write_part("up", 1, io.BytesIO(b"x"))
    assert error.value.code == "storage_unsupported"
    assert driver.supports_direct_upload is True
