"""رسم المنحنيات على صورة PNG رمادية بلا أي اعتماد خارجي، بالأسلوب نفسه لـ GraphPlot.vue.

الوورد لا يعرض SVG بثبات، فنرسم الشبكة والمحورين والمنحنيات والنقاط المفتوحة والمغلقة بمضاعفة
3 بكسلات لكل بكسل CSS (≈ 288 نقطة في البوصة)، والأرقام بخطوط متجهية صغيرة (0-9 و − و x و y)، وحروف تسميات الأشكال في letters.py.
"""

from __future__ import annotations

import math
import struct
import zlib
from typing import Any

from ..domain import arabic_shaping, axis_names, outline_font
from ..domain.figure_layout import Point, triangle_layout
from ..domain.graphs import (
    COMPACT_UNIT,
    GLYPH_ADVANCE,
    LABEL_CHAR_WIDTH,
    LABEL_SIZE,
    TRIANGLE_SIDE,
    TRIANGLE_SIDE_COMPACT,
    is_number_line,
    is_triangle,
)
from .letters import LETTERS

K = 3  # بكسل صورة لكل بكسل CSS
PAD = 22
LINE_HEIGHT = 48  # ارتفاع رسم خط الأعداد
LINE_AXIS = 18  # موضع الخط من أعلى الرسم؛ الأعداد تحته
INK = 0  # أسود
SHADE = 217  # رمادي المنطقة المظللة؛ النص الأسود فوقه مقروء في الطباعة
GRID = 153  # رمادي الشبكة
# محور الدوران (قرار المالك 2026-12-08): شرطة ونقطة بالحبر في كل المخرجات، فلا يُخلط بمنحنى مصمت (2.2) ولا بالمستقيم
# المساعد المتقطع (6 و5)؛ السماكة والنمط ببكسل CSS (شرطة، فجوة، نقطة، فجوة)، ويطابقهما ROTATION_AXIS في
# frontend/src/utils/graphTicks.ts (يحرس تطابقهما GraphPlot.test.ts). الغطاء الدائري يزيد كل قطعة سماكتها.
ROTATION_AXIS = 1.8
ROTATION_DASH = (12, 4.5, 1, 4.5)
# تسمية محور الدوران (قرار المالك 2026-12-08، متابعة #348): خارج الشبكة عند طرف خطها، والصورة تتسع لها فلا تغطي منحنى
# ولا منطقة ولا نقطة ولا رقمًا. فجوة الصندوق عن الشبكة وعن سهمي المحورين واسميهما، وهامش ثابت عند كل حافة تتسع، وصندوق
# اسم المحور الإحداثي (عرضه وما فوق خطه الأساسي وما تحته) ببكسل CSS؛ يطابقها ROTATION_LABEL في graphTicks.ts.
ROTATION_LABEL_GAP = 4
ROTATION_LABEL_MARGIN = 4
AXIS_NAME_WIDTH = 12
AXIS_NAME_ABOVE = 12
AXIS_NAME_BELOW = 4
GLYPH_SAMPLES = 4  # عيّنات رأسية لكل بكسل في ملء حروف النص العربي
SOFT = 85  # رمادي أرقام المحاور
# أرقام المحورين ببكسل CSS: (ارتفاع الرقم، بُعد سطر أرقام x تحت المحور، بُعد أرقام y يسار المحور). المصغّر أصغر
# وأقرب إلى المحورين (قرار المالك 2026-12-05): هالة −1 على محور y لا تقص −1 على محور x ولا تقطع خط الشبكة عند
# x = −1، والكبير كما كان. GraphPlot.vue يتبعها بخط 12px للكبير و10px للمصغّر.
TICK_LAYOUT = {False: (8.6, 15, 6), True: (7.2, 11.5, 3.5)}

# حروف متجهية على صندوق عرضه 4 وارتفاعه 6 (الرأس للأسفل)، كل حرف خطوط متعددة النقاط.
_SIX = [
    (3.6, 0.4),
    (2.5, 0),
    (1, 0),
    (0, 1.4),
    (0, 5),
    (1, 6),
    (3, 6),
    (4, 5),
    (4, 3.6),
    (3, 2.8),
    (1, 2.8),
    (0, 3.6),
]
GLYPHS: dict[str, list[list[tuple[float, float]]]] = {
    "0": [[(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0)]],
    "1": [[(1, 1.2), (2.2, 0), (2.2, 6)], [(1, 6), (3.4, 6)]],
    "2": [[(0, 1), (1, 0), (3, 0), (4, 1), (4, 2.2), (0, 6), (4, 6)]],
    "3": [
        [(0, 0.6), (1, 0), (3, 0), (4, 1), (4, 2), (3, 3), (1.5, 3)],
        [(3, 3), (4, 4), (4, 5), (3, 6), (1, 6), (0, 5.4)],
    ],
    "4": [[(3, 6), (3, 0), (0, 4), (4, 4)]],
    "5": [[(4, 0), (0.4, 0), (0, 3), (2.6, 2.6), (4, 3.8), (4, 5), (3, 6), (1, 6), (0, 5.2)]],
    "6": [_SIX],
    "7": [[(0, 0), (4, 0), (1.6, 6)]],
    "8": [
        [(1, 0), (3, 0), (4, 1), (4, 2), (3, 3), (1, 3), (0, 2), (0, 1), (1, 0)],
        [(1, 3), (0, 4), (0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3)],
    ],
    "9": [[(4 - x, 6 - y) for x, y in _SIX]],
    "-": [[(0.5, 3), (3.5, 3)]],
    "x": [[(0, 1.5), (4, 6)], [(4, 1.5), (0, 6)]],
    "y": [[(0, 1.5), (2, 6)], [(4, 1.5), (1, 8)]],
}
GLYPHS |= LETTERS  # x وy السابقتان خارج letters.py فلا يتغير رسم المحاور
GLYPHS["−"] = GLYPHS["-"]
DESCENDERS = frozenset("gjpqy")


class Canvas:
    def __init__(self, width: int, height: int) -> None:
        self.w, self.h = width, height
        self.buf = bytearray(b"\xff" * (width * height))

    def darken(self, x: int, y: int, cover: float, level: int) -> None:
        if 0 <= x < self.w and 0 <= y < self.h and cover > 0:
            index = y * self.w + x
            target = 255 - min(cover, 1.0) * (255 - level)
            if target < self.buf[index]:
                self.buf[index] = int(target)

    def lighten(self, x: int, y: int, cover: float) -> None:
        if 0 <= x < self.w and 0 <= y < self.h and cover > 0:
            index = y * self.w + x
            self.buf[index] = int(self.buf[index] + (255 - self.buf[index]) * min(cover, 1.0))

    def disc(self, cx: float, cy: float, radius: float, level: int) -> None:
        for y in range(int(cy - radius - 1), int(cy + radius + 2)):
            for x in range(int(cx - radius - 1), int(cx + radius + 2)):
                self.darken(x, y, radius + 0.5 - math.hypot(x + 0.5 - cx, y + 0.5 - cy), level)

    def ring(self, cx: float, cy: float, radius: float, width: float) -> None:
        for y in range(int(cy - radius - width - 1), int(cy + radius + width + 2)):
            for x in range(int(cx - radius - width - 1), int(cx + radius + width + 2)):
                dist = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
                if dist < radius - width / 2:
                    self.lighten(x, y, 1.0)
                self.darken(x, y, width / 2 + 0.5 - abs(dist - radius), INK)

    def rect(self, x0: float, y0: float, x1: float, y1: float, level: int | None) -> None:
        """مستطيل مصمت؛ level=None يعني أبيض (هالة خلف الأرقام)."""
        for y in range(max(int(y0), 0), min(int(y1) + 1, self.h)):
            row = y * self.w
            for x in range(max(int(x0), 0), min(int(x1) + 1, self.w)):
                if level is None:
                    self.buf[row + x] = 255
                else:
                    self.buf[row + x] = min(self.buf[row + x], level)

    def fill(self, corners: list[tuple[float, float]], level: int) -> None:
        """مضلع مصمت بقاعدة الزوجي والفردي على مراكز البكسلات."""
        edges = list(zip(corners, corners[1:] + corners[:1], strict=True))
        ys = [y for _, y in corners]
        for y in range(max(int(min(ys)), 0), min(int(max(ys)) + 1, self.h)):
            cy = y + 0.5
            crossings = sorted(
                x0 + (cy - y0) * (x1 - x0) / (y1 - y0)
                for (x0, y0), (x1, y1) in edges
                if (y0 <= cy) != (y1 <= cy)
            )
            for start, end in zip(crossings[::2], crossings[1::2], strict=True):
                for x in range(max(round(start), 0), min(round(end), self.w)):
                    self.darken(x, y, 1.0, level)

    def line(
        self,
        p0: tuple[float, float],
        p1: tuple[float, float],
        width: float,
        level: int = INK,
        dash: tuple[float, ...] | None = None,
    ) -> None:
        """dash أطوال متناوبة (مرسوم، فارغ، ...) تتكرر من أول الخط؛ طرف القطعة المرسومة منها."""
        length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if length == 0:
            return
        step = 0.5
        count = int(length / step) + 1
        radius = width / 2
        for i in range(count + 1):
            d = min(i * step, length)
            if dash and not dash_on(d % sum(dash), dash):
                continue
            t = d / length
            self.disc(p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t, radius, level)

    def polyline(
        self,
        points: list[tuple[float, float]],
        width: float,
        level: int = INK,
        dash: tuple[float, ...] | None = None,
    ) -> None:
        for a, b in zip(points, points[1:], strict=False):
            self.line(a, b, width, level, dash)

    def triangle(self, a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> None:
        xs, ys = (a[0], b[0], c[0]), (a[1], b[1], c[1])

        def inside(px: float, py: float) -> bool:
            d1 = (px - b[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (py - b[1])
            d2 = (px - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (py - c[1])
            d3 = (px - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (py - a[1])
            return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))

        for y in range(int(min(ys)) - 1, int(max(ys)) + 2):
            for x in range(int(min(xs)) - 1, int(max(xs)) + 2):
                hits = sum(inside(x + (i + 0.5) / 3, y + (j + 0.5) / 3) for i in range(3) for j in range(3))
                self.darken(x, y, hits / 9, INK)

    def text(
        self,
        value: str,
        x: float,
        baseline: float,
        size: float,
        level: int,
        anchor: str = "start",
        halo: bool = True,
    ) -> None:
        """size = ارتفاع الرقم بالبكسل؛ anchor: start | middle | end (من اليسار)."""
        unit = size / 6
        left, _ = text_span(value, x, size, anchor)
        top = baseline - size
        if halo:
            self.rect(*text_box(value, x, baseline, size, anchor), None)
        for index, char in enumerate(value):
            ox = left + index * GLYPH_ADVANCE * unit
            for stroke in GLYPHS.get(char, []):
                self.polyline(
                    [(ox + gx * unit, top + gy * unit) for gx, gy in stroke], max(unit * 0.62, 1.8), level
                )

    def fill_rings(self, rings: list[list[tuple[float, float]]], level: int) -> None:
        """كفافات حرف مملوءة بقاعدة اللفّ غير الصفري (الثقوب بعكس اتجاه الكفاف الخارجي) وبحافة ناعمة: أربع عيّنات
        رأسية لكل بكسل وتغطية أفقية دقيقة. للنص العربي المرسوم بحدود الحروف (`outline_text`)."""
        edges = [
            (x0, y0, x1, y1)
            for ring in rings
            for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1], strict=True)
            if y0 != y1
        ]
        if not edges:
            return
        ys = [e[1] for e in edges] + [e[3] for e in edges]
        for y in range(max(int(min(ys)), 0), min(int(max(ys)) + 1, self.h)):
            cover: dict[int, float] = {}
            for sample in range(GLYPH_SAMPLES):
                cy = y + (sample + 0.5) / GLYPH_SAMPLES
                crossings = sorted(
                    (x0 + (cy - y0) * (x1 - x0) / (y1 - y0), 1 if y1 > y0 else -1)
                    for x0, y0, x1, y1 in edges
                    if (y0 <= cy) != (y1 <= cy)
                )
                winding, start = 0, 0.0
                for x, step in crossings:
                    before, winding = winding, winding + step
                    if before == 0:
                        start = x
                    elif winding == 0:
                        for px in range(math.floor(start), math.floor(x) + 1):
                            cover[px] = cover.get(px, 0.0) + min(x, px + 1) - max(start, px)
            for px, amount in cover.items():
                self.darken(px, y, amount / GLYPH_SAMPLES, level)

    def outline_text(self, value: str, cx: float, baseline: float, size: float, level: int) -> None:
        """نص (يُشكَّل ويُرتَّب للعرض بـ `arabic_shaping.visual`) بحدود حروف خط الورقة، مركزه الأفقي cx وخط أساسه
        baseline وحجمه size (em) بالبكسل. الدالة الواحدة لكل نص عربي في الصورة."""
        font = outline_font.OutlineFont.load(axis_names.FONT)
        scale = size / font.units_per_em
        shown = arabic_shaping.visual(value)
        x = cx - sum(font.glyph(char).advance for char in shown) * scale / 2
        for char in shown:
            glyph = font.glyph(char)
            rings = [
                [(x + gx * scale, baseline - gy * scale) for gx, gy in contour] for contour in glyph.contours
            ]
            if rings:
                self.fill_rings(rings, level)
            x += glyph.advance * scale

    def png(self) -> bytes:
        raw = b"".join(b"\x00" + bytes(self.buf[y * self.w : (y + 1) * self.w]) for y in range(self.h))

        def chunk(kind: bytes, data: bytes) -> bytes:
            body = kind + data
            return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

        dpi = round(96 * K / 0.0254)
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 0, 0, 0, 0))
            + chunk(b"pHYs", struct.pack(">IIB", dpi, dpi, 1))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b"")
        )


def dash_on(offset: float, dash: tuple[float, ...]) -> bool:
    """هل الموضع offset (داخل دورة النمط) في قطعة مرسومة؟ القطع المرسومة في المواضع الزوجية، وطرفها منها."""
    end = 0.0
    for index, part in enumerate(dash):
        end += part
        if offset <= end:
            return index % 2 == 0
    return False


def text_span(value: str, x: float, size: float, anchor: str = "start") -> tuple[float, float]:
    """(يسار النص، عرضه) بالبكسل؛ size ارتفاع الرقم وanchor: start | middle | end."""
    unit = size / 6
    width = len(value) * GLYPH_ADVANCE * unit - (GLYPH_ADVANCE - 4) * unit
    return x - (width / 2 if anchor == "middle" else width if anchor == "end" else 0), width


def text_box(
    value: str, x: float, baseline: float, size: float, anchor: str = "start"
) -> tuple[float, float, float, float]:
    """صندوق هالة النص البيضاء (يسار، أعلى، يمين، أسفل) بالبكسل: ما يمحوه `Canvas.text` تحت حروفه."""
    unit = size / 6
    left, width = text_span(value, x, size, anchor)
    return (
        left - unit,
        baseline - size - unit,
        left + width + unit,
        baseline + unit * (3 if DESCENDERS & set(value) else 1),
    )


Box = tuple[float, float, float, float]


def _meets(a: Box, b: Box, gap: float) -> bool:
    """هل يتقاطع الصندوقان أو يقربان أقل من gap؟"""
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def rotation_layout(graph: dict[str, Any], compact: bool = False) -> dict[str, Any]:
    """تخطيط تسميات محور الدوران، المصدر الواحد لصورة Word (توأمه rotationLayout في graphTicks.ts) ببكسل CSS.

    الأفقي y = c تسميته يمين نهاية الشبكة بفجوة ثابتة ومنتصفها الرأسي على الخط، والرأسي x = c فوق أعلى الشبكة
    ومنتصفها الأفقي على الخط؛ وإن قاربت سهم المحور الإحداثي أو اسمه أُزيحت إلى الخارج (يمينًا للأفقي وأعلى للرأسي).
    عرض الصندوق من أقصى تقدّم للحروف (`GLYPH_ADVANCE`) وارتفاعه من ارتفاع الرقم، فهو حدٌّ أعلى لنص Word والشاشة معًا.
    تتسع الصورة من كل جهة يخرج منها صندوق، والإحداثيات المعادة بعد الإزاحة `shift` (يسار، أعلى).
    يعيد width وheight (بعد الاتساع) وshift وlabels: كل تسمية text وx وbaseline وanchor وbox وsize.
    """
    x_min, x_max, y_min, y_max = graph["window"]
    unit = COMPACT_UNIT if compact else 26
    width, height = (x_max - x_min) * unit + PAD * 2, (y_max - y_min) * unit + PAD * 2

    def ox(v: float) -> float:
        return PAD + (v - x_min) * unit

    def oy(v: float) -> float:
        return PAD + (y_max - v) * unit

    digit = TICK_LAYOUT[compact][0]
    cell = digit / 6
    gap = ROTATION_LABEL_GAP
    name_top, name_bottom = AXIS_NAME_ABOVE, AXIS_NAME_BELOW
    obstacles: list[Box] = [
        (ox(x_max), oy(0) - 4.5, ox(x_max) + 10, oy(0) + 4.5),  # رأس سهم x
        (
            ox(x_max) + 6,
            oy(0) - 8 - name_top,
            ox(x_max) + 6 + AXIS_NAME_WIDTH,
            oy(0) - 8 + name_bottom,
        ),  # اسم x
        (ox(0) - 4.5, oy(y_max) - 10, ox(0) + 4.5, oy(y_max)),  # رأس سهم y
        (
            ox(0) + 8,
            oy(y_max) - 4 - name_top,
            ox(0) + 8 + AXIS_NAME_WIDTH,
            oy(y_max) - 4 + name_bottom,
        ),  # اسم y
    ]
    names = _axis_name_boxes(graph, compact, ox, oy)
    if names:  # اسما المحورين الحقيقيان بدل صندوقَي x وy الثابتين، فلا تتقاطع تسمية دوران معهما
        obstacles = [obstacles[0], obstacles[2], *(item["box"] for item in names)]
    labels: list[dict[str, Any]] = []
    for kind, at, text in graph.get("axes", []):
        if not text:
            continue
        w, h = len(text) * GLYPH_ADVANCE * cell + 2 * cell, digit + 6 * cell
        if kind == "y":
            box = (ox(x_max) + gap, oy(at) - h / 2, ox(x_max) + gap + w, oy(at) + h / 2)
            for _ in obstacles:  # الإزاحة تُعاد حتى لا يبقى تقاطع (كل إزاحة تتجاوز سهمًا أو اسمًا)
                for obstacle in obstacles:
                    if _meets(box, obstacle, gap):
                        box = (obstacle[2] + gap, box[1], obstacle[2] + gap + w, box[3])
            anchor, x = "start", box[0] + cell
        else:
            box = (ox(at) - w / 2, oy(y_max) - gap - h, ox(at) + w / 2, oy(y_max) - gap)
            for _ in obstacles:
                for obstacle in obstacles:
                    if _meets(box, obstacle, gap):
                        box = (box[0], obstacle[1] - gap - h, box[2], obstacle[1] - gap)
            anchor, x = "middle", (box[0] + box[2]) / 2
        labels.append(
            {
                "text": text,
                "x": x,
                "baseline": box[1] + digit + 3 * cell,
                "anchor": anchor,
                "box": box,
                "size": digit,
            }
        )
    margin = ROTATION_LABEL_MARGIN
    placed = [*labels, *names]  # الصورة تتسع لكل صندوق يخرج منها: تسميات الدوران واسما المحورين
    left = max((math.ceil(margin - b["box"][0]) for b in placed if b["box"][0] < 0), default=0)
    top = max((math.ceil(margin - b["box"][1]) for b in placed if b["box"][1] < 0), default=0)
    right = max((math.ceil(b["box"][2] - width + margin) for b in placed if b["box"][2] > width), default=0)
    bottom = max(
        (math.ceil(b["box"][3] - height + margin) for b in placed if b["box"][3] > height), default=0
    )
    for item in placed:
        a, b, c, d = item["box"]
        item["box"] = (a + left, b + top, c + left, d + top)
        item["x"] += left
        item["baseline"] += top
    return {
        "width": width + left + right,
        "height": height + top + bottom,
        "shift": (left, top),
        "labels": labels,
        "names": names,
    }


def _axis_name_boxes(graph: dict[str, Any], compact: bool, ox, oy) -> list[dict[str, Any]]:
    """صندوقا اسمي المحورين خارج الشبكة عند رأسي سهميهما (ببكسل CSS قبل الإزاحة)، أو فارغة بلا `axis_names`.

    الأفقي يمين طرف سهم المحور السيني بفجوة ومنتصفه الرأسي على الخط، والرأسي فوق طرف سهم المحور الصادي بفجوة ومنتصفه
    الأفقي على الخط. مركز النص مركز صندوقه في الإخراجين (توأمه `axisNameBoxes` في graphTicks.ts).
    """
    given = graph.get("axis_names")
    if not given:
        return []
    x_min, x_max, y_min, y_max = graph["window"]
    size = axis_names.NAME_SIZE[compact]
    horizontal, vertical = given
    boxes = []
    w, h = axis_names.box_size(horizontal, size)
    left = ox(x_max) + axis_names.ARROW + axis_names.GAP
    top = oy(0) - h / 2
    boxes.append((horizontal, left, top, left + w, top + h))
    w, h = axis_names.box_size(vertical, size)
    bottom = oy(y_max) - axis_names.ARROW - axis_names.GAP
    boxes.append((vertical, ox(0) - w / 2, bottom - h, ox(0) + w / 2, bottom))
    return [
        {
            "text": text,
            "x": (a + c) / 2,
            "baseline": b + axis_names.PAD + axis_names.ASCENT * size,
            "box": (a, b, c, d),
            "size": size,
        }
        for text, a, b, c, d in boxes
    ]


def render_graph(graph: dict[str, Any], compact: bool = False) -> tuple[bytes, float, float]:
    """يعيد (PNG، العرض، الارتفاع) بوحدة بكسل CSS، أي 96 بكسلًا للبوصة عند الحجم الطبيعي."""
    x_min, x_max, y_min, y_max = graph["window"]
    unit = COMPACT_UNIT if compact else 26
    if is_number_line(graph):
        return render_number_line(graph, unit)
    if is_triangle(graph):
        return render_triangle(graph, compact)
    layout = rotation_layout(graph, compact)
    width, height = layout["width"], layout["height"]
    dx, dy = layout["shift"]
    canvas = Canvas(round(width * K), round(height * K))

    def sx(v: float) -> float:
        return (PAD + dx + (v - x_min) * unit) * K

    def sy(v: float) -> float:
        return (PAD + dy + (y_max - v) * unit) * K

    regions = [[(sx(px), sy(py)) for px, py in region] for region in graph.get("regions", [])]
    for region in regions:  # التظليل أولًا: الشبكة والمحاوران والأرقام والمنحنى كلها فوقه
        canvas.fill(region, SHADE)

    thick = round(1 * K)
    for v in range(x_min, x_max + 1):
        canvas.rect(sx(v) - thick / 2, sy(y_max), sx(v) + thick / 2, sy(y_min), GRID)
    for v in range(y_min, y_max + 1):
        canvas.rect(sx(x_min), sy(v) - thick / 2, sx(x_max), sy(v) + thick / 2, GRID)

    axis = 1.3 * K
    head = 9 * K
    x_end, y_end = sx(x_max) + 10 * K, sy(y_max) - 10 * K
    canvas.line((sx(x_min) + head * 0.6, sy(0)), (x_end - head * 0.6, sy(0)), axis)
    canvas.line((sx(0), sy(y_min) - head * 0.6), (sx(0), y_end + head * 0.6), axis)
    half = head / 2
    canvas.triangle((x_end, sy(0)), (x_end - head, sy(0) - half), (x_end - head, sy(0) + half))
    canvas.triangle((sx(x_min), sy(0)), (sx(x_min) + head, sy(0) - half), (sx(x_min) + head, sy(0) + half))
    canvas.triangle((sx(0), y_end), (sx(0) - half, y_end + head), (sx(0) + half, y_end + head))
    canvas.triangle((sx(0), sy(y_min)), (sx(0) - half, sy(y_min) - head), (sx(0) + half, sy(y_min) - head))

    dash = (6 * K, 5 * K)
    for v in graph.get("asymptotes", []):
        canvas.line((sx(v), sy(y_min)), (sx(v), sy(y_max)), 1.3 * K, INK, dash)

    # محور الدوران قبل الأرقام: هالاتها البيضاء فوقه فلا يشطب الرقم الذي يمر به، والمنحنى فوقه
    rotation = graph.get("axes", [])
    pattern = tuple(part * K for part in ROTATION_DASH)
    for kind, at, _ in rotation:
        ends = (
            ((sx(x_min), sy(at)), (sx(x_max), sy(at)))
            if kind == "y"
            else ((sx(at), sy(y_min)), (sx(at), sy(y_max)))
        )
        canvas.line(*ends, ROTATION_AXIS * K, INK, pattern)

    digit, below, beside = TICK_LAYOUT[compact]
    size = digit * K
    step = 2 if max(x_max - x_min, y_max - y_min) > 12 else 1
    for v in range(x_min + 1, x_max):
        if v != 0 and v % step == 0:
            canvas.text(str(v), sx(v), sy(0) + below * K, size, SOFT, "middle")
    for v in range(y_min + 1, y_max):
        if v != 0 and v % step == 0:
            canvas.text(str(v), sx(0) - beside * K, sy(v) + 4 * K, size, SOFT, "end")
    if layout["names"]:  # اسما المحورين العربيان بدل x وy، بحدود حروف خط الورقة
        for item in layout["names"]:
            canvas.outline_text(item["text"], item["x"] * K, item["baseline"] * K, item["size"] * K, INK)
    else:
        canvas.text("x", sx(x_max) + 6 * K, sy(0) - 8 * K, size * 0.75, INK)
        canvas.text("y", sx(0) + 8 * K, sy(y_max) - 4 * K, size * 0.75, INK)

    # المنحنى في المقدمة: يُرسم بعد الشبكة والمحاور والأرقام (وهالاتها البيضاء) فلا يقطعه شيء
    for region in regions:  # حد المنطقة بحبر الورقة (3:1 فوق الأبيض والتظليل)
        canvas.polyline(region, 1.3 * K)
    for path in graph.get("lines", []):
        canvas.polyline([(sx(px), sy(py)) for px, py in path], 1.3 * K, INK, dash)
    for path in graph.get("curves", []):
        canvas.polyline([(sx(px), sy(py)) for px, py in path], 2.2 * K)

    for px, py, closed in graph.get("dots", []):
        if closed:
            canvas.disc(sx(px), sy(py), 4.2 * K + 0.9 * K, INK)
        else:
            canvas.ring(sx(px), sy(py), 4.2 * K, 1.8 * K)

    # تسمية محور الدوران في المقدمة خارج الشبكة عند طرف خطها (rotation_layout)
    for item in layout["labels"]:
        canvas.text(item["text"], item["x"] * K, item["baseline"] * K, size, INK, item["anchor"])
    return canvas.png(), width, height


def render_triangle(graph: dict[str, Any], compact: bool = False) -> tuple[bytes, float, float]:
    """المثلث بلا شبكة ولا محاور، بحجم ثابت لا تحدده النافذة."""
    side = TRIANGLE_SIDE_COMPACT if compact else TRIANGLE_SIDE
    figure = graph["figure"]
    layout = triangle_layout(figure["triangles"], side, LABEL_CHAR_WIDTH, figure.get("cuts"))
    width, height = layout["width"], layout["height"]
    canvas = Canvas(width * K, height * K)

    def scaled(point: Point) -> Point:
        return point[0] * K, point[1] * K

    texts: list[tuple[str, Point]] = []
    for region in layout["cuts"]["regions"]:  # تحت الخطوط والنصوص
        canvas.fill([scaled(point) for point in region], SHADE)
    for shape in layout["shapes"]:
        for line in shape["outline"]:
            canvas.polyline([scaled(point) for point in line], 1.8 * K)
        for path in shape["squares"] + [points for _, points in shape["arcs"]] + shape["parallels"]:
            canvas.polyline([scaled(point) for point in path], 1.3 * K)
        for start, end in shape["ticks"]:
            canvas.line(scaled(start), scaled(end), 1.3 * K)
        texts += [(text, center) for text, center, _ in shape["names"] + shape["labels"]]
        texts += [(text, center) for _, text, center, _ in shape["angle_labels"]]
    cuts = layout["cuts"]
    for line in cuts["lines"]:
        canvas.polyline([scaled(point) for point in line], 1.8 * K)
    for path in [points for _, points in cuts["squares"] + cuts["arcs"]] + cuts["parallels"]:
        canvas.polyline([scaled(point) for point in path], 1.3 * K)
    for start, end in cuts["ticks"]:
        canvas.line(scaled(start), scaled(end), 1.3 * K)
    texts += [(text, center) for text, center, _ in cuts["names"] + cuts["labels"] + cuts["texts"]]
    # بلا هالة بيضاء: الهندسة تضمن ألا يقطع نص خطًّا، فلا يُمحى شيء
    for text, point in texts:
        px, py = scaled(point)
        canvas.text(text, px, py + LABEL_SIZE * K / 2, LABEL_SIZE * K, INK, "middle", halo=False)
    return canvas.png(), width, height


def render_number_line(graph: dict[str, Any], unit: int) -> tuple[bytes, float, float]:
    """خط أفقي بتدريج وأعداد وسهمين، وكل فترة شريط سميك فوقه: طرف مصمت أو مفرغ، وغير المحدود سهم."""
    low, high = graph["window"][:2]
    width, height = (high - low) * unit + PAD * 2, LINE_HEIGHT
    canvas = Canvas(round(width * K), round(height * K))
    y = LINE_AXIS * K

    def sx(v: float) -> float:
        return (PAD + (v - low) * unit) * K

    def arrow(tip: float, side: int, length: float, half: float) -> None:
        """رأس سهم طرفه tip ويشير يمينًا (side=1) أو يسارًا (side=-1)."""
        back = tip - side * length
        canvas.triangle((tip, y), (back, y - half), (back, y + half))

    head = 9 * K
    left, right = sx(low) - 14 * K, sx(high) + 14 * K
    canvas.line((left + head * 0.6, y), (right - head * 0.6, y), 1.3 * K)
    arrow(left, -1, head, head / 2)
    arrow(right, 1, head, head / 2)
    for v in range(low, high + 1):
        canvas.line((sx(v), y - 4 * K), (sx(v), y + 4 * K), 1.0 * K)
        canvas.text(str(v), sx(v), y + 20 * K, 8.6 * K, SOFT, "middle")

    big = 13 * K
    for start, end, closed_start, closed_end in graph.get("intervals", []):
        first = left + big * 0.6 if start is None else sx(start)
        last = right - big * 0.6 if end is None else sx(end)
        canvas.line((first, y), (last, y), 5 * K)
        if start is None:
            arrow(left, -1, big, big * 0.6)
        if end is None:
            arrow(right, 1, big, big * 0.6)
        for value, closed in ((start, closed_start), (end, closed_end)):
            if value is None:
                continue
            if closed:
                canvas.disc(sx(value), y, 5.5 * K, INK)
            else:
                canvas.ring(sx(value), y, 4.8 * K, 1.8 * K)
    return canvas.png(), width, height
