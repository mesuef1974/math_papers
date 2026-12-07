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
import string
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from functools import lru_cache

from . import outline_font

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
# رمادي حروف «inside» على مقياس 0 (أسود) إلى 255: أفتح رمادي بتباين 4.5:1 على الأبيض (مراجعة #341). محاكاة صور الهاتف
# التي قارنت النمطين قيست بـ 150، فأرقامها لـ «inside» لا تصدق على هذا الأغمق، ويُعاد قياسه إن عاد النمط.
LABEL_GRAY = 118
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

DEFAULT_DPI = 300  # دقة صورة Word: فوق دقة صورة الهاتف للورقة، ونسخ الطلاب صورة لكل ورقة (مراجعة #341)
# صورة Word بلوحة ألوان (PNG مفهرس، بايت للبكسل): الإطار حبر أسود ورمادي ولون الأرقام على الورق الأبيض وحدها، فتدرّجان
# من الأبيض يسعان حوافه الناعمة بخطأ لا يتجاوز مستوى واحدًا. صورة RGB كانت ثلاثة أضعافها، ولا يضغطها ZIP ملف Word.
RAMP_LEVELS = 128  # درجات كل تدرّج (والتدرّج الواحد 256 حين يكون لون الأرقام رماديًا)
PNG_COMPRESSION = 6  # zlib

# النص بخط الورقة المضمَّن (Noto Naskh Arabic، قرار المالك 2026-12-07): الرقم وحروف الأعمدة بالغامق، وحروف «inside»
# ونص الرمز بالعادي. مقاييسها من ملف الخط نفسه في المواصفة، فتضع صفحة الطباعة النص حيث تضعه صورة Word.
NUMBER_FONT = outline_font.BOLD
LABEL_FONT = outline_font.REGULAR
CODE_FONT = outline_font.REGULAR
DIGITS = "0123456789"
CODE_ALPHABET = string.ascii_letters + DIGITS + "_.-/:"  # محارف رمز الورقة (`sheet_code.CODE_PATTERN`)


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


def _em(font: outline_font.OutlineFont, units: float) -> float:
    return round(units / font.units_per_em, 4)


@lru_cache(maxsize=1)
def font_metrics() -> dict:
    """مقاييس النص من ملفات الخط المضمَّن بنسبة إلى حجمه (em): أعلى الأرقام وحروف الخيارات فوق خط الأساس، وحبر نص الرمز
    وتقدّم كل محرف فيه. يكتبها `spec()` لصفحة الطباعة، ويرسم بها `render`، فالموضع واحد في PDF وWord."""
    number = outline_font.OutlineFont.load(NUMBER_FONT)
    label = outline_font.OutlineFont.load(LABEL_FONT)
    code = outline_font.OutlineFont.load(CODE_FONT)
    glyphs = [code.glyph(c) for c in CODE_ALPHABET]
    return {
        "number": {
            "digit_top": _em(number, max(number.glyph(c).box[3] for c in DIGITS)),
            "letter_top": _em(number, max(number.glyph(c).box[3] for c in OPTIONS)),
        },
        "label": {"letter_top": _em(label, max(label.glyph(c).box[3] for c in OPTIONS))},
        "code": {
            "ink": [_em(code, min(g.box[1] for g in glyphs)), _em(code, max(g.box[3] for g in glyphs))],
            "advances": {c: _em(code, g.advance) for c, g in zip(CODE_ALPHABET, glyphs, strict=True)},
        },
    }


@dataclass(frozen=True)
class TextPlace:
    """موضع نص في الإطار بالمليمتر: حجم الخط (em)، ومركز تقدّمه أفقيًا، وخط أساسه."""

    size: float
    x: float
    baseline: float


def number_place(slot: Slot) -> TextPlace:
    m = font_metrics()["number"]
    box = slot.number
    return TextPlace(NUMBER_HEIGHT / m["digit_top"], (box.x0 + box.x1) / 2, slot.cy + NUMBER_HEIGHT / 2)


def header_place(header: Header) -> TextPlace:
    m = font_metrics()["number"]
    box = header.box
    return TextPlace(NUMBER_HEIGHT / m["letter_top"], header.cx, (box.y0 + box.y1) / 2 + NUMBER_HEIGHT / 2)


def label_place(bubble: Bubble) -> TextPlace:
    height = min(LABEL_HEIGHT, 2 * (BUBBLE_RADIUS - LABEL_INSET))
    return TextPlace(height / font_metrics()["label"]["letter_top"], bubble.cx, bubble.cy + height / 2)


def code_text_place(text: str) -> TextPlace:
    """نص الرمز بأكبر حجم يسع فيه حبره ارتفاع صندوقه وتقدّمه عرضه، في وسطه؛ عرضه المرسوم تقدّمه بالضبط
    (`textLength` في صفحة الطباعة)."""
    m = font_metrics()["code"]
    bottom, top = m["ink"]
    box = code_text_box()
    width = sum(m["advances"][c] for c in text)
    size = min((box.y1 - box.y0) / (top - bottom), (box.x1 - box.x0) / width)
    return TextPlace(size, (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2 + (top + bottom) / 2 * size)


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
        "fonts": font_metrics(),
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


Color = tuple[int, int, int]  # RGB
INK_RGB: Color = (0, 0, 0)


def _bgr(color: Color) -> tuple[int, int, int]:
    return (color[2], color[1], color[0])


def _draw_text(img, text: str, path, place: TextPlace, s: float, color: Color) -> None:
    """النص بحدود حروف الخط المضمَّن مملوءة (حافة ناعمة)، مركز تقدّمه وخط أساسه من `place`، كما يضعه SVG بـ
    `text-anchor="middle"` على خط الأساس."""
    import cv2
    import numpy as np

    font = outline_font.OutlineFont.load(path)
    scale = place.size * s / font.units_per_em  # بكسل لكل وحدة خط
    x = place.x * s - font.advance(text) * scale / 2
    baseline = place.baseline * s
    unit = 1 << _SHIFT
    for char in text:
        glyph = font.glyph(char)
        polygons = [
            np.array(
                [
                    [round((x + gx * scale) * unit), round((baseline - gy * scale) * unit)]
                    for gx, gy in contour
                ],
                dtype=np.int32,
            )
            for contour in glyph.contours
        ]
        if polygons:  # حرفًا حرفًا: الكفاف الداخلي ثقب في حرفه، ولا يمحو تراكب حرفين أحدهما
            cv2.fillPoly(img, polygons, _bgr(color), cv2.LINE_AA, _SHIFT)
        x += glyph.advance * scale


@lru_cache(maxsize=4)
def _static_layer(
    numbers: tuple[int, ...], answers: tuple[int, ...] | None, dpi: int, label_style: str, number_color: Color
):
    """ما لا يتغيّر بين نسخ الطلاب من ورقة واحدة: العلامات والدوائر والأرقام والحروف. نسخ الشعبة (حتى 40 ورقة
    بنموذجين ومفتاحيهما) تأخذ هذه الطبقة نفسها ويُرسم رمز كل نسخة على نسخة منها. للقراءة وحدها."""
    import cv2
    import numpy as np

    s = dpi / 25.4
    img = np.full((round(HEIGHT * s), round(WIDTH * s), 3), _PAPER, dtype=np.uint8)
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
    gray = (LABEL_GRAY, LABEL_GRAY, LABEL_GRAY)
    for index, slot in enumerate(slots()[: len(numbers)]):
        _draw_text(img, str(numbers[index]), NUMBER_FONT, number_place(slot), s, number_color)
        for option, bubble in enumerate(slot.bubbles):
            center = (round(bubble.cx * s * unit), round(bubble.cy * s * unit))
            filled = answers is not None and answers[index] == option
            radius = BUBBLE_RADIUS * s - (0 if filled else stroke / 2)  # الحافة الخارجية عند نصف القطر
            ink = _bgr(INK_RGB)
            cv2.circle(img, center, round(radius * unit), ink, -1 if filled else stroke, cv2.LINE_AA, _SHIFT)
            if label_style == "inside" and not filled:
                _draw_text(img, bubble.option, LABEL_FONT, label_place(bubble), s, gray)
    if label_style == "above" and numbers:
        used_columns = {slot.column for slot in slots()[: len(numbers)]}
        for header in headers():
            if header.column in used_columns:
                _draw_text(img, header.option, NUMBER_FONT, header_place(header), s, number_color)
    img.flags.writeable = False
    return img


def render(
    numbers: Sequence[int],
    answers: Sequence[int] | None = None,
    *,
    qr_rows: Sequence[str] = (),
    code_text: str = "",
    dpi: int = DEFAULT_DPI,
    label_style: str = LABEL_STYLE,
    number_color: Color = INK_RGB,
):
    """الإطار صورة ملونة (numpy بترتيب BGR) بالدقة `dpi`. `numbers` رقم كل سؤال موضوعي بترتيبه (الخانة i للسؤال
    i)، و`answers` رقم الخيار الصحيح لكل سؤال (-1 بلا خيار) للمفتاح، و`qr_rows` مصفوفة الرمز بمنطقتها الهادئة
    («1» للداكنة) تملأ صندوقه، و`code_text` نصه تحته، و`number_color` لون الأرقام وحروف الأعمدة (RGB؛ عنابي الهوية
    من باني Word). العلامات والدوائر والرمز بالحبر الأسود."""
    _check(numbers, answers, qr_rows, code_text)
    if label_style not in LABEL_STYLES:
        raise ValueError(f"نمط حروف غير معروف: {label_style}")
    base = _static_layer(
        tuple(numbers), None if answers is None else tuple(answers), dpi, label_style, tuple(number_color)
    )
    img = base.copy()
    if qr_rows:
        s = dpi / 25.4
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
        _draw_text(img, code_text, CODE_FONT, code_text_place(code_text), s, INK_RGB)
    return img


def answer_grid_png(
    numbers: Sequence[int],
    answers: Sequence[int] | None = None,
    *,
    qr_rows: Sequence[str] = (),
    code_text: str = "",
    dpi: int = DEFAULT_DPI,
    label_style: str = LABEL_STYLE,
    number_color: Color = INK_RGB,
) -> bytes:
    """الإطار صورة PNG لملف Word، تُوضع بعرض `WIDTH` مم بالضبط."""

    img = render(
        numbers,
        answers,
        qr_rows=qr_rows,
        code_text=code_text,
        dpi=dpi,
        label_style=label_style,
        number_color=number_color,
    )
    return indexed_png(img, number_color)


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    import struct
    import zlib

    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def indexed_png(img, number_color: Color = INK_RGB) -> bytes:
    """صورة BGR من `render` بلوحة ألوان من تدرّجين من الأبيض: إلى الأسود، وإلى `number_color`. البكسل الرمادي على
    تدرّج الأسود، والملوّن (حواف الأرقام وحروف الأعمدة وحدها) إلى أقرب التدرّجين بتغطية لونه بالمربعات الصغرى. الأسود
    والأبيض واللون نفسه مداخل مضبوطة في اللوحة."""
    import struct
    import zlib

    import numpy as np

    height, width = img.shape[:2]
    color = np.array(number_color, dtype=np.float32)
    neutral = bool(np.all(color == color[0]))
    gray_levels = 2 * RAMP_LEVELS if neutral else RAMP_LEVELS
    gray_top = gray_levels - 1
    gray_palette = np.rint(np.arange(gray_levels) * 255 / gray_top)
    palette = [np.repeat(gray_palette[:, None], 3, axis=1)]

    # الرمادي (القنوات الثلاث متساوية) يكفيه قناة واحدة: جدول من 256 قيمة إلى درجة التدرّج
    to_gray = np.rint(np.arange(256) * gray_top / 255).astype(np.uint8)
    index = to_gray[img[..., 1]]
    tinted = np.flatnonzero((img[..., 0] != img[..., 1]) | (img[..., 1] != img[..., 2]))  # أسرع من max/min
    if len(tinted):
        rgb = img.reshape(-1, 3)[tinted][:, ::-1].astype(np.float32)
        gray_index = np.rint(rgb.mean(axis=1) * gray_top / 255).astype(np.int32)
        error_gray = np.abs(rgb - gray_palette[gray_index][:, None]).max(axis=1)
        best = gray_index
        if not neutral:
            span = 255 - color
            top = RAMP_LEVELS - 1
            cover = np.clip((255 - rgb) @ span / float(span @ span), 0, 1)
            color_index = np.rint(cover * top).astype(np.int32)
            color_palette = 255 - np.arange(RAMP_LEVELS)[:, None] / top * span[None, :]
            error_color = np.abs(rgb - color_palette[color_index]).max(axis=1)
            best = np.where(error_color < error_gray, gray_levels + color_index, gray_index)
            palette.append(color_palette)
        index.reshape(-1)[tinted] = best
    elif not neutral:
        palette.append(255 - np.arange(RAMP_LEVELS)[:, None] / (RAMP_LEVELS - 1) * (255 - color)[None, :])
    plte = np.clip(np.rint(np.concatenate(palette)), 0, 255).astype(np.uint8)

    rows = np.zeros((height, width + 1), dtype=np.uint8)  # بايت المرشّح 0 أول كل صف
    rows[:, 1:] = index
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0))
        + _png_chunk(b"PLTE", plte.tobytes())
        + _png_chunk(b"IDAT", zlib.compress(rows.tobytes(), PNG_COMPRESSION))
        + _png_chunk(b"IEND", b"")
    )
