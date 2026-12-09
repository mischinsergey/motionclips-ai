"""Рендер вертикального клипа по плану монтажа (ТЗ §5.9, §9.1).

Рендер — один вызов FFmpeg: окно 9:16, склейка кусков без пауз, зумы, графика, звук,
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
from app.services.motion.edit_plan import EditPlan, Shot, zoom_expression
from app.services.reframe import ReframePlan

TIMEOUT_SECONDS = 900
#: Больше ключевых кадров — точнее путь, но длиннее выражение и медленнее фильтр.
MAX_KEYFRAMES = 61
#: По вертикали зум центрируется выше середины кадра: там обычно лицо.
ZOOM_FOCUS_Y = 0.38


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


def _even(value: float) -> int:
    rounded = int(round(value))
    return max(2, rounded - rounded % 2)


def build_edit_command(
    source: Path,
    destination: Path,
    *,
    edit: EditPlan,
    plan: ReframePlan,
    clip_start_ms: int,
    has_audio: bool,
    binary: str,
    fps: int = 30,
    captions_file: str | None = None,
    overlay_filters: list[str] | None = None,
    overlay_video: str | None = None,
    height: int | None = None,
    crf: int | None = None,
    encoder_preset: str = "veryfast",
    oversample: float = 2.0,
    normalize_audio: bool = True,
) -> list[str]:
    """Один проход FFmpeg: кадрирование, склейка кусков, зумы, графика и звук.

    Граф:
    1. окно 9:16 (статичное или по пути лица) и приведение к постоянному fps;
    2. `split`/`trim` на куски плана и `concat` — так вырезаются паузы и заминки;
       у каждого куска звука короткий fade на краях, чтобы склейка не щёлкала;
    3. `zoompan` с выражением масштаба по времени готового клипа: панч на склейках и
       плавный наезд на длинных кусках. Кадр перед ним увеличен (oversample), иначе
       медленный наезд «дрожит» из-за округления координат до целых пикселей;
    4. прозрачный слой Remotion поверх, затем ASS (если графика недоступна);
    5. выравнивание громкости под соцсети (-14 LUFS).
    """
    crop = plan.crop
    target_w, target_h = preview_size(height)
    expression = build_crop_expression(plan.keyframes)
    zooms = any(
        abs(shot.zoom_from - 1.0) > 1e-3 or abs(shot.zoom_to - 1.0) > 1e-3 for shot in edit.shots
    )
    factor = oversample if zooms else 1.0
    work_w, work_h = _even(target_w * factor), _even(target_h * factor)

    shots = edit.shots
    count = len(shots)
    source_seconds = edit.source_duration_ms / 1000

    graph: list[str] = [
        f"[0:v]crop={crop.width}:{crop.height}:x='{expression}':y={crop.y},"
        f"scale={work_w}:{work_h}:flags=lanczos,setsar=1,fps={fps},split={count}"
        + "".join(f"[vs{index}]" for index in range(count))
    ]
    if has_audio:
        graph.append(
            "[0:a]aresample=48000:async=1,asplit="
            + str(count)
            + "".join(f"[as{index}]" for index in range(count))
        )

    concat_inputs: list[str] = []
    for index, shot in enumerate(shots):
        start = (shot.src_start_ms - clip_start_ms) / 1000
        end = (shot.src_end_ms - clip_start_ms) / 1000
        graph.append(
            f"[vs{index}]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[v{index}]"
        )
        concat_inputs.append(f"[v{index}]")
        if has_audio:
            length = max(0.03, end - start)
            fade = min(0.015, length / 4)
            graph.append(
                f"[as{index}]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS,"
                f"afade=t=in:st=0:d={fade:.3f},"
                f"afade=t=out:st={max(0.0, length - fade):.3f}:d={fade:.3f}[a{index}]"
            )
            concat_inputs.append(f"[a{index}]")

    audio_flag = 1 if has_audio else 0
    graph.append(
        "".join(concat_inputs)
        + f"concat=n={count}:v=1:a={audio_flag}[cv]"
        + ("[ca]" if has_audio else "")
    )

    if zooms:
        graph.append(
            f"[cv]zoompan=z='{zoom_expression(edit, fps)}'"
            f":x='(iw-iw/zoom)/2':y='(ih-ih/zoom)*{ZOOM_FOCUS_Y}'"
            f":d=1:s={target_w}x{target_h}:fps={fps},setsar=1[zv]"
        )
    else:
        graph.append(f"[cv]scale={target_w}:{target_h}:flags=lanczos,setsar=1[zv]")

    current = "[zv]"
    inputs = [
        binary,
        "-y",
        "-v",
        "error",
        "-ss",
        f"{clip_start_ms / 1000:.3f}",
        "-t",
        f"{source_seconds:.3f}",
        "-i",
        str(source),
    ]
    if overlay_video:
        inputs += ["-i", overlay_video]
        graph.append(f"[1:v]format=rgba,scale={target_w}:{target_h}[ov]")
        graph.append(f"{current}[ov]overlay=0:0:format=auto:eof_action=pass[comp]")
        current = "[comp]"

    tail: list[str] = []
    if overlay_filters:
        tail.extend(overlay_filters)
    if captions_file:
        # Имя файла вместо полного пути: FFmpeg на Windows ломается на «C:» в фильтре,
        # поэтому процесс запускается с рабочим каталогом, где лежит ASS.
        tail.append(f"ass={captions_file}")
    tail.append("format=yuv420p")
    graph.append(f"{current}{','.join(tail)}[v]")

    if has_audio:
        audio_chain = "loudnorm=I=-14:TP=-1.5:LRA=11," if normalize_audio else ""
        graph.append(f"[ca]{audio_chain}aresample=48000[a]")

    command = [*inputs, "-filter_complex", ";".join(graph), "-map", "[v]"]
    if has_audio:
        command += ["-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    else:
        command += ["-an"]
    command += [
        "-c:v",
        "libx264",
        "-preset",
        encoder_preset,
        "-crf",
        str(crf if crf is not None else settings.preview_crf),
        "-r",
        str(fps),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(destination),
    ]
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


def render_edit(
    source: Path,
    destination: Path,
    *,
    edit: EditPlan,
    plan: ReframePlan,
    clip_start_ms: int,
    has_audio: bool = True,
    fps: int = 30,
    captions_path: Path | None = None,
    overlay_filters: list[str] | None = None,
    overlay_video: Path | None = None,
    work_dir: Path | None = None,
    height: int | None = None,
    crf: int | None = None,
    encoder_preset: str = "veryfast",
    max_duration_ms: int | None = None,
    oversample: float = 2.0,
) -> Path:
    """Рендерит смонтированный клип по плану монтажа."""
    binary = shutil.which(settings.ffmpeg_binary)
    if binary is None:
        raise PreviewRenderError(
            "ffmpeg_unavailable",
            "Video rendering is not available on this server.",
            internal=f"FFMPEG_BINARY={settings.ffmpeg_binary}",
        )
    if not source.is_file():
        raise PreviewRenderError("source_missing", "The source file is no longer available.")
    if not edit.shots or edit.source_duration_ms <= 0:
        raise PreviewRenderError("invalid_bounds", "The clip bounds are invalid.")

    duration_limit = max_duration_ms or settings.preview_max_duration_seconds * 1000
    if edit.duration_ms > duration_limit:
        raise PreviewRenderError(
            "clip_too_long",
            f"Rendering is limited to {duration_limit // 1000} seconds.",
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    command = build_edit_command(
        source,
        destination,
        edit=edit,
        plan=plan,
        clip_start_ms=clip_start_ms,
        has_audio=has_audio,
        binary=binary,
        fps=fps,
        captions_file=captions_path.name if captions_path else None,
        overlay_filters=overlay_filters,
        overlay_video=overlay_video.name if overlay_video else None,
        height=height,
        crf=crf,
        encoder_preset=encoder_preset,
        oversample=oversample,
    )
    cwd = str(work_dir) if work_dir else (str(captions_path.parent) if captions_path else None)
    try:
        completed = subprocess.run(  # noqa: S603 - список аргументов, без shell
            command,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
            cwd=cwd,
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
    fps: int = 30,
) -> Path:
    """Рендер одного непрерывного куска без монтажа (служебный и тестовый путь)."""
    if end_ms <= start_ms:
        raise PreviewRenderError("invalid_bounds", "The clip bounds are invalid.")
    edit = EditPlan(
        shots=[Shot(src_start_ms=start_ms, src_end_ms=end_ms)],
        source_duration_ms=end_ms - start_ms,
    )
    return render_edit(
        source,
        destination,
        edit=edit,
        plan=plan,
        clip_start_ms=start_ms,
        has_audio=has_audio,
        fps=fps,
        captions_path=captions_path,
        overlay_filters=overlay_filters,
        overlay_video=overlay_video,
        work_dir=work_dir,
        height=height,
        crf=crf,
        encoder_preset=encoder_preset,
        max_duration_ms=max_duration_ms,
    )
