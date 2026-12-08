"""تشويه صورة هاتف حتمي مشترك لاختبارات قراءة الكاميرا (M7.2): الرمز وحده، وورقة التظليل بعلاماتها ودوائرها.

ليس قياس دقة: مجموعة المرجع وبوابة الدقة صور هواتف حقيقية خارج المستودع (قرار المالك 2026-12-06).
"""

from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import numpy as np

from apps.papers.domain.answer_grid import BUBBLE_RADIUS

ROTATION_DEGREES = 7
# المنظور المائل بنسبة من ضلعي الصفحة (كانت إزاحات بالبكسل لصفحة 700 × 900 فبقيت كما هي لها)
_SKEW = ((18 / 700, 10 / 900), (-4 / 700, 26 / 900), (-30 / 700, -6 / 900), (6 / 700, -22 / 900))
JPEG_QUALITY = 70


def as_photo(page: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """دوران 7°، ومنظور مائل، وتغبيش خفيف، وإضاءة غير مستوية، وضغط JPEG بجودة 70. يعيد الصورة ملونة كما يرسلها
    الهاتف، ومصفوفة 3 × 3 تنقل نقطة الصفحة (بالبكسل) إلى موضعها في الصورة، فيُقاس التصحيح على الحقيقة لا على
    ما يظنه القارئ."""
    h, w = page.shape
    rotation = np.vstack([cv2.getRotationMatrix2D((w / 2, h / 2), ROTATION_DEGREES, 1.0), [0, 0, 1]])
    img = cv2.warpAffine(page, rotation[:2], (w, h), borderValue=255)
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[x + dx * w, y + dy * h] for (x, y), (dx, dy) in zip(src, _SKEW, strict=True)])
    perspective = cv2.getPerspectiveTransform(src, dst)
    img = cv2.warpPerspective(img, perspective, (w, h), borderValue=255)
    img = cv2.GaussianBlur(img, (3, 3), 0.8)
    shade = np.linspace(0.78, 1.0, w, dtype=np.float32)[None, :]  # ظل من جانب الورقة
    img = np.clip(img.astype(np.float32) * shade, 0, 255).astype(np.uint8)
    color = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    ok, jpeg = cv2.imencode(".jpg", color, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    assert ok
    photo = cv2.imdecode(np.frombuffer(jpeg.tobytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
    return photo, perspective @ rotation


def jpeg(image: np.ndarray, quality: int = 90) -> bytes:
    """الصورة بايتات JPEG كما يرفعها الهاتف."""
    ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    assert ok
    return data.tobytes()


@dataclass(frozen=True)
class Pen:
    """شدة تظليل بقلم: رمادي الحبر، ونصف قطر التظليل نسبةً إلى الدائرة، وكثافة الخطوط (محاكاة M7.2 ب نفسها)."""

    name: str
    ink: int
    cover: float
    density: float


HEAVY = Pen("ثقيل", 25, 1.00, 1.00)
BLUE = Pen("قلم أزرق", 85, 0.90, 0.90)
PENCIL = Pen("رصاص", 120, 0.85, 0.75)
FAINT = Pen("باهت", 150, 0.70, 0.60)
PENS = (HEAVY, BLUE, PENCIL)  # ما يُقرأ؛ والباهت يُحال


def shade(
    page: np.ndarray, centers: Sequence[tuple[float, float]], radius: float, pen: Pen, seed: int = 7
) -> np.ndarray:
    """تظليل بشري مصطنع حتمي لكل مركز (بكسل) في صفحة رمادية: قطع ناقص مزاح قليلًا عن المركز ومائل، مملوء بخطوط
    متوازية بسمك القلم وفجوات بينها وضغط غير مستوٍ. `radius` نصف قطر الدائرة بالبكسل."""
    rng = np.random.default_rng(seed)
    out = page.astype(np.float32)
    pixels_per_mm = radius / BUBBLE_RADIUS
    width = max(1, round(0.5 * pixels_per_mm))
    for x, y in centers:
        cx, cy = x + rng.uniform(-0.25, 0.25) * radius, y + rng.uniform(-0.25, 0.25) * radius
        a = pen.cover * radius * rng.uniform(0.92, 1.08)
        b = a * rng.uniform(0.85, 1.0)
        size = int(2 * radius + 8)
        ox, oy = int(cx) - size // 2, int(cy) - size // 2
        ellipse = np.zeros((size, size), np.uint8)
        cv2.ellipse(
            ellipse,
            (size // 2, size // 2),
            (round(a), round(b)),
            rng.uniform(0, 180),
            0,
            360,
            255,
            -1,
            cv2.LINE_AA,
        )
        strokes = np.zeros_like(ellipse)
        tilt = np.deg2rad(rng.uniform(-25, 25))
        dx, dy = np.cos(tilt), np.sin(tilt)
        for t in np.arange(-size, size, width / pen.density):
            if rng.random() < 0.08 * (1.2 - pen.density):
                continue  # ضربة ناقصة
            p0 = (int(size / 2 - t * dy - size * dx), int(size / 2 + t * dx - size * dy))
            p1 = (int(size / 2 - t * dy + size * dx), int(size / 2 + t * dx + size * dy))
            cv2.line(strokes, p0, p1, 255, width, cv2.LINE_AA)
        alpha = (ellipse.astype(np.float32) / 255) * (strokes.astype(np.float32) / 255)
        alpha *= rng.uniform(0.85, 1.0, alpha.shape).astype(np.float32)
        ink = pen.ink + rng.normal(0, 6, alpha.shape).astype(np.float32)
        patch = out[oy : oy + size, ox : ox + size]
        out[oy : oy + size, ox : ox + size] = np.minimum(patch, patch * (1 - alpha) + ink * alpha)
    return np.clip(out, 0, 255).astype(np.uint8)


def docx_frames(data: bytes, width_cm: float, *, color: bool = False) -> list[np.ndarray]:
    """صور ملف Word التي عرضها `width_cm` بالضبط (إطار ورقة التظليل) بترتيبها في المتن، رمادية كما تقرؤها الكاميرا
    (أو بألوانها BGR مع `color`)."""
    import io

    from docx import Document
    from docx.shared import Cm

    doc = Document(io.BytesIO(data))
    frames = []
    for shape in doc.inline_shapes:
        if shape.width != Cm(width_cm):
            continue
        blip = shape._inline.graphic.graphicData.pic.blipFill.blip
        blob = doc.part.related_parts[blip.embed].blob
        flags = cv2.IMREAD_COLOR if color else cv2.IMREAD_GRAYSCALE
        frames.append(cv2.imdecode(np.frombuffer(blob, dtype=np.uint8), flags))
    return frames
