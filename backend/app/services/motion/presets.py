"""Визуальные пресеты и safe areas (ТЗ §7.2–§7.4, §7.6).

Пресет — это данные, а не захардкоженный ролик: он задаёт палитру, типографику, стиль
субтитров, поля и лимиты строк. Размеры указаны в системе 1080×1920 и масштабируются
под фактический размер рендера, поэтому один пресет работает и для превью 540×960.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

CANVAS_WIDTH = 1080
CANVAS_HEIGHT = 1920

#: Интерфейсные зоны TikTok/Reels/Shorts, в которые нельзя ставить важный текст.
SAFE_AREA = {
    "top": 220,  # шапка приложения
    "bottom": 420,  # подписи, кнопки, описание
    "left": 60,
    "right": 60,
}


@dataclass(frozen=True, slots=True)
class MotionPreset:
    id: str
    name: str
    font_family: str
    font_size: int
    bold: bool
    uppercase: bool
    primary_color: str
    accent_color: str
    outline_width: int
    shadow: int
    border_style: int
    alignment: int
    margin_v: int
    margin_h: int
    max_chars_per_line: int
    max_words_per_line: int
    max_line_ms: int
    max_gap_ms: int
    animation: str
    #: Как появляются слова субтитров: pop — каждое слово «выпрыгивает» по таймкоду,
    #: karaoke — строка целиком, активное слово подсвечено, fade — мягкое проявление.
    caption_style: str = "pop"
    #: Как выделено активное слово: box — плашка акцентного цвета, color — цвет текста.
    highlight: str = "color"
    #: Центр блока субтитров по вертикали, доля высоты кадра.
    caption_y: float = 0.68
    #: Сила панч-зумов на склейках (0 — без зумов, 1 — стандарт).
    zoom_strength: float = 1.0
    #: Шрифт графики Remotion (CSS font-family).
    display_font: str = '"Segoe UI Black", "Arial Black", Arial, sans-serif'
    display_weight: int = 900

    def describe(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "font": self.font_family,
            "font_size": self.font_size,
            "bold": self.bold,
            "uppercase": self.uppercase,
            "primary": self.primary_color,
            "accent": self.accent_color,
            "outline": self.outline_width,
            "animation": self.animation,
            "caption_style": self.caption_style,
            "highlight": self.highlight,
            "zoom_strength": self.zoom_strength,
        }


PRESETS: dict[str, MotionPreset] = {
    "bold_creator": MotionPreset(
        id="bold_creator",
        name="Bold Creator",
        font_family="Arial",
        font_size=92,
        bold=True,
        uppercase=True,
        primary_color="#FFFFFF",
        accent_color="#F97316",
        outline_width=8,
        shadow=3,
        border_style=1,
        alignment=2,
        margin_v=430,
        margin_h=70,
        max_chars_per_line=18,
        max_words_per_line=4,
        max_line_ms=2600,
        max_gap_ms=700,
        animation="pop",
        caption_style="pop",
        highlight="box",
        caption_y=0.66,
        zoom_strength=1.0,
    ),
    "premium_editorial": MotionPreset(
        id="premium_editorial",
        name="Premium Editorial",
        font_family="Georgia",
        font_size=68,
        bold=False,
        uppercase=False,
        primary_color="#F5F5F4",
        accent_color="#D6B98C",
        outline_width=3,
        shadow=1,
        border_style=1,
        alignment=2,
        margin_v=380,
        margin_h=110,
        max_chars_per_line=28,
        max_words_per_line=7,
        max_line_ms=3600,
        max_gap_ms=900,
        animation="fade",
        caption_style="fade",
        highlight="color",
        caption_y=0.72,
        zoom_strength=0.55,
        display_font='Georgia, "Times New Roman", serif',
        display_weight=700,
    ),
    "business_explainer": MotionPreset(
        id="business_explainer",
        name="Business Explainer",
        font_family="Segoe UI",
        font_size=74,
        bold=True,
        uppercase=False,
        primary_color="#FFFFFF",
        accent_color="#38BDF8",
        outline_width=5,
        shadow=2,
        border_style=1,
        alignment=2,
        margin_v=400,
        margin_h=90,
        max_chars_per_line=24,
        max_words_per_line=6,
        max_line_ms=3200,
        max_gap_ms=800,
        animation="slide",
        caption_style="karaoke",
        highlight="color",
        caption_y=0.7,
        zoom_strength=0.8,
        display_font='"Segoe UI Semibold", "Segoe UI", Arial, sans-serif',
        display_weight=700,
    ),
    "product_motion": MotionPreset(
        id="product_motion",
        name="Clean Pop",
        font_family="Arial",
        font_size=80,
        bold=True,
        uppercase=False,
        primary_color="#FFFFFF",
        accent_color="#22C55E",
        outline_width=6,
        shadow=4,
        border_style=3,
        alignment=2,
        margin_v=340,
        margin_h=80,
        max_chars_per_line=20,
        max_words_per_line=5,
        max_line_ms=2800,
        max_gap_ms=750,
        animation="pop",
        caption_style="karaoke",
        highlight="box",
        caption_y=0.7,
        zoom_strength=1.15,
    ),
}

DEFAULT_PRESET = "bold_creator"


def get_preset(preset_id: str | None) -> MotionPreset:
    return PRESETS.get((preset_id or "").strip(), PRESETS[DEFAULT_PRESET])


def list_presets() -> list[dict[str, object]]:
    return [preset.describe() for preset in PRESETS.values()]


def scale_for(target_height: int) -> float:
    """Коэффициент пересчёта размеров из системы 1080×1920 в целевой размер."""
    return max(0.1, target_height / CANVAS_HEIGHT)


def scaled(preset: MotionPreset, target_height: int) -> MotionPreset:
    """Пресет с размерами, приведёнными к высоте рендера."""
    factor = scale_for(target_height)
    return replace(
        preset,
        font_size=max(12, round(preset.font_size * factor)),
        outline_width=max(1, round(preset.outline_width * factor)),
        shadow=max(0, round(preset.shadow * factor)),
        margin_v=round(preset.margin_v * factor),
        margin_h=round(preset.margin_h * factor),
    )


def safe_area_pixels(target_width: int, target_height: int) -> dict[str, int]:
    factor = scale_for(target_height)
    return {
        "top": round(SAFE_AREA["top"] * factor),
        "bottom": round(SAFE_AREA["bottom"] * factor),
        "left": round(SAFE_AREA["left"] * factor),
        "right": round(SAFE_AREA["right"] * factor),
    }


def inside_safe_area(
    *, x: int, y: int, width: int, height: int, target_width: int, target_height: int
) -> bool:
    """Проверяет, что прямоугольник не попадает в интерфейсные зоны приложения."""
    margins = safe_area_pixels(target_width, target_height)
    return (
        x >= margins["left"]
        and x + width <= target_width - margins["right"]
        and y >= margins["top"]
        and y + height <= target_height - margins["bottom"]
    )
