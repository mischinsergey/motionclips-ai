"""Внешний вид субтитров и плашек, который пользователь выбирает для клипа.

Пресет задаёт стиль по умолчанию, а `CaptionLook` хранит то, что пользователь поменял
вручную: цвета, шрифт, размер, анимацию, выделение активного слова и место субтитров.
Пустое поле означает «как в пресете». Хранится в `clip_candidates.edit_json["look"]`.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from app.services.motion.presets import MotionPreset

POSITIONS = ("auto", "top", "middle", "bottom")
CAPTION_STYLES = ("pop", "karaoke", "fade")
HIGHLIGHTS = ("box", "color", "none")
SIZES = {"s": 0.82, "m": 1.0, "l": 1.18}

#: Системные шрифты: Remotion рендерит в Chromium и берёт шрифты из ОС.
FONTS: dict[str, tuple[str, int]] = {
    "black": ('"Segoe UI Black", "Arial Black", Arial, sans-serif', 900),
    "impact": ('Impact, "Anton", "Arial Narrow Bold", "Arial Black", sans-serif', 400),
    "clean": ('"Segoe UI Semibold", "Segoe UI", Inter, Arial, sans-serif', 700),
    "serif": ('Georgia, "Times New Roman", serif', 700),
    "mono": ('Consolas, "Courier New", monospace', 700),
}

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _choice(value: Any, allowed) -> str | None:
    text = str(value or "").strip().lower()
    return text if text in allowed else None


def _color(value: Any) -> str | None:
    text = str(value or "").strip()
    return text.upper() if _HEX.match(text) else None


@dataclass(frozen=True, slots=True)
class CaptionLook:
    style: str | None = None
    highlight: str | None = None
    text_color: str | None = None
    accent_color: str | None = None
    font: str | None = None
    size: str = "m"
    uppercase: bool | None = None
    #: Где субтитры: auto — там, где нет лиц; top / middle / bottom — вручную.
    position: str = "auto"
    #: Плашки-образы (эмодзи, числа, графики) над говорящим.
    callouts: bool = True
    #: Заголовок-хук в первые секунды. По умолчанию выключен: слова уже есть в субтитрах.
    hook: bool = False

    @classmethod
    def from_json(cls, data: Any) -> CaptionLook:
        if not isinstance(data, dict):
            return cls()
        uppercase = data.get("uppercase")
        return cls(
            style=_choice(data.get("style"), CAPTION_STYLES),
            highlight=_choice(data.get("highlight"), HIGHLIGHTS),
            text_color=_color(data.get("text_color")),
            accent_color=_color(data.get("accent_color")),
            font=_choice(data.get("font"), FONTS),
            size=_choice(data.get("size"), SIZES) or "m",
            uppercase=uppercase if isinstance(uppercase, bool) else None,
            position=_choice(data.get("position"), POSITIONS) or "auto",
            callouts=bool(data.get("callouts", True)),
            hook=bool(data.get("hook", False)),
        )

    def merged(self, changes: dict[str, Any]) -> CaptionLook:
        """Новые значения поверх текущих. Пустая строка сбрасывает поле к пресету."""
        data = self.as_json()
        for key, value in changes.items():
            if key in data:
                data[key] = None if value == "" else value
        return CaptionLook.from_json(data)

    def as_json(self) -> dict[str, Any]:
        return asdict(self)

    def apply(self, style: dict[str, Any], preset: MotionPreset) -> dict[str, Any]:
        """Стиль графики Remotion с правками пользователя поверх пресета."""
        result = dict(style)
        if self.style:
            result["captionStyle"] = self.style
        if self.highlight:
            result["highlight"] = self.highlight
        if self.text_color:
            result["primary"] = self.text_color
        if self.accent_color:
            result["accent"] = self.accent_color
        if self.font:
            family, weight = FONTS[self.font]
            result["font"] = family
            result["weight"] = weight
        if self.uppercase is not None:
            result["uppercase"] = self.uppercase
        result["fontSize"] = int(round(result.get("fontSize", preset.font_size) * SIZES[self.size]))
        return result


__all__ = ["CAPTION_STYLES", "FONTS", "HIGHLIGHTS", "POSITIONS", "SIZES", "CaptionLook"]
