"""وصف رسم بياني مستقل عن العرض: الخادم يحسب النقاط، والواجهة ترسمها SVG.

الوصف بيانات JSON بسيطة (أرقام فقط)، فلا يحمل نصًا يُحقن في الصفحة. الإحداثيات رياضية (y للأعلى)،
والنافذة أعداد صحيحة حتى تقع خطوط الشبكة على الأعداد كما في رسوم الكتاب.
"""

from __future__ import annotations

import itertools
import math
import string
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import sympy as sp

from . import axis_names as axis_name_rules

SAMPLES = 240
REGION_TOLERANCE = 1e-9  # سماحية حدّي المنطقة عند حافة النافذة وعند تلامسهما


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


ARC_STEP = 5  # أقصى درجات بين عيّنتين متجاورتين في قوس الزاوية
ANGLE_RADIUS = 0.9  # أكبر نصف قطر لقوس زاوية بوحدات الشبكة
ANGLE_RADIUS_MIN = 0.25  # أصغر نصف قطر يُرسم: دونه لا يُقرأ القوس
ANGLE_STEP = 0.25  # ما ينقصه نصف قطر كل قوس تالٍ عند الرأس نفسه
ARM_TOLERANCE = 0.05  # بالدرجات: القطعة ضلع للقوس وإن كُتبت سعته مقرّبة (18.43 لـ atan2(1, 3))


def angle_span(start_deg: float, end_deg: float) -> float:
    """مدى الزاوية بعكس عقارب الساعة من الاتجاه الأول إلى الثاني، في [0, 360)؛ صفر إن اتحد الاتجاهان."""
    span = (end_deg - start_deg) % 360
    return 0.0 if span < 1e-9 or span > 360 - 1e-9 else span


def arc_points(
    vx: float, vy: float, radius: float, start_deg: float, end_deg: float
) -> list[tuple[float, float]]:
    """عيّنات القوس بإحداثيات الرسم: ⌈المدى / ARC_STEP⌉ قطعة على الأقل اثنتان، وهي نفسها في كل عارض (`arcPoints` في graphTicks.ts)."""
    span = angle_span(start_deg, end_deg)
    count = max(2, math.ceil(span / ARC_STEP))
    out = []
    for i in range(count + 1):
        angle = math.radians(start_deg + span * i / count)
        out.append((round(vx + radius * math.cos(angle), 4), round(vy + radius * math.sin(angle), 4)))
    return out


@dataclass
class Graph:
    window: Window
    label: str = "f"  # اسم الدالة المرسومة: f أو f′ أو f′′؛ فارغ لرسم أكثر من دالة فلا تسمية تحته
    curves: list[list[tuple[float, float]]] = field(default_factory=list)
    dots: list[tuple[float, float, bool]] = field(default_factory=list)  # (x, y, مغلقة؟)
    asymptotes: list[float] = field(default_factory=list)  # خطوط رأسية متقطعة
    lines: list[list[tuple[float, float]]] = field(default_factory=list)  # مستقيمات مساعدة متقطعة (مماس)
    # مناطق مظلّلة: كل منطقة مضلع مغلق (آخر نقطة هي الأولى) بعيّنات حدها العلوي من اليسار ثم السفلي من اليمين
    regions: list[list[tuple[float, float]]] = field(default_factory=list)
    # محاور الدوران: (x أو y، القيمة، التسمية)؛ "y" خط أفقي y = c و"x" خط رأسي x = c
    axes: list[tuple[str, float, str]] = field(default_factory=list)
    # اسما المحورين (أفقي، رأسي) بدل x وy عند رأسي سهميهما، مثل ("حقيقي", "تخيلي") للمستوى المركب (قرار المالك 2026-12-08)
    axis_names: tuple[str, str] | None = None
    # قطع بين نقطتين (x0, y0, x1, y1, بسهم عند الطرف الثاني؟، متقطعة؟) لأضلاع المتجهات والقطر والمقياس
    segments: list[tuple[float, float, float, float, bool, bool]] = field(default_factory=list)
    dot_labels: list[tuple[float, float, str]] = field(default_factory=list)  # (x, y, التسمية) لنقطة مرسومة
    angles: list[tuple[float, float, float, float, str]] = field(
        default_factory=list
    )  # (رأس x، رأس y، بداية°، نهاية°، تسمية)

    def __post_init__(self) -> None:
        if self.axis_names is not None:
            self.axis_names = axis_name_rules.check(self.axis_names)

    @staticmethod
    def _function(func: sp.Expr | Callable[[float], float]) -> Callable[[float], float]:
        return (
            func
            if callable(func) and not isinstance(func, sp.Expr)
            else sp.lambdify(sp.Symbol("x", real=True), func, "math")
        )

    def add_curve(self, func: sp.Expr | Callable[[float], float], start: float, end: float) -> Graph:
        """يرسم الدالة على [start, end] ويقطع المنحنى حيث يخرج من النافذة أو لا يُعرَّف."""
        f = self._function(func)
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

    def add_dot(self, px: float, py: float, closed: bool = True, label: str | None = None) -> Graph:
        """نقطة مفتوحة أو مغلقة، بتسمية اختيارية (z₁ أو 3+2i) في مفتاح مستقل لا في صف النقطة.

        موضع التسمية من `rotation_layout` (في الجهة البعيدة عن الأصل وبقية الرسم، بلا تقاطع مع شيء)، ولا موضع خالٍ خطأ عند البناء.
        """
        if not self.window.contains(px, py):
            raise ValueError(f"النقطة ({px}, {py}) خارج النافذة")
        if label is not None:
            Triangle._check_text(label)
        self.dots.append((float(px), float(py), closed))
        if label is not None:
            self.dot_labels.append((float(px), float(py), label))
        return self

    def add_segment(
        self,
        start: tuple[float, float],
        end: tuple[float, float],
        *,
        arrow: bool = False,
        dashed: bool = False,
    ) -> Graph:
        """قطعة بين نقطتين داخل النافذة: مصمتة بحبر المنحنى أو متقطعة كالمستقيم المساعد، وبرأس سهم عند `end` للمتجه."""
        for px, py in (start, end):
            if not self.window.contains(px, py):
                raise ValueError(f"طرف القطعة ({px}, {py}) خارج النافذة")
        if math.hypot(end[0] - start[0], end[1] - start[1]) < 1e-9:
            raise ValueError("القطعة صفرية: طرفاها نقطة واحدة")
        self.segments.append((float(start[0]), float(start[1]), float(end[0]), float(end[1]), arrow, dashed))
        return self

    def add_angle(self, vertex: tuple[float, float], start_deg: float, end_deg: float, label: str) -> Graph:
        """قوس زاوية بعكس عقارب الساعة حول رأس داخل النافذة من اتجاه `start_deg` إلى `end_deg` (درجات من المحور السيني الموجب).

        نصف قطره أصغر من أقصر قطعة تخرج من الرأس على ضلعيه (`angle_radius`)، وتسميته بجانب منتصفه بلا تقاطع.
        """
        if not self.window.contains(*vertex):
            raise ValueError(f"رأس الزاوية {vertex} خارج النافذة")
        if angle_span(start_deg, end_deg) == 0:
            raise ValueError("الزاوية صفرية: الضلعان في اتجاه واحد")
        Triangle._check_text(label)
        self.angles.append((float(vertex[0]), float(vertex[1]), float(start_deg), float(end_deg), label))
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

    def add_region(
        self,
        upper: sp.Expr | Callable[[float], float] | float,
        lower: sp.Expr | Callable[[float], float] | float,
        start: float,
        end: float,
    ) -> Graph:
        """يظلّل ما بين حدّين على [start, end]: كل حد دالة (كـ add_curve) أو 0 للمحور السيني.

        المنطقة بين منحنيين متقاطعين منطقتان على جانبي نقطة التقائهما، كل منهما باستدعاء.
        """
        w = self.window
        if not (w.x_min <= start < end <= w.x_max):
            raise ValueError(f"فترة المنطقة [{start}, {end}] فارغة أو خارج النافذة")
        bounds = [
            (lambda _x, c=float(b): c) if isinstance(b, int | float) else self._function(b)
            for b in (upper, lower)
        ]
        tops: list[tuple[float, float]] = []
        bottoms: list[tuple[float, float]] = []
        gap = 0.0
        for i in range(SAMPLES + 1):
            px = start + (end - start) * i / SAMPLES
            try:
                high, low = (float(f(px)) for f in bounds)
            except (ValueError, ZeroDivisionError, OverflowError):
                raise ValueError(f"حد المنطقة غير معرَّف عند x = {px:g}") from None
            if not all(
                math.isfinite(v) and w.y_min - REGION_TOLERANCE <= v <= w.y_max + REGION_TOLERANCE
                for v in (high, low)
            ):
                raise ValueError(f"حد المنطقة خارج النافذة عند x = {px:g}")
            if high < low - REGION_TOLERANCE:
                raise ValueError(f"الحد العلوي تحت السفلي عند x = {px:g}")
            gap = max(gap, high - low)
            tops.append((round(px, 4), round(high, 4)))
            bottoms.append((round(px, 4), round(low, 4)))
        if gap <= REGION_TOLERANCE:
            raise ValueError("المنطقة فارغة: الحدان متطابقان على الفترة")
        polygon = [*tops, *reversed(bottoms)]
        self.regions.append([*polygon, polygon[0]])
        return self

    def add_axis(self, kind: str, at: float, label: str | None = None) -> Graph:
        """محور دوران: kind هو "y" لخط أفقي y = at أو "x" لخط رأسي x = at، بتسمية قصيرة (معادلته افتراضًا).

        يُرسم بالحبر شرطة ونقطة (قرار المالك 2026-12-08) فلا يُخلط بمنحنى مصمت ولا بالمستقيم المساعد المتقطع، وتحت أرقام
        المحورين فلا يشطبها. وقد يقع على محور إحداثي (y = 0: الدوران حول المحور السيني)، فلا يظهر نمطه على خط المحور
        المصمت إلا سماكة خفيفة في شرطاته، وتدل عليه تسميته.

        تسميته خارج الشبكة عند طرف خطه (الأفقي يمين نهايتها والرأسي فوق أعلاها، وتُزاح إن قاربت سهم المحور الإحداثي
        أو اسمه) والصورة تتسع لها، فلا تغطي منحنى ولا منطقة ولا نقطة ولا رقمًا (`rotation_layout` في `word/graph_png.py`
        و`rotationLayout` في `graphTicks.ts`). ومحور دوران واحد في الرسم (مسائل الحجوم بمحور واحد).
        """
        if self.axes:
            raise ValueError("في الرسم محور دوران واحد: مسائل الحجوم بمحور واحد")
        w = self.window
        low, high = (w.y_min, w.y_max) if kind == "y" else (w.x_min, w.x_max)
        if kind not in ("x", "y"):
            raise ValueError("محور الدوران x أو y")
        if not low <= at <= high:
            raise ValueError(f"محور الدوران {kind} = {at} خارج النافذة")
        text = label if label is not None else f"{kind} = {at:g}".replace("-", "−")
        Triangle._check_text(text)
        self.axes.append((kind, float(at), text))
        return self

    def as_dict(self) -> dict[str, Any]:
        w = self.window
        data: dict[str, Any] = {
            "window": [w.x_min, w.x_max, w.y_min, w.y_max],
            "label": self.label,
            "curves": [[list(p) for p in c] for c in self.curves],
            "dots": [[px, py, closed] for px, py, closed in self.dots],
            "asymptotes": self.asymptotes,
            "lines": [[list(p) for p in line] for line in self.lines],
        }
        # المفتاحان الجديدان عند وجودهما وحدهما: كل رسم قائم بايتًا ببايت (بصمات الأوراق المحفوظة ولقطات الباقات)
        if self.regions:
            data["regions"] = [[list(p) for p in region] for region in self.regions]
        if self.axes:
            data["axes"] = [list(axis) for axis in self.axes]
        if self.axis_names is not None:
            data["axis_names"] = list(self.axis_names)
        if self.segments:
            data["segments"] = [
                [x0, y0, x1, y1, arrow, dashed] for x0, y0, x1, y1, arrow, dashed in self.segments
            ]
        if self.dot_labels:
            data["dot_labels"] = [list(item) for item in self.dot_labels]
        if self.angles:
            seen: dict[tuple[float, float], int] = {}
            data["angles"] = []
            for angle in self.angles:  # أقواس الرأس الواحد بأنصاف أقطار متدرجة فلا يبتلع أحدها الآخر
                rank = seen.get((angle[0], angle[1]), 0)
                seen[angle[0], angle[1]] = rank + 1
                data["angles"].append([*angle, self._angle_radius(angle, rank)])
        if self.dot_labels or self.angles:
            # لا موضع خالٍ لتسمية خطأ هنا، عند البناء، بالمقياسين: القاموس نفسه يُرسم كبيرًا ومصغّرًا (استيراد متأخر: graph_png
            # يستورد هذه الوحدة، وهو المصدر الواحد للتخطيط)
            from ..word.graph_png import rotation_layout

            rotation_layout(data, False)
            rotation_layout(data, True)
        return data

    def _arm_length(self, vertex: tuple[float, float], direction: float) -> float:
        """أقصر قطعة تخرج من الرأس على الضلع في الاتجاه `direction`، وإلا المسافة إلى حافة النافذة على الشعاع نفسه."""
        vx, vy = vertex
        lengths = []
        for x0, y0, x1, y1, _, _ in self.segments:
            for ax, ay, bx, by in ((x0, y0, x1, y1), (x1, y1, x0, y0)):
                if math.hypot(ax - vx, ay - vy) < 1e-9:
                    heading = math.degrees(math.atan2(by - ay, bx - ax))
                    if abs((heading - direction + 180) % 360 - 180) < ARM_TOLERANCE:
                        lengths.append(math.hypot(bx - ax, by - ay))
        if lengths:
            return min(lengths)
        w = self.window
        dx, dy = math.cos(math.radians(direction)), math.sin(math.radians(direction))
        reach = []
        if dx > 1e-12:
            reach.append((w.x_max - vx) / dx)
        if dx < -1e-12:
            reach.append((w.x_min - vx) / dx)
        if dy > 1e-12:
            reach.append((w.y_max - vy) / dy)
        if dy < -1e-12:
            reach.append((w.y_min - vy) / dy)
        return min(reach)

    def _angle_radius(self, angle: tuple[float, float, float, float, str], rank: int = 0) -> float:
        """نصف قطر القوس: نصف أقصر ضلعيه وبحد أعلى ناقصًا `ANGLE_STEP` لكل قوس سبقه عند الرأس نفسه، داخل النافذة كله وإلا `ValueError`."""
        vx, vy, start, end, label = angle
        arms = min(self._arm_length((vx, vy), start), self._arm_length((vx, vy), end))
        radius = round(min(ANGLE_RADIUS, arms / 2) - ANGLE_STEP * rank, 4)
        if radius < ANGLE_RADIUS_MIN:
            raise ValueError(f"ضلعا الزاوية {label!r} أقصر من أن يتسع لقوسها")
        if not all(self.window.contains(px, py) for px, py in arc_points(vx, vy, radius, start, end)):
            raise ValueError(f"قوس الزاوية {label!r} يخرج من النافذة")
        return radius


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
LABEL_CHARS = frozenset(string.ascii_letters + string.digits + " +-−=./()°²√?₁₂θ")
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


MAX_PARTS = 3  # أعمدة نموذج المساحة أو صفوفه على الأكثر


class Rectangle:
    """مستطيل أضلاعه توازي المحورين، رؤوسه A ثم B ثم C ثم D من الأسفل الأيسر عكس عقارب الساعة.

    names=None يخفي الأسماء وتبقى ABCD مرجعًا للأضلاع. محتواه كله في figure.cuts، ونقاطه في anchors (لا يُرسم
    اسمها) أو vertices (يُرسم)، فلا مثلثات فيه ولا مسار عرض غير مسار المثلث.
    """

    def __init__(self, width: float, height: float, names: str | None = None) -> None:
        if not all(math.isfinite(v) for v in (width, height)):
            raise ValueError("بُعدا المستطيل موجبان")
        letters = "ABCD" if names is None else names
        if len(letters) != 4 or len(set(letters)) != 4 or not set(letters) <= set(string.ascii_uppercase):
            raise ValueError("أربعة أحرف لاتينية كبيرة مختلفة للرؤوس")
        # الفحص على المقرَّب لأنه ما يُرسم: بُعد يصير صفرًا أو يضمحل أمام الآخر لا شكل له
        self.width, self.height = round(float(width), 4), round(float(height), 4)
        shorter, longer = sorted((self.width, self.height))
        if longer <= 0 or shorter <= TOLERANCE * longer:
            raise ValueError("بُعدا المستطيل موجبان، ولا يضمحل أحدهما أمام الآخر")
        self.names, self.shown = letters, names is not None
        w, h = self.width, self.height
        self.corners: dict[str, Point] = dict(
            zip(letters, ((0.0, 0.0), (w, 0.0), (w, h), (0.0, h)), strict=True)
        )
        self.labels: dict[frozenset[str], tuple[str, str, str]] = {}
        self.right_angles = False
        self.diagonal: tuple[str, str, str] | None = None
        self.inner: tuple[float, str | None, str, str, str] | None = None
        self.parts: tuple[list[float], list[float], list[str], list[str]] | None = None
        self.cells: dict[tuple[int, int], str] = {}
        self.shaded: list[tuple[int, int]] = []

    def _check_alone(self) -> None:
        if self.diagonal or self.inner or self.parts:
            raise ValueError("قطر واحد أو مستطيل داخلي واحد أو نموذج مساحة واحد، ولا يجتمع اثنان")

    def _check_edge_texts(self, labels: dict, column_texts: list[str], row_texts: list[str]) -> None:
        """الحافة العليا والجانبية تُسمَّيان كاملتين أو بأجزائهما، لا الاثنين."""
        a, _, c, d = self.names
        if (any(column_texts) and frozenset((d, c)) in labels) or (
            any(row_texts) and frozenset((a, d)) in labels
        ):
            raise ValueError("تسمية الحافة كاملة لا تجتمع مع تسمية أجزائها")

    def label_side(self, start: str, end: str, text: str) -> Rectangle:
        sides = [set(pair) for pair in zip(self.names, self.names[1:] + self.names[0], strict=True)]
        if start == end or {start, end} not in sides:
            raise ValueError(f"لا ضلع باسم {start}{end}")
        Triangle._check_text(text)
        labels = {**self.labels, frozenset((start, end)): (start, end, text)}
        if self.parts:
            self._check_edge_texts(labels, self.parts[2], self.parts[3])
        self.labels = labels
        return self

    def mark_right_angles(self) -> Rectangle:
        self.right_angles = True
        return self

    def add_diagonal(self, start: str, end: str, text: str | None = None) -> Rectangle:
        """قطر واحد بين رأسين متقابلين، بتسمية اختيارية عند منتصفه."""
        a, b, c, d = self.names
        if start == end or {start, end} not in ({a, c}, {b, d}):
            raise ValueError(f"{start}{end} ليس قطرًا")
        self._check_alone()
        if text is not None:
            Triangle._check_text(text)
        self.diagonal = (start, end, text or "")
        return self

    def add_inner(
        self,
        margin: float,
        shade: str | None = None,
        margin_text: str | None = None,
        width_text: str | None = None,
        height_text: str | None = None,
    ) -> Rectangle:
        """مستطيل داخلي بهامش واحد من الجهات الأربع؛ shade يظلل الإطار (frame) أو الداخل (inner).

        عرض الهامش يُسمّى على آخر الحافة العليا، يحدّه امتداد الضلع الأيمن الداخلي إليها فيُقرأ مهما ضاق الإطار.
        """
        self._check_alone()
        least = TOLERANCE * max(self.width, self.height)
        margin = round(float(margin), 4)  # المقرَّب هو ما يُرسم
        if not (
            math.isfinite(margin) and margin > least and min(self.width, self.height) - 2 * margin > least
        ):
            raise ValueError("الهامش موجب ويترك مستطيلًا داخليًا موجب البعدين")
        if shade not in (None, "frame", "inner"):
            raise ValueError("المظلل الإطار frame أو الداخل inner")
        for text in (margin_text, width_text, height_text):
            if text is not None:
                Triangle._check_text(text)
        self.inner = (margin, shade, margin_text or "", width_text or "", height_text or "")
        return self

    def split(
        self,
        columns: list[float],
        rows: list[float],
        column_texts: list[str] | None = None,
        row_texts: list[str] | None = None,
        cells: dict[tuple[int, int], str] | None = None,
        shaded: list[tuple[int, int]] | None = None,
    ) -> Rectangle:
        """نموذج المساحة: أعمدة من اليسار وصفوف من الأعلى بأبعادها الحقيقية، والخلية (عمود، صف) من الصفر.

        التسمية الفارغة "" لا تُكتب. نص الخلية في مركزها، ولا يُقبل إن لم يتسع له صندوقها في أصغر رسم.
        """
        self._check_alone()
        edges = []  # حدود الأعمدة ثم الصفوف كما تُرسم
        for parts, total in ((columns, self.width), (rows, self.height)):
            if not 1 <= len(parts) <= MAX_PARTS or not all(math.isfinite(v) and v > 0 for v in parts):
                raise ValueError("من جزء إلى ثلاثة أجزاء موجبة في كل اتجاه")
            if abs(sum(parts) - total) > TOLERANCE * total:
                raise ValueError("مجموع أجزاء التقسيم لا يطابق بُعد المستطيل")
            bounds = _bounds(parts, total)
            if any(end - start <= TOLERANCE * total for start, end in itertools.pairwise(bounds)):
                raise ValueError("جزء من التقسيم يضمحل أو يتجاوز بُعد المستطيل")
            edges.append(bounds)
        texts = []
        for given, parts in ((column_texts, columns), (row_texts, rows)):
            given = list(given) if given else [""] * len(parts)
            if len(given) != len(parts):
                raise ValueError("تسمية لكل جزء")
            for text in filter(None, given):
                Triangle._check_text(text)
            texts.append(given)
        self._check_edge_texts(self.labels, *texts)
        cells, shaded = dict(cells or {}), list(dict.fromkeys(shaded or []))
        for column, row in [*cells, *shaded]:
            if not (0 <= column < len(columns) and 0 <= row < len(rows)):
                raise ValueError(f"الخلية ({column}, {row}) خارج الشبكة")
        for (column, row), text in cells.items():
            Triangle._check_text(text)
            (left, right), (above, below) = (
                bounds[at : at + 2] for bounds, at in zip(edges, (column, row), strict=True)
            )
            self._check_cell(right - left, below - above, text)
        self.parts = ([float(v) for v in columns], [float(v) for v in rows], *texts)
        self.cells, self.shaded = cells, shaded
        return self

    def _check_cell(self, width: float, height: float, text: str) -> None:
        # figure_layout يستورد من هذا الملف، فاستيراد ثوابت صندوق النص منه هنا
        from .figure_layout import BOX_HEIGHT, BOX_PAD, CHAR_WIDTHS, GAP

        scale = TRIANGLE_SIDE_COMPACT / max(self.width, self.height)
        wide = len(text) * max(CHAR_WIDTHS) + 2 * (BOX_PAD + GAP)
        if width * scale <= wide or height * scale <= BOX_HEIGHT + 2 * GAP:
            raise ValueError(f"نص الخلية {text!r} لا يتسع له صندوقها")

    def as_dict(self) -> dict[str, Any]:
        """المفاتيح الجديدة في figure.cuts يكتبها هذا الباني وحده، فبصمات الأشكال الأخرى لا تتغير."""
        w, h = self.width, self.height
        corners = [{"name": n, "x": px, "y": py} for n, (px, py) in self.corners.items()]
        cuts: dict[str, Any] = _empty_cuts() | {
            "anchors": [] if self.shown else corners,
            "vertices": corners if self.shown else [],
            "center": _rounded((w / 2, h / 2)),
            "regions": [],
            "texts": [],
        }

        def line(start: Point, end: Point) -> None:
            cuts["segments"].append({"ends": [_rounded(start), _rounded(end)], "arrows": 0})

        def outline(ring: list[Point]) -> None:
            for start, end in zip(ring, ring[1:] + ring[:1], strict=True):
                line(start, end)

        def anchor(name: str, point: Point) -> str:
            x, y = _rounded(point)
            cuts["anchors"].append({"name": name, "x": x, "y": y})
            return name

        def label(start: str, end: str, text: str) -> None:
            if text:
                cuts["labels"].append({"side": [start, end], "text": text})

        def write(point: Point, text: str) -> None:
            if text:
                x, y = _rounded(point)
                cuts["texts"].append({"x": x, "y": y, "text": text})

        def shade(ring: list[Point]) -> None:
            cuts["regions"].append([_rounded(point) for point in ring])

        ring = list(self.corners.values())
        outline(ring)
        for start, end, text in self.labels.values():
            label(start, end, text)
        if self.right_angles:
            cuts["squares"] = [
                {"vertex": name, "arms": [self.names[i - 1], self.names[(i + 1) % 4]]}
                for i, name in enumerate(self.names)
            ]
        if self.diagonal:
            start, end, text = self.diagonal
            line(self.corners[start], self.corners[end])
            label(start, end, text)
        if self.inner:
            m, shaded, margin_text, width_text, height_text = self.inner
            inner = [(m, m), (w - m, m), (w - m, h - m), (m, h - m)]
            outline(inner)
            if shaded == "inner":
                shade(inner)
            elif shaded == "frame":  # مضلع واحد: المحيط الخارجي ثم الداخلي بعكس اتجاهه
                shade([*ring, ring[0], inner[0], *reversed(inner)])
            if margin_text:
                line((w - m, h - m), (w - m, h))
                label(anchor("_m", (w - m, h)), self.names[2], margin_text)
            write((w / 2, m + (h - 2 * m) / 4), width_text)
            write((m + (w - 2 * m) / 4, h / 2), height_text)
        if self.parts:
            columns, rows, column_texts, row_texts = self.parts
            xs = _bounds(columns, w)
            ys = [h - done for done in _bounds(rows, h)]  # من الأعلى
            for x in xs[1:-1]:
                line((x, 0.0), (x, h))
            for y in ys[1:-1]:
                line((0.0, y), (w, y))
            top = [anchor(f"_c{i}", (x, h)) for i, x in enumerate(xs)]
            left = [anchor(f"_r{i}", (0.0, y)) for i, y in enumerate(ys)]
            for names, texts in ((top, column_texts), (left, row_texts)):
                for start, end, text in zip(names, names[1:], texts, strict=False):
                    label(start, end, text)

            def cell(column: int, row: int) -> list[Point]:
                x0, x1, y0, y1 = xs[column], xs[column + 1], ys[row + 1], ys[row]
                return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

            for at in self.shaded:
                shade(cell(*at))
            for at, text in self.cells.items():
                (x0, y0), _, (x1, y1), _ = cell(*at)
                write(((x0 + x1) / 2, (y0 + y1) / 2), text)
        return _figure_dict([], cuts)


def _rounded(point: Point) -> list[float]:
    return [round(float(v), 4) for v in point]


def _bounds(parts: list[float], total: float) -> list[float]:
    """حدود أجزاء التقسيم كما تُرسم، من الصفر إلى البُعد: يتحقق منها split ويرسمها as_dict.

    الحد الأخير البُعد نفسه لا مجموع الأجزاء (يخالفه ضمن السماحية)، فما قبله يجب أن يبقى دونه.
    """
    return [0.0, *(round(float(done), 4) for done in itertools.accumulate(parts[:-1])), total]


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
