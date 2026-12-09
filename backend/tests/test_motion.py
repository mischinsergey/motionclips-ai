"""Motion Design Engine: пресеты, safe area, композиция и ASS-субтитры."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.services.motion import (
    Canvas,
    CaptionWord,
    Composition,
    Layer,
    build_ass,
    build_clip_composition,
    caption_line_count,
    check_safe_area,
    get_preset,
    group_words,
    list_presets,
    safe_area_pixels,
    scaled,
)
from app.services.motion.presets import inside_safe_area
from app.services.preview_render import preview_size, render_preview
from app.services.reframe import plan_reframe
from tests.conftest import find_binary

FFMPEG = find_binary("ffmpeg")
needs_ffmpeg = pytest.mark.skipif(not FFMPEG, reason="FFmpeg is not available")


# --- пресеты ---------------------------------------------------------------


def test_four_presets_are_available():
    ids = {preset["id"] for preset in list_presets()}
    assert ids == {"bold_creator", "premium_editorial", "business_explainer", "product_motion"}


def test_unknown_preset_falls_back_to_default():
    assert get_preset("nope").id == "bold_creator"
    assert get_preset(None).id == "bold_creator"
    assert get_preset("premium_editorial").id == "premium_editorial"


def test_preset_scales_to_preview_height():
    preset = get_preset("bold_creator")
    scaled_preset = scaled(preset, 960)
    assert scaled_preset.font_size == round(preset.font_size * 0.5)
    assert scaled_preset.margin_v == round(preset.margin_v * 0.5)
    # Смысловые свойства не меняются при масштабировании.
    assert scaled_preset.uppercase is True
    assert scaled_preset.accent_color == preset.accent_color


def test_safe_area_scales_and_rejects_violations():
    margins = safe_area_pixels(540, 960)
    assert margins["bottom"] == 210
    assert inside_safe_area(x=60, y=400, width=420, height=200, target_width=540, target_height=960)
    # Текст у самого низа попадает в интерфейсную зону приложения.
    assert not inside_safe_area(
        x=60, y=800, width=420, height=200, target_width=540, target_height=960
    )


# --- группировка и ASS -----------------------------------------------------


def _words(items: list[tuple[int, int, str]]) -> list[CaptionWord]:
    return [CaptionWord(start_ms=s, end_ms=e, text=t) for s, e, t in items]


def test_words_are_grouped_by_length():
    preset = get_preset("bold_creator")
    words = _words([(index * 300, index * 300 + 280, "word") for index in range(8)])
    lines = group_words(
        words,
        max_chars=preset.max_chars_per_line,
        max_words=preset.max_words_per_line,
        max_line_ms=preset.max_line_ms,
        max_gap_ms=preset.max_gap_ms,
    )
    assert len(lines) >= 2
    assert all(len(line.words) <= preset.max_words_per_line for line in lines)


def test_long_pause_starts_a_new_line():
    words = _words(
        [(0, 400, "первое"), (420, 800, "слово"), (4000, 4400, "после"), (4400, 4800, "паузы")]
    )
    lines = group_words(words, max_chars=40, max_words=6, max_line_ms=4000, max_gap_ms=700)
    assert len(lines) == 2
    assert lines[0].text == "первое слово"
    assert lines[1].text == "после паузы"


def test_ass_header_and_karaoke_tags():
    preset = get_preset("bold_creator")
    width, height = preview_size()
    ass = build_ass(
        words=_words([(0, 500, "Hello"), (500, 1000, "world")]),
        preset=scaled(preset, height),
        width=width,
        height=height,
    )
    assert "[Script Info]" in ass
    assert f"PlayResX: {width}" in ass
    assert f"PlayResY: {height}" in ass
    assert "Style: Caption,Arial" in ass
    assert "{\\k50}HELLO" in ass, "Bold Creator пишет капсом и подсвечивает активное слово"
    assert "Dialogue: 0,0:00:00.00,0:00:01.00,Caption" in ass


def test_cyrillic_captions_are_kept_intact():
    preset = get_preset("business_explainer")
    ass = build_ass(
        words=_words([(0, 600, "Привет"), (600, 1200, "мир")]),
        preset=scaled(preset, 960),
        width=540,
        height=960,
    )
    assert "Привет" in ass and "мир" in ass
    assert "\\k60" in ass


def test_braces_are_escaped_so_ass_is_not_broken():
    ass = build_ass(
        words=_words([(0, 500, "{evil}"), (500, 900, "text")]),
        preset=scaled(get_preset("premium_editorial"), 960),
        width=540,
        height=960,
    )
    assert "{evil}" not in ass
    assert "(evil)" in ass


def test_uppercase_can_be_disabled_for_a_preset():
    preset = scaled(get_preset("bold_creator"), 960)
    ass = build_ass(
        words=_words([(0, 500, "hello")]), preset=preset, width=540, height=960, uppercase=False
    )
    assert "hello" in ass
    assert "HELLO" not in ass


def test_caption_line_count_matches_grouping():
    preset = get_preset("bold_creator")
    words = _words([(index * 300, index * 300 + 280, "word") for index in range(9)])
    assert caption_line_count(words, preset=scaled(preset, 960)) == len(
        group_words(
            words,
            max_chars=preset.max_chars_per_line,
            max_words=preset.max_words_per_line,
            max_line_ms=preset.max_line_ms,
            max_gap_ms=preset.max_gap_ms,
        )
    )


# --- композиция ------------------------------------------------------------


def test_composition_has_caption_layer_and_metadata():
    preset = scaled(get_preset("product_motion"), 960)
    composition = build_clip_composition(
        preset=preset,
        width=540,
        height=960,
        fps=30,
        duration_ms=5000,
        caption_line_count=3,
        brand_kit_id=None,
    )
    assert composition.canvas.width == 540
    assert composition.template_id == "clip_product_motion"
    captions = next(layer for layer in composition.layers if layer.type == "caption")
    assert captions.properties["preset"] == "product_motion"
    assert captions.properties["lines"] == 3
    assert captions.end_ms == 5000


def test_composition_rejects_broken_layers():
    with pytest.raises(ValueError):
        Composition(
            canvas=Canvas(width=540, height=960, fps=30),
            layers=[
                Layer(id="a", type="caption", start_ms=1000, end_ms=500),
            ],
        )

    with pytest.raises(ValueError):
        Composition(
            canvas=Canvas(width=540, height=960, fps=30),
            layers=[
                Layer(id="same", type="caption", start_ms=0, end_ms=100),
                Layer(id="same", type="text", start_ms=0, end_ms=100),
            ],
        )


def test_safe_area_check_flags_text_under_the_ui():
    preset = scaled(get_preset("bold_creator"), 960)
    ok, box = check_safe_area(preset=preset, width=540, height=960, lines=2)
    assert ok is True
    assert box["y"] > 0

    # Если отступ снизу мал, текст уходит в интерфейсную зону.
    tiny_margin = replace(preset, margin_v=0)
    ok_low, _ = check_safe_area(preset=tiny_margin, width=540, height=960, lines=3)
    assert ok_low is False


# --- рендер с субтитрами ---------------------------------------------------


@needs_ffmpeg
def test_render_burns_captions_into_video(tmp_path, sample_video_bytes):
    from PIL import Image

    source = tmp_path / "source.mp4"
    source.write_bytes(sample_video_bytes)
    plan = plan_reframe(
        source=source,
        source_width=320,
        source_height=240,
        start_ms=0,
        end_ms=2500,
    )

    preset = scaled(get_preset("bold_creator"), 960)
    width, height = preview_size()
    ass_path = tmp_path / "captions.ass"
    ass_path.write_text(
        build_ass(
            words=_words(
                [
                    (0, 800, "ACME"),
                    (800, 1600, "CLIP"),
                    (1600, 2400, "TEST"),
                ]
            ),
            preset=preset,
            width=width,
            height=height,
        ),
        encoding="utf-8",
    )

    destination = tmp_path / "with-captions.mp4"
    render_preview(
        source,
        destination,
        plan=plan,
        start_ms=0,
        end_ms=2500,
        has_audio=True,
        captions_path=ass_path,
    )
    assert destination.is_file() and destination.stat().st_size > 0

    # Достаём кадр и проверяем, что акцентный цвет субтитров действительно появился в кадре.
    frame = tmp_path / "frame.png"
    import subprocess

    subprocess.run(  # noqa: S603
        [
            FFMPEG,
            "-y",
            "-v",
            "error",
            "-ss",
            "0.5",
            "-i",
            str(destination),
            "-frames:v",
            "1",
            str(frame),
        ],
        check=True,
        capture_output=True,
    )
    image = Image.open(frame).convert("RGB")
    accent = (0xF9, 0x73, 0x16)
    highlighted = sum(
        1
        for pixel in image.getdata()
        if abs(pixel[0] - accent[0]) < 40
        and abs(pixel[1] - accent[1]) < 40
        and abs(pixel[2] - accent[2]) < 40
    )
    assert highlighted > 50, "активное слово должно подсвечиваться акцентным цветом"


def test_overlays_produce_three_layers(tmp_path):
    from app.services.motion.overlays import build_overlays, resolve_font
    from app.services.motion.presets import PRESETS

    if resolve_font() is None:
        import pytest

        pytest.skip("no font with Cyrillic support on this machine")

    plan = build_overlays(
        preset=PRESETS["bold_creator"],
        width=1080,
        height=1920,
        title="Очень длинный заголовок фрагмента, который должен переноситься",
        duration_ms=30_000,
        work_dir=tmp_path,
    )
    assert plan is not None
    joined = " ".join(plan.filters)
    assert "drawbox" in joined, "акцентная полоса"
    assert "overlay_hook.txt" in joined, "плашка-хук"
    assert "overlay_chip.txt" in joined, "бейдж пресета"

    hook = (tmp_path / "overlay_hook.txt").read_text(encoding="utf-8")
    assert "\n" in hook, "длинный заголовок переносится на две строки"
    assert len(max(hook.splitlines(), key=len)) <= 27, "строка не вылезает за кадр"
    assert (tmp_path / "overlay_chip.txt").read_text(encoding="utf-8") == "BOLD CREATOR"


def test_overlays_scale_with_frame(tmp_path):
    from app.services.motion.overlays import build_overlays
    from app.services.motion.presets import PRESETS

    small = build_overlays(
        preset=PRESETS["bold_creator"],
        width=540,
        height=960,
        title="Тест",
        duration_ms=10_000,
        work_dir=tmp_path,
    )
    big = build_overlays(
        preset=PRESETS["bold_creator"],
        width=1080,
        height=1920,
        title="Тест",
        duration_ms=10_000,
        work_dir=tmp_path,
    )
    if small is None or big is None:
        import pytest

        pytest.skip("no font available")
    assert small.filters != big.filters, "размеры пересчитываются под кадр"
