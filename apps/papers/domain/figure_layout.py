"""تخطيط رسم المثلثات والقطع: مواضع الخطوط والعلامات والنصوص بالبكسل، هندسة خالصة بلا رسم.

يرسمه Word من `word/graph_png.py`، وتوأمه في الواجهة `frontend/src/utils/triangleLayout.ts`، ويقرأ به المولّد
مقروئية الشكل قبل قبوله (`texts_stay_close`).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from typing import Any

from .graphs import LABEL_CHAR_WIDTH, TOLERANCE, TRIANGLE_SIDE, TRIANGLE_SIDE_COMPACT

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


ON_LINE = 0.01  # طرف أقرب من ذلك إلى القطعة واقع عليها: الإحداثيات مقرّبة إلى ثلاث منازل


def _crosses(a: Point, b: Point, c: Point, d: Point) -> bool:
    """هل تقطع القطعة ab القطعة cd في نقطة داخل كلتيهما؛ طرف واقع على الأخرى ليس قطعًا."""

    def apart(p: Point, q: Point, r: Point, s: Point) -> bool:
        """r وs على جانبين مختلفين من المستقيم pq."""
        length = math.dist(p, q)
        one, two = (((q[0] - p[0]) * (t[1] - p[1]) - (q[1] - p[1]) * (t[0] - p[0])) / length for t in (r, s))
        return min(abs(one), abs(two)) > ON_LINE and one * two < 0

    return apart(a, b, c, d) and apart(c, d, a, b)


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


NAME_REACH = 12  # أول بُعد لمركز اسم النقطة عنها
SLIDE_LIMIT = 10  # أبعد ما ينزلق النص على شعاعه عن أول موضع؛ بعده يُجرَّب شعاع مائل
NAME_TURNS = tuple(math.radians(degrees) for degrees in (15, 30, 45, 60, 75, 90))  # الاسم يدور حول نقطته
LABEL_TURNS = NAME_TURNS[:2]  # والتسمية تبقى بمحاذاة قطعتها، خارجها ثم على جانبها الآخر


class CrowdedError(ValueError):
    """نص لا يتسع له موضع قرب قطعته أو نقطته."""


def _slide(
    origin: Point,
    way: Point,
    start: float,
    text: str,
    char_width: float,
    free: Callable[[Box], bool],
    limit: float = math.inf,
) -> tuple[Point, Box, float] | None:
    """أقرب موضع على الشعاع من start يكون صندوق النص فيه خاليًا، ولا شيء إن لم يوجد قبل start + limit."""
    reach = start
    while reach <= start + limit:
        center = (origin[0] + way[0] * reach, origin[1] + way[1] * reach)
        box = _box(center, text, char_width)
        if free(box):
            return center, box, reach
        reach += 0.5
    return None


def _turned(way: Point, angle: float) -> Point:
    cos, sin = math.cos(angle), math.sin(angle)
    return way[0] * cos - way[1] * sin, way[0] * sin + way[1] * cos


def _settle(
    origin: Point,
    ways: list[Point],
    first: Callable[[Point], float],
    text: str,
    char_width: float,
    free: Callable[[Box], bool],
    turns: tuple[float, ...],
    limit: float,
    strict: bool,
    near: Callable[[Box], bool] | None = None,
) -> tuple[Point, Box, float, Point]:
    """موضع النص قرب origin واتجاهه: على أحد الاتجاهات ways، وإن ضاقت فعلى أقل ميل عنها (من turns) يتسع له.

    first يعطي أول بُعد على الاتجاه، والنص لا ينزلق بعده أكثر من limit، فلا يعبر شكلًا مجاورًا إلى ما وراءه
    حيث يُنسب إلى غير قطعته. near شرط تسمية القطعة فوق خلوّ صندوقها (free)، ومعه يُجرَّب عكس الاتجاهات بالميل
    نفسه: التسمية على الجانب الآخر من قطعتها. وما لا يتسع له موضع يرفع CrowdedError في الوضع الصارم (به يرفض
    المولّد الشكل)، وفي الرسم يأخذ أقرب موضع خالٍ على اتجاهاته الأولى مهما بعُد.
    """
    sides = [ways, [(-wx, -wy) for wx, wy in ways]] if near else [ways]
    fits = near or free
    for side, turn in itertools.product(sides, (0.0, *turns)):
        tilted = [w for way in side for w in ([_turned(way, turn), _turned(way, -turn)] if turn else [way])]
        found = [
            (*slid, w) for w in tilted if (slid := _slide(origin, w, first(w), text, char_width, fits, limit))
        ]
        if found:
            return min(found, key=lambda slid: slid[2])
    if strict:
        raise CrowdedError(text)
    return min(
        ((*_slide(origin, w, first(w), text, char_width, free), w) for w in ways), key=lambda slid: slid[2]
    )


def _clear_of_side(way: Point, text: str, char_width: float) -> float:
    """أول بُعد لتسمية عن منتصف قطعتها: يبقى صندوقها على 8 من القطعة."""
    return 8 + abs(way[0]) * len(text) * char_width / 2 + abs(way[1]) * BOX_HEIGHT / 2


def _past(way: Point, name: str, text: str, char_width: float) -> float:
    """ما يقطعه صندوق text على الشعاع way ليتجاوز صندوق الاسم name المتمركز على الشعاع نفسه."""
    wide = (len(name) + len(text)) * char_width / 2 + 2 * BOX_PAD + GAP
    high = BOX_HEIGHT + GAP
    return min(wide / abs(way[0]) if way[0] else math.inf, high / abs(way[1]) if way[1] else math.inf)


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
    triangles: list[dict[str, Any]],
    longest: float,
    char_width: float,
    cuts: dict[str, Any] | None = None,
    strict: bool = False,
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
    المستطيل (graphs.Rectangle) قطع بلا مثلثات: anchors نقاط لا يُرسم اسمها، وvertices رؤوس يُرسم اسمها بعيدًا عن
    center، وتسمياته خارجه (وتسمية القطر فوقه)، وregions مضلعات مظللة تُرسم تحت كل شيء، وtexts نصوص مثبتة عند
    نقاطها لا تنزلق: ما يقطعه خط أو نص منها يُرفض في الوضع الصارم.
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
    borders: list[tuple[Point, Point]] = []  # الأضلاع والقطع بلا علاماتها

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
        borders.extend(sides)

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
    hidden = cuts.get("anchors", []) + cuts.get("vertices", [])
    spots = points | {p["name"]: pixel(p["x"], p["y"]) for p in cut_points + hidden}
    added = [pixel(p["x"], p["y"]) for p in cut_points]
    center = tuple(sum(axis) / len(added) for axis in zip(*added, strict=True)) if added else (0.0, 0.0)
    middle_of_shape = pixel(*cuts["center"]) if cuts.get("center") else None
    center = middle_of_shape or center
    lines = [[pixel(*end) for end in segment["ends"]] for segment in cut_lines]
    borders.extend((line[0], line[1]) for line in lines)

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
        "texts": [],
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

    def name_at(
        point: Point, ways: list[Point], text: str, start: float = NAME_REACH, limit: float = SLIDE_LIMIT
    ) -> tuple[Point, Box, float, Point]:
        """اسم نقطة (أو تسمية زاويتها خارج المثلث) حولها."""
        return _settle(point, ways, lambda _: start, text, char_width, free, NAME_TURNS, limit, strict)

    def label_at(middle: Point, ways: list[Point], text: str) -> tuple[Point, Box]:
        """تسمية قطعة عند منتصفها، لا يفصلها عنها ضلع ولا قطعة."""

        def first(way: Point) -> float:
            return _clear_of_side(way, text, char_width)

        def beside(box: Box) -> bool:
            center = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            return free(box) and not any(_crosses(middle, center, a, b) for a, b in borders)

        placed = _settle(
            middle, ways, first, text, char_width, free, LABEL_TURNS, SLIDE_LIMIT, strict, beside
        )
        return placed[:2]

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

    # النصوص المثبتة عند نقاطها قبل غيرها، فيتجنبها ما بعدها
    for item in cuts.get("texts", []):
        spot = pixel(item["x"], item["y"])
        box = _box(spot, item["text"], char_width)
        if strict and not free(box):
            raise CrowdedError(item["text"])
        boxes.append(box)
        cut["texts"].append((item["text"], spot, box))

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
        place_at, box, _, _ = name_at(point, ways, name)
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
        elif middle_of_shape and math.dist(middle, middle_of_shape) < 0.5:  # القطر: فوقه أولًا
            ways = [(-uy, ux) if ux < 0 else (uy, -ux)]
        else:
            ways = [_outward(middle, (ux, uy), center)]
        place_at, box = label_at(middle, ways, item["text"])
        boxes.append(box)
        cut["labels"].append((item["text"], place_at, box))
    for item in cuts.get("vertices", []):
        point = spots[item["name"]]
        way = _unit(point[0] - center[0], point[1] - center[1])
        place_at, box, _, _ = name_at(point, [way], item["name"])
        boxes.append(box)
        cut["names"].append((item["name"], place_at, box))
    for out in drawn:
        for item in out["shape"].get("labels", []) + out["shape"].get("part_labels", []):
            middle, _, normal = out["side_frame"](item["side"], points | out["place"])
            text = item["text"]
            center, box = label_at(middle, [normal], text)
            boxes.append(box)
            out["labels"].append((text, center, box))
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
            center, box, reach, way = name_at(vertex, ways, name)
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
                # يبدأ من موضع الاسم نفسه، فيتجاوز صندوقه أولًا
                limit = SLIDE_LIMIT + _past(way, name, text, char_width)
                found = name_at((vx, vy), [way], text, after, limit)[:2]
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
            "texts": [(text, at(c), moved(box)) for text, c, box in cut["texts"]],
            "regions": [path(pixel(*p) for p in region) for region in cuts.get("regions", [])],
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


CHAR_WIDTHS = (LABEL_CHAR_WIDTH, 9)  # عرض الحرف في Word ثم على الشاشة (GraphPlot.vue)


def texts_stay_close(figure: dict[str, Any]) -> bool:
    """هل يُقرأ الشكل في حجمي الرسم وعرضَي الحرف: كل نص قرب قطعته أو نقطته، لا بعيدًا حيث يُنسب إلى غيرها."""
    try:
        for longest in (TRIANGLE_SIDE, TRIANGLE_SIDE_COMPACT):
            for char_width in CHAR_WIDTHS:
                triangle_layout(figure["triangles"], longest, char_width, figure.get("cuts"), strict=True)
    except CrowdedError:
        return False
    return True
