"""Правила валидации ресурсов: MIME, безопасные имена, план частей."""

from __future__ import annotations

import pytest

from app.services.media_rules import (
    ValidationFailure,
    extension_for,
    is_supported_mime,
    media_warnings,
    normalize_mime,
    plan_upload,
    sanitize_filename,
    validate_new_asset,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Windows\\system32\\evil.mp4", "evil.mp4"),
        ("my podcast #1.mp4", "my podcast _1.mp4"),
        ("....//..//x.mp4", "x.mp4"),
        ("файл с пробелом.mp4", "файл с пробелом.mp4"),
        ("", "file"),
        ("   ", "file"),
        ("a\x00b.mp4", "ab.mp4"),
    ],
)
def test_sanitize_filename_removes_paths_and_control_chars(raw, expected):
    assert sanitize_filename(raw) == expected


def test_sanitize_filename_keeps_cyrillic_readable():
    # ТЗ §15.6: корректная работа кириллицы.
    result = sanitize_filename("Подкаст — выпуск 1.mp4")
    assert "Подкаст" in result
    assert "/" not in result and "\\" not in result


def test_sanitize_filename_is_length_bounded():
    assert len(sanitize_filename("a" * 500 + ".mp4")) <= 120


@pytest.mark.parametrize(
    "mime,asset_type,allowed",
    [
        ("video/mp4", "source_video", True),
        ("video/mp4; codecs=avc1", "source_video", True),
        ("VIDEO/MP4", "source_video", True),
        ("video/x-matroska", "source_video", False),
        ("text/plain", "source_video", False),
        ("image/png", "logo", True),
        ("image/svg+xml", "logo", True),
        ("image/jpeg", "logo", False),
        ("audio/mpeg", "audio", True),
    ],
)
def test_mime_support_matrix(mime, asset_type, allowed):
    assert is_supported_mime(asset_type, mime) is allowed


def test_normalize_mime_strips_parameters():
    assert normalize_mime("Video/MP4; codecs=avc1") == "video/mp4"


def test_extension_comes_from_mime_not_from_filename():
    # Расширение не должно браться из пользовательской строки, если MIME известен.
    assert extension_for("video/quicktime", "clip.exe") == "mov"
    assert extension_for("image/png", "logo.txt") == "png"


def test_unsupported_mime_raises_with_safe_message():
    with pytest.raises(ValidationFailure) as error:
        validate_new_asset("source_video", "text/plain", 1000)
    assert error.value.code == "unsupported_mime_type"
    assert "text/plain" not in error.value.message


def test_oversized_file_raises_file_too_large():
    with pytest.raises(ValidationFailure) as error:
        validate_new_asset("source_video", "video/mp4", 4 * 1024 * 1024)
    assert error.value.code == "file_too_large"


def test_empty_file_is_rejected():
    with pytest.raises(ValidationFailure) as error:
        validate_new_asset("source_video", "video/mp4", 0)
    assert error.value.code == "empty_file"


def test_upload_plan_uses_configurable_part_size():
    plan = plan_upload(1024)
    assert plan.total_parts == 1
    plan = plan_upload(1024 * 1024 * 2 + 1)
    assert plan.total_parts == 3


def test_too_many_parts_is_rejected(monkeypatch):
    from app.services import media_rules

    monkeypatch.setattr(media_rules.settings, "upload_max_parts", 2, raising=False)
    with pytest.raises(ValidationFailure) as error:
        plan_upload(1024 * 1024 * 10)
    assert error.value.code == "upload_too_many_parts"


def test_low_resolution_produces_warning():
    warnings = media_warnings(height=480, duration_ms=60_000, asset_type="source_video")
    assert warnings and warnings[0]["code"] == "low_resolution"


def test_good_resolution_has_no_warnings():
    assert media_warnings(height=1080, duration_ms=60_000, asset_type="source_video") == []
