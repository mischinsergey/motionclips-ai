"""Генерация логотипа бренда в SVG (ТЗ §8: Brand Kit).

Логотип нужен для burn-in в роликах. Модель рисует SVG по названию и стилю, а если
провайдер недоступен или вернул мусор — генерируется детерминированная монограмма.
Генерация никогда не ломает запрос: Brand Kit остаётся рабочим даже без LLM.
"""

from __future__ import annotations

import html
import re
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.adapters.storage.base import Storage
from app.core.errors import AppError
from app.db.models.brand_kit import BrandKit
from app.db.models.media import MediaAsset
from app.db.models.user import User
from app.services.brand_kits import get_brand_kit

MAX_SVG_BYTES = 200_000

STYLE_HINTS = {
    "minimal": "flat vector, single accent colour, no gradients, generous whitespace",
    "bold": "heavy geometric shape, high contrast, confident lettering",
    "tech": "gradient from accent colour to a darker tint, subtle grid or node motif",
}

SYSTEM_PROMPT = """You design production-ready SVG logos.

Rules:
1. Return a single <svg> element with viewBox="0 0 512 512" and explicit width/height 512.
2. No <script>, no external references, no embedded raster images, no <foreignObject>.
3. The logo must be legible at 64 px: simple shapes, one accent colour family.
4. Use only these elements: svg, g, path, rect, circle, ellipse, polygon, text with
   font-family="Arial, sans-serif".
5. Respond with JSON: {"svg": "<svg ...>...</svg>"} and nothing else."""


@dataclass(frozen=True, slots=True)
class LogoResult:
    svg: bytes
    provider: str


def _initials(brand_name: str) -> str:
    words = [word for word in re.split(r"[\s\-_]+", brand_name.strip()) if word]
    if not words:
        return "ML"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def monogram_svg(brand_name: str, accent: str = "#F97316", style: str = "minimal") -> bytes:
    """Детерминированный запасной логотип: монограмма в скруглённом квадрате."""
    letters = html.escape(_initials(brand_name), quote=True)
    accent = accent if re.fullmatch(r"#[0-9A-Fa-f]{6}", accent or "") else "#F97316"
    radius = 96 if style != "bold" else 44
    weight = 800 if style in {"bold", "tech"} else 700
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" '
        'width="512" height="512">'
        f'<rect width="512" height="512" rx="{radius}" fill="{accent}"/>'
        '<text x="50%" y="52%" dominant-baseline="middle" text-anchor="middle" '
        f'fill="#0B0C10" font-family="Arial, sans-serif" font-size="196" font-weight="{weight}" '
        f'letter-spacing="4">{letters}</text>'
        "</svg>"
    )
    return svg.encode("utf-8")


def _sanitize(raw: str) -> bytes | None:
    """Оставляет только безопасный SVG: без скриптов, ссылок и внешних включений."""
    start = raw.find("<svg")
    end = raw.rfind("</svg>")
    if start == -1 or end == -1:
        return None
    svg = raw[start : end + len("</svg>")]
    lowered = svg.lower()
    forbidden = (
        "<script",
        "javascript:",
        "onload=",
        "onerror=",
        "<foreignobject",
        "<image",
        "href=",
    )
    if any(token in lowered for token in forbidden):
        return None
    if not svg.startswith("<svg") or "viewBox" not in svg:
        return None
    data = svg.encode("utf-8")
    if len(data) > MAX_SVG_BYTES:
        return None
    return data


def generate_svg(
    brand_name: str,
    *,
    accent: str = "#F97316",
    style: str = "minimal",
    llm=None,
) -> LogoResult:
    """Пробует модель, затем монограмму. Возвращает готовые байты SVG."""
    hint = STYLE_HINTS.get(style, STYLE_HINTS["minimal"])
    prompt = (
        f"Brand name: {brand_name}\nAccent colour: {accent}\nStyle: {hint}\n"
        "Design a logo mark: the accent colour may dominate, text is optional."
    )
    if llm is not None:
        try:
            raw = llm.complete_json(
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt,
                json_schema=None,
                max_tokens=1500,
            )
            candidate = raw.get("svg") if isinstance(raw, dict) else None
            if isinstance(candidate, str):
                cleaned = _sanitize(candidate)
                if cleaned is not None:
                    return LogoResult(svg=cleaned, provider=getattr(llm, "name", "llm"))
        except Exception:  # noqa: BLE001 - любой сбой провайдера не должен ломать бренд-кит
            pass
    return LogoResult(svg=monogram_svg(brand_name, accent=accent, style=style), provider="monogram")


def store_logo(
    session: Session,
    user: User,
    *,
    brand_kit_id: str,
    result: LogoResult,
    storage: Storage,
    position: str | None = None,
) -> tuple[BrandKit, MediaAsset]:
    """Сохраняет логотип как ресурс и привязывает к бренд-киту.

    FFmpeg не умеет SVG, поэтому перед сохранением растеризуем его в PNG через Remotion.
    Если графика недоступна, остаётся SVG: логотип всё равно сохранится.
    """
    kit = get_brand_kit(session, user, brand_kit_id)
    asset_id = str(uuid.uuid4())
    import tempfile
    from pathlib import Path

    # Загруженный растровый файл не нужно растеризовать: он уже PNG/JPEG/WebP.
    uploaded = result.provider == "upload" and not result.svg.lstrip().startswith(b"<svg")
    raster = result.svg if uploaded else rasterize(svg_data_url(result.svg))
    if raster is not None:
        payload, suffix, mime = raster, "png", "image/png"
    else:
        payload, suffix, mime = result.svg, "svg", "image/svg+xml"
    storage_key = f"{kit.workspace_id}/logos/{asset_id}.{suffix}"

    with tempfile.TemporaryDirectory(prefix="logo-") as temp_dir:
        local = Path(temp_dir) / f"logo.{suffix}"
        local.write_bytes(payload)
        storage.put_file(local, storage_key)

    asset = MediaAsset(
        id=asset_id,
        workspace_id=kit.workspace_id,
        project_id=None,
        asset_type="logo",
        status="ready",
        storage_key=storage_key,
        original_filename=f"{brand_kit_id}-logo.{suffix}",
        safe_filename=f"logo.{suffix}",
        mime_type=mime,
        size_bytes=len(payload),
    )
    session.add(asset)
    kit.logo_asset_id = asset_id
    if position:
        kit.logo_position = position
    session.commit()
    session.refresh(asset)
    session.refresh(kit)
    return kit, asset


def svg_data_url(svg: bytes) -> str:
    import base64

    return f"data:image/svg+xml;base64,{base64.b64encode(svg).decode('ascii')}"


__all__ = [
    "LogoResult",
    "generate_svg",
    "monogram_svg",
    "store_logo",
    "svg_data_url",
    "STYLE_HINTS",
]


def _guard_storage(storage: Storage) -> None:
    if not hasattr(storage, "put_bytes"):
        raise AppError(
            code="storage_unsupported",
            message="This storage does not support logo generation.",
            status_code=500,
        )


def rasterize(svg_data: str, size: int = 512) -> bytes | None:
    """SVG → PNG через Remotion renderStill. None, если графика недоступна."""
    from app.services.motion import remotion

    node = remotion.node_binary()
    script = remotion.MOTION_DIR / "scripts" / "render-logo.mjs"
    if node is None or not script.is_file() or not (remotion.MOTION_DIR / "node_modules").is_dir():
        return None
    import json
    import subprocess
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory(prefix="logo-png-") as temp_dir:
        props_path = Path(temp_dir) / "props.json"
        out_path = Path(temp_dir) / "logo.png"
        props_path.write_text(json.dumps({"svg": svg_data, "size": size}), encoding="utf-8")
        try:
            completed = subprocess.run(  # noqa: S603 - фиксированный список аргументов
                [node, str(script), str(out_path), "--props", str(props_path)],
                capture_output=True,
                timeout=180,
                check=False,
                cwd=str(remotion.MOTION_DIR),
                text=True,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if completed.returncode != 0 or not out_path.is_file():
            return None
        return out_path.read_bytes()


def brand_logo_data_url(session, storage, brand) -> str | None:
    """Логотип бренд-кита как data URL для графического слоя."""
    from app.db.models.media import MediaAsset

    if brand is None or not getattr(brand, "logo_asset_id", None):
        return None
    asset = session.get(MediaAsset, brand.logo_asset_id)
    if asset is None:
        return None
    try:
        path = storage.local_path(asset.storage_key)
    except Exception:  # noqa: BLE001 - отсутствующий логотип не должен ломать рендер
        return None
    from app.services.motion.remotion import logo_data_url as _to_data_url

    return _to_data_url(path)


def decode_upload(data_url: str) -> LogoResult:
    """Разбирает data URL из браузера: SVG санитайзится, растр проходит как есть."""
    if not data_url.startswith("data:") or "," not in data_url:
        raise AppError(code="invalid_logo", message="The logo file is invalid.", status_code=400)
    header, _, payload = data_url.partition(",")
    mime = header[5:].split(";")[0].lower()
    allowed = {"image/png", "image/jpeg", "image/webp", "image/svg+xml"}
    if mime not in allowed:
        raise AppError(
            code="unsupported_logo_type",
            message="Upload a PNG, JPEG, WebP or SVG logo.",
            status_code=400,
        )
    import base64
    import binascii

    try:
        raw = base64.b64decode(payload, validate=False)
    except (ValueError, binascii.Error) as exc:
        raise AppError(
            code="invalid_logo", message="The logo file is invalid.", status_code=400
        ) from exc
    if len(raw) > 2_000_000:
        raise AppError(
            code="logo_too_large", message="The logo must be smaller than 2 MB.", status_code=400
        )
    if mime == "image/svg+xml":
        cleaned = _sanitize(raw.decode("utf-8", errors="replace"))
        if cleaned is None:
            raise AppError(code="invalid_logo", message="That SVG cannot be used.", status_code=400)
        return LogoResult(svg=cleaned, provider="upload")
    return LogoResult(svg=raw, provider="upload")
