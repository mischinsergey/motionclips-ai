"""Рендер рекламного ролика из storyboard (ТЗ §6.6, §9.1).

Собирает вертикальное видео 1080×1920: фон, текстовые карточки сцен через ASS и
озвучку от TTS-провайдера. Товарные медиа пока не подключены — это следующий шаг,
поэтому фон нейтральный, а факты показываются текстом подтверждённых утверждений.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

from app.adapters.storage.base import Storage
from app.adapters.tts import TtsProvider, estimate_duration_ms
from app.core.config import settings
from app.core.security import utcnow
from app.db.models.ad import AdBrief, AdConcept, Storyboard, StoryboardScene
from app.db.models.export import EXPORT_READY, ExportAsset
from app.services.motion.captions import CaptionWord, build_ass
from app.services.motion.presets import get_preset, scaled
from app.services.preview_render import PreviewRenderError, preview_size, read_frame_size

# Раскладки по типу концепции (ТЗ §6.6): товар, характеристики и проблемный сценарий
# выглядят по-разному, а не одинаково.
LAYOUTS: dict[str, dict[str, float | str]] = {
    "product_showcase": {"background": "0x111827", "image_width": 0.82, "image_y": 0.30},
    "feature_highlights": {"background": "0x0F172A", "image_width": 0.55, "image_y": 0.16},
    "problem_solution": {"background": "0x1F1B16", "image_width": 0.45, "image_y": 0.12},
}
TIMEOUT_SECONDS = 600


def _concat_wav(parts: list[Path], destination: Path) -> Path:
    with wave.open(str(destination), "wb") as output:
        params = None
        for part in parts:
            with wave.open(str(part), "rb") as source:
                if params is None:
                    params = source.getparams()
                    output.setparams(params)
                output.writeframes(source.readframes(source.getnframes()))
    return destination


def _scene_words(scene: StoryboardScene, start_ms: int) -> list[CaptionWord]:
    text = scene.on_screen_text or scene.voiceover_text
    words = [word for word in text.split() if word]
    if not words:
        return []
    span = max(1, scene.duration_ms // len(words))
    return [
        CaptionWord(
            start_ms=start_ms + index * span,
            end_ms=start_ms + (index + 1) * span,
            text=word,
        )
        for index, word in enumerate(words)
    ]


def render_ad(
    *,
    concept: AdConcept,
    brief: AdBrief,
    storyboard: Storyboard,
    scenes: list[StoryboardScene],
    tts: TtsProvider,
    storage: Storage,
    storage_key: str,
    product_image: Path | None = None,
    progress=None,
) -> dict[str, Any]:
    report = progress or (lambda *_args, **_kwargs: None)
    binary = shutil.which(settings.ffmpeg_binary)
    if binary is None:
        raise PreviewRenderError("ffmpeg_unavailable", "Video rendering is not available.")

    work_dir = Path(tempfile.mkdtemp(prefix="motionclips-ad-"))
    try:
        report(15, "Synthesising the voiceover")
        audio_parts: list[Path] = []
        for index, scene in enumerate(scenes):
            text = (scene.voiceover_text or scene.on_screen_text).strip()
            if not text:
                continue
            part = work_dir / f"voice_{index}.wav"
            tts.synthesize(text, part, language=brief.language)
            audio_parts.append(part)

        narration = work_dir / "narration.wav"
        if audio_parts:
            _concat_wav(audio_parts, narration)
        else:
            narration = None  # type: ignore[assignment]

        width, height = preview_size(settings.export_height)

        report(45, "Building caption timeline")
        cursor = 0
        words: list[CaptionWord] = []
        for scene in scenes:
            words.extend(_scene_words(scene, cursor))
            cursor += scene.duration_ms
        total_ms = max(cursor, brief.duration_seconds * 1000)

        preset = scaled(get_preset("product_motion"), settings.export_height)
        ass_path = work_dir / "ad.ass"
        ass_path.write_text(
            build_ass(words=words, preset=preset, width=width, height=height),
            encoding="utf-8",
        )

        report(60, "Rendering the video")
        destination = work_dir / "ad.mp4"
        layout = LAYOUTS.get(concept.concept_type, LAYOUTS["product_showcase"])
        command = [
            binary,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c={layout['background']}:s={width}x{height}:r=30:d={total_ms / 1000:.3f}",
        ]

        audio_index: int | None = None
        if product_image is not None:
            command += ["-i", str(product_image)]
            image_index = 1
            if narration is not None:
                command += ["-i", str(narration)]
                audio_index = 2
        elif narration is not None:
            command += ["-i", str(narration)]
            audio_index = 1

        if product_image is not None:
            # Фото товара — защищённый слой: вписывается по ширине без деформации.
            image_width = int(width * layout["image_width"]) // 2 * 2
            filters = (
                f"[{image_index}:v]scale={image_width}:-2:force_original_aspect_ratio=decrease,"
                f"pad={image_width}:ih:(ow-iw)/2:0:color=#00000000[img];"
                f"[0:v][img]overlay=(W-w)/2:{int(height * layout['image_y'])}[bg];"
                f"[bg]ass={ass_path.name}[v]"
            )
        else:
            filters = f"[0:v]ass={ass_path.name}[v]"

        command += ["-filter_complex", filters, "-map", "[v]"]
        if audio_index is not None:
            command += ["-map", f"{audio_index}:a"]
        command += ["-c:v", "libx264", "-preset", "veryfast"]
        command += ["-crf", str(settings.export_crf), "-pix_fmt", "yuv420p"]
        if audio_index is not None:
            command += ["-c:a", "aac", "-b:a", "128k", "-shortest"]
        else:
            command += ["-an"]
        command += ["-movflags", "+faststart", str(destination)]

        completed = subprocess.run(  # noqa: S603 - список аргументов, без shell
            command,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
            cwd=str(work_dir),
        )
        if completed.returncode != 0 or not destination.is_file():
            raise PreviewRenderError(
                "ad_render_failed",
                "We could not render this ad.",
                internal=completed.stderr.decode("utf-8", errors="replace")[-600:],
            )

        report(85, "Checking the result")
        size = read_frame_size(destination)
        if size != (width, height):
            raise PreviewRenderError(
                "ad_render_wrong_size",
                "The rendered ad has an unexpected size.",
                internal=str(size),
            )

        report(92, "Saving the ad")
        storage.put_file(destination, storage_key)

        export = ExportAsset(
            project_id=None,
            ad_concept_id=concept.id,
            product_id=brief.product_id,
            workspace_id=storage_key.split("/", 1)[0],
            storage_key=storage_key,
            file_size=destination.stat().st_size,
            duration_ms=total_ms,
            width=width,
            height=height,
            codec="h264",
            status=EXPORT_READY,
            title=concept.title,
            template_id="ad_storyboard",
            template_version=1,
            motion_preset=preset.id,
            render_settings={
                "source": "storyboard",
                "tts": tts.name,
                "scenes": len(scenes),
                "audio": narration is not None,
            },
            composition_json={
                "storyboard_id": storyboard.id,
                "canvas": {"width": width, "height": height, "fps": 30},
            },
        )
        return {"export": export, "scenes": len(scenes), "duration_ms": total_ms}
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def ad_storage_key(workspace_id: str, concept_id: str) -> str:
    return f"{workspace_id}/ads/{concept_id}/{int(utcnow().timestamp())}.mp4"


def estimate_ad_duration_ms(scenes: list[StoryboardScene]) -> int:
    return sum(
        estimate_duration_ms(scene.voiceover_text or scene.on_screen_text) for scene in scenes
    )
