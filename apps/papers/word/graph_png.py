"""رسم المنحنيات على صورة PNG رمادية بلا أي اعتماد خارجي، بالأسلوب نفسه لـ GraphPlot.vue.

الوورد لا يعرض SVG بثبات، فنرسم الشبكة والمحورين والمنحنيات والنقاط المفتوحة والمغلقة بمضاعفة
3 بكسلات لكل بكسل CSS (≈ 288 نقطة في البوصة)، والأرقام بخطوط متجهية صغيرة (0-9 و − و x و y)، وحروف تسميات الأشكال في letters.py.
"""

from __future__ import annotations

import math
import struct
import zlib
from collections.abc import Callable
from typing import Any

from ..domain.graphs import (
    COMPACT_UNIT,
    GLYPH_ADVANCE,
    LABEL_CHAR_WIDTH,
    LABEL_SIZE,
    TOLERANCE,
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
GRID = 153  # رمادي الشبكة
SOFT = 85  # رمادي أرقام المحاور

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

    def line(
        self,
        p0: tuple[float, float],
        p1: tuple[float, float],
        width: float,
        level: int = INK,
        dash: tuple[float, float] | None = None,
    ) -> None:
        length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if length == 0:
            return
        step = 0.5
        count = int(length / step) + 1
        radius = width / 2
        for i in range(count + 1):
            d = min(i * step, length)
            if dash and (d % (dash[0] + dash[1])) > dash[0]:
                continue
            t = d / length
            self.disc(p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t, radius, level)

    def polyline(
        self,
        points: list[tuple[float, float]],
        width: float,
        level: int = INK,
        dash: tuple[float, float] | None = None,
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
        width = len(value) * GLYPH_ADVANCE * unit - (GLYPH_ADVANCE - 4) * unit
        left = x - (width / 2 if anchor == "middle" else width if anchor == "end" else 0)
        top = baseline - size
        if halo:
            self.rect(
                left - unit,
                top - unit,
                left + width + unit,
                baseline + unit * (3 if DESCENDERS & set(value) else 1),
                None,
            )
        for index, char in enumerate(value):
            ox = left + index * GLYPH_ADVANCE * unit
            for stroke in GLYPHS.get(char, []):
                self.polyline(
                    [(ox + gx * unit, top + gy * unit) for gx, gy in stroke], max(unit * 0.62, 1.8), level
                )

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


def render_graph(graph: dict[str, Any], compact: bool = False) -> tuple[bytes, float, float]:
    """يعيد (PNG، العرض، الارتفاع) بوحدة بكسل CSS، أي 96 بكسلًا للبوصة عند الحجم الطبيعي."""
    x_min, x_max, y_min, y_max = graph["window"]
    unit = COMPACT_UNIT if compact else 26
    if is_number_line(graph):
        return render_number_line(graph, unit)
    if is_triangle(graph):
        return render_triangle(graph, compact)
    width, height = (x_max - x_min) * unit + PAD * 2, (y_max - y_min) * unit + PAD * 2
    canvas = Canvas(round(width * K), round(height * K))

    def sx(v: float) -> float:
        return (PAD + (v - x_min) * unit) * K

    def sy(v: float) -> float:
        return (PAD + (y_max - v) * unit) * K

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

    size = 8.6 * K
    step = 2 if max(x_max - x_min, y_max - y_min) > 12 else 1
    for v in range(x_min + 1, x_max):
        if v != 0 and v % step == 0:
            canvas.text(str(v), sx(v), sy(0) + 15 * K, size, SOFT, "middle")
    for v in range(y_min + 1, y_max):
        if v != 0 and v % step == 0:
            canvas.text(str(v), sx(0) - 6 * K, sy(v) + 4 * K, size, SOFT, "end")
    canvas.text("x", sx(x_max) + 6 * K, sy(0) - 8 * K, size * 0.75, INK)
    canvas.text("y", sx(0) + 8 * K, sy(y_max) - 4 * K, size * 0.75, INK)

    # المنحنى في المقدمة: يُرسم بعد الشبكة والمحاور والأرقام (وهالاتها البيضاء) فلا يقطعه شيء
    for path in graph.get("lines", []):
        canvas.polyline([(sx(px), sy(py)) for px, py in path], 1.3 * K, INK, dash)
    for path in graph.get("curves", []):
        canvas.polyline([(sx(px), sy(py)) for px, py in path], 2.2 * K)

    for px, py, closed in graph.get("dots", []):
        if closed:
            canvas.disc(sx(px), sy(py), 4.2 * K + 0.9 * K, INK)
        else:
            canvas.ring(sx(px), sy(py), 4.2 * K, 1.8 * K)
    return canvas.png(), width, height


Point = tuple[float, float]


Box = tuple[float, float, float, float]  # يسار، أعلى، يمين، أسفل

BOX_HEIGHT = 18  # يتسع للحرف ذي الذيل حول مركزه
BOX_PAD = 2  # هامش أفقي من كل جهة داخل الصندوق
GAP = 2  # أقل فراغ بين صندوق النص وما حوله
EDGE = 4  # هامش الصورة حول أبعد عنصر


def _unit(dx: float, dy: float) -> Point:
    length = math.hypot(dx, dy)
    return dx / length, dy / length


def _box(center: Point, text: str, char_width: float) -> Box:
    half_w, half_h = len(text) * char_width / 2 + BOX_PAD, BOX_HEIGHT / 2
    return center[0] - half_w, center[1] - half_h, center[0] + half_w, center[1] + half_h


def _grow(box: Box, by: float) -> Box:
    return box[0] - by, box[1] - by, box[2] + by, box[3] + by


def boxes_overlap(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def segment_hits_box(start: Point, end: Point, box: Box) -> bool:
    """هل تمر القطعة داخل المستطيل (قص Liang-Barsky)."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    low, high = 0.0, 1.0
    edges = (
        (-dx, start[0] - box[0]),
        (dx, box[2] - start[0]),
        (-dy, start[1] - box[1]),
        (dy, box[3] - start[1]),
    )
    for p, q in edges:
        if p == 0:
            if q < 0:
                return False
        elif p < 0:
            low = max(low, q / p)
        else:
            high = min(high, q / p)
    return low <= high


def _inside(point: Point, corners: list[Point]) -> bool:
    turns = [
        (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])
        for a, b in zip(corners, corners[1:] + corners[:1], strict=True)
    ]
    return all(t >= 0 for t in turns) or all(t <= 0 for t in turns)


def _covers(side: tuple[Point, Point], part: tuple[Point, Point]) -> bool:
    """هل القطعة part كلها فوق side، بالسماحية نفسها في الباني."""
    (ax, ay), (bx, by) = side
    dx, dy = bx - ax, by - ay
    square = dx * dx + dy * dy
    return all(
        abs(dx * (py - ay) - dy * (px - ax)) <= TOLERANCE * square
        and -TOLERANCE <= ((px - ax) * dx + (py - ay) * dy) / square <= 1 + TOLERANCE
        for px, py in part
    )


def _away(start: Point, end: Point, corners: list[Point]) -> Point:
    """عمود الضلع الخارج من المثلث ذي الرؤوس corners."""
    nx, ny = _unit(start[1] - end[1], end[0] - start[0])
    cx, cy = (sum(axis) / 3 for axis in zip(*corners, strict=True))
    sign = 1 if nx * (start[0] - cx) + ny * (start[1] - cy) > 0 else -1
    return nx * sign, ny * sign


def _slide(
    origin: Point, way: Point, start: float, text: str, char_width: float, free: Callable[[Box], bool]
) -> tuple[Point, Box, float]:
    """أقرب موضع على الشعاع من start يكون صندوق النص فيه خاليًا."""
    reach = start
    while True:
        center = (origin[0] + way[0] * reach, origin[1] + way[1] * reach)
        box = _box(center, text, char_width)
        if free(box):
            return center, box, reach
        reach += 0.5


def _arm(origin: Point, end: Point) -> tuple[float, Point]:
    """طول الذراع من الرأس واتجاهه."""
    dx, dy = end[0] - origin[0], end[1] - origin[1]
    return math.hypot(dx, dy), _unit(dx, dy)


def _square(vertex: Point, a: Point, b: Point, p: float, q: float) -> list[Point]:
    """مربع القائمة بين ذراعين اتجاهاهما a وb وطولاهما p وq."""
    (vx, vy), (ax, ay), (bx, by) = vertex, a, b
    size = min(10.0, p / 4, q / 4)
    return [
        (vx + ax * size, vy + ay * size),
        (vx + (ax + bx) * size, vy + (ay + by) * size),
        (vx + bx * size, vy + by * size),
    ]


def _arcs(vertex: Point, a: Point, b: Point, p: float, q: float, count: int) -> tuple[float, list]:
    """(نصف قطر أول قوس، الأقواس) داخل الزاوية بين الذراعين."""
    (vx, vy), (ax, ay), (bx, by) = vertex, a, b
    start = math.atan2(ay, ax)
    sweep = math.atan2(ax * by - ay * bx, ax * bx + ay * by)  # الزاوية الداخلة بإشارتها
    radius = min(14.0, p / 4, q / 4)
    paths = []
    for i in range(count):
        r = radius + i * 3.5
        angles = [start + sweep * step / 16 for step in range(17)]
        paths.append([(vx + r * math.cos(t), vy + r * math.sin(t)) for t in angles])
    return radius, paths


def _ticks(base: Point, along: Point, across: Point, count: int) -> list[tuple[Point, Point]]:
    """شرطات التطابق حول base، عمودية على الاتجاه along."""
    (mx, my), (ux, uy), (nx, ny) = base, along, across
    ticks = []
    for i in range(count):
        shift = (i - (count - 1) / 2) * 4
        px, py = mx + ux * shift, my + uy * shift
        ticks.append(((px - nx * 5, py - ny * 5), (px + nx * 5, py + ny * 5)))
    return ticks


def _arrows(base: Point, along: Point, across: Point, count: int) -> list[list[Point]]:
    """أسهم التوازي حول base باتجاه along."""
    (mx, my), (ux, uy), (nx, ny) = base, along, across
    arrows = []
    for i in range(count):
        shift = (i - (count - 1) / 2) * 7
        px, py = mx + ux * shift, my + uy * shift
        first, second = ((px - ux * 3 + nx * w, py - uy * 3 + ny * w) for w in (4.5, -4.5))
        arrows.append([first, (px + ux * 3, py + uy * 3), second])
    return arrows


def _between(start: Point, end: Point) -> tuple[Point, Point]:
    """منتصف القطعة واتجاهها."""
    middle = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
    return middle, _unit(end[0] - start[0], end[1] - start[1])


def _outward(point: Point, along: Point, center: Point) -> Point:
    """عمود الاتجاه along عند point مبتعدًا عن center."""
    nx, ny = -along[1], along[0]
    sign = 1 if nx * (point[0] - center[0]) + ny * (point[1] - center[1]) > 0 else -1
    return nx * sign, ny * sign


def triangle_layout(
    triangles: list[dict[str, Any]], longest: float, char_width: float, cuts: dict[str, Any] | None = None
) -> dict:
    """موضع كل عنصر بإحداثيات الصورة (بكسل CSS) وأبعادها، كما في utils/triangleLayout.ts.

    مقياس واحد للمحورين يجعل أطول ضلع longest بكسلًا، فلا أثر لوحدة الإحداثيات. اسم الرأس خارج المثلث على
    امتداد منصف زاويته، وتسمية الضلع عند منتصفه خارجه، ومربع القائمة وأقواس الزوايا داخله، والشرطات عمودية
    على الضلع حول منتصفه، وأسهم التوازي باتجاهه؛ وإن اجتمعا على ضلع أزيحت الأسهم باتجاهه والشرطات بعكسه.
    تسمية الزاوية على منصفها داخل المثلث في أقرب موضع يتسع لصندوقها بعد القوس، وإلا فخارجه بعد اسم الرأس.
    صناديق النصوص لا تتقاطع ولا يقطعها خط مرسوم، والصورة تحيط بكل العناصر.
    في المثلثين: اسم الرأس المشترك مرة واحدة (وفي المتقاطعين بين الضلعين خارج المثلثين)، وضلع المثلث الثاني
    الواقع فوق ضلع الأول لا يُرسم ثانية، وتسمية جزء من ضلع عند منتصف الجزء.
    cuts قطع بين نقاط مسماة (figure.cuts): قطع المثلث الداخلية، أو المتوازيات والقواطع بلا مثلثات. اسم النقطة
    على ضلع المثلث خارجه على عمود الضلع، وعند تقاطع قاطع مع متوازٍ في الزاوية الخارجة عن القاطعين. تسمية الجزء
    عند منتصفه: خارج المثلث أو خارج القاطعين، وللقطعة الداخلية على أقرب جانبيها.
    """
    cuts = cuts or {}
    cut_points, cut_lines = cuts.get("points", []), cuts.get("segments", [])
    corners_xy = [(v["x"], v["y"]) for shape in triangles for v in shape["vertices"]]
    extent = corners_xy + [tuple(end) for segment in cut_lines for end in segment["ends"]]
    left = min(x for x, _ in extent)
    top = max(y for _, y in extent)
    scale = longest / max(
        [
            math.dist((a["x"], a["y"]), (b["x"], b["y"]))
            for shape in triangles
            for a in shape["vertices"]
            for b in shape["vertices"]
        ]
        + [math.dist(*segment["ends"]) for segment in cut_lines]
    )

    def pixel(x: float, y: float) -> Point:
        return round((x - left) * scale, 3), round((top - y) * scale, 3)

    segments: list[tuple[Point, Point]] = []  # كل خط مرسوم
    drawn: list[dict[str, Any]] = []
    points: dict[str, Point] = {}  # مواضع رؤوس المثلثين معًا
    earlier: list[tuple[Point, Point]] = []  # أضلاع ما رُسم قبل المثلث

    for shape in triangles:
        place = {v["name"]: pixel(v["x"], v["y"]) for v in shape["vertices"]}
        corners = list(place.values())
        points |= place
        cx, cy = (sum(axis) / 3 for axis in zip(*corners, strict=True))

        def side_frame(
            side: list[str], at: dict[str, Point] = place, cx=cx, cy=cy
        ) -> tuple[Point, Point, Point]:
            """منتصف الضلع (أو جزئه) واتجاهه وعموده الخارج من المثلث."""
            (ax, ay), (bx, by) = at[side[0]], at[side[1]]
            mx, my = (ax + bx) / 2, (ay + by) / 2
            ux, uy = _unit(bx - ax, by - ay)
            sign = 1 if -uy * (mx - cx) + ux * (my - cy) > 0 else -1
            return (mx, my), (ux, uy), (-uy * sign, ux * sign)

        def corner(name: str, place=place) -> tuple:
            """الرأس وطولا ضلعيه واتجاهاهما ومنصف زاويته الداخلة."""
            vx, vy = place[name]
            legs = [(px - vx, py - vy) for other, (px, py) in place.items() if other != name]
            p, q = (math.hypot(*leg) for leg in legs)
            a, b = (_unit(*leg) for leg in legs)
            return (vx, vy), (p, q), a, b, _unit(a[0] + b[0], a[1] + b[1])

        squares = []
        for name in shape.get("right_angles", []):
            vertex, (p, q), a, b, _ = corner(name)
            squares.append(_square(vertex, a, b, p, q))

        arcs, wanted = [], []
        for item in shape.get("arcs", []):
            (vx, vy), (p, q), (ax, ay), (bx, by), bisector = corner(item["vertex"])
            radius, paths = _arcs((vx, vy), (ax, ay), (bx, by), p, q, item["count"])
            arcs += [(item["vertex"], path) for path in paths]
            if item.get("text"):
                to_opposite = p * q * math.hypot(ax + bx, ay + by) / (p + q)
                outer = radius + (item["count"] - 1) * 3.5
                wanted.append((item["vertex"], item["text"], (vx, vy), bisector, outer, to_opposite))

        # إزاحة كل ضلع يجمع العلامتين، باتجاه سهمه
        marked = {frozenset(item["side"]) for item in shape.get("ticks", [])}
        shifts = {}
        for item in shape.get("parallels", []):
            if frozenset(item["side"]) in marked:
                _, (ux, uy), _ = side_frame(item["side"])
                shifts[frozenset(item["side"])] = (ux * 9, uy * 9)

        ticks = []
        for item in shape.get("ticks", []):
            (mx, my), along, across = side_frame(item["side"])
            sx, sy = shifts.get(frozenset(item["side"]), (0, 0))
            ticks += _ticks((mx - sx, my - sy), along, across, item["count"])

        parallels = []
        for item in shape.get("parallels", []):
            (mx, my), along, across = side_frame(item["side"])
            sx, sy = shifts.get(frozenset(item["side"]), (0, 0))
            parallels += _arrows((mx + sx, my + sy), along, across, item["count"])

        sides = list(zip(corners, corners[1:] + corners[:1], strict=True))
        uncovered = [side for side in sides if not any(_covers(prev, side) for prev in earlier)]
        outline = [[*corners, corners[0]]] if len(uncovered) == 3 else [list(side) for side in uncovered]
        earlier.extend(sides)

        lines = [*outline, *squares, *(arc for _, arc in arcs), *parallels, *ticks]
        for path in lines:
            segments.extend(zip(path, path[1:], strict=False))
        drawn.append(
            {
                "shape": shape,
                "place": place,
                "side_frame": side_frame,
                "corner": corner,
                "wanted": wanted,
                "corners": corners,
                "outline": outline,
                "squares": squares,
                "arcs": arcs,
                "ticks": ticks,
                "parallels": parallels,
                "names": [],
                "labels": [],
                "angle_labels": [],
            }
        )

    # القطع: نقاطها المسماة وخطوطها وعلاماتها
    spots = points | {p["name"]: pixel(p["x"], p["y"]) for p in cut_points}
    added = [pixel(p["x"], p["y"]) for p in cut_points]
    center = tuple(sum(axis) / len(added) for axis in zip(*added, strict=True)) if added else (0.0, 0.0)
    lines = [[pixel(*end) for end in segment["ends"]] for segment in cut_lines]

    def angle(item: dict[str, Any]) -> tuple:
        vertex = spots[item["vertex"]]
        (p, a), (q, b) = (_arm(vertex, spots[name]) for name in item["arms"])
        return vertex, a, b, p, q

    cut = {
        "lines": lines,
        "squares": [(item["vertex"], _square(*angle(item))) for item in cuts.get("squares", [])],
        "arcs": [
            (item["vertex"], path)
            for item in cuts.get("arcs", [])
            for path in _arcs(*angle(item), item["count"])[1]
        ],
        "ticks": [],
        "parallels": [],
        "names": [],
        "labels": [],
    }
    for item in cuts.get("ticks", []):
        middle, (ux, uy) = _between(*(spots[name] for name in item["side"]))
        cut["ticks"] += _ticks(middle, (ux, uy), (-uy, ux), item["count"])
    for line, segment in zip(lines, cut_lines, strict=True):
        if segment.get("arrows"):
            middle, (ux, uy) = _between(*line)
            cut["parallels"] += _arrows(middle, (ux, uy), (-uy, ux), segment["arrows"])
    for path in [*lines, *cut["parallels"], *cut["ticks"], *(p for _, p in cut["squares"] + cut["arcs"])]:
        segments.extend(zip(path, path[1:], strict=False))

    boxes: list[Box] = []

    def free(box: Box) -> bool:
        grown = _grow(box, GAP)
        return not any(boxes_overlap(grown, other) for other in boxes) and not any(
            segment_hits_box(a, b, grown) for a, b in segments
        )

    def outside(start: Point, end: Point) -> Point | None:
        """عمود الخارج إن كانت القطعة على ضلع مثلث."""
        for out in drawn:
            ring = out["corners"]
            for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
                if _covers((a, b), (start, end)):
                    return _away(a, b, ring)
        return None

    # أسماء نقاط القطع أولًا فتلاصق نقاطها
    for item in cut_points:
        name = item["name"]
        point = spots[name]
        way = outside(point, point)
        if way:
            ways = [way]
        else:  # تقاطع متوازٍ (ذي الأسهم) مع قاطع
            through = sorted(
                (
                    (not segment.get("arrows"), _between(*line)[1])
                    for line, segment in zip(lines, cut_lines, strict=True)
                    if _covers((line[0], line[1]), (point, point))
                ),
                key=lambda found: found[0],
            )
            (_, (px, py)), (_, (tx, ty)) = through
            nx, ny = _outward(point, (tx, ty), center)
            if px * nx + py * ny < 0:
                px, py = -px, -py
            ways = [_unit(px + tx, py + ty), _unit(px - tx, py - ty)]
        found = [_slide(point, w, 12, name, char_width, free) for w in ways]
        place_at, box, _ = min(found, key=lambda slid: slid[2])
        boxes.append(box)
        cut["names"].append((name, place_at, box))

    # تسميات الأضلاع ثم أسماء الرؤوس ثم تسميات الزوايا: كلٌّ يتجنب ما سبقه
    for item in cuts.get("labels", []):
        start, end = (spots[name] for name in item["side"])
        middle, (ux, uy) = _between(start, end)
        way = outside(start, end)
        if way:
            ways = [way]
        elif triangles:  # قطعة داخلية: أقرب الجانبين
            ways = [(-uy, ux), (uy, -ux)]
        else:
            ways = [_outward(middle, (ux, uy), center)]
        found = []
        for nx, ny in ways:
            reach = 8 + abs(nx) * len(item["text"]) * char_width / 2 + abs(ny) * BOX_HEIGHT / 2
            found.append(_slide(middle, (nx, ny), reach, item["text"], char_width, free))
        place_at, box, _ = min(found, key=lambda slid: slid[2])
        boxes.append(box)
        cut["labels"].append((item["text"], place_at, box))
    for out in drawn:
        for item in out["shape"].get("labels", []) + out["shape"].get("part_labels", []):
            middle, _, (nx, ny) = out["side_frame"](item["side"], points | out["place"])
            start = 8 + abs(nx) * len(item["text"]) * char_width / 2 + abs(ny) * BOX_HEIGHT / 2
            center, box, _ = _slide(middle, (nx, ny), start, item["text"], char_width, free)
            boxes.append(box)
            out["labels"].append((item["text"], center, box))
    named: dict[str, tuple[Point, float]] = {}  # اتجاه اسم الرأس وبُعده
    for index, out in enumerate(drawn):
        for name in out["place"]:
            if name in named:
                continue
            vertex, _, a, b, (dx, dy) = out["corner"](name)
            ways = [(-dx, -dy)]
            for other in drawn[index + 1 :]:
                if name in other["place"]:
                    ox, oy = other["corner"](name)[4]
                    if dx * ox + dy * oy < -0.99:  # متقابلتان بالرأس: الاسم بين الضلعين خارج المثلثين
                        ways = [_unit(a[0] - b[0], a[1] - b[1]), _unit(b[0] - a[0], b[1] - a[1])]
            # رأس على ضلع المثلث الأول: اسمه على عمود ذلك الضلع خارجًا، لصيقًا بنقطته
            for other in drawn[:index]:
                ring = other["corners"]
                for start, end in zip(ring, ring[1:] + ring[:1], strict=True):
                    if name not in other["place"] and _covers((start, end), (vertex, vertex)):
                        ways = [_away(start, end, ring)]
            slides = [(_slide(vertex, way, 12, name, char_width, free), way) for way in ways]
            (center, box, reach), way = min(slides, key=lambda found: found[0][2])
            named[name] = way, reach
            boxes.append(box)
            out["names"].append((name, center, box))
    for out in drawn:
        for name, text, (vx, vy), (dx, dy), outer, to_opposite in out["wanted"]:
            found = None
            for step in range(math.floor((to_opposite - outer) * 2)):
                reach = outer + step / 2
                center = (vx + dx * reach, vy + dy * reach)
                box = _box(center, text, char_width)
                x0, y0, x1, y1 = _grow(box, GAP)
                around = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
                if all(_inside(point, out["corners"]) for point in around) and free(box):
                    found = center, box
                    break
            if found is None:
                way, after = named[name]
                found = _slide((vx, vy), way, after, text, char_width, free)[:2]
            boxes.append(found[1])
            out["angle_labels"].append((name, text, *found))

    # الإزاحة بعدد صحيح من البكسلات، فلا يتغير تنقيط الأضلاع باتساع الصورة
    xs = [p[0] for segment in segments for p in segment] + [v for box in boxes for v in (box[0], box[2])]
    ys = [p[1] for segment in segments for p in segment] + [v for box in boxes for v in (box[1], box[3])]
    ox, oy = math.ceil(EDGE - min(xs)), math.ceil(EDGE - min(ys))

    def at(point: Point) -> Point:
        return point[0] + ox, point[1] + oy

    def path(points) -> list[Point]:
        return [at(point) for point in points]

    def moved(box: Box) -> Box:
        return box[0] + ox, box[1] + oy, box[2] + ox, box[3] + oy

    return {
        "width": math.ceil(max(xs) + ox + EDGE),
        "height": math.ceil(max(ys) + oy + EDGE),
        "cuts": {
            "lines": [path(line) for line in cut["lines"]],
            "squares": [(vertex, path(points)) for vertex, points in cut["squares"]],
            "arcs": [(vertex, path(points)) for vertex, points in cut["arcs"]],
            "ticks": [path(tick) for tick in cut["ticks"]],
            "parallels": [path(arrow) for arrow in cut["parallels"]],
            "names": [(text, at(c), moved(box)) for text, c, box in cut["names"]],
            "labels": [(text, at(c), moved(box)) for text, c, box in cut["labels"]],
        },
        "shapes": [
            {
                "corners": path(out["corners"]),
                "outline": [path(line) for line in out["outline"]],
                "squares": [path(square) for square in out["squares"]],
                "arcs": [(vertex, path(points)) for vertex, points in out["arcs"]],
                "ticks": [path(tick) for tick in out["ticks"]],
                "parallels": [path(arrow) for arrow in out["parallels"]],
                "names": [(text, at(center), moved(box)) for text, center, box in out["names"]],
                "labels": [(text, at(center), moved(box)) for text, center, box in out["labels"]],
                "angle_labels": [
                    (vertex, text, at(center), moved(box))
                    for vertex, text, center, box in out["angle_labels"]
                ],
            }
            for out in drawn
        ],
    }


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
    texts += [(text, center) for text, center, _ in cuts["names"] + cuts["labels"]]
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
