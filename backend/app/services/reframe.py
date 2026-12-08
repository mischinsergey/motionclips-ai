"""Auto Reframe: расчёт окна кадрирования 9:16 и плавного пути (ТЗ §5.9).

Три режима MVP:
- ``center`` — окно по центру, самый предсказуемый и дешёвый;
- ``manual`` — пользователь задаёт горизонтальное положение окна;
- ``face_follow`` — окно следует за крупнейшим лицом, путь сглаживается, чтобы не было
  дёрганья и резких скачков при кратковременной потере лица.

Планировщик отделён от рендера: его можно проверить числами, не кодируя видео.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import settings

CROP_MODES = ("center", "manual", "face_follow")
TARGET_ASPECT = 9 / 16


@dataclass(slots=True)
class CropWindow:
    """Прямоугольник кадрирования в координатах исходника."""

    width: int
    height: int
    x: int
    y: int


@dataclass(slots=True)
class ReframePlan:
    mode: str
    source_width: int
    source_height: int
    crop: CropWindow
    #: Путь окна: (время от начала клипа, мс; x в пикселях исходника).
    keyframes: list[tuple[int, int]] = field(default_factory=list)
    face_hits: int = 0
    face_samples: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def is_static(self) -> bool:
        return len({x for _, x in self.keyframes}) <= 1


def _even(value: int) -> int:
    return value - (value % 2)


def crop_box(source_width: int, source_height: int) -> tuple[int, int]:
    """Наибольшее окно 9:16, целиком помещающееся в исходник, с чётными сторонами."""
    width = _even(min(source_width, int(round(source_height * TARGET_ASPECT))))
    height = _even(min(source_height, int(round(width / TARGET_ASPECT))))
    if width < 2 or height < 2:
        raise ValueError("source frame is too small for 9:16 cropping")
    return width, height


def max_offset(source_width: int, crop_width: int) -> int:
    return max(0, source_width - crop_width)


def _clamp(value: int, lower: int, upper: int) -> int:
    return max(lower, min(upper, value))


def center_x(source_width: int, crop_width: int) -> int:
    return max_offset(source_width, crop_width) // 2


def manual_x(source_width: int, crop_width: int, offset: float) -> int:
    """offset: 0.0 — левый край, 1.0 — правый, 0.5 — центр."""
    bounded = min(1.0, max(0.0, offset))
    return int(round(bounded * max_offset(source_width, crop_width)))


def smooth_track(
    samples: list[tuple[int, int | None]],
    *,
    source_width: int,
    crop_width: int,
    window: int = 5,
    max_step_px: int = 48,
) -> tuple[list[tuple[int, int]], int]:
    """Сглаживает путь лица: заполняет провалы, усредняет и ограничивает шаг.

    Возвращает ключевые кадры (мс, x) и число сэмплов, где лицо было найдено.
    Ограничение шага — прямая реализация требования «не допускать резких скачков
    при кратковременной потере лица» (ТЗ §5.9).
    """
    found = [(time_ms, x) for time_ms, x in samples if x is not None]
    if not found:
        fallback = center_x(source_width, crop_width)
        return [(0, fallback)], 0

    # 1. Заполняем провалы линейной интерполяцией между найденными точками.
    filled: list[tuple[int, int]] = []
    for time_ms, x in samples:
        if x is not None:
            filled.append((time_ms, x))
            continue
        previous = next((s for s in reversed(found) if s[0] < time_ms), None)
        following = next((s for s in found if s[0] > time_ms), None)
        if previous and following:
            span = following[0] - previous[0]
            ratio = (time_ms - previous[0]) / span if span else 0.0
            filled.append((time_ms, int(round(previous[1] + (following[1] - previous[1]) * ratio))))
        elif previous:
            filled.append((time_ms, previous[1]))
        elif following:
            filled.append((time_ms, following[1]))
        else:  # pragma: no cover - недостижимо: found непустой
            filled.append((time_ms, center_x(source_width, crop_width)))

    # 2. Скользящее среднее.
    averaged: list[tuple[int, int]] = []
    for index, (time_ms, _value) in enumerate(filled):
        left = max(0, index - window // 2)
        right = min(len(filled), index + window // 2 + 1)
        chunk = filled[left:right]
        averaged.append((time_ms, int(round(sum(x for _, x in chunk) / len(chunk)))))

    # 3. Ограничение шага и рамки кадра.
    limit = max_offset(source_width, crop_width)
    result: list[tuple[int, int]] = []
    previous_x: int | None = None
    for time_ms, raw_x in averaged:
        x = _clamp(raw_x - crop_width // 2, 0, limit)
        if previous_x is not None:
            x = _clamp(x, previous_x - max_step_px, previous_x + max_step_px)
            x = _clamp(x, 0, limit)
        result.append((time_ms, x))
        previous_x = x

    return result, len(found)


def detect_face_centers(
    source: Path,
    *,
    start_ms: int,
    end_ms: int,
    sample_ms: int | None = None,
) -> list[tuple[int, int | None]]:
    """Ищет крупнейшее лицо в кадрах-сэмплах. Возвращает (время, центр_x | None).

    Используется каскад Хаара из OpenCV: он есть в комплекте и не требует загрузки моделей.
    Если OpenCV недоступен, возвращается пустой список — рендер корректно откатится к центру.
    """
    try:
        import cv2  # noqa: PLC0415 - тяжёлый импорт только на пути face_follow
    except ImportError:  # pragma: no cover - зависит от окружения
        return []

    step = sample_ms or settings.reframe_face_sample_ms
    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    detector = cv2.CascadeClassifier(str(cascade_path))
    if detector.empty():  # pragma: no cover - повреждённый пакет OpenCV
        return []

    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():  # pragma: no cover - файл уже проверен ffprobe
        return []

    samples: list[tuple[int, int | None]] = []
    try:
        time_ms = max(0, start_ms)
        while time_ms <= end_ms:
            capture.set(cv2.CAP_PROP_POS_MSEC, time_ms)
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = detector.detectMultiScale(
                gray, scaleFactor=1.15, minNeighbors=5, minSize=(48, 48)
            )
            if len(faces) == 0:
                samples.append((time_ms - start_ms, None))
            else:
                # Крупнейшее лицо важнее мелких фоновых.
                x, _y, width, _height = max(faces, key=lambda box: int(box[2]) * int(box[3]))
                samples.append((time_ms - start_ms, int(x + width / 2)))
            time_ms += step
    finally:
        capture.release()
    return samples


def plan_reframe(
    *,
    source: Path,
    source_width: int,
    source_height: int,
    start_ms: int,
    end_ms: int,
    mode: str = "center",
    offset: float = 0.5,
) -> ReframePlan:
    """Строит план кадрирования для клипа."""
    if mode not in CROP_MODES:
        mode = "center"
    width, height = crop_box(source_width, source_height)
    crop = CropWindow(width=width, height=height, x=center_x(source_width, width), y=0)

    if mode == "center":
        return ReframePlan(
            mode=mode,
            source_width=source_width,
            source_height=source_height,
            crop=crop,
            keyframes=[(0, crop.x)],
        )

    if mode == "manual":
        x = manual_x(source_width, width, offset)
        crop.x = x
        return ReframePlan(
            mode=mode,
            source_width=source_width,
            source_height=source_height,
            crop=crop,
            keyframes=[(0, x)],
        )

    samples = detect_face_centers(source, start_ms=start_ms, end_ms=end_ms)
    keyframes, hits = smooth_track(
        samples,
        source_width=source_width,
        crop_width=width,
        window=settings.reframe_smoothing_window,
    )
    warnings: list[str] = []
    if not samples or hits == 0:
        warnings.append("no_face_detected")
        keyframes = [(0, center_x(source_width, width))]
    elif hits < len(samples) / 2:
        warnings.append("face_partially_detected")

    return ReframePlan(
        mode=mode,
        source_width=source_width,
        source_height=source_height,
        crop=crop,
        keyframes=keyframes or [(0, center_x(source_width, width))],
        face_hits=hits,
        face_samples=len(samples),
        warnings=warnings,
    )
