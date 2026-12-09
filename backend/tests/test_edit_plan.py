"""План монтажа: вырезка пауз и заминок, зумы на склейках, перенос слов на новую шкалу."""

from __future__ import annotations

from app.services.clip_render import merge_word_pieces
from app.services.motion.captions import CaptionLine, CaptionWord, pick_keywords
from app.services.motion.edit_plan import (
    EditSettings,
    SourceWord,
    ZoomStyle,
    build_plan,
    is_filler,
    keep_ranges,
    scale_zoom,
    zoom_expression,
)
from app.services.motion.layout import choose_layout, overlap, zoom_band
from app.services.motion.look import CaptionLook
from app.services.motion.moments import heuristic_moments
from app.services.motion.presets import get_preset, scaled
from app.services.motion.remotion import build_request, callouts_from_moments
from app.services.motion.silence import parse_silences


def _words(*items: tuple[int, int, str]) -> list[SourceWord]:
    return [SourceWord(start, end, text) for start, end, text in items]


SPEECH = _words(
    (1000, 1400, "Мы"),
    (1450, 2000, "запустили"),
    (2050, 2600, "продукт"),
    # Пауза 2,4 с — её нужно вырезать.
    (5000, 5300, "э-э"),
    (5600, 6100, "за"),
    (6150, 6500, "один"),
    (6550, 7000, "день"),
)


def test_filler_detection_covers_stretched_sounds():
    assert is_filler("э-э") and is_filler("Эээ,") and is_filler("ммм") and is_filler("um")
    assert not is_filler("ну") and not is_filler("это") and not is_filler("мама")


def test_off_pace_keeps_the_clip_whole():
    ranges, fillers = keep_ranges(
        SPEECH, clip_start_ms=0, clip_end_ms=8000, settings=EditSettings(pace="off")
    )
    assert ranges == [(0, 8000)] and fillers == 0


def test_long_pause_and_filler_are_cut():
    ranges, fillers = keep_ranges(
        SPEECH, clip_start_ms=0, clip_end_ms=8000, settings=EditSettings(pace="natural")
    )
    assert fillers == 1
    assert len(ranges) == 2
    first, second = ranges
    # Голова клипа без тишины: начинается чуть раньше первого слова.
    assert 900 <= first[0] <= 1000
    assert first[1] < 3000
    # Второй кусок начинается после заминки, но до слова «за».
    assert 5300 <= second[0] <= 5600
    assert second[1] >= 7000


def test_filler_is_cut_even_inside_a_short_gap():
    words = _words((0, 400, "раз"), (450, 700, "эм"), (750, 1200, "два"))
    ranges, fillers = keep_ranges(
        words, clip_start_ms=0, clip_end_ms=1300, settings=EditSettings(pace="natural")
    )
    assert fillers == 1
    assert len(ranges) == 2
    assert ranges[0][1] <= 480 and ranges[1][0] >= 670


def test_silence_inside_a_stretched_word_is_cut():
    words = _words((0, 500, "раз"), (500, 4000, "два"))  # Whisper растянул слово на паузу
    ranges, _ = keep_ranges(
        words,
        clip_start_ms=0,
        clip_end_ms=4100,
        settings=EditSettings(pace="natural"),
        silences=[(1200, 3600)],
    )
    assert len(ranges) == 2
    removed = sum(end - start for start, end in ranges)
    assert removed < 4100 - 1500


def test_plan_alternates_zoom_on_every_cut():
    words = _words(
        (0, 800, "раз"),
        (2000, 2800, "два"),
        (4000, 4800, "три"),
        (6000, 6800, "четыре"),
    )
    plan = build_plan(words, clip_start_ms=0, clip_end_ms=7000, settings=EditSettings(pace="tight"))
    assert plan.cut_count == 3
    zooms = [shot.zoom_from for shot in plan.shots]
    assert all(abs(a - b) > 0.05 for a, b in zip(zooms, zooms[1:], strict=False))
    # Шкала готового клипа непрерывна: каждый кусок начинается там, где кончился предыдущий.
    for previous, current in zip(plan.shots, plan.shots[1:], strict=False):
        assert current.out_start_ms == previous.out_end_ms
    assert plan.duration_ms < 7000


def test_single_shot_gets_a_slow_push_in():
    words = _words((0, 1000, "один"), (1100, 2000, "кусок"))
    plan = build_plan(words, clip_start_ms=0, clip_end_ms=2100)
    assert len(plan.shots) == 1
    assert plan.shots[0].zoom_to > plan.shots[0].zoom_from


def test_zooms_can_be_disabled():
    plan = build_plan(SPEECH, clip_start_ms=0, clip_end_ms=8000, settings=EditSettings(zooms=False))
    assert all(shot.zoom_from == shot.zoom_to == 1.0 for shot in plan.shots)


def test_emphasis_shot_gets_a_stronger_punch():
    style = ZoomStyle()
    plan = build_plan(
        SPEECH,
        clip_start_ms=0,
        clip_end_ms=8000,
        settings=EditSettings(pace="natural"),
        emphasis_ms=[6200],
        zoom=style,
    )
    assert plan.shots[-1].emphasis
    assert plan.shots[-1].zoom_from == style.emphasis_punch


def test_words_are_remapped_and_fillers_dropped():
    plan = build_plan(SPEECH, clip_start_ms=0, clip_end_ms=8000)
    texts = [word.text for word in plan.words]
    assert "э-э" not in texts
    assert texts == ["Мы", "запустили", "продукт", "за", "один", "день"]
    assert plan.words[0].start_ms < 200
    for word in plan.words:
        assert 0 <= word.start_ms < word.end_ms <= plan.duration_ms
    # После вырезанной паузы «за» идёт почти сразу за «продукт».
    gap = plan.words[3].start_ms - plan.words[2].end_ms
    assert gap < 600


def test_output_time_mapping():
    plan = build_plan(SPEECH, clip_start_ms=0, clip_end_ms=8000)
    assert plan.to_output_ms(4000) is None  # вырезано
    assert plan.to_output_ms(6200) is not None


def test_zoom_expression_is_piecewise_and_eased():
    plan = build_plan(
        _words((0, 4000, "длинный"), (6000, 7000, "кусок")),
        clip_start_ms=0,
        clip_end_ms=7100,
        settings=EditSettings(pace="tight"),
    )
    expression = zoom_expression(plan, 30)
    assert expression.startswith("if(lt((on/30),")
    assert "3-2*" in expression  # плавный наезд на длинном куске


def test_zoom_strength_scales():
    soft = scale_zoom(ZoomStyle(), 0.5)
    assert 1.0 < soft.punch < ZoomStyle().punch


def test_silencedetect_output_is_parsed():
    output = (
        "[silencedetect @ 0x1] silence_start: 1.25\n"
        "[silencedetect @ 0x1] silence_end: 2.5 | silence_duration: 1.25\n"
        "[silencedetect @ 0x1] silence_start: 9.9\n"
    )
    assert parse_silences(output, 10_000, 20_500) == [(11_250, 12_500), (19_900, 20_500)]


def test_word_pieces_are_merged():
    words = _words((0, 300, "кто"), (300, 450, "-то"), (500, 900, "пришёл"), (900, 950, ","))
    merged = merge_word_pieces(words)
    assert [word.text for word in merged] == ["кто-то", "пришёл,"]


def test_one_keyword_per_line_prefers_numbers():
    line = CaptionLine(
        0,
        1000,
        [
            CaptionWord(0, 300, "заработали"),
            CaptionWord(300, 600, "100"),
            CaptionWord(600, 1000, "тысяч"),
        ],
    )
    pick_keywords([line])
    assert [word.emphasis for word in line.words] == [False, True, False]


def test_heuristic_moments_find_numbers_with_units():
    words = [
        CaptionWord(0, 300, "мы"),
        CaptionWord(300, 600, "выросли"),
        CaptionWord(600, 900, "на"),
        CaptionWord(900, 1200, "40%"),
        CaptionWord(1200, 1500, "за"),
        CaptionWord(1500, 1800, "3"),
        CaptionWord(1800, 2200, "месяца"),
    ]
    moments = heuristic_moments(words, duration_ms=3000)
    # «выросли на 40%» — это рост: график вверх с числом, без слов.
    assert moments and moments[0]["kind"] == "trend"
    assert moments[0]["direction"] == "up"
    assert moments[0]["value"] == "40%"


def test_heuristic_moments_turn_units_into_symbols():
    words = [
        CaptionWord(0, 300, "вложили"),
        CaptionWord(300, 600, "8"),
        CaptionWord(600, 900, "тысяч"),
        CaptionWord(900, 1200, "долларов"),
    ]
    moments = heuristic_moments(words, duration_ms=3000)
    assert moments[0] == {"time_ms": 300, "kind": "number", "value": "8K", "emoji": "💰"}


def test_overlay_request_follows_the_edited_timeline():
    plan = build_plan(SPEECH, clip_start_ms=0, clip_end_ms=8000)
    preset = scaled(get_preset("bold_creator"), 960)
    request = build_request(
        plan=plan,
        preset=preset,
        width=540,
        height=960,
        fps=30,
        clip_start_ms=0,
        hook_text="Запуск за один день",
        moments=[{"time_ms": 1450, "kind": "number", "value": "1 дн", "emoji": "📅"}],
        look=CaptionLook(hook=True),
    )
    props = request.as_props()
    assert props["durationInFrames"] == round(plan.duration_ms / 1000 * 30)
    assert props["hook"]["text"] == "Запуск за один день"
    # Кегль в системе 1080×1920 — Remotion масштабирует сам.
    assert props["style"]["fontSize"] == get_preset("bold_creator").font_size
    words = [word for line in props["captions"] for word in line["words"]]
    assert [word["text"] for word in words][:3] == ["Мы", "запустили", "продукт"]
    assert all(word["fromFrame"] < props["durationInFrames"] for word in words)
    assert props["cuts"] == [round(ms / 1000 * 30) for ms in plan.cut_points_ms()]
    assert props["callouts"][0]["type"] == "number"
    assert props["callouts"][0]["value"] == "1 дн"


def test_hook_is_off_by_default_and_look_overrides_the_preset():
    plan = build_plan(SPEECH, clip_start_ms=0, clip_end_ms=8000)
    preset = scaled(get_preset("bold_creator"), 960)
    look = CaptionLook.from_json(
        {"text_color": "#ffee00", "font": "serif", "size": "l", "highlight": "none", "x": 1}
    )
    request = build_request(
        plan=plan,
        preset=preset,
        width=540,
        height=960,
        fps=30,
        clip_start_ms=0,
        hook_text="Запуск за один день",
        look=look,
        layout=choose_layout([(0.55, 0.85)]),
    )
    props = request.as_props()
    assert props["hook"] is None
    assert props["style"]["primary"] == "#FFEE00"
    assert props["style"]["highlight"] == "none"
    assert props["style"]["font"].startswith("Georgia")
    assert props["style"]["fontSize"] > get_preset("bold_creator").font_size
    # Лицо внизу кадра: субтитры уходят выше лица.
    assert props["style"]["captionY"] + 0.065 < 0.55


def test_look_merge_resets_a_field_with_an_empty_string():
    look = CaptionLook.from_json({"text_color": "#FFFFFF", "position": "top"})
    merged = look.merged({"text_color": "", "position": "bogus", "callouts": False})
    assert merged.text_color is None
    assert merged.position == "auto"
    assert merged.callouts is False


def test_layout_keeps_captions_off_stacked_faces():
    # Сплит-скрин: одно лицо сверху, другое снизу. Свободна только середина.
    layout = choose_layout([(0.08, 0.36), (0.6, 0.86)])
    assert layout.caption_y == 0.5
    assert overlap(layout.caption_y, 0.065, list(layout.faces)) < 0.01


def test_layout_respects_manual_position_and_moves_callouts_away():
    layout = choose_layout([(0.1, 0.4)], position="bottom")
    assert layout.caption_y == 0.7
    # Плашка не на лице и не на субтитрах.
    assert not 0.06 <= layout.callout_y <= 0.44
    assert abs(layout.callout_y - layout.caption_y) > 0.15


def test_layout_without_faces_uses_the_preset_position():
    assert choose_layout([], default_caption_y=0.66).caption_y == 0.66


def test_zoom_band_grows_away_from_the_focus_point():
    top, bottom = zoom_band((0.6, 0.8), zoom=1.25, focus_y=0.4)
    assert top == 0.6 and bottom > 0.8


def test_callout_in_a_cut_pause_moves_to_the_next_shot():
    plan = build_plan(SPEECH, clip_start_ms=0, clip_end_ms=8000)
    callouts = callouts_from_moments(
        [{"time_ms": 4000, "kind": "emoji", "emoji": "🔥"}],
        plan=plan,
        clip_start_ms=0,
        fps=30,
        not_before_ms=0,
    )
    # Момент попал в вырезанную паузу: плашка начинается на следующем куске.
    assert len(callouts) <= 1
    if callouts:
        assert callouts[0].from_frame >= round(plan.shots[1].out_start_ms / 1000 * 30)
