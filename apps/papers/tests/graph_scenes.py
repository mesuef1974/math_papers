"""رسوم مزدحمة لكل حالة من أمثلة الوحدة 7 التسعة من 12 علمي ف2 (مثال 7.2/1 و7.2/2 و7.2/4 و7.2/5 و7.3/1 و7.3/3 و7.4/1 و7.4/4 و7.4/5).

الأعداد كما تكتبها أسئلة الوحدة (z₁ وz₂ وθ والعدد المركب بصورته القياسية) وباسمي المحورين «حقيقي» و«تخيلي». مصدر واحد
للفحصين: `test_graphs.py` (الصناديق لا تتقاطع في `graph_png`) و`GraphPlot.test.ts` (في `graphTicks.ts`) من الملف
`frontend/src/utils/labelLayout.fixture.json` الذي يكتبه `python manage.py shell` من `scenes()` ويحرس تطابقه الاختباران.
"""

from __future__ import annotations

import math

from apps.papers.domain.graphs import Graph, Window

NAMES = ("حقيقي", "تخيلي")


def _graph(bound: int = 5) -> Graph:
    return Graph(Window(-bound, bound, -bound, bound), label="", axis_names=NAMES)


def _point(graph: Graph, x: float, y: float, label: str) -> Graph:
    return graph.add_dot(x, y, label=label)


def conjugate_points() -> Graph:  # 7.2 مثال 1: عدد ومرافقه
    g = _graph()
    _point(g, 3, 2, "3+2i")
    return _point(g, 3, -2, "3-2i")


def modulus() -> Graph:  # 7.2 مثال 2: القطعة من الأصل طولًا للمقياس
    g = _graph()
    g.add_segment((0, 0), (3, 4))
    return _point(g, 3, 4, "3+4i")


def parallelogram() -> Graph:  # 7.2 مثال 4: ضلعان سهمان وضلعا الإكمال متقطعان والقطر سهم
    g = _graph()
    g.add_segment((0, 0), (3, 1), arrow=True).add_segment((0, 0), (1, 3), arrow=True)
    g.add_segment((3, 1), (4, 4), dashed=True).add_segment((1, 3), (4, 4), dashed=True)
    g.add_segment((0, 0), (4, 4), arrow=True)
    _point(g, 3, 1, "z₁")
    _point(g, 1, 3, "z₂")
    _point(g, 4, 4, "z₁+z₂")
    return _point(g, 0, 0, "O")


def distance() -> Graph:  # 7.2 مثال 5: قطعة بين نقطتين موسومتين
    g = _graph()
    g.add_segment((-2, 1), (3, -2))
    _point(g, -2, 1, "z₁")
    return _point(g, 3, -2, "z₂")


def polar() -> Graph:  # 7.3 مثال 1: النقطة والقطعة وقوس السعة
    g = _graph()
    g.add_segment((0, 0), (2, 3))
    _point(g, 2, 3, "2+3i")
    return g.add_angle((0, 0), 0, 56.31, "θ")


def product() -> Graph:  # 7.3 مثال 3: نقطتان وقوسا سعتيهما
    g = _graph()
    g.add_segment((0, 0), (3, 1)).add_segment((0, 0), (-2, 2))
    _point(g, 3, 1, "z₁")
    _point(g, -2, 2, "z₂")
    return g.add_angle((0, 0), 0, 18.43, "θ₁").add_angle((0, 0), 0, 135, "θ₂")


def de_moivre() -> Graph:  # 7.4 مثال 1: نقطة وقوس سعتها
    g = _graph()
    g.add_segment((0, 0), (-3, 2))
    _point(g, -3, 2, "-3+2i")
    return g.add_angle((0, 0), 0, 146.31, "θ")


def polar_third_quadrant() -> Graph:  # نقطة في الربع الثالث وقوس سعتها أكبر من 180°
    g = _graph()
    g.add_segment((0, 0), (-3, -2))
    _point(g, -3, -2, "-3-2i")
    return g.add_angle((0, 0), 0, 213.69, "θ")


def polar_fourth_quadrant() -> Graph:  # نقطة في الربع الرابع وقوس سعتها 326°
    g = _graph()
    g.add_segment((0, 0), (3, -2))
    _point(g, 3, -2, "3-2i")
    return g.add_angle((0, 0), 0, 326.31, "θ")


def negative_root() -> Graph:  # 7.4 مثال 4: جذور على دائرة مركزها الأصل
    g = _graph().add_circle((0, 0), 2)
    r = math.sqrt(2)
    for x, y, label in ((r, r, "1+i"), (-r, r, "-1+i"), (-r, -r, "-1-i"), (r, -r, "1-i")):
        _point(g, round(x, 4), round(y, 4), label)
    return g


def six_roots() -> Graph:  # 7.4 مثال 5: ست جذور موسومة على دائرة ومضلعها
    g = _graph(4).add_circle((0, 0), 3)
    roots = [
        (round(3 * math.cos(k * math.pi / 3), 4), round(3 * math.sin(k * math.pi / 3), 4)) for k in range(6)
    ]
    for index, (x, y) in enumerate(roots):
        g.add_segment((x, y), roots[(index + 1) % 6])
    for (x, y), label in zip(
        roots, ("3", "1.5+2.6i", "-1.5+2.6i", "-3", "-1.5-2.6i", "1.5-2.6i"), strict=True
    ):
        _point(g, x, y, label)
    return g


BUILDERS = {
    "conjugate_points": conjugate_points,
    "modulus": modulus,
    "parallelogram": parallelogram,
    "distance": distance,
    "polar": polar,
    "product": product,
    "de_moivre": de_moivre,
    "polar_third_quadrant": polar_third_quadrant,
    "polar_fourth_quadrant": polar_fourth_quadrant,
    "negative_root": negative_root,
    "six_roots": six_roots,
}


def scenes() -> dict[str, dict]:
    return {name: build().as_dict() for name, build in BUILDERS.items()}


def fixture() -> dict[str, dict]:
    """لكل مشهد رسمه وتخطيطه بالمقياسين (أبعاد الصورة والإزاحة وصناديق تسميات النقاط والأقواس مقرّبة إلى 1e-3)."""
    from apps.papers.word.graph_png import rotation_layout

    def rounded(box) -> list[float]:
        return [round(v, 3) for v in box]

    out = {}
    for name, graph in scenes().items():
        layouts = {}
        for key, compact in (("normal", False), ("compact", True)):
            layout = rotation_layout(graph, compact)
            layouts[key] = {
                "width": layout["width"],
                "height": layout["height"],
                "shift": list(layout["shift"]),
                "labels": [
                    {"text": item["text"], "box": rounded(item["box"])}
                    for item in [*layout["dot_labels"], *layout["angle_labels"]]
                ],
            }
        out[name] = {"graph": graph, **layouts}
    return out
