"""Где поставить субтитры и плашки, чтобы они не закрывали лицо говорящего.

В кадре 9:16 ищутся все лица (в сплит-скрине их два, одно над другим) и переводятся
в вертикальные полосы — доли высоты готового кадра. Затем для субтитров и для плашек
выбирается позиция, которая меньше всего пересекается с лицами и друг с другом.

Панч-зумы растягивают кадр от точки фокуса, поэтому полосы лиц расширяются с учётом
самого сильного зума. Если OpenCV нет или лиц не нашлось, остаются позиции пресета.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

Band = tuple[float, float]

#: Половина высоты блока субтитров (две строки) и плашки, в долях кадра.
CAPTION_HALF = 0.065
CALLOUT_HALF = 0.085
#: Запас вокруг лица: лоб, подбородок, движения головы.
FACE_MARGIN = 0.02

#: Центры, куда можно поставить субтитры, в порядке предпочтения.
CAPTION_SLOTS: dict[str, float] = {"bottom": 0.7, "top": 0.2, "middle": 0.5}
CAPTION_AUTO_ORDER = (0.7, 0.78, 0.5, 0.45, 0.55, 0.22, 0.6, 0.4)
CALLOUT_ORDER = (0.2, 0.13, 0.28, 0.5, 0.4, 0.62, 0.8)


@dataclass(frozen=True, slots=True)
class Layout:
    caption_y: float
    callout_y: float
    faces: tuple[Band, ...] = ()
    position: str = "auto"
    caption_overlap: float = 0.0

    def as_json(self) -> dict[str, object]:
        return {
            "caption_y": round(self.caption_y, 3),
            "callout_y": round(self.callout_y, 3),
            "faces": [[round(top, 3), round(bottom, 3)] for top, bottom in self.faces],
            "position": self.position,
            "caption_overlap": round(self.caption_overlap, 3),
        }


def merge_bands(bands: list[Band]) -> list[Band]:
    merged: list[Band] = []
    for top, bottom in sorted(bands):
        if merged and top <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], bottom))
        else:
            merged.append((top, bottom))
    return merged


def zoom_band(band: Band, *, zoom: float, focus_y: float) -> Band:
    """Полоса лица с учётом зума: точки удаляются от фокуса в `zoom` раз."""
    top, bottom = band
    zoomed_top = focus_y + (top - focus_y) * zoom
    zoomed_bottom = focus_y + (bottom - focus_y) * zoom
    return (max(0.0, min(top, zoomed_top)), min(1.0, max(bottom, zoomed_bottom)))


def overlap(center: float, half: float, bands: list[Band]) -> float:
    top, bottom = center - half, center + half
    return sum(max(0.0, min(bottom, b) - max(top, a)) for a, b in bands)


def _best(order, half: float, bands: list[Band]) -> tuple[float, float]:
    best = order[0]
    best_score = overlap(best, half, bands)
    for center in order[1:]:
        score = overlap(center, half, bands)
        if score < best_score - 1e-6:
            best, best_score = center, score
    return best, best_score


def choose_layout(
    faces: list[Band],
    *,
    position: str = "auto",
    default_caption_y: float = 0.68,
) -> Layout:
    """Позиции субтитров и плашек по найденным лицам и выбору пользователя."""
    bands = merge_bands(
        [(max(0.0, top - FACE_MARGIN), min(1.0, bottom + FACE_MARGIN)) for top, bottom in faces]
    )
    if position in CAPTION_SLOTS:
        caption_y = CAPTION_SLOTS[position]
        caption_overlap = overlap(caption_y, CAPTION_HALF, bands)
    elif bands:
        caption_y, caption_overlap = _best(CAPTION_AUTO_ORDER, CAPTION_HALF, bands)
    else:
        caption_y, caption_overlap = default_caption_y, 0.0

    # Плашка не должна закрывать ни лицо, ни субтитры.
    caption_band = (caption_y - CAPTION_HALF - 0.02, caption_y + CAPTION_HALF + 0.02)
    callout_y, _ = _best(CALLOUT_ORDER, CALLOUT_HALF, merge_bands([*bands, caption_band]))
    return Layout(
        caption_y=caption_y,
        callout_y=callout_y,
        faces=tuple(bands),
        position=position,
        caption_overlap=caption_overlap,
    )


def detect_face_bands(
    source: Path,
    *,
    start_ms: int,
    end_ms: int,
    crop_x: int,
    crop_width: int,
    crop_height: int,
    samples: int = 8,
    zoom: float = 1.0,
    focus_y: float = 0.38,
) -> list[Band]:
    """Вертикальные полосы лиц внутри окна 9:16, в долях высоты кадра."""
    try:
        import cv2  # noqa: PLC0415 - тяжёлый импорт только при рендере
    except ImportError:  # pragma: no cover - зависит от окружения
        return []

    detector = cv2.CascadeClassifier(
        str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
    )
    if detector.empty():  # pragma: no cover
        return []
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():  # pragma: no cover
        return []

    duration = max(1, end_ms - start_ms)
    found: list[Band] = []
    hits = 0
    try:
        for index in range(samples):
            time_ms = start_ms + int(duration * (index + 0.5) / samples)
            capture.set(cv2.CAP_PROP_POS_MSEC, time_ms)
            ok, frame = capture.read()
            if not ok or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = detector.detectMultiScale(
                gray, scaleFactor=1.12, minNeighbors=5, minSize=(40, 40)
            )
            for x, y, width, height in faces:
                center = x + width / 2
                if not crop_x <= center <= crop_x + crop_width:
                    continue
                # Каскад находит только овал лица: добавляем лоб и подбородок.
                top = (y - height * 0.15) / crop_height
                bottom = (y + height * 1.05) / crop_height
                found.append((max(0.0, top), min(1.0, bottom)))
                hits += 1
    finally:
        capture.release()

    if not found:
        return []
    # Одиночные ложные срабатывания не должны сдвигать субтитры.
    bands = merge_bands(found)
    min_hits = max(1, samples // 4)
    stable = [
        band
        for band in bands
        if sum(1 for face in found if face[0] < band[1] and face[1] > band[0]) >= min_hits
    ]
    return [zoom_band(band, zoom=zoom, focus_y=focus_y) for band in stable]


__all__ = [
    "CAPTION_SLOTS",
    "Layout",
    "choose_layout",
    "detect_face_bands",
    "merge_bands",
    "overlap",
    "zoom_band",
]
