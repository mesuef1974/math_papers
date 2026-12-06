"""اعتماديات قراءة الكاميرا (M7.2 أ): OpenCV وnumpy يقرآن رمز ورقة حقيقيًا من صورة كما ستُستعمل.

ليس قياس دقة: الرمز يُرسم من مصفوفة segno نفسها ثم يُدار ويُصغَّر ويُشوَّه منظوره ويُضغط JPEG، فيثبت الاختبار أن
الاعتمادية في القفل تفك الصورة وتقرأ QR بنصه في كل بيئة تثبّت القفل (CI وصورة النشر). مجموعة المرجع وبوابة الدقة
99% صور هواتف حقيقية خارج المستودع (قرار المالك 2026-12-06).
"""

import cv2
import numpy as np
import pytest

from apps.papers import sheet_code
from apps.papers.sheet_code import SavedCopy

GENERATOR = "a1b2c3d4e5f6"  # pragma: allowlist secret — بصمة مولّد مختلقة للاختبار لا سرّ
DIGEST = "0f1e2d3c4b5a"  # pragma: allowlist secret — بصمة نسخة مختلقة للاختبار لا سرّ
# نسخة طالب من اختبار تجريبي محفوظ (3/E): أطول الرموز التي على ورقة تظليل، فهو أكثف QR تقرؤه الكاميرا
COPY = SavedCopy(sheet_code.EXAM, 4321, "B", 98765, GENERATOR, DIGEST)
MODULE_PX = 4  # بكسل لكل وحدة بعد التصغير: أقل من نصف ما تعطيه صورة هاتف لرمز 2.8 سم على A4 (نحو 11)


def _page_with_qr(code: str) -> np.ndarray:
    """صفحة بيضاء رمادية وعليها الرمز بمنطقته الهادئة، بالبكسل لكل وحدة `MODULE_PX`."""
    rows = sheet_code.qr_rows(code)
    modules = np.array([[ch == "1" for ch in row] for row in rows], dtype=bool)
    qr = np.where(modules, 0, 255).astype(np.uint8)
    qr = np.pad(qr, sheet_code.QR_QUIET, constant_values=255)
    qr = cv2.resize(qr, None, fx=MODULE_PX, fy=MODULE_PX, interpolation=cv2.INTER_NEAREST)
    page = np.full((900, 700), 255, dtype=np.uint8)
    top, left = 520, 380  # الرمز عند طرف السطر بعد الشبكة كما في ورقة التظليل
    page[top : top + qr.shape[0], left : left + qr.shape[1]] = qr
    return page


def _as_photo(page: np.ndarray) -> np.ndarray:
    """تشويه صورة هاتف حتمي: دوران 7°، ومنظور مائل، وتغبيش خفيف، وإضاءة غير مستوية، وضغط JPEG بجودة 70."""
    h, w = page.shape
    rotation = cv2.getRotationMatrix2D((w / 2, h / 2), 7, 1.0)
    img = cv2.warpAffine(page, rotation, (w, h), borderValue=255)
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[18, 10], [w - 4, 26], [w - 30, h - 6], [6, h - 22]])
    img = cv2.warpPerspective(img, cv2.getPerspectiveTransform(src, dst), (w, h), borderValue=255)
    img = cv2.GaussianBlur(img, (3, 3), 0.8)
    shade = np.linspace(0.78, 1.0, w, dtype=np.float32)[None, :]  # ظل من جانب الورقة
    img = np.clip(img.astype(np.float32) * shade, 0, 255).astype(np.uint8)
    color = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    ok, jpeg = cv2.imencode(".jpg", color, [cv2.IMWRITE_JPEG_QUALITY, 70])
    assert ok
    return cv2.imdecode(np.frombuffer(jpeg.tobytes(), dtype=np.uint8), cv2.IMREAD_COLOR)


def test_qr_code_is_read_back_from_a_distorted_photo():
    code = sheet_code.encode(COPY)
    photo = _as_photo(_page_with_qr(code))
    assert photo is not None and photo.ndim == 3  # JPEG فُكّ صورة ملونة كما يرسلها الهاتف

    text, points, _ = cv2.QRCodeDetector().detectAndDecode(photo)

    assert points is not None
    assert text == code
    assert sheet_code.decode(text) == COPY  # التوقيع سليم بعد المرور بالصورة


def test_word_qr_png_decodes_and_reads():
    """صورة QR التي يضعها ملف Word (`qr_png`، PNG من segno بلا Pillow) يفكها OpenCV ويقرؤها."""
    code = sheet_code.encode(COPY)
    png = np.frombuffer(sheet_code.qr_png(code, scale=4), dtype=np.uint8)
    img = cv2.imdecode(png, cv2.IMREAD_GRAYSCALE)
    assert img is not None

    text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)

    assert text == code


@pytest.mark.parametrize("blank", [np.full((400, 300), 255, np.uint8), np.zeros((400, 300), np.uint8)])
def test_no_code_reads_as_empty_not_a_guess(blank):
    """صورة بلا رمز تعيد نصًّا فارغًا لا شيئًا يُخمَّن، فيُحيلها القارئ للمعلم."""
    text, _, _ = cv2.QRCodeDetector().detectAndDecode(blank)
    assert text == ""
