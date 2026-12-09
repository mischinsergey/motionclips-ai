"""Превью-рендер вертикального клипа (ТЗ §5.9, §9.1).

Рендер — один вызов FFmpeg: обрезка окна 9:16, масштабирование до превью-высоты,
перекодирование в H.264/AAC. Для режима «слежение за лицом» окно задаётся выражением
`crop=x=...`, которое линейно интерполирует путь между ключевыми кадрами: это даёт
плавное панорамирование без дрожания и без покадрового рендера в Python.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterable
from pathlib import Path

from app.core.config import settings
from app.services.reframe import ReframePlan

TIMEOUT_SECONDS = 900
#: Больше ключевых кадров — точнее путь, но длиннее выражение и медленнее фильтр.
MAX_KEYFRAMES = 61


class PreviewRenderError(Exception):
    def __init__(self, code: str, message: str, internal: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.internal = internal


def preview_size(height: int | None = None) -> tuple[int, int]:
    """Размер превью 9:16 с чётными сторонами (по умолчанию 540×960)."""
    target_height = height or settings.preview_height
    width = int(round(target_height * 9 / 16))
    width -= width % 2
    target_height -= target_height % 2
    return width, target_height


def _downsample(
    keyframes: list[tuple[int, int]], limit: int = MAX_KEYFRAMES
) -> list[tuple[int, int]]:
    if len(keyframes) <= limit:
        return keyframes
    step = len(keyframes) / limit
    sampled = [keyframes[min(len(keyframes) - 1, int(index * step))] for index in range(limit)]
    sampled[-1] = keyframes[-1]
    # Дубликаты времени ломают деление в выражении — убираем.
    unique: list[tuple[int, int]] = []
    for time_ms, x in sampled:
        if unique and time_ms <= unique[-1][0]:
            time_ms = unique[-1][0] + 1
        unique.append((time_ms, x))
    return unique


def build_crop_expression(keyframes: Iterable[tuple[int, int]]) -> str:
    """Выражение FFmpeg для x с линейной интерполяцией между ключевыми кадрами."""
    points = _downsample(sorted(keyframes))
    if not points:
        return "0"
    if len({x for _, x in points}) <= 1:
        return str(points[0][1])

    parts: list[str] = []
    for (time_a, x_a), (time_b, x_b) in zip(points, points[1:], strict=False):
        span = max(1, time_b - time_a)
        seconds_a = time_a / 1000
        seconds_b = time_b / 1000
        interpolation = f"({x_a}+({x_b - x_a})*(t-{seconds_a:.3f})/{span / 1000:.3f})"
        parts.append((seconds_b, interpolation))

    # Строим вложенные if от последнего сегмента к первому.
    expression = str(points[-1][1])
    for seconds_b, interpolation in reversed(parts):
        expression = f"if(lt(t,{seconds_b:.3f}),{interpolation},{expression})"
    return expression


def build_command(
    source: Path,
    destination: Path,
    *,
    plan: ReframePlan,
    start_ms: int,
    end_ms: int,
    has_audio: bool,
    binary: str,
    captions_file: str | None = None,
    overlay_filters: list[str] | None = None,
    overlay_video: str | None = None,
    height: int | None = None,
    crf: int | None = None,
    encoder_preset: str = "veryfast",
) -> list[str]:
    crop = plan.crop
    target_w, target_h = preview_size(height)
    expression = build_crop_expression(plan.keyframes)
    crop_filter = f"crop={crop.width}:{crop.height}:x='{expression}':y={crop.y}"
    scale_filter = f"scale={target_w}:{target_h}:flags=lanczos,setsar=1"
    filters = [crop_filter, scale_filter]
    ass_filter = None
    if captions_file:
        # Имя файла вместо полного пути: FFmpeg на Windows ломается на «C:» в фильтре,
        # поэтому процесс запускается с рабочим каталогом, где лежит ASS.
        ass_filter = f"ass={captions_file}"
    if overlay_filters:
        # Моушен-слои идут после субтитров: плашки перекрывают текст.
        filters.extend(overlay_filters)

    command = [
        binary,
        "-y",
        "-v",
        "error",
        "-ss",
        f"{start_ms / 1000:.3f}",
        "-t",
        f"{(end_ms - start_ms) / 1000:.3f}",
        "-i",
        str(source),
    ]

    if overlay_video:
        # Графический слой Remotion накладывается одним проходом, а субтитры рисуются
        # ПОСЛЕ него: иначе CTA-карточка затемняет текст.
        command += ["-i", overlay_video, "-filter_complex"]
        graph = (
            f"[0:v]{','.join(filters)}[base];"
            f"[1:v]format=rgba,scale={target_w}:{target_h}[ov];"
            f"[base][ov]overlay=0:0:format=auto:eof_action=pass[comp]"
        )
        if ass_filter:
            graph += f";[comp]{ass_filter}[v]"
            command.append(graph)
            command += ["-map", "[v]"]
        else:
            command.append(graph.replace("[comp]", "[v]"))
            command += ["-map", "[v]"]
        if has_audio:
            command += ["-map", "0:a?", "-c:a", "aac", "-b:a", "128k", "-shortest"]
        else:
            command += ["-an"]
    else:
        if ass_filter:
            filters.append(ass_filter)
        command += ["-vf", ",".join(filters)]
        if has_audio:
            command += ["-c:a", "aac", "-b:a", "128k", "-shortest"]
        else:
            command += ["-an"]

    command += [
        "-c:v",
        "libx264",
        "-preset",
        encoder_preset,
        "-crf",
        str(crf if crf is not None else settings.preview_crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]
    command.append(str(destination))
    return command


def read_frame_size(source: Path) -> tuple[int, int] | None:
    """Реальный размер кадра из самого файла.

    Метаданным ресурса доверять нельзя: они могли быть получены другой пробой или устареть.
    Неверный размер окна даёт «Invalid too big crop area» вместо внятной ошибки.
    """
    binary = shutil.which(settings.ffprobe_binary)
    if binary is None or not source.is_file():
        return None
    try:
        completed = subprocess.run(  # noqa: S603 - фиксированный список аргументов
            [
                binary,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=p=0",
                str(source),
            ],
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):  # pragma: no cover - сбой запуска
        return None
    if completed.returncode != 0:
        return None
    raw = completed.stdout.decode("utf-8", errors="replace").strip()
    if "," not in raw:
        return None
    width, _, height = raw.partition(",")
    try:
        return int(width), int(height)
    except ValueError:
        return None


def render_preview(
    source: Path,
    destination: Path,
    *,
    plan: ReframePlan,
    start_ms: int,
    end_ms: int,
    has_audio: bool = True,
    captions_path: Path | None = None,
    overlay_filters: list[str] | None = None,
    overlay_video: Path | None = None,
    work_dir: Path | None = None,
    height: int | None = None,
    crf: int | None = None,
    encoder_preset: str = "veryfast",
    max_duration_ms: int | None = None,
) -> Path:
    binary = shutil.which(settings.ffmpeg_binary)
    if binary is None:
        raise PreviewRenderError(
            "ffmpeg_unavailable",
            "Video rendering is not available on this server.",
            internal=f"FFMPEG_BINARY={settings.ffmpeg_binary}",
        )
    if not source.is_file():
        raise PreviewRenderError("source_missing", "The source file is no longer available.")
    if end_ms <= start_ms:
        raise PreviewRenderError("invalid_bounds", "The clip bounds are invalid.")

    duration_limit = max_duration_ms or settings.preview_max_duration_seconds * 1000
    if end_ms - start_ms > duration_limit:
        raise PreviewRenderError(
            "clip_too_long",
            f"Preview is limited to {settings.preview_max_duration_seconds} seconds.",
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    command = build_command(
        source,
        destination,
        plan=plan,
        start_ms=start_ms,
        end_ms=end_ms,
        has_audio=has_audio,
        binary=binary,
        captions_file=captions_path.name if captions_path else None,
        overlay_filters=overlay_filters,
        overlay_video=overlay_video.name if overlay_video else None,
        height=height,
        crf=crf,
        encoder_preset=encoder_preset,
    )
    try:
        completed = subprocess.run(  # noqa: S603 - список аргументов, без shell
            command,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
            cwd=str(work_dir)
            if work_dir
            else (str(captions_path.parent) if captions_path else None),
        )
    except subprocess.TimeoutExpired as exc:
        raise PreviewRenderError(
            "render_timeout",
            "Rendering took too long. Try a shorter clip.",
            internal=str(exc),
        ) from exc
    except OSError as exc:  # pragma: no cover - сбой запуска процесса
        raise PreviewRenderError(
            "ffmpeg_unavailable", "Video rendering failed to start.", internal=str(exc)
        ) from exc

    if completed.returncode != 0 or not destination.is_file():
        raise PreviewRenderError(
            "render_failed",
            "We could not render this clip. Try different bounds or crop mode.",
            internal=completed.stderr.decode("utf-8", errors="replace")[-800:],
        )
    if destination.stat().st_size == 0:
        raise PreviewRenderError("render_empty", "The rendered clip came out empty.")
    return destination
