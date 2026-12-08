"""Motion Design Engine: пресеты, композиция и субтитры (ТЗ §7)."""

from app.services.motion.captions import CaptionWord, build_ass, caption_line_count, group_words
from app.services.motion.composition import (
    Canvas,
    Composition,
    Layer,
    build_clip_composition,
    check_safe_area,
)
from app.services.motion.presets import (
    DEFAULT_PRESET,
    PRESETS,
    MotionPreset,
    get_preset,
    list_presets,
    safe_area_pixels,
    scaled,
)

__all__ = [
    "DEFAULT_PRESET",
    "PRESETS",
    "Canvas",
    "CaptionWord",
    "Composition",
    "Layer",
    "MotionPreset",
    "build_ass",
    "build_clip_composition",
    "caption_line_count",
    "check_safe_area",
    "get_preset",
    "group_words",
    "list_presets",
    "safe_area_pixels",
    "scaled",
]
