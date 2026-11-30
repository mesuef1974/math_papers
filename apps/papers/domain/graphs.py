"""وصف رسم بياني مستقل عن العرض: الخادم يحسب النقاط، والواجهة ترسمها SVG.

الوصف بيانات JSON بسيطة (أرقام فقط)، فلا يحمل نصًا يُحقن في الصفحة. الإحداثيات رياضية (y للأعلى)،
والنافذة أعداد صحيحة حتى تقع خطوط الشبكة على الأعداد كما في رسوم الكتاب.
"""

from __future__ import annotations

import math
import string
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import sympy as sp

SAMPLES = 240


@dataclass(frozen=True)
class Window:
    x_min: int
    x_max: int
    y_min: int
    y_max: int

    def __post_init__(self) -> None:
        if not (self.x_min < 0 < self.x_max and self.y_min < 0 < self.y_max):
            raise ValueError("النافذة يجب أن تحوي نقطة الأصل حتى يظهر المحوران")

    def contains(self, px: float, py: float) -> bool:
        return self.x_min <= px <= self.x_max and self.y_min <= py <= self.y_max


@dataclass
class Graph:
    window: Window
    label: str = "f"  # اسم الدالة المرسومة: f أو f′ أو f′′؛ فارغ لرسم أكثر من دالة فلا تسمية تحته
    curves: list[list[tuple[float, float]]] = field(default_factory=list)
    dots: list[tuple[float, float, bool]] = field(default_factory=list)  # (x, y, مغلقة؟)
    asymptotes: list[float] = field(default_factory=list)  # خطوط رأسية متقطعة
    lines: list[list[tuple[float, float]]] = field(default_factory=list)  # مستقيمات مساعدة متقطعة (مماس)

    def add_curve(self, func: sp.Expr | Callable[[float], float], start: float, end: float) -> Graph:
        """يرسم الدالة على [start, end] ويقطع المنحنى حيث يخرج من النافذة أو لا يُعرَّف."""
        f = (
            func
            if callable(func) and not isinstance(func, sp.Expr)
            else sp.lambdify(sp.Symbol("x", real=True), func, "math")
        )
        segment: list[tuple[float, float]] = []
        for i in range(SAMPLES + 1):
            px = start + (end - start) * i / SAMPLES
            try:
                py = float(f(px))
            except (ValueError, ZeroDivisionError, OverflowError):
                py = math.nan
            margin = (self.window.y_max - self.window.y_min) * 0.02
            if math.isfinite(py) and self.window.y_min - margin <= py <= self.window.y_max + margin:
                segment.append((round(px, 4), round(py, 4)))
            elif segment:
                self._keep(segment)
                segment = []
        self._keep(segment)
        return self

    def add_circle(self, center: tuple[float, float], radius: float) -> Graph:
        """دائرة كاملة منحنى واحدًا مغلقًا (آخر نقطة هي الأولى). النافذة بمقياس واحد على المحورين في العارضات."""
        h, k = center
        w = self.window
        if radius <= 0 or not (w.contains(h - radius, k - radius) and w.contains(h + radius, k + radius)):
            raise ValueError(f"الدائرة ({h}, {k}, {radius}) ليست كاملة داخل النافذة")
        turn = [2 * math.pi * (i % SAMPLES) / SAMPLES for i in range(SAMPLES + 1)]
        self.curves.append(
            [(round(h + radius * math.cos(t), 4), round(k + radius * math.sin(t), 4)) for t in turn]
        )
        return self

    def _keep(self, segment: list[tuple[float, float]]) -> None:
        if len(segment) >= 2:
            self.curves.append(segment)

    def add_dot(self, px: float, py: float, closed: bool = True) -> Graph:
        if not self.window.contains(px, py):
            raise ValueError(f"النقطة ({px}, {py}) خارج النافذة")
        self.dots.append((float(px), float(py), closed))
        return self

    def add_asymptote(self, px: float) -> Graph:
        self.asymptotes.append(float(px))
        return self

    def add_line(self, slope: float, through: tuple[float, float]) -> Graph:
        x0, y0 = through
        w = self.window
        ends = [(w.x_min, y0 + slope * (w.x_min - x0)), (w.x_max, y0 + slope * (w.x_max - x0))]
        self.lines.append([(round(px, 4), round(py, 4)) for px, py in ends])
        return self

    def as_dict(self) -> dict[str, Any]:
        w = self.window
        return {
            "window": [w.x_min, w.x_max, w.y_min, w.y_max],
            "label": self.label,
            "curves": [[list(p) for p in c] for c in self.curves],
            "dots": [[px, py, closed] for px, py, closed in self.dots],
            "asymptotes": self.asymptotes,
            "lines": [[list(p) for p in line] for line in self.lines],
        }


NUMBER_LINE = "number_line"


class NumberLine:
    """خط أعداد لمجموعات الحل: فترات على [low, high]، وNone طرف غير محدود. بلا فترات هو خط فارغ يرسم عليه الطالب."""

    def __init__(self, low: int, high: int) -> None:
        if not low < high:
            raise ValueError("طرفا خط الأعداد غير مرتبين")
        self.low, self.high = low, high
        self.intervals: list[tuple[float | None, float | None, bool, bool]] = []

    def add_interval(
        self, start: float | None, end: float | None, closed_start: bool = False, closed_end: bool = False
    ) -> NumberLine:
        """الأطراف المحدودة داخل الخط تمامًا (فلا يلتبس طرف بسهم)، وغير المحدود مفتوح دائمًا."""
        if any(v is not None and not self.low < v < self.high for v in (start, end)):
            raise ValueError(f"الفترة ({start}, {end}) خارج خط الأعداد")
        if start is not None and end is not None and not start < end:
            raise ValueError(f"الفترة ({start}, {end}) فارغة")
        self.intervals.append(
            (
                None if start is None else float(start),
                None if end is None else float(end),
                closed_start and start is not None,
                closed_end and end is not None,
            )
        )
        return self

    def as_dict(self) -> dict[str, Any]:
        """مفاتيح Graph نفسها (الفارغ منها فارغ) فتمر في المسار نفسه، ومعها kind وintervals."""
        return {
            "kind": NUMBER_LINE,
            "window": [self.low, self.high, -1, 1],
            "label": "",
            "curves": [],
            "dots": [],
            "asymptotes": [],
            "lines": [],
            "intervals": [list(interval) for interval in self.intervals],
        }


def is_number_line(graph: dict[str, Any] | None) -> bool:
    """رسم المستوى بلا kind (ومنه المحفوظ قبله) ليس خط أعداد."""
    return bool(graph) and graph.get("kind") == NUMBER_LINE


TRIANGLE = "triangle"
TOLERANCE = 1e-3  # سماحية الهندسة نسبةً إلى طول الضلع
LABEL_LENGTH = 10
# ما يرسمه عارض Word من الحروف (GLYPHS)، فلا تقبل التسمية حرفًا يسقط من الصورة
LABEL_CHARS = frozenset(string.ascii_letters + string.digits + " +-−=./()°²√")
# مقاس حروف الأشكال في صورة Word (بكسل CSS)
LABEL_SIZE = 10  # ارتفاع الحرف الكبير
GLYPH_ADVANCE = 5.6  # المسافة بين حرفين على صندوق ارتفاعه 6
LABEL_CHAR_WIDTH = LABEL_SIZE * GLYPH_ADVANCE / 6
COMPACT_UNIT = 17  # بكسلات الوحدة في أصغر مقياس
# طول أطول ضلع في رسم المثلث (بكسل CSS) مهما كانت وحدة إحداثياته؛ نظيراهما في utils/triangleLayout.ts
TRIANGLE_SIDE = 180
TRIANGLE_SIDE_COMPACT = 120


class Triangle:
    """مثلث برؤوس مسماة. الإحداثيات رياضية (y للأعلى) تحدد الشكل وحده، والعارض يحدد الحجم بمقياس واحد للمحورين."""

    def __init__(
        self,
        first: tuple[str, float, float],
        second: tuple[str, float, float],
        third: tuple[str, float, float],
    ) -> None:
        vertices = (first, second, third)
        if any(len(name) != 1 or name not in string.ascii_uppercase for name, _, _ in vertices):
            raise ValueError("اسم الرأس حرف لاتيني كبير واحد")
        self.points = {name: (round(float(px), 4), round(float(py), 4)) for name, px, py in vertices}
        if len(self.points) != 3:
            raise ValueError("أسماء الرؤوس مكررة")
        if not all(math.isfinite(v) for point in self.points.values() for v in point):
            raise ValueError("إحداثيات الرؤوس أعداد منتهية")
        a, b, c = self.points.values()
        cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(cross) <= TOLERANCE * max(math.dist(a, b), math.dist(b, c), math.dist(c, a)) ** 2:
            raise ValueError("الرؤوس الثلاثة على استقامة واحدة")
        self.labels: dict[frozenset[str], tuple[str, str, str]] = {}
        self.right_angles: list[str] = []
        self.ticks: dict[frozenset[str], tuple[str, str, int]] = {}
        self.arcs: dict[str, tuple[int, str]] = {}
        self.parallels: dict[frozenset[str], tuple[str, str, int]] = {}
        # القطع من الرؤوس: اسم النقطة -> (الرأس، النقطة، عدد أقواس المنصف أو 0 للعمود)
        self.cuts: dict[str, tuple[str, Point, int]] = {}
        self.part_labels: dict[frozenset[str], tuple[str, str, str]] = {}
        self.part_ticks: dict[frozenset[str], tuple[str, str, int]] = {}

    def _opposite(self, vertex: str) -> list[str]:
        """طرفا الضلع المقابل للرأس."""
        return [name for name in self.points if name != vertex]

    def _check_cut(self, vertex: str, name: str) -> None:
        self._vertex(vertex)
        if len(name) != 1 or name not in string.ascii_uppercase:
            raise ValueError("اسم النقطة حرف لاتيني كبير واحد")
        if name in self.points or name in self.cuts:
            raise ValueError(f"الاسم {name} مستعمل")
        if any(vertex == used for used, _, _ in self.cuts.values()):
            raise ValueError(f"من الرأس {vertex} قطعة قبلها")
        if len(self.cuts) == 2:
            raise ValueError("قطعتان في المثلث على الأكثر")

    def add_altitude(self, vertex: str, name: str) -> Triangle:
        """العمود من الرأس على الضلع المقابل، بمربع قائمة عند قدمه name."""
        self._check_cut(vertex, name)
        start, end = (self.points[other] for other in self._opposite(vertex))
        dx, dy = end[0] - start[0], end[1] - start[1]
        px, py = self.points[vertex]
        t = ((px - start[0]) * dx + (py - start[1]) * dy) / (dx * dx + dy * dy)
        if not TOLERANCE < t < 1 - TOLERANCE:
            raise ValueError(f"قدم العمود من {vertex} ليست داخل الضلع المقابل")
        self.cuts[name] = (vertex, (round(start[0] + dx * t, 4), round(start[1] + dy * t, 4)), 0)
        return self

    def add_bisector(self, vertex: str, name: str, count: int = 1) -> Triangle:
        """منصف زاوية الرأس إلى الضلع المقابل، بأقواس متطابقة على نصفيها."""
        self._check_cut(vertex, name)
        if vertex in self.right_angles or vertex in self.arcs:
            raise ValueError(f"على الرأس {vertex} علامة زاوية، وعلامة المنصف قوساه")
        if count not in (1, 2, 3):
            raise ValueError("أقواس الزاوية قوس أو اثنان أو ثلاثة")
        start, end = (self.points[other] for other in self._opposite(vertex))
        first, second = (math.dist(self.points[vertex], point) for point in (start, end))
        t = first / (first + second)  # نظرية المنصف
        point = tuple(round(a + (b - a) * t, 4) for a, b in zip(start, end, strict=True))
        self.cuts[name] = (vertex, point, count)
        return self

    def _is_part(self, start: str, end: str) -> bool:
        """True لجزء يمس نقطة قطع (جزء الضلع المقسوم أو القطعة نفسها)، وFalse لضلع كامل."""
        for name, other in ((start, end), (end, start)):
            if name in self.cuts:
                vertex = self.cuts[name][0]
                if other == vertex or other in self._opposite(vertex):
                    return True
                raise ValueError(f"لا جزء باسم {start}{end}")
        self._side(start, end)
        return False

    def _side(self, start: str, end: str) -> frozenset[str]:
        if start == end or start not in self.points or end not in self.points:
            raise ValueError(f"لا ضلع باسم {start}{end}")
        return frozenset((start, end))

    @staticmethod
    def _check_text(text: str) -> None:
        if not text.strip() or len(text) > LABEL_LENGTH or not set(text) <= LABEL_CHARS:
            raise ValueError(f"تسمية غير صالحة: {text!r}")

    def _vertex(self, name: str) -> None:
        if name not in self.points:
            raise ValueError(f"لا رأس باسم {name}")

    def label_side(self, start: str, end: str, text: str) -> Triangle:
        """تسمية ضلع، أو جزء منه أو قطعة داخلية بعد إضافة القطع."""
        part = self._is_part(start, end)
        self._check_text(text)
        self._check_whole_or_halves(start, end, self.labels, self.part_labels, "تسمية")
        (self.part_labels if part else self.labels)[frozenset((start, end))] = (start, end, text)
        return self

    def _check_whole_or_halves(self, start: str, end: str, wholes: dict, parts: dict, what: str) -> None:
        """الضلع المقسوم يحمل العلامة كاملًا أو على جزأيه، لا الاثنين: منتصف الضلع قد يقع على منتصف جزء."""
        side = frozenset((start, end))
        for name, (vertex, _, _) in self.cuts.items():
            whole = frozenset(self._opposite(vertex))
            halves = [frozenset((name, other)) for other in whole]
            if (side in halves and whole in wholes) or (
                side == whole and any(half in parts for half in halves)
            ):
                raise ValueError(f"{what} الضلع كاملًا لا تجتمع مع {what} جزأيه")

    def mark_right_angle(self, name: str) -> Triangle:
        self._vertex(name)
        if name in self.arcs or self._bisected(name):
            raise ValueError(f"على الرأس {name} قوس، والقائمة علامتها المربع وحده")
        cx, cy = self.points[name]
        (ux, uy), (vx, vy) = ((px - cx, py - cy) for other, (px, py) in self.points.items() if other != name)
        if abs(ux * vx + uy * vy) > TOLERANCE * math.hypot(ux, uy) * math.hypot(vx, vy):
            raise ValueError(f"الزاوية عند {name} ليست قائمة")
        if name not in self.right_angles:
            self.right_angles.append(name)
        return self

    def _bisected(self, name: str) -> bool:
        return any(vertex == name and count for vertex, _, count in self.cuts.values())

    def mark_congruent(self, start: str, end: str, count: int = 1) -> Triangle:
        part = self._is_part(start, end)
        if count not in (1, 2, 3):
            raise ValueError("علامة التطابق شرطة أو اثنتان أو ثلاث")
        self._check_whole_or_halves(start, end, self.ticks, self.part_ticks, "شرطات")
        (self.part_ticks if part else self.ticks)[frozenset((start, end))] = (start, end, count)
        return self

    def mark_angle(self, name: str, count: int = 1, text: str | None = None) -> Triangle:
        """قوس أو اثنان أو ثلاثة داخل الزاوية (لتمييز المتطابقة)، وتسمية اختيارية لقياسها."""
        self._vertex(name)
        if name in self.right_angles:
            raise ValueError(f"الزاوية عند {name} قائمة وعلامتها المربع وحده")
        if self._bisected(name):
            raise ValueError(f"على الرأس {name} منصف وعلامته قوساه")
        if count not in (1, 2, 3):
            raise ValueError("أقواس الزاوية قوس أو اثنان أو ثلاثة")
        if text is not None:
            self._check_text(text)
        self.arcs[name] = (count, text or "")
        return self

    def mark_parallel(self, start: str, end: str, count: int = 1) -> Triangle:
        """سهم توازٍ أو اثنان عند منتصف الضلع، يشيران من start إلى end."""
        side = self._side(start, end)
        if count not in (1, 2):
            raise ValueError("علامة التوازي سهم أو سهمان")
        self.parallels[side] = (start, end, count)
        return self

    def element(self) -> dict[str, Any]:
        """عنصر المثلث في figure.triangles. part_labels يملؤها TriangleFigure، وكل علامة بافتراض فارغ."""
        return {
            "vertices": [{"name": n, "x": px, "y": py} for n, (px, py) in self.points.items()],
            "labels": [{"side": [a, b], "text": t} for a, b, t in self.labels.values()],
            "right_angles": list(self.right_angles),
            "ticks": [{"side": [a, b], "count": n} for a, b, n in self.ticks.values()],
            "arcs": [{"vertex": v, "count": n, "text": t} for v, (n, t) in self.arcs.items()],
            "parallels": [{"side": [a, b], "count": n} for a, b, n in self.parallels.values()],
            "part_labels": [],
        }

    def cut_element(self) -> dict[str, Any]:
        """محتوى figure.cuts: نقاط القطع وقطعها وعلاماتها؛ فارغ لمثلث بلا قطع."""
        cuts = _empty_cuts()
        for name, (vertex, point, count) in self.cuts.items():
            cuts["points"].append({"name": name, "x": point[0], "y": point[1]})
            cuts["segments"].append({"ends": [list(self.points[vertex]), list(point)], "arrows": 0})
            first, second = self._opposite(vertex)
            if count:
                cuts["arcs"] += [
                    {"vertex": vertex, "arms": arms, "count": count}
                    for arms in ([first, name], [name, second])
                ]
            else:  # المربع على الطرف الأبعد عن القدم، فهو أوسع
                far = max((first, second), key=lambda other: math.dist(point, self.points[other]))
                cuts["squares"].append({"vertex": name, "arms": [vertex, far]})
        cuts["labels"] = [{"side": [a, b], "text": t} for a, b, t in self.part_labels.values()]
        cuts["ticks"] = [{"side": [a, b], "count": n} for a, b, n in self.part_ticks.values()]
        return cuts

    def as_dict(self) -> dict[str, Any]:
        return _figure_dict([self.element()], self.cut_element())


def _empty_cuts() -> dict[str, list]:
    return {"points": [], "segments": [], "labels": [], "ticks": [], "squares": [], "arcs": []}


def _figure_dict(triangles: list[dict[str, Any]], cuts: dict[str, list] | None = None) -> dict[str, Any]:
    """مفاتيح Graph نفسها (الفارغ منها فارغ) ومعها kind وfigure.

    النافذة تحيط بالرؤوس وأطراف القطع ولا يقرؤها العارضان للمثلث؛ حجم الرسم وهامشه بالبكسل.
    """
    cuts = cuts or _empty_cuts()
    ends = [end for segment in cuts["segments"] for end in segment["ends"]]
    xs = [v["x"] for shape in triangles for v in shape["vertices"]] + [x for x, _ in ends]
    ys = [v["y"] for shape in triangles for v in shape["vertices"]] + [y for _, y in ends]
    return {
        "kind": TRIANGLE,
        "window": [
            math.floor(min(xs)) - 1,
            math.ceil(max(xs)) + 1,
            math.floor(min(ys)) - 1,
            math.ceil(max(ys)) + 1,
        ],
        "label": "",
        "curves": [],
        "dots": [],
        "asymptotes": [],
        "lines": [],
        "intervals": [],
        "figure": {"triangles": triangles, "cuts": cuts},
    }


Point = tuple[float, float]


def _cross(origin: Point, a: Point, b: Point) -> float:
    return (a[0] - origin[0]) * (b[1] - origin[1]) - (a[1] - origin[1]) * (b[0] - origin[0])


def _along(point: Point, start: Point, end: Point) -> float | None:
    """موضع النقطة على القطعة (0 عند start و1 عند end)، أو None إن لم تكن على مستقيمها."""
    length = math.dist(start, end)
    if abs(_cross(start, end, point)) > TOLERANCE * length**2:
        return None
    dx, dy = end[0] - start[0], end[1] - start[1]
    return ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length**2


def _on_segment(point: Point, start: Point, end: Point) -> bool:
    t = _along(point, start, end)
    return t is not None and -TOLERANCE <= t <= 1 + TOLERANCE


def _sides(triangle: Triangle) -> list[tuple[Point, Point]]:
    a, b, c = triangle.points.values()
    return [(a, b), (b, c), (c, a)]


def _segments_meet(p: Point, q: Point, r: Point, s: Point) -> bool:
    """تقاطع أو تماس."""
    if any(_on_segment(*args) for args in ((p, r, s), (q, r, s), (r, p, q), (s, p, q))):
        return True
    return _cross(p, q, r) * _cross(p, q, s) < 0 and _cross(r, s, p) * _cross(r, s, q) < 0


def _contains(triangle: Triangle, point: Point) -> bool:
    turns = [_cross(a, b, point) for a, b in _sides(triangle)]
    return all(t > 0 for t in turns) or all(t < 0 for t in turns)


def _shared_vertex(first: Triangle, second: Triangle) -> str:
    """الرأس المشترك الوحيد بالاسم والإحداثي نفسيهما."""
    shared = first.points.keys() & second.points.keys()
    if len(shared) != 1:
        raise ValueError("يلزم رأس مشترك واحد بالضبط")
    (name,) = shared
    longest = max(math.dist(a, b) for a, b in _sides(first) + _sides(second))
    if math.dist(first.points[name], second.points[name]) > TOLERANCE * longest:
        raise ValueError(f"الرأس المشترك {name} بإحداثيين مختلفين")
    return name


def _legs(triangle: Triangle, name: str) -> list[Point]:
    """اتجاها الضلعين الخارجين من الرأس (متجها وحدة)."""
    x, y = triangle.points[name]
    legs = []
    for other, (px, py) in triangle.points.items():
        if other != name:
            length = math.hypot(px - x, py - y)
            legs.append(((px - x) / length, (py - y) / length))
    return legs


class TriangleFigure:
    """مثلثان في نظام إحداثيات واحد بأحد أوضاعه: separate أو crossed (ربطة العنق) أو nested.

    البناء بدوال الأوضاع وحدها، وهي تتحقق من الهندسة؛ التشابه نفسه لا يُفرض.
    """

    def __init__(self, first: Triangle, second: Triangle) -> None:
        if first.cuts or second.cuts:
            raise ValueError("القطع الداخلية للمثلث الواحد وحده")
        self.triangles = (first, second)
        self.part_labels: tuple[dict, dict] = ({}, {})
        self.part_ticks: dict[frozenset[str], tuple[str, str, int]] = {}

    @classmethod
    def separate(cls, first: Triangle, second: Triangle) -> TriangleFigure:
        if first.points.keys() & second.points.keys():
            raise ValueError("أسماء الرؤوس مكررة بين المثلثين")
        if any(_segments_meet(*a, *b) for a in _sides(first) for b in _sides(second)):
            raise ValueError("المثلثان المنفصلان يتقاطعان")
        pairs = ((first, second), (second, first))
        if any(_contains(outer, next(iter(inner.points.values()))) for outer, inner in pairs):
            raise ValueError("أحد المثلثين المنفصلين يحتوي الآخر")
        return cls(first, second)

    @classmethod
    def crossed(cls, first: Triangle, second: Triangle) -> TriangleFigure:
        name = _shared_vertex(first, second)
        others = _legs(second, name)
        for ux, uy in _legs(first, name):
            if not any(abs(ux * vy - uy * vx) <= TOLERANCE and ux * vx + uy * vy < 0 for vx, vy in others):
                raise ValueError(f"أضلاع المثلثين عند {name} ليست على استقامة")
        return cls(first, second)

    @classmethod
    def nested(cls, big: Triangle, small: Triangle) -> TriangleFigure:
        name = _shared_vertex(big, small)
        apex = big.points[name]
        ends = [point for other, point in big.points.items() if other != name]
        for other, point in small.points.items():
            if other == name:
                continue
            for end in ends:
                t = _along(point, apex, end)
                if t is not None and TOLERANCE < t < 1 - TOLERANCE:
                    ends.remove(end)  # رأس واحد على كل ضلع
                    break
            else:
                raise ValueError(f"الرأس {other} ليس على ضلع من ضلعي المثلث الكبير")
        return cls(big, small)

    def label_part(self, start: str, end: str, text: str) -> TriangleFigure:
        """تسمية جزء من ضلع بين نقطتين مسمّاتين عليه، كالباقي من ضلع الكبير بعد رأس الصغير."""
        Triangle._check_text(text)
        self.part_labels[self._part_owner(start, end)][frozenset((start, end))] = (start, end, text)
        return self

    def mark_part_congruent(self, start: str, end: str, count: int = 1) -> TriangleFigure:
        """شرطات التطابق على جزء من ضلع، كنصف ضلع الكبير بعد رأس الصغير؛ تُحفظ في figure.cuts.ticks."""
        if count not in (1, 2, 3):
            raise ValueError("علامة التطابق شرطة أو اثنتان أو ثلاث")
        self._part_owner(start, end)
        self.part_ticks[frozenset((start, end))] = (start, end, count)
        return self

    def _part_owner(self, start: str, end: str) -> int:
        """رقم المثلث الذي يقع الجزء على ضلع من أضلاعه."""
        points = {**self.triangles[1].points, **self.triangles[0].points}
        if start == end or start not in points or end not in points:
            raise ValueError(f"لا جزء باسم {start}{end}")
        if any({start, end} <= t.points.keys() for t in self.triangles):
            raise ValueError(f"{start}{end} ضلع كامل وتسميته بـ label_side")
        for index, triangle in enumerate(self.triangles):
            if any(_on_segment(points[start], *s) and _on_segment(points[end], *s) for s in _sides(triangle)):
                return index
        raise ValueError(f"{start}{end} ليس جزءًا من ضلع")

    def as_dict(self) -> dict[str, Any]:
        elements = []
        for triangle, parts in zip(self.triangles, self.part_labels, strict=True):
            element = triangle.element()
            element["part_labels"] = [{"side": [a, b], "text": t} for a, b, t in parts.values()]
            elements.append(element)
        cuts = _empty_cuts()
        cuts["ticks"] = [{"side": [a, b], "count": n} for a, b, n in self.part_ticks.values()]
        return _figure_dict(elements, cuts)


EXTENSION = 0.15  # امتداد المتوازيات والقاطعين بعد نقاط التقاطع، نسبةً إلى بُعد الشكل


class Transversals:
    """مستقيمان أو ثلاثة متوازية أفقية (levels من الأعلى إلى الأسفل) يقطعها قاطعان.

    كل قاطع نقطتان على مستقيمه، وnames[i] حروف نقاط تقاطعه من الأعلى إلى الأسفل.
    """

    def __init__(
        self,
        levels: tuple[float, ...],
        first: tuple[Point, Point],
        second: tuple[Point, Point],
        names: tuple[str, str],
        arrows: int = 1,
    ) -> None:
        if len(levels) not in (2, 3) or any(a <= b for a, b in zip(levels, levels[1:], strict=False)):
            raise ValueError("متوازيان أو ثلاثة من الأعلى إلى الأسفل")
        if arrows not in (1, 2):
            raise ValueError("علامة التوازي سهم أو سهمان")
        letters = "".join(names)
        if any(len(chars) != len(levels) for chars in names) or not set(letters) <= set(
            string.ascii_uppercase
        ):
            raise ValueError("حرف لاتيني كبير لكل نقطة تقاطع")
        if len(set(letters)) != len(letters):
            raise ValueError("أسماء النقاط مكررة")
        values = [*levels, *(v for line in (first, second) for point in line for v in point)]
        if not all(math.isfinite(v) for v in values):
            raise ValueError("الإحداثيات أعداد منتهية")
        directions = []
        for start, end in (first, second):
            dx, dy = end[0] - start[0], end[1] - start[1]
            if abs(dy) <= TOLERANCE * math.hypot(dx, dy):
                raise ValueError("القاطع يوازي المتوازيات")
            directions.append((dx, dy))
        (ax, ay), (bx, by) = directions
        if abs(ax * by - ay * bx) <= TOLERANCE * math.hypot(ax, ay) * math.hypot(bx, by):
            raise ValueError("القاطعان متوازيان")

        def x_at(line: tuple[Point, Point], y: float) -> float:
            (x0, y0), (x1, y1) = line
            return x0 + (y - y0) * (x1 - x0) / (y1 - y0)

        top, bottom = levels[0], levels[-1]
        gaps = [x_at(second, y) - x_at(first, y) for y in (top, bottom)]
        small = TOLERANCE * (top - bottom)
        if min(abs(gap) for gap in gaps) <= small or gaps[0] * gaps[1] < 0:
            raise ValueError("القاطعان يتقاطعان بين أول متوازٍ وآخره أو عليهما")

        self.levels, self.arrows, self.names = tuple(levels), arrows, tuple(names)
        self.points: dict[str, Point] = {
            name: (round(x_at(line, y), 4), round(float(y), 4))
            for line, chars in zip((first, second), names, strict=True)
            for name, y in zip(chars, levels, strict=True)
        }
        xs = [x for x, _ in self.points.values()]
        margin = EXTENSION * max(top - bottom, max(xs) - min(xs))
        self.parallels = []
        for y in levels:
            crossings = (x_at(first, y), x_at(second, y))
            self.parallels.append(((min(crossings) - margin, y), (max(crossings) + margin, y)))
        beyond = EXTENSION * (top - bottom)
        self.transversals = [
            tuple((x_at(line, y), y) for y in (top + beyond, bottom - beyond)) for line in (first, second)
        ]
        self.labels: dict[frozenset[str], tuple[str, str, str]] = {}

    def label_part(self, start: str, end: str, text: str) -> Transversals:
        """تسمية جزء من قاطع بين نقطتين متتاليتين عليه."""
        Triangle._check_text(text)
        pairs = [set(pair) for chars in self.names for pair in zip(chars, chars[1:], strict=False)]
        if {start, end} not in pairs or start == end:
            raise ValueError(f"{start}{end} ليس جزءًا بين نقطتين متتاليتين على قاطع")
        self.labels[frozenset((start, end))] = (start, end, text)
        return self

    def as_dict(self) -> dict[str, Any]:
        cuts = _empty_cuts()
        cuts["points"] = [{"name": n, "x": px, "y": py} for n, (px, py) in self.points.items()]
        cuts["segments"] = [
            {"ends": [[round(float(v), 4) for v in end] for end in line], "arrows": arrows}
            for lines, arrows in ((self.parallels, self.arrows), (self.transversals, 0))
            for line in lines
        ]
        cuts["labels"] = [{"side": [a, b], "text": t} for a, b, t in self.labels.values()]
        return _figure_dict([], cuts)


def is_triangle(graph: dict[str, Any] | None) -> bool:
    return bool(graph) and graph.get("kind") == TRIANGLE


def value_at(graph: dict[str, Any], px: float) -> list[float]:
    """قيم المنحنيات المرسومة عند px (للاختبارات: الجواب يُقرأ من الرسم نفسه)."""
    found = []
    for curve in graph["curves"]:
        for (x0, y0), (x1, y1) in zip(curve, curve[1:], strict=False):
            if x0 <= px <= x1 and x1 > x0:
                found.append(y0 + (y1 - y0) * (px - x0) / (x1 - x0))
                break
    return found
