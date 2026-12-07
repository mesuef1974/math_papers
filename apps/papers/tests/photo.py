"""تشويه صورة هاتف حتمي مشترك لاختبارات قراءة الكاميرا (M7.2): الرمز وحده، وورقة التظليل بعلاماتها ودوائرها.

ليس قياس دقة: مجموعة المرجع وبوابة الدقة صور هواتف حقيقية خارج المستودع (قرار المالك 2026-12-06).
"""

import cv2
import numpy as np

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
