"""هندسة ورقة التظليل (M7.2 ب، قرار المالك 2026-12-06): مصدر واحد بالمليمتر لما تطبعه PDF وWord وما تقرؤه الكاميرا.

الإطار W × H مم بأربع علامات ArUco في أركانه (`DICT_4X4_50`)، ومعرّف كل علامة يحمل إصدار الشبكة وركنها
`4 * (GRID_VERSION - 1) + k` (k: 0 أعلى يسار، 1 أعلى يمين، 2 أسفل يمين، 3 أسفل يسار)، فالورقة المطبوعة بتخطيط آخر
لا تُقرأ بهذا ولا تُخمَّن. حول كل علامة هامش أبيض لا يُرسم فيه شيء. الخانات ثابتة بالسعة لا بعدد الأسئلة: عمودان × 10،
والعدد الأقل يملأ العمود الأول ثم الثاني، فموضع الخانة لا يتغيّر بين ورقة وأخرى. ورمز الورقة في صندوق ثابت أسفل الشبكة
ونصه تحته، ليُعاد فكّه من القصاصة المصحَّحة إن فشل في الصورة كلها.

الوحدة نقية بلا Django: `spec()` قاموس صريح يكتبه أمر إدارة ملفًا تقرؤه صفحة الطباعة، و`answer_grid_png` يرسم الإطار
صورة واحدة لملف Word. OpenCV يُستورد داخل الدوال فلا يحمّله من يستورد الثوابت وحدها.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from functools import lru_cache

GRID_VERSION = 1
UNIT = "mm"
WIDTH = 170.0
HEIGHT = 150.0

MARKER_DICTIONARY = "DICT_4X4_50"
MARKER_DICTIONARY_SIZE = 50  # معرّفات القاموس؛ كل إصدار يأخذ أربعة
MARKER_SIZE = 10.0  # ضلع العلامة بحدّها الأسود
MARKER_CELLS = 6  # 4 × 4 بتات وحدّ بخلية من كل جهة
MARKER_QUIET = 3.0  # الهامش الأبيض حول كل علامة
CORNERS = ("top-left", "top-right", "bottom-right", "bottom-left")

COLUMNS = 2
ROWS = 10
CAPACITY = COLUMNS * ROWS
ROW_TOP = 16.0  # أعلى الصف الأول: بعد العلامة العليا وهامشها
ROW_PITCH = 9.0
BUBBLE_DIAMETER = 6.0
BUBBLE_RADIUS = BUBBLE_DIAMETER / 2
STROKE = 0.35  # سمك خط الدائرة
OPTIONS = ("A", "B", "C", "D")  # من اليسار، كترتيب الخيارات في الورقة
COLUMN_OFFSET = 80.0
NUMBER_BOX = (15.0, 25.0)  # مدى رقم السؤال أفقيًا في العمود الأول
BUBBLE_X = (32.0, 42.0, 52.0, 62.0)  # مراكز دوائر العمود الأول
MAX_NUMBER = 99  # رقم السؤال المطبوع رقمان على الأكثر في صندوقه

# الحروف: «inside» داخل الدائرة رماديًّا، أو «above» فوق كل عمود والدوائر فارغة. نمط واحد ثابت، والمواضع والعلامات
# لا تتبعه فتبديله لا يحتاج إصدار تخطيط. «above» بقرار المالك 2026-12-07 من محاكاة صور الهاتف للنمطين (الدائرة
# الفارغة أنظف فيُفصل التظليل الباهت بهامش أوسع)، ويُراجع بصور الهاتف الحقيقية لبوابة القارئ.
LABEL_STYLES = ("inside", "above")
LABEL_STYLE = "above"
LABEL_GRAY = 150  # رمادي حروف «inside» على مقياس 0 (أسود) إلى 255
HEADER_BOX = (10.5, 15.5)  # مدى حروف «above» رأسيًّا: تحت حافة الإطار وفوق الصف الأول
# ارتفاع النص المرسوم بالمليمتر (أقصاه في صندوقه): رقم السؤال وحرف «above»، وحرف «inside» داخل الدائرة بعد إنقاصها
NUMBER_HEIGHT = 3.2
LABEL_HEIGHT = 2.4
LABEL_INSET = 1.2

CODE_BOX = (66.0, 108.0, 28.0)  # x وy أعلى يسار وضلع، والمنطقة الهادئة للرمز داخله
CODE_TEXT_BOX = (
    MARKER_QUIET + MARKER_SIZE + MARKER_QUIET,
    137.0,
    WIDTH - 2 * MARKER_QUIET - MARKER_SIZE,
    142.0,
)

DEFAULT_DPI = 600


class GridCapacityError(ValueError):
    """أسئلة موضوعية أكثر من سعة الشبكة: خطأ صريح لا قصّ."""


@dataclass(frozen=True)
class Box:
    x0: float
    y0: float
    x1: float
    y1: float

    def intersects(self, other: Box) -> bool:
        return self.x0 < other.x1 and other.x0 < self.x1 and self.y0 < other.y1 and other.y0 < self.y1

    def contains(self, other: Box) -> bool:
        return self.x0 <= other.x0 and self.y0 <= other.y0 and other.x1 <= self.x1 and other.y1 <= self.y1

    def grown(self, margin: float) -> Box:
        return Box(self.x0 - margin, self.y0 - margin, self.x1 + margin, self.y1 + margin)


@dataclass(frozen=True)
class Marker:
    id: int
    corner: str
    x: float
    y: float
    size: float
    cells: tuple[str, ...]  # صف لكل سطر خلايا، «1» للداكنة (الحدّ معها) كمصفوفة QR في `sheet_code.qr_rows`

    @property
    def box(self) -> Box:
        return Box(self.x, self.y, self.x + self.size, self.y + self.size)

    @property
    def points(self) -> tuple[tuple[float, float], ...]:
        """زوايا العلامة بترتيب ArUco (أعلى يسار، أعلى يمين، أسفل يمين، أسفل يسار) فيُبنى التصحيح من 16 نقطة."""
        b = self.box
        return ((b.x0, b.y0), (b.x1, b.y0), (b.x1, b.y1), (b.x0, b.y1))


@dataclass(frozen=True)
class Bubble:
    option: str
    cx: float
    cy: float

    @property
    def box(self) -> Box:
        return Box(
            self.cx - BUBBLE_RADIUS, self.cy - BUBBLE_RADIUS, self.cx + BUBBLE_RADIUS, self.cy + BUBBLE_RADIUS
        )


@dataclass(frozen=True)
class Slot:
    slot: int  # موضع الخانة 1..CAPACITY، لا رقم السؤال المطبوع فيها
    column: int
    row: int
    number: Box  # صندوق رقم السؤال
    bubbles: tuple[Bubble, ...]

    @property
    def cy(self) -> float:
        return (self.number.y0 + self.number.y1) / 2


def marker_id(corner: int, version: int = GRID_VERSION) -> int:
    return 4 * (version - 1) + corner


def _marker_origin(corner: int) -> tuple[float, float]:
    near = MARKER_QUIET
    far_x = WIDTH - MARKER_QUIET - MARKER_SIZE
    far_y = HEIGHT - MARKER_QUIET - MARKER_SIZE
    return ((near, near), (far_x, near), (far_x, far_y), (near, far_y))[corner]


@lru_cache(maxsize=MARKER_DICTIONARY_SIZE)
def marker_cells(ident: int) -> tuple[str, ...]:
    """خلايا العلامة من قاموس OpenCV نفسه الذي يكشفها، بحدّها: «1» حيث يرسم `generateImageMarker` أسود."""
    import cv2

    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, MARKER_DICTIONARY))
    image = cv2.aruco.generateImageMarker(dictionary, ident, MARKER_CELLS)
    return tuple("".join("1" if value == 0 else "0" for value in row) for row in image)


def markers() -> tuple[Marker, ...]:
    return tuple(
        Marker(marker_id(k), CORNERS[k], *_marker_origin(k), MARKER_SIZE, marker_cells(marker_id(k)))
        for k in range(len(CORNERS))
    )


def slots() -> tuple[Slot, ...]:
    """كل خانات السعة بمواضعها الثابتة: العمود الأول 1..ROWS ثم الثاني."""
    result = []
    for index in range(CAPACITY):
        column, row = divmod(index, ROWS)
        dx = column * COLUMN_OFFSET
        top = ROW_TOP + row * ROW_PITCH
        cy = top + ROW_PITCH / 2
        number = Box(NUMBER_BOX[0] + dx, top, NUMBER_BOX[1] + dx, top + ROW_PITCH)
        bubbles = tuple(Bubble(option, x + dx, cy) for option, x in zip(OPTIONS, BUBBLE_X, strict=True))
        result.append(Slot(index + 1, column, row, number, bubbles))
    return tuple(result)


@dataclass(frozen=True)
class Header:
    """حرف نمط «above» فوق عمود دوائره: مركزه أفقيًّا مركز الدائرة، وصندوقه مربع بارتفاع `HEADER_BOX`."""

    option: str
    column: int
    cx: float

    @property
    def box(self) -> Box:
        half = (HEADER_BOX[1] - HEADER_BOX[0]) / 2
        return Box(self.cx - half, HEADER_BOX[0], self.cx + half, HEADER_BOX[1])


def headers() -> tuple[Header, ...]:
    return tuple(
        Header(option, column, x + column * COLUMN_OFFSET)
        for column in range(COLUMNS)
        for option, x in zip(OPTIONS, BUBBLE_X, strict=True)
    )


def code_box() -> Box:
    x, y, size = CODE_BOX
    return Box(x, y, x + size, y + size)


def code_text_box() -> Box:
    return Box(*CODE_TEXT_BOX)


def frame() -> Box:
    return Box(0.0, 0.0, WIDTH, HEIGHT)


def spec() -> dict:
    """المواصفة الصريحة التي يكتبها أمر الإدارة ملفًا لصفحة الطباعة، ويطابقها حارس؛ أرقام بالمليمتر وحدها."""
    return {
        "version": GRID_VERSION,
        "unit": UNIT,
        "width": WIDTH,
        "height": HEIGHT,
        "capacity": CAPACITY,
        "columns": COLUMNS,
        "rows": ROWS,
        "bubble_radius": BUBBLE_RADIUS,
        "stroke": STROKE,
        "options": list(OPTIONS),
        "label_style": LABEL_STYLE,
        "label_gray": LABEL_GRAY,
        "number_height": NUMBER_HEIGHT,
        "label_height": LABEL_HEIGHT,
        "label_inset": LABEL_INSET,
        "marker_dictionary": MARKER_DICTIONARY,
        "marker_quiet": MARKER_QUIET,
        "markers": [
            {
                "id": m.id,
                "corner": m.corner,
                "x": m.x,
                "y": m.y,
                "size": m.size,
                "cells": list(m.cells),
                "points": [list(p) for p in m.points],
            }
            for m in markers()
        ],
        "slots": [
            {
                "slot": s.slot,
                "column": s.column,
                "row": s.row,
                "number": asdict(s.number),
                "bubbles": [asdict(b) for b in s.bubbles],
            }
            for s in slots()
        ],
        "headers": [{**asdict(h), "box": asdict(h.box)} for h in headers()],
        "header_box": list(HEADER_BOX),
        "code": {"x": CODE_BOX[0], "y": CODE_BOX[1], "size": CODE_BOX[2], "quiet_included": True},
        "code_text": asdict(code_text_box()),
    }


def spec_json() -> str:
    """نص ملف المواصفة كما يكتبه `write_answer_grid`: ثابت الترتيب بسطر أخير، فالمطابقة بايتًا ببايت."""
    return json.dumps(spec(), ensure_ascii=False, indent=2) + "\n"


# ---------- الرسم لملف Word ----------

_SHIFT = 4  # دقة ما دون البكسل في رسم OpenCV: الإحداثيات × 16
_INK = 0
_PAPER = 255


def check_rows(numbers: Sequence[int], answers: Sequence[int] | None) -> None:
    """ما تسعه الشبكة: يرفضه حارس حمولة الطباعة (422) بالرسالة نفسها قبل أن يرسمه Word أو PDF."""
    if len(numbers) > CAPACITY:
        raise GridCapacityError(
            f"ورقة التظليل تسع {CAPACITY} سؤالًا موضوعيًا على الأكثر، وفي هذه الورقة {len(numbers)}"
        )
    if any(not 1 <= n <= MAX_NUMBER for n in numbers):
        raise ValueError(f"رقم سؤال موضوعي خارج 1..{MAX_NUMBER} في ورقة التظليل")
    if answers is not None and len(answers) != len(numbers):
        raise ValueError("عدد الإجابات لا يساوي عدد الأسئلة")
    if answers is not None and any(not -1 <= a < len(OPTIONS) for a in answers):
        raise ValueError(f"رقم الخيار الصحيح خارج خيارات ورقة التظليل ({len(OPTIONS)})")


def _check(
    numbers: Sequence[int], answers: Sequence[int] | None, qr_rows: Sequence[str], code_text: str
) -> None:
    check_rows(numbers, answers)
    if bool(qr_rows) != bool(code_text):
        raise ValueError("الرمز ونصه معًا أو لا شيء")


def _fit_text(cv2, text: str, box_w: float, box_h: float, thickness: int) -> tuple[float, int, int, int]:
    """أكبر مقياس لخط Hershey يسع فيه النص الصندوق؛ يعيد المقياس والعرض والارتفاع وما تحت السطر بالبكسل."""
    font = cv2.FONT_HERSHEY_SIMPLEX
    (w1, h1), _ = cv2.getTextSize(text, font, 1.0, thickness)
    scale = min(box_w / max(w1, 1), box_h / max(h1, 1))
    while True:
        (w, h), base = cv2.getTextSize(text, font, scale, thickness)
        if (w <= box_w and h + base <= box_h) or scale < 0.05:
            return scale, w, h, base
        scale *= 0.97


def _put_centered(
    cv2, img, text: str, box: Box, s: float, *, color: int, height: float, thickness: int
) -> None:
    """نص بخط Hershey في وسط الصندوق، بارتفاع أقصاه `height` مم ولا يخرج عنه."""
    w_px, h_px = (box.x1 - box.x0) * s, min(height, box.y1 - box.y0) * s
    scale, w, h, base = _fit_text(cv2, text, w_px, h_px, thickness)
    cx, cy = (box.x0 + box.x1) / 2 * s, (box.y0 + box.y1) / 2 * s
    origin = (round(cx - w / 2), round(cy + (h - base) / 2))
    cv2.putText(img, text, origin, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thickness, cv2.LINE_AA)


def render(
    numbers: Sequence[int],
    answers: Sequence[int] | None = None,
    *,
    qr_rows: Sequence[str] = (),
    code_text: str = "",
    dpi: int = DEFAULT_DPI,
    label_style: str = LABEL_STYLE,
):
    """الإطار صورة رمادية (numpy) بالدقة `dpi`. `numbers` رقم كل سؤال موضوعي بترتيبه (الخانة i للسؤال i)،
    و`answers` رقم الخيار الصحيح لكل سؤال (-1 بلا خيار) للمفتاح، و`qr_rows` مصفوفة الرمز بمنطقتها الهادئة
    («1» للداكنة) تملأ صندوقه، و`code_text` نصه تحته."""
    import cv2
    import numpy as np

    _check(numbers, answers, qr_rows, code_text)
    if label_style not in LABEL_STYLES:
        raise ValueError(f"نمط حروف غير معروف: {label_style}")
    s = dpi / 25.4
    img = np.full((round(HEIGHT * s), round(WIDTH * s)), _PAPER, dtype=np.uint8)
    unit = 1 << _SHIFT

    for marker in markers():
        # الخلية بكسلات صحيحة في وسط صندوق العلامة، فلا تتفاوت الخلايا بالتقريب
        cell = max(1, round(marker.size / MARKER_CELLS * s))
        x0 = round((marker.x + marker.size / 2) * s - cell * MARKER_CELLS / 2)
        y0 = round((marker.y + marker.size / 2) * s - cell * MARKER_CELLS / 2)
        for r, row in enumerate(marker.cells):
            for c, dark in enumerate(row):
                if dark == "1":
                    img[y0 + r * cell : y0 + (r + 1) * cell, x0 + c * cell : x0 + (c + 1) * cell] = _INK

    stroke = max(1, round(STROKE * s))
    for index, slot in enumerate(slots()[: len(numbers)]):
        _put_centered(
            cv2, img, str(numbers[index]), slot.number, s, color=_INK, height=NUMBER_HEIGHT, thickness=stroke
        )
        for option, bubble in enumerate(slot.bubbles):
            center = (round(bubble.cx * s * unit), round(bubble.cy * s * unit))
            filled = answers is not None and answers[index] == option
            radius = BUBBLE_RADIUS * s - (0 if filled else stroke / 2)  # الحافة الخارجية عند نصف القطر
            cv2.circle(img, center, round(radius * unit), _INK, -1 if filled else stroke, cv2.LINE_AA, _SHIFT)
            if label_style == "inside" and not filled:
                _put_centered(
                    cv2,
                    img,
                    bubble.option,
                    bubble.box.grown(-LABEL_INSET),
                    s,
                    color=LABEL_GRAY,
                    height=LABEL_HEIGHT,
                    thickness=max(1, stroke // 2),
                )
    if label_style == "above" and numbers:
        used_columns = {slot.column for slot in slots()[: len(numbers)]}
        for header in headers():
            if header.column in used_columns:
                _put_centered(
                    cv2, img, header.option, header.box, s, color=_INK, height=NUMBER_HEIGHT, thickness=stroke
                )

    if qr_rows:
        box = code_box()
        side = (box.x1 - box.x0) * s
        module = math.floor(side / len(qr_rows))
        if module < 1:
            raise ValueError("الرمز أكثف من دقة الصورة")
        x0 = round(box.x0 * s + (side - module * len(qr_rows)) / 2)
        y0 = round(box.y0 * s + (side - module * len(qr_rows)) / 2)
        for r, row in enumerate(qr_rows):
            for c, dark in enumerate(row):
                if dark == "1":
                    img[y0 + r * module : y0 + (r + 1) * module, x0 + c * module : x0 + (c + 1) * module] = (
                        _INK
                    )
        text = code_text_box()
        thin = max(1, stroke // 2)
        _put_centered(cv2, img, code_text, text, s, color=_INK, height=text.y1 - text.y0, thickness=thin)
    return img


def answer_grid_png(
    numbers: Sequence[int],
    answers: Sequence[int] | None = None,
    *,
    qr_rows: Sequence[str] = (),
    code_text: str = "",
    dpi: int = DEFAULT_DPI,
    label_style: str = LABEL_STYLE,
) -> bytes:
    """الإطار صورة PNG لملف Word، تُوضع بعرض `WIDTH` مم بالضبط."""
    import cv2

    img = render(numbers, answers, qr_rows=qr_rows, code_text=code_text, dpi=dpi, label_style=label_style)
    ok, png = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError("تعذّر ترميز صورة ورقة التظليل")
    return png.tobytes()
