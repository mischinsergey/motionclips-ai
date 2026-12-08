"""Композиция рендера: структурированный JSON вместо «магических» флагов (ТЗ §7.5).

Каждый рендер описывается одним объектом: холст, фон, слои с таймингами и анимациями,
ссылки на Brand Kit и шаблон. Это позволяет сохранить композицию рядом с клипом,
воспроизвести рендер и позже отдать её другому движку без изменения бизнес-логики.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.motion.presets import MotionPreset, inside_safe_area

LayerType = Literal["caption", "image", "video", "text", "shape", "logo", "card"]
BackgroundType = Literal["video", "image", "solid"]


class Canvas(BaseModel):
    model_config = ConfigDict(extra="forbid")

    width: int = Field(gt=0, le=7680)
    height: int = Field(gt=0, le=7680)
    fps: int = Field(gt=0, le=120)


class Background(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: BackgroundType = "video"
    color: str | None = None


class Animation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["fade", "slide", "pop", "reveal", "none"] = "none"
    duration_ms: int = Field(default=0, ge=0, le=5000)


class Layer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=64)
    type: LayerType
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    z_index: int = Field(default=0, ge=0, le=1000)
    properties: dict[str, Any] = Field(default_factory=dict)
    animation_in: Animation = Field(default_factory=Animation)
    animation_out: Animation = Field(default_factory=Animation)

    @model_validator(mode="after")
    def _bounds_ordered(self) -> Layer:
        if self.end_ms <= self.start_ms:
            raise ValueError("layer end_ms must be after start_ms")
        return self


class Composition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canvas: Canvas
    background: Background = Field(default_factory=Background)
    layers: list[Layer] = Field(default_factory=list, max_length=64)
    brand_kit_id: str | None = None
    template_id: str = "clip_basic"
    template_version: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def _unique_layer_ids(self) -> Composition:
        seen = set()
        for layer in self.layers:
            if layer.id in seen:
                raise ValueError(f"duplicate layer id: {layer.id}")
            seen.add(layer.id)
        return self


def build_clip_composition(
    *,
    preset: MotionPreset,
    width: int,
    height: int,
    fps: int,
    duration_ms: int,
    caption_line_count: int,
    brand_kit_id: str | None = None,
    has_logo: bool = False,
) -> Composition:
    """Собирает композицию клипа: видео-фон + слой субтитров (+ логотип)."""
    layers: list[Layer] = [
        Layer(
            id="captions",
            type="caption",
            start_ms=0,
            end_ms=max(1, duration_ms),
            z_index=10,
            properties={
                "preset": preset.id,
                "font": preset.font_family,
                "font_size": preset.font_size,
                "uppercase": preset.uppercase,
                "primary_color": preset.primary_color,
                "accent_color": preset.accent_color,
                "margin_v": preset.margin_v,
                "margin_h": preset.margin_h,
                "lines": caption_line_count,
                "highlight": "active_word",
            },
            animation_in=Animation(type=preset.animation, duration_ms=180),
            animation_out=Animation(type="fade", duration_ms=180),
        )
    ]

    if has_logo:
        layers.append(
            Layer(
                id="logo",
                type="logo",
                start_ms=0,
                end_ms=max(1, duration_ms),
                z_index=20,
                properties={"position": "bottom_right", "asset": "brand_kit.logo_asset_id"},
                animation_in=Animation(type="fade", duration_ms=250),
            )
        )

    return Composition(
        canvas=Canvas(width=width, height=height, fps=fps),
        background=Background(type="video"),
        layers=layers,
        brand_kit_id=brand_kit_id,
        template_id=f"clip_{preset.id}",
        template_version=1,
    )


def caption_text_box(
    *, preset: MotionPreset, width: int, height: int, lines: int
) -> tuple[int, int, int, int]:
    """Оценка габаритов текстового блока субтитров: (x, y, ширина, высота)."""
    line_height = int(preset.font_size * 1.25)
    block_height = max(line_height, line_height * max(1, lines))
    box_width = width - preset.margin_h * 2
    x = preset.margin_h
    # При нижнем выравнивании текст растёт вверх от отступа снизу.
    y = height - preset.margin_v - block_height
    return x, max(0, y), box_width, block_height


def check_safe_area(
    *, preset: MotionPreset, width: int, height: int, lines: int
) -> tuple[bool, dict[str, int]]:
    x, y, box_width, box_height = caption_text_box(
        preset=preset, width=width, height=height, lines=lines
    )
    ok = inside_safe_area(
        x=x,
        y=y,
        width=box_width,
        height=box_height,
        target_width=width,
        target_height=height,
    )
    return ok, {"x": x, "y": y, "width": box_width, "height": box_height}
