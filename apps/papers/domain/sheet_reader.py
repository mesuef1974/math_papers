"""قارئ ورقة التظليل من صورة هاتف (M7.2 ج، قرارات المالك 2026-12-06 و2026-12-08).

الترتيب: العلامات الأربع للإصدار الجاري بمعرّفاتها، ثم تصحيح المنظور من زواياها الست عشرة، ثم الرمز من صندوقه الثابت
(`locate`)؛ ثم يعرف الغلاف عدد الأسئلة من النسخة المطبوعة بوصفة الرمز، فتُقرأ دوائر أول `count` خانة (`read_marks`).
الهندسة كلها من `answer_grid` بالمليمتر: لا رقم منسوخ هنا إلا ما يخص القراءة.

درجة الدائرة قتامة قرصها الداخلي نسبةً إلى الورق حولها (حلقة خارجها)، فلا تتبع إضاءة الصورة ولا لون الطابعة. والحالة
من عتبتين (`EMPTY_MAX` و`FILLED_MIN`): ما دون الأولى فارغ، وما فوق الثانية مظلَّل، وما بينهما ملتبس. السؤال بلا تظليل
«متروك»، وبمظلَّلتين فأكثر «ملغى» كما تقول تعليمات الورقة، وبملتبسة «ملتبس» يُحيل الورقة ولا يُخمَّن. والعتبتان من
محاكاة صور الهاتف (`D:/مصادر أوراق/m72b_measure`)، وتُعايَران بصور الهاتف الحقيقية لبوابة الدقة تعديلَ ثوابت وحده،
والدرجات تُعاد مع كل سؤال لذلك.

كل فشل في الصورة إحالة بسببها لا استثناء. الصورة لا تُحفظ ولا تخرج من هنا: `Page` تحمل الصورة المصحَّحة في الذاكرة
للقراءة وحدها، والنتيجة أرقام. نقية بلا Django، وOpenCV يُستورد داخل الدوال كـ `answer_grid`.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache

from . import answer_grid as g

# الدقة: الصورة المصحَّحة 12 بكسل لكل مم (نحو 7 لكل وحدة رمز)، والصورة الواردة يُصغَّر ضلعها الأطول إلى حد يكفي العلامات
# والرمز ويُبقي الزمن قصيرًا. والبايتات والبكسلات حدّان يمنعان صورة مفخخة من استنفاد الذاكرة.
RECTIFIED_PX_PER_MM = 12.0
MAX_SIDE = 3200
MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 60_000_000

# خطأ إسقاط زوايا العلامات بعد التصحيح (مم): فوقه كشف خاطئ أو ورقة مطوية، فلا يُقرأ موضع دائرة منه.
MAX_REPROJECTION_MM = 0.8

# القرص الداخلي داخل خط الدائرة بهامش، والحلقة المرجعية خارجه في الورق الأبيض (مم من المركز).
INNER_RADIUS = g.BUBBLE_RADIUS - g.STROKE - 0.15
RING = (g.BUBBLE_RADIUS + 0.6, g.BUBBLE_RADIUS + 1.3)

# العتبتان (قتامة نسبية 0..1)، من محاكاة صور الهاتف القاسية (مكتب ودوران 12° ومنظور 5% وظل وتصغير إلى 900 بكسل وJPEG
# 55): الفارغ أقصاه 0.042، والرصاص (حبر 120) 0.27 إلى 0.47، والباهت (150) 0.12 إلى 0.26، والباهت جدًا (180) 0.04 إلى
# 0.14. فالمظلَّل من 0.20 (الرصاص كله وبعض الباهت، والقراءة صحيحة فيهما)، والفارغ إلى 0.08 فلا يُقرأ باهت متروكًا إلا
# أثرًا كأثر الممحاة، وما بينهما يُحيل. المقرَّر نهائيًا من صور الهاتف الحقيقية لبوابة الدقة.
EMPTY_MAX = 0.08
FILLED_MIN = 0.20


class Reason(StrEnum):
    """سبب إحالة الورقة إلى المعلم. أسباب الصورة من هنا، وأسباب الرمز من الغلاف."""

    NOT_IMAGE = "not_image"
    MARKERS_MISSING = "markers_missing"
    OTHER_LAYOUT = "other_layout"
    OLD_LAYOUT = "old_layout"
    CODE_UNREADABLE = "code_unreadable"
    CODE_REJECTED = "code_rejected"
    NOT_ANSWER_SHEET = "not_answer_sheet"
    AMBIGUOUS = "ambiguous"


MESSAGES = {
    Reason.NOT_IMAGE: "الملف ليس صورة تُقرأ",
    Reason.MARKERS_MISSING: "لم تظهر العلامات الأربع في أركان ورقة التظليل كاملة؛ صوّر الورقة كلها مستوية",
    Reason.OTHER_LAYOUT: "ورقة التظليل بتخطيط غير هذا الإصدار",
    Reason.OLD_LAYOUT: "ورقة تظليل مطبوعة قبل إطار العلامات، فتُصحَّح يدويًا",
    Reason.CODE_UNREADABLE: "رمز الورقة لا يُقرأ في الصورة",
    Reason.CODE_REJECTED: "رمز الورقة غير صالح",
    Reason.NOT_ANSWER_SHEET: "الرمز ليس لورقة تظليل اختبار تجريبي",
    Reason.AMBIGUOUS: "في الورقة تظليل باهت أو ملتبس يحتاج المعلم",
}


class MarkState(StrEnum):
    ANSWERED = "answered"
    BLANK = "blank"  # متروك: يُحسب خطأ ولا يُحيل (قرار المالك 2026-12-08)
    CANCELLED = "cancelled"  # تظليل مزدوج: إجابة ملغاة
    AMBIGUOUS = "ambiguous"  # باهت أو ملتبس: يُحيل الورقة


@dataclass(frozen=True)
class Mark:
    state: MarkState
    option: int | None  # رقم الخيار المقروء (0 = A) للمجاب وحده
    scores: tuple[float, ...]  # درجة كل دائرة بترتيب الخيارات، للتشخيص والمعايرة


@dataclass(frozen=True)
class Page:
    """ورقة التظليل بعد التصحيح: الصورة بـ `RECTIFIED_PX_PER_MM` في الذاكرة للقراءة وحدها، ونص الرمز كما قُرئ."""

    rectified: object  # numpy uint8 رمادية بأبعاد الإطار
    code: str


@dataclass(frozen=True)
class Referral:
    reason: Reason

    @property
    def message(self) -> str:
        return MESSAGES[self.reason]


def _decode(data: bytes):
    import cv2
    import numpy as np

    if not data or len(data) > MAX_BYTES:
        return None
    buffer = np.frombuffer(data, dtype=np.uint8)
    try:
        image = cv2.imdecode(buffer, cv2.IMREAD_GRAYSCALE)
    except cv2.error:
        return None
    if image is None or image.size == 0 or image.size > MAX_PIXELS:
        return None
    side = max(image.shape)
    if side > MAX_SIDE:
        scale = MAX_SIDE / side
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return image


def _markers(image) -> dict[int, object]:
    import cv2

    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, g.MARKER_DICTIONARY))
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    corners, ids, _ = cv2.aruco.ArucoDetector(dictionary, params).detectMarkers(image)
    if ids is None:
        return {}
    found: dict[int, object] = {}
    for ident, quad in zip(ids.ravel(), corners, strict=True):
        found.setdefault(int(ident), quad.reshape(4, 2))  # المكرر (انعكاس أو ورقتان) لا يُختار منه
    return found


def _homography(found: dict[int, object]):
    """من الصورة إلى المليمتر بزوايا العلامات الأربع (16 نقطة)، أو None إن تجاوز خطأ الإسقاط حده."""
    import cv2
    import numpy as np

    markers = g.markers()
    src = np.concatenate([found[m.id] for m in markers]).astype(np.float64)
    dst = np.array([p for m in markers for p in m.points], dtype=np.float64)
    h, _ = cv2.findHomography(src, dst, 0)
    if h is None:
        return None
    projected = cv2.perspectiveTransform(src.reshape(-1, 1, 2), h).reshape(-1, 2)
    if float(np.linalg.norm(projected - dst, axis=1).max()) > MAX_REPROJECTION_MM:
        return None
    return h


def read_code(image) -> str:
    """نص QR في الصورة: كاشف ArUco أولًا (قرأ كل إطارات Word المقيسة)، ثم الكاشف التقليدي الذي يفوته بعض الرموز
    النظيفة، ثم الاثنان بعد التكبير مرتين."""
    import cv2

    detectors = (cv2.QRCodeDetectorAruco(), cv2.QRCodeDetector())
    for scaled in (False, True):
        candidate = cv2.resize(image, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC) if scaled else image
        for detector in detectors:
            try:
                text, _, _ = detector.detectAndDecode(candidate)
            except cv2.error:
                continue
            if text:
                return text
    return ""


def locate(data: bytes) -> Page | Referral:
    """الورقة المصحَّحة ورمزها من بايتات صورة، أو إحالة بسببها."""
    import cv2
    import numpy as np

    image = _decode(data)
    if image is None:
        return Referral(Reason.NOT_IMAGE)
    found = _markers(image)
    current = {m.id for m in g.markers()}
    if not current <= found.keys():
        if found.keys() - current:
            return Referral(Reason.OTHER_LAYOUT)
        if not found and read_code(image):
            return Referral(Reason.OLD_LAYOUT)  # رمز بلا إطار علامات: ورقة طُبعت قبل #341
        return Referral(Reason.MARKERS_MISSING)
    h = _homography(found)
    if h is None:
        return Referral(Reason.MARKERS_MISSING)
    k = RECTIFIED_PX_PER_MM
    rectified = cv2.warpPerspective(
        image,
        np.diag([k, k, 1.0]) @ h,
        (round(g.WIDTH * k), round(g.HEIGHT * k)),
        flags=cv2.INTER_LINEAR,
        borderValue=255,
    )
    box = g.code_box()
    crop = rectified[round(box.y0 * k) : round(box.y1 * k), round(box.x0 * k) : round(box.x1 * k)]
    code = read_code(crop) or read_code(image)
    if not code:
        return Referral(Reason.CODE_UNREADABLE)
    rectified.flags.writeable = False
    return Page(rectified, code.strip())


@dataclass(frozen=True)
class _Window:
    half: int
    inner: object  # قناع القرص الداخلي
    ring: object  # قناع الحلقة المرجعية


@lru_cache(maxsize=1)
def _window() -> _Window:
    import numpy as np

    k = RECTIFIED_PX_PER_MM
    half = int(np.ceil(RING[1] * k)) + 1
    yy, xx = np.mgrid[-half : half + 1, -half : half + 1].astype(np.float64) / k
    distance = np.hypot(xx, yy)
    return _Window(half, distance <= INNER_RADIUS, (distance >= RING[0]) & (distance <= RING[1]))


def bubble_score(rectified, cx: float, cy: float) -> float:
    """قتامة القرص الداخلي للدائرة التي مركزها (cx، cy) مم نسبةً إلى وسيط الحلقة البيضاء حولها: 0 ورق، 1 حبر أسود."""
    import numpy as np

    window = _window()
    k = RECTIFIED_PX_PER_MM
    x, y = round(cx * k), round(cy * k)
    patch = rectified[y - window.half : y + window.half + 1, x - window.half : x + window.half + 1].astype(
        np.float64
    )
    paper = float(np.median(patch[window.ring]))
    if paper <= 0:
        return 1.0
    return float(np.clip(1 - patch[window.inner].mean() / paper, 0.0, 1.0))


def classify(scores: tuple[float, ...]) -> Mark:
    """حالة السؤال من درجات دوائره: مظلَّلة واحدة بلا ملتبس مجاب، ومظلَّلتان فأكثر ملغى، وأي ملتبس (ولا مظلَّلتين)
    ملتبس، ولا شيء متروك."""
    filled = [i for i, s in enumerate(scores) if s >= FILLED_MIN]
    unclear = [i for i, s in enumerate(scores) if EMPTY_MAX < s < FILLED_MIN]
    if len(filled) >= 2:
        return Mark(MarkState.CANCELLED, None, scores)
    if unclear:
        return Mark(MarkState.AMBIGUOUS, None, scores)
    if filled:
        return Mark(MarkState.ANSWERED, filled[0], scores)
    return Mark(MarkState.BLANK, None, scores)


def read_marks(page: Page, count: int) -> tuple[Mark, ...]:
    """حالة كل سؤال من أول `count` خانة بترتيب الخانات (الخانة i للسؤال الموضوعي i)."""
    if not 0 <= count <= g.CAPACITY:
        raise ValueError(f"عدد الأسئلة خارج سعة الشبكة ({g.CAPACITY})")
    return tuple(
        classify(tuple(round(bubble_score(page.rectified, b.cx, b.cy), 4) for b in slot.bubbles))
        for slot in g.slots()[:count]
    )
