import hashlib
import itertools
import json
import math
import random
import struct
import zlib
from pathlib import Path

import pytest
import sympy as sp

from apps.curriculum.models import BlueprintItem
from apps.papers import services
from apps.papers.api import PartOut
from apps.papers.domain import grade10_graph_problems
from apps.papers.domain import graphs as graph_module
from apps.papers.domain.figure_layout import (
    CHAR_WIDTHS,
    CrowdedError,
    _crosses,
    boxes_overlap,
    segment_hits_box,
    texts_stay_close,
    triangle_layout,
)
from apps.papers.domain.generators import Problem
from apps.papers.domain.graphs import (
    COMPACT_UNIT,
    LABEL_CHAR_WIDTH,
    LABEL_CHARS,
    TRIANGLE_SIDE,
    TRIANGLE_SIDE_COMPACT,
    Graph,
    NumberLine,
    Rectangle,
    Transversals,
    Triangle,
    TriangleFigure,
    Window,
    is_triangle,
    value_at,
)
from apps.papers.tests import graph_scenes
from apps.papers.tests.figure_texts import TEXT_REACH, text_gaps
from apps.papers.word import graph_png
from apps.papers.word.graph_png import GLYPHS, K, render_graph

x = sp.Symbol("x", real=True)


def test_window_must_contain_origin():
    with pytest.raises(ValueError):
        Window(1, 5, -5, 5)


def test_curve_is_split_where_it_leaves_the_window():
    graph = Graph(Window(-5, 5, -5, 5)).add_curve(x**2 - 3, -5, 5)
    assert len(graph.curves) == 1  # يخرج من الأعلى عند الطرفين فيُقص دون أن ينقسم
    split = Graph(Window(-5, 5, -5, 5)).add_curve(1 / x, -5, 5)
    assert len(split.curves) == 2  # خط التقارب x=0 يقسم المنحنى
    for curve in split.curves:
        assert all(-5.2 <= py <= 5.2 for _, py in curve)


def test_value_at_reads_the_drawn_curve():
    graph = Graph(Window(-5, 5, -5, 5)).add_curve(2 * x - 1, -2, 3).as_dict()
    assert value_at(graph, 1.0)[0] == pytest.approx(1.0, abs=1e-3)
    assert value_at(graph, 4.0) == []


def test_circle_is_one_closed_curve_at_the_radius():
    graph = Graph(Window(-7, 7, -7, 7), label="").add_circle((2, -1), 4).as_dict()
    (curve,) = graph["curves"]
    assert curve[0] == curve[-1] and len(curve) > 100
    assert all(math.hypot(px - 2, py + 1) == pytest.approx(4, abs=1e-3) for px, py in curve)
    # محيط كامل: لا فجوة بين نقطتين متتاليتين، ومجموع الأوتار هو المحيط
    chords = [math.dist(a, b) for a, b in zip(curve, curve[1:], strict=False)]
    assert max(chords) < 0.2 and sum(chords) == pytest.approx(8 * math.pi, abs=0.01)


@pytest.mark.parametrize(("center", "radius"), [((4, 0), 4), ((0, -6), 2), ((0, 0), 0)])
def test_circle_must_fit_in_the_window(center, radius):
    with pytest.raises(ValueError):
        Graph(Window(-7, 7, -7, 7)).add_circle(center, radius)


def png_rows(graph: Graph, compact: bool) -> list[bytes]:
    """صفوف البكسل من صورة Word (رمادية 8 بت بلا مرشّحات)."""
    png, _, _ = render_graph(graph.as_dict(), compact=compact)
    width, height = struct.unpack(">II", png[16:24])
    start = png.index(b"IDAT")
    (length,) = struct.unpack(">I", png[start - 4 : start])
    raw = zlib.decompress(png[start + 4 : start + 4 + length])
    return [raw[row * (width + 1) + 1 : (row + 1) * (width + 1)] for row in range(height)]


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_draws_the_circle_with_equal_scale(compact):
    """عرض الدائرة وارتفاعها بالبكسل: ما تغيّر في الصورة حين أُضيفت الدائرة."""
    window = Window(-7, 7, -7, 7)
    bare = png_rows(Graph(window, label=""), compact)
    drawn = png_rows(Graph(window, label="").add_circle((1, -2), 4), compact)
    changed = [
        (col, row)
        for row, (before, after) in enumerate(zip(bare, drawn, strict=True))
        for col, (a, b) in enumerate(zip(before, after, strict=True))
        if a != b
    ]
    cols, rows = [c for c, _ in changed], [r for _, r in changed]
    across, down = max(cols) - min(cols), max(rows) - min(rows)
    assert abs(across - down) <= 1
    assert across == pytest.approx(8 * (17 if compact else 26) * K, abs=3 * K)


def compact_axes() -> tuple[list[bytes], list[bytes], int, int, list[tuple[int, int]]]:
    """الرسم المصغّر على [−5, 5]² ومرجعه نافذة y فيها من −1 (أرقام x في مواضعها نفسها، ولا رقم y سالب لأن الأرقام
    داخل النافذة لا على حافتها). يعيد الصورتين وعمود x = −1 وصف المحور x وبكسلات حبر الرقم −1 على محور x من المرجع
    (أغمق من الشبكة: الرقم بالرمادي SOFT والشبكة أفتح)."""
    full = png_rows(Graph(Window(-5, 5, -5, 5), label=""), compact=True)
    ref = png_rows(Graph(Window(-5, 5, -1, 5), label=""), compact=True)
    column = round((graph_png.PAD + 4 * COMPACT_UNIT) * K)
    axis = round((graph_png.PAD + 5 * COMPACT_UNIT) * K)
    ink = [
        (col, row)
        for row in range(axis + 2 * K, axis + 20 * K)
        for col in range(column - 9 * K, column + 9 * K)
        if ref[row][col] < (graph_png.SOFT + graph_png.GRID) // 2
    ]
    return full, ref, column, axis, ink


def test_compact_y_label_keeps_the_x_label_minus_one_whole():
    """قرار المالك 2026-12-05 «أرقام أصغر» في المصغّر: هالة −1 على محور y كانت تقص −1 على محور x. كل بكسل من حبر
    −1 على محور x كما هو في المرجع الذي لا رقم y تحت محوره."""
    full, ref, _, _, ink = compact_axes()
    assert len(ink) > 40
    cut = [(col, row) for col, row in ink if full[row][col] != ref[row][col]]
    assert not cut, f"{len(cut)} بكسل من −1 على محور x غيّرها رقم على محور y"


def test_compact_y_labels_do_not_break_the_grid_line_at_minus_one():
    """خط الشبكة عند x = −1 متصل من أعلى الشبكة إلى أسفلها في المصغّر: لا تقطعه هالة رقم على محور y. المستثنى المحور
    x وهالة −1 على محور x الموضوعة عليه عمدًا."""
    full, _, column, axis, ink = compact_axes()
    top = round(graph_png.PAD * K) + 2
    bottom = round((graph_png.PAD + 10 * COMPACT_UNIT) * K) - 2
    skip = range(axis - 2 * K, max(row for _, row in ink) + 3 * K)
    white = [row for row in range(top, bottom) if row not in skip and full[row][column] == 255]
    assert not white, f"خط الشبكة عند x = −1 مقطوع في {len(white)} صفًّا"


@pytest.mark.parametrize("compact", [False, True])
def test_tick_layout_is_the_owner_decision(compact):
    """الكبير كما كان (8.6 و15 و6)، والمصغّر 7.2 و11.5 و3.5 (قرار المالك 2026-12-05)؛ GraphPlot.vue يتبعه."""
    assert graph_png.TICK_LAYOUT[compact] == ((7.2, 11.5, 3.5) if compact else (8.6, 15, 6))


def test_dots_outside_window_are_rejected():
    with pytest.raises(ValueError):
        Graph(Window(-5, 5, -5, 5)).add_dot(6, 0)


def test_serialized_graph_is_plain_numbers():
    data = (
        Graph(Window(-4, 4, -3, 3), label="f′")
        .add_curve(x, -4, 4)
        .add_dot(0, 0, closed=False)
        .add_line(1, (0, 0))
        .as_dict()
    )
    assert data["window"] == [-4, 4, -3, 3]
    assert data["dots"] == [[0.0, 0.0, False]]
    assert data["label"] == "f′"
    assert all(isinstance(v, float) for curve in data["curves"] for point in curve for v in point)


@pytest.mark.parametrize("compact", [False, True])
def test_number_line_picture_is_much_wider_than_tall(compact):
    line = NumberLine(-7, 7).add_interval(None, -2, closed_end=True).add_interval(3, None)
    png, width, height = render_graph(line.as_dict(), compact=compact)
    assert png.startswith(b"\x89PNG") and width > 4 * height
    empty, _, _ = render_graph(NumberLine(-7, 7).as_dict(), compact=compact)
    assert empty != png


def test_number_line_keeps_graph_keys_and_opens_infinite_ends():
    plane = Graph(Window(-5, 5, -5, 5)).as_dict()
    line = NumberLine(-7, 7).add_interval(None, 2, True, True).as_dict()
    assert set(line) == set(plane) | {"kind", "intervals"}
    assert line["intervals"] == [[None, 2.0, False, True]]


@pytest.mark.parametrize(("start", "end"), [(-7, 0), (0, 8), (3, 3), (4, 1)])
def test_number_line_rejects_an_interval_outside_or_empty(start, end):
    with pytest.raises(ValueError):
        NumberLine(-7, 7).add_interval(start, end)


def right_triangle() -> Triangle:
    return (
        Triangle(("A", 0, 0), ("B", 4, 0), ("C", 0, 3))
        .label_side("B", "C", "x + 1")
        .mark_right_angle("A")
        .mark_congruent("A", "B", 2)
    )


def test_triangle_keeps_graph_keys_and_its_window_holds_the_vertices():
    data = right_triangle().as_dict()
    assert data["kind"] == "triangle"
    assert set(data) == set(NumberLine(-7, 7).as_dict()) | {"figure"}
    assert data["label"] == "" and not any(data[k] for k in ("curves", "dots", "asymptotes", "lines"))
    x_min, x_max, y_min, y_max = data["window"]
    (shape,) = data["figure"]["triangles"]
    assert [v["name"] for v in shape["vertices"]] == ["A", "B", "C"]
    assert all(x_min < v["x"] < x_max and y_min < v["y"] < y_max for v in shape["vertices"])
    assert shape["labels"] == [{"side": ["B", "C"], "text": "x + 1"}]
    assert shape["right_angles"] == ["A"]
    assert shape["ticks"] == [{"side": ["A", "B"], "count": 2}]


@pytest.mark.parametrize(
    "vertices",
    [
        (("A", 0, 0), ("B", 1, 1), ("C", 3, 3)),
        (("A", 0, 0), ("A", 4, 0), ("C", 0, 3)),
        (("AB", 0, 0), ("B", 4, 0), ("C", 0, 3)),
    ],
)
def test_triangle_rejects_collinear_or_badly_named_vertices(vertices):
    with pytest.raises(ValueError):
        Triangle(*vertices)


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("mark_right_angle", ("B",)),
        ("mark_right_angle", ("D",)),
        ("mark_congruent", ("A", "B", 0)),
        ("mark_congruent", ("A", "B", 4)),
        ("mark_congruent", ("A", "D", 1)),
        ("label_side", ("A", "D", "3")),
        ("label_side", ("A", "A", "3")),
        ("label_side", ("A", "B", "طول")),
        ("label_side", ("A", "B", "x" * 11)),
    ],
)
def test_triangle_rejects_a_wrong_mark(method, args):
    with pytest.raises(ValueError):
        getattr(right_triangle(), method)(*args)


def test_is_triangle_only_for_triangles():
    saved = Graph(Window(-5, 5, -5, 5)).as_dict()
    assert is_triangle(right_triangle().as_dict())
    others = (saved, {**saved, "kind": "plane"}, NumberLine(-7, 7).as_dict(), None)
    assert not any(is_triangle(graph) for graph in others)


def rendered_part(graph: dict) -> dict:
    problem = Problem(
        lesson="3.3",
        stem="س",
        answer="1",
        steps=("خطوة",),
        wrong=(),
        level="K",
        variant="t",
        check={},
        graph=graph,
    )
    slot = services.PartSlot("", "3.3", "درس", BlueprintItem.Kind.ESSAY, 2, "K")
    return services.render_part(problem, slot, random.Random(1))


OLD_CUT_KEYS = ("points", "segments", "labels", "ticks", "squares", "arcs")
# مفاتيح المستطيل: لا يكتبها باني غيره، والمخطط يملؤها فارغة عند الإخراج
NEW_CUTS = {"anchors": [], "vertices": [], "center": None, "regions": [], "texts": []}
EMPTY_CUTS = {key: [] for key in OLD_CUT_KEYS} | NEW_CUTS


def filled(graph: dict) -> dict:
    """ناتج as_dict كما يخرجه المخطط: مفاتيح المستطيل الغائبة فارغة."""
    figure = graph["figure"]
    return {**graph, "figure": {**figure, "cuts": NEW_CUTS | figure["cuts"]}}


@pytest.mark.django_db
def test_triangle_passes_through_the_part_schema_whole(loaded_courses):
    data = right_triangle().as_dict()
    assert PartOut.model_validate(rendered_part(data)).model_dump(mode="json")["graph"] == filled(data)
    saved = Graph(Window(-5, 5, -5, 5)).as_dict()
    out = PartOut.model_validate(rendered_part(saved)).model_dump(mode="json")["graph"]
    assert out["kind"] == "plane" and out["figure"] == {"triangles": [], "cuts": EMPTY_CUTS}


def pixels(png: bytes) -> tuple[bytes, int]:
    """(الصفوف بعد فك الضغط، طول الصف مع بايت المرشِّح)."""
    start = png.index(b"IDAT")
    (length,) = struct.unpack(">I", png[start - 4 : start])
    (width,) = struct.unpack(">I", png[16:20])
    return zlib.decompress(png[start + 4 : start + 4 + length]), width + 1


def layout_of(shape: Triangle, compact: bool = False) -> dict:
    side = TRIANGLE_SIDE_COMPACT if compact else TRIANGLE_SIDE
    return triangle_layout(shape.as_dict()["figure"]["triangles"], side, LABEL_CHAR_WIDTH)


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_draws_the_triangle_with_equal_scale(compact):
    data = right_triangle().as_dict()
    png, width, height = render_graph(data, compact=compact)
    assert png.startswith(b"\x89PNG")
    assert struct.unpack(">II", png[16:24]) == (width * K, height * K)
    a, b, c = layout_of(right_triangle(), compact)["shapes"][0]["corners"]
    assert math.dist(a, b) / 4 == pytest.approx(math.dist(a, c) / 3, abs=1e-3)
    assert math.dist(b, c) == pytest.approx(TRIANGLE_SIDE_COMPACT if compact else TRIANGLE_SIDE, abs=1e-3)
    other = Triangle(("A", 0, 0), ("B", 4, 0), ("C", 1, 3)).as_dict()
    bare = Triangle(("A", 0, 0), ("B", 4, 0), ("C", 0, 3)).as_dict()
    assert len({png, render_graph(other, compact)[0], render_graph(bare, compact)[0]}) == 3


def test_every_allowed_label_character_has_a_word_glyph():
    assert LABEL_CHARS - {" "} <= set(GLYPHS)


def plain_triangle() -> Triangle:
    return Triangle(("A", 0, 0), ("B", 4, 0), ("C", 0, 3))


def test_triangle_serializes_arcs_and_parallels_as_plain_json():
    data = plain_triangle().mark_angle("B", 2, "40°").mark_angle("C").mark_parallel("B", "A", 2).as_dict()
    (shape,) = data["figure"]["triangles"]
    assert shape["arcs"] == [
        {"vertex": "B", "count": 2, "text": "40°"},
        {"vertex": "C", "count": 1, "text": ""},
    ]
    assert shape["parallels"] == [{"side": ["B", "A"], "count": 2}]
    assert json.loads(json.dumps(data)) == data
    (bare,) = plain_triangle().as_dict()["figure"]["triangles"]
    assert bare["arcs"] == [] and bare["parallels"] == []


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("mark_angle", ("B", 0)),
        ("mark_angle", ("B", 4)),
        ("mark_angle", ("D",)),
        ("mark_angle", ("A",)),  # عليه مربع القائمة
        ("mark_angle", ("B", 1, "س")),
        ("mark_angle", ("B", 1, " ")),
        ("mark_angle", ("B", 1, "x" * 11)),
        ("mark_parallel", ("A", "B", 0)),
        ("mark_parallel", ("A", "B", 3)),
        ("mark_parallel", ("A", "D")),
        ("mark_parallel", ("A", "A")),
    ],
)
def test_triangle_rejects_a_wrong_arc_or_parallel_mark(method, args):
    with pytest.raises(ValueError):
        getattr(right_triangle(), method)(*args)


def test_triangle_rejects_a_right_angle_square_over_an_arc():
    with pytest.raises(ValueError):
        plain_triangle().mark_angle("A").mark_right_angle("A")


@pytest.mark.django_db
def test_triangle_saved_before_arcs_opens_and_draws_as_with_empty_keys(loaded_courses):
    """المحفوظ بلا مفتاحي arcs وparallels يُرسم كالمحفوظ بهما فارغين."""
    data = right_triangle().as_dict()
    saved = json.loads(json.dumps(data))
    for key in ("arcs", "parallels"):
        del saved["figure"]["triangles"][0][key]
    assert PartOut.model_validate(rendered_part(saved)).model_dump(mode="json")["graph"] == filled(data)
    assert render_graph(saved)[0] == render_graph(data)[0]
    # نافذة #236 الأوسع لا تغيّر الرسم
    assert render_graph({**saved, "window": [-4, 8, -4, 7]})[0] == render_graph(data)[0]


def test_triangle_picture_follows_the_glyph_width(monkeypatch):
    labelled = plain_triangle().label_side("A", "C", "x + 10").as_dict()
    narrow = render_graph(labelled)[1]
    monkeypatch.setattr(graph_png, "LABEL_CHAR_WIDTH", graph_png.LABEL_CHAR_WIDTH * 2)
    assert render_graph(labelled)[1] > narrow


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_puts_the_triangle_sides_where_the_layout_says(compact):
    png = render_graph(plain_triangle().as_dict(), compact=compact)[0]
    raw, stride = pixels(png)
    a, b, c = layout_of(plain_triangle(), compact)["shapes"][0]["corners"]

    def pixel(point) -> int:
        return raw[round(point[1] * K) * stride + 1 + round(point[0] * K)]

    def middle(p, q):
        return (p[0] + q[0]) / 2, (p[1] + q[1]) / 2

    for point in (a, b, c, middle(a, b), middle(a, c), middle(b, c)):
        assert pixel(point) == 0, point
    assert pixel((b[0], c[1])) == 255 and pixel(middle(a, middle(b, c))) == 255


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_draws_arcs_and_parallel_arrows(compact):
    def png(shape: Triangle) -> bytes:
        return render_graph(shape.as_dict(), compact=compact)[0]

    pictures = [
        png(plain_triangle()),
        png(plain_triangle().mark_angle("B")),
        png(plain_triangle().mark_angle("B", 2)),
        png(plain_triangle().mark_angle("B", 1, "x")),
        png(plain_triangle().mark_parallel("A", "B")),
        png(plain_triangle().mark_parallel("B", "A")),
        png(plain_triangle().mark_parallel("A", "B", 2)),
    ]
    assert len(set(pictures)) == len(pictures)


def corner_shape(**marks) -> dict:
    vertices = [{"name": n, "x": px, "y": py} for n, px, py in (("A", 0, 0), ("B", 200, 0), ("C", 0, 200))]
    return {"vertices": vertices, "labels": [], "right_angles": [], "ticks": [], **marks}


def test_arc_stays_inside_and_its_text_sits_past_it_on_the_bisector():
    shape = corner_shape(arcs=[{"vertex": "A", "count": 3, "text": "x"}])
    (out,) = triangle_layout([shape], 200 * math.sqrt(2), 9)["shapes"]
    assert [vertex for vertex, _ in out["arcs"]] == ["A"] * 3
    ax, ay = out["corners"][0]
    points = [point for _, arc in out["arcs"] for point in arc]
    assert all(px >= ax - 1e-6 and py <= ay + 1e-6 for px, py in points)
    ((_, _, (px, py), _),) = out["angle_labels"]
    assert px - ax == pytest.approx(ay - py)
    assert math.dist((ax, ay), (px, py)) > max(math.dist((ax, ay), point) for point in points)


def test_congruent_ticks_and_parallel_arrows_part_ways_on_one_side():
    shape = corner_shape(
        ticks=[{"side": ["B", "A"], "count": 3}], parallels=[{"side": ["A", "B"], "count": 2}]
    )
    (out,) = triangle_layout([shape], 200 * math.sqrt(2), 9)["shapes"]
    ticks_end = max(point[0] for tick in out["ticks"] for point in tick)
    assert ticks_end < min(point[0] for arrow in out["parallels"] for point in arrow)


def preview_case(name: str, k: int = 1) -> Triangle:
    """الحالات أ وب وج من معاينة #237، ومثلث عادي؛ k يضاعف الإحداثيات."""

    def build(*vertices):
        return Triangle(*((n, px * k, py * k) for n, px, py in vertices))

    if name == "small":
        shape = build(("D", 0, 0), ("E", 2, 0), ("F", 0, 1)).mark_right_angle("D")
        return shape.mark_angle("E", 1, "27°").mark_angle("F", 2, "y")
    if name == "acute":
        return build(("K", 0, 0), ("L", 9, 0), ("M", 8, 1)).mark_angle("K", 1, "6°")
    if name == "apex":
        return build(("P", 0, 0), ("Q", 6, 0), ("R", 3, 5)).mark_angle("R", 1, "2x")
    shape = build(("A", 0, 0), ("B", 5, 0), ("C", 1, 4)).mark_angle("B", 1, "40°")
    return shape.label_side("A", "B", "x + 1").label_side("A", "C", "12").mark_parallel("B", "C")


CASES = ["small", "acute", "apex", "plain"]


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize("name", CASES)
def test_similar_triangles_make_the_same_picture(name, compact):
    one, ten = (render_graph(preview_case(name, k).as_dict(), compact) for k in (1, 10))
    assert one == ten


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize("name", CASES)
def test_text_boxes_neither_overlap_nor_cross_a_side(name, compact):
    layout = layout_of(preview_case(name), compact)
    (shape,) = layout["shapes"]
    boxes = [item[-1] for key in ("names", "labels", "angle_labels") for item in shape[key]]
    assert len(boxes) >= 4
    assert not any(boxes_overlap(a, b) for a, b in itertools.combinations(boxes, 2))
    for side in itertools.combinations(shape["corners"], 2):
        assert not any(segment_hits_box(*side, box) for box in boxes)
    assert all(
        0 <= x0 and 0 <= y0 and x1 <= layout["width"] and y1 <= layout["height"] for x0, y0, x1, y1 in boxes
    )


def test_segment_hits_box():
    box = (0.0, 0.0, 10.0, 10.0)
    assert segment_hits_box((-5, 5), (15, 5), box) and segment_hits_box((2, 2), (3, 3), box)
    assert not segment_hits_box((-5, 12), (15, 12), box) and not segment_hits_box((-5, 5), (-1, 5), box)


def inside_triangle(point, corners) -> bool:
    def area(p, q, r) -> float:
        return abs((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]))

    a, b, c = corners
    return area(point, a, b) + area(point, b, c) + area(point, c, a) <= area(a, b, c) * (1 + 1e-9)


@pytest.mark.parametrize(("name", "expected"), [("acute", False), ("plain", True)])
def test_angle_text_goes_outside_only_when_it_cannot_fit(name, expected):
    (shape,) = layout_of(preview_case(name))["shapes"]
    ((_, _, center, _),) = shape["angle_labels"]
    assert inside_triangle(center, shape["corners"]) is expected


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize("name", CASES)
def test_angle_text_erases_no_side_pixel(name, compact):
    def dark_side_pixels(graph: dict) -> int:
        side = TRIANGLE_SIDE_COMPACT if compact else TRIANGLE_SIDE
        (shape,) = triangle_layout(graph["figure"]["triangles"], side, LABEL_CHAR_WIDTH)["shapes"]
        raw, stride = pixels(render_graph(graph, compact)[0])
        count = 0
        for (ax, ay), (bx, by) in itertools.combinations(shape["corners"], 2):
            for i in range(401):
                px, py = ax + (bx - ax) * i / 400, ay + (by - ay) * i / 400
                count += raw[int(py * K) * stride + 1 + int(px * K)] < 128
        return count

    labelled = preview_case(name).as_dict()
    bare = json.loads(json.dumps(labelled))
    for arc in bare["figure"]["triangles"][0]["arcs"]:
        arc["text"] = ""
    assert dark_side_pixels(labelled) >= dark_side_pixels(bare) > 1000


# --- مثلثان متشابهان بأوضاعهما ---


def pair_figure(mode: str) -> TriangleFigure:
    """شكل مثبت لكل وضع؛ القيم نفسها في utils/triangleLayout.test.ts."""
    if mode == "separate":
        return TriangleFigure.separate(
            Triangle(("A", 0, 0), ("B", 4, 0), ("C", 1, 3)).label_side("A", "B", "8"),
            Triangle(("D", 6, 0), ("E", 8, 0), ("F", 6.5, 1.5)).label_side("D", "E", "4"),
        )
    if mode == "crossed":
        first = Triangle(("A", -4, 3), ("B", -4, -1), ("C", 0, 0)).label_side("C", "A", "6")
        second = Triangle(("D", 2, -1.5), ("E", 2, 0.5), ("C", 0, 0)).label_side("C", "D", "3")
        return TriangleFigure.crossed(first.mark_angle("C", 1, "x"), second.mark_angle("C", 1, "x"))
    big = Triangle(("A", 2, 5), ("B", 0, 0), ("C", 7, 0)).label_side("B", "C", "15").mark_angle("B")
    small = Triangle(("A", 2, 5), ("D", 0.8, 2), ("E", 5, 2)).mark_angle("D")
    small.label_side("A", "D", "6").label_side("D", "E", "9")
    return TriangleFigure.nested(big, small).label_part("D", "B", "4").label_part("E", "C", "x")


# (العرض، الارتفاع، ولكل مثلث: أسماء رؤوسه ثم تسميات أضلاعه ثم زواياه بمراكزها)
PAIR_LAYOUTS = {
    "separate": (
        382,
        183,
        [
            [("A", 11.27, 159.3), ("B", 201.79, 156.87), ("C", 60.67, 13.32), ("8", 105.85, 169.28)],
            [("D", 265.82, 159.3), ("E", 371.5, 156.87), ("F", 294.02, 76.96), ("4", 317.98, 169.28)],
        ],
    ),
    "crossed": (
        256,
        212,
        [
            [
                ("A", 14.41, 13.82),
                ("B", 11.38, 180.03),
                ("C", 167.07, 117.81),
                ("6", 102.74, 64.68),
                ("x", 132.14, 126.57),
            ],
            [("D", 241.59, 198.18), ("E", 244.62, 103.97), ("3", 189.26, 174.32), ("x", 195.86, 139.43)],
        ],
    ),
    "nested": (
        221,
        183,
        [
            [
                ("A", 69.5, 13.25),
                ("B", 11.06, 159.01),
                ("C", 210.28, 156.87),
                ("15", 110.1, 169.28),
                ("4", 16.77, 121.06),
                ("x", 186.14, 114.42),
            ],
            [("D", 30.22, 96.91), ("E", 158.18, 91.47), ("6", 42.23, 57.42), ("9", 94.82, 118.37)],
        ],
    ),
}
MODES = list(PAIR_LAYOUTS)


def pair_layout(mode: str, compact: bool = False) -> dict:
    side = TRIANGLE_SIDE_COMPACT if compact else TRIANGLE_SIDE
    return triangle_layout(pair_figure(mode).as_dict()["figure"]["triangles"], side, LABEL_CHAR_WIDTH)


def pair_texts(shape: dict) -> list[tuple]:
    """(النص، مركزه، صندوقه) لكل نص في المثلث."""
    return shape["names"] + shape["labels"] + [item[1:] for item in shape["angle_labels"]]


@pytest.mark.django_db
@pytest.mark.parametrize("mode", MODES)
def test_triangle_pair_serializes_as_two_triangles(loaded_courses, mode):
    data = pair_figure(mode).as_dict()
    assert data["kind"] == "triangle" and set(data) == set(right_triangle().as_dict())
    assert json.loads(json.dumps(data)) == data
    first, second = data["figure"]["triangles"]
    assert set(first) == set(second) == set(right_triangle().element())
    shared = {v["name"] for v in first["vertices"]} & {v["name"] for v in second["vertices"]}
    assert len(shared) == (0 if mode == "separate" else 1)
    assert PartOut.model_validate(rendered_part(data)).model_dump(mode="json")["graph"] == filled(data)


def tri(names: str, *points: tuple[float, float]) -> Triangle:
    return Triangle(*((n, *p) for n, p in zip(names, points, strict=True)))


@pytest.mark.parametrize(
    ("mode", "second"),
    [
        ("separate", tri("ADE", (6, 0), (8, 0), (6, 2))),  # اسم مكرر
        ("separate", tri("DEF", (2, 1), (6, 1), (6, 3))),  # تقاطع
        ("separate", tri("DEF", (4, 0), (6, 0), (6, 2))),  # تماس
        ("separate", tri("DEF", (1, 1), (2, 1), (1, 2))),  # محتوى
        ("separate", tri("DEF", (-5, -5), (20, -5), (-5, 20))),  # يحتوي
        ("crossed", tri("ADE", (1, 0), (-1, 0), (1, -2))),  # إحداثيان للرأس المشترك
        ("crossed", tri("ADE", (0, 0), (-2, 0), (-1, -2))),  # ضلع ليس على استقامة
        ("crossed", tri("ADE", (0, 0), (2, 0), (0, 2))),  # على الضلعين نفسيهما لا مقابلهما
        ("crossed", tri("ABE", (0, 0), (4, 0), (0, -2))),  # رأسان مشتركان
        ("crossed", tri("DEF", (0, 0), (-2, 0), (0, -2))),  # لا رأس مشترك
        ("nested", tri("ADE", (0, 0), (2, 0), (1, 1))),  # رأس داخل الكبير لا على ضلعه
        ("nested", tri("ADE", (0, 0), (5, 0), (0, 2))),  # خارج الضلع
        ("nested", tri("ADE", (0, 0), (4, 0), (0, 2))),  # على طرف الضلع
        ("nested", tri("ADE", (0, 1), (2, 0), (0, 2))),  # إحداثيان للرأس المشترك
    ],
)
def test_triangle_pair_rejects_a_wrong_geometry(mode, second):
    with pytest.raises(ValueError):
        getattr(TriangleFigure, mode)(tri("ABC", (0, 0), (4, 0), (0, 4)), second)


@pytest.mark.parametrize(
    "args",
    [("A", "B", "1"), ("D", "D", "1"), ("D", "Z", "1"), ("D", "C", "1"), ("D", "B", "س")],
)
def test_label_part_rejects_what_is_not_a_part_of_a_side(args):
    with pytest.raises(ValueError):
        pair_figure("nested").label_part(*args)


@pytest.mark.parametrize("mode", MODES)
def test_triangle_pair_layout_is_the_pinned_one(mode):
    # عرض الحرف 9 كما تمرره GraphPlot.vue، فيتطابق العارضان
    layout = triangle_layout(pair_figure(mode).as_dict()["figure"]["triangles"], TRIANGLE_SIDE, 9)
    width, height, shapes = PAIR_LAYOUTS[mode]
    assert (layout["width"], layout["height"]) == (width, height)
    for shape, expected in zip(layout["shapes"], shapes, strict=True):
        assert [text for text, _, _ in pair_texts(shape)] == [text for text, _, _ in expected]
        centers = [v for _, center, _ in pair_texts(shape) for v in center]
        assert centers == pytest.approx([v for _, *center in expected for v in center], abs=0.01)


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize("mode", MODES)
def test_triangle_pair_texts_are_clear_of_each_other_and_of_every_line(mode, compact):
    layout = pair_layout(mode, compact)
    shapes = layout["shapes"]
    longest = max(math.dist(a, b) for s in shapes for a, b in itertools.combinations(s["corners"], 2))
    assert longest == pytest.approx(TRIANGLE_SIDE_COMPACT if compact else TRIANGLE_SIDE, abs=1e-2)

    boxes = [box for shape in shapes for _, _, box in pair_texts(shape)]
    assert not any(boxes_overlap(a, b) for a, b in itertools.combinations(boxes, 2))
    segments = [side for s in shapes for side in itertools.combinations(s["corners"], 2)]
    for s in shapes:
        for path in s["squares"] + [p for _, p in s["arcs"]] + s["ticks"] + s["parallels"]:
            segments += itertools.pairwise(path)
    assert not any(segment_hits_box(*segment, box) for segment in segments for box in boxes)
    assert all(
        0 <= x0 and 0 <= y0 and x1 <= layout["width"] and y1 <= layout["height"] for x0, y0, x1, y1 in boxes
    )
    names = [text for shape in shapes for text, _, _ in shape["names"]]
    assert len(names) == len(set(names)) == (6 if mode == "separate" else 5)


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize("mode", MODES)
def test_word_png_draws_both_triangles(mode, compact):
    png, width, height = render_graph(pair_figure(mode).as_dict(), compact=compact)
    layout = pair_layout(mode, compact)
    assert (width, height) == (layout["width"], layout["height"])
    raw, stride = pixels(png)
    for shape in layout["shapes"]:
        for x, y in shape["corners"]:
            assert raw[round(y * K) * stride + 1 + round(x * K)] == 0


def test_nested_shared_sides_are_drawn_once_and_parts_are_labelled_at_their_middle():
    big, small = pair_layout("nested")["shapes"]
    assert [len(path) for path in big["outline"]] == [4]
    assert small["outline"] == [[small["corners"][1], small["corners"][2]]]  # DE وحده
    b, d = big["corners"][1], small["corners"][1]
    (center,) = [center for text, center, _ in big["labels"] if text == "4"]
    middle = ((b[0] + d[0]) / 2, (b[1] + d[1]) / 2)
    along = (center[0] - middle[0]) * (d[0] - b[0]) + (center[1] - middle[1]) * (d[1] - b[1])
    assert along == pytest.approx(0, abs=0.1)


# ناتج المثلث الواحد قبل إضافة المثلثين (#238): الأبعاد والرؤوس ومراكز النصوص وبصمة البكسلات
SINGLE_238 = {
    "small": (
        (204, 128),
        [20.0, 105.498, 180.997, 105.498, 20.0, 25.0],
        [11.161, 114.337, 192.676, 108.255, 13.165, 13.942, 105.084, 87.577, 36.561, 51.795],
        ("176be5f1d3442391", "fbff8bacd728ef65"),  # pragma: allowlist secret
    ),
    "acute": (
        (250, 63),
        [48.0, 45.0, 228.0, 45.0, 208.0, 25.0],
        [36.023, 45.746, 239.087, 49.592, 211.894, 13.65, 15.563, 47.019],
        ("b4099a195dfa7efe", "b8bea97a106b7211"),  # pragma: allowlist secret
    ),
    "apex": (
        (224, 194),
        [22.0, 175.0, 202.0, 175.0, 112.0, 25.0],
        [11.558, 180.912, 212.442, 180.912, 112.0, 13.0, 112.0, 58.5],
        ("6e794e5ac8ac0336", "0762047a3523b9cc"),  # pragma: allowlist secret
    ),
    "plain": (
        (202, 183),
        [21.0, 152.279, 180.099, 152.279, 52.82, 25.0],
        [11.542, 159.664, 191.186, 156.871, 49.617, 13.435]  # الأسماء
        + [100.549, 169.279, 18.247, 83.974, 130.21, 131.614],  # الأضلاع ثم الزاوية
        ("a63966d2ee7059d9", "71bf761b609fb3be"),  # pragma: allowlist secret
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_single_triangle_is_drawn_as_before(name):
    size, corners, centers, hashes = SINGLE_238[name]
    layout = layout_of(preview_case(name))
    (shape,) = layout["shapes"]
    assert (layout["width"], layout["height"]) == size
    assert [v for point in shape["corners"] for v in point] == pytest.approx(corners, abs=1e-3)
    assert [v for _, center, _ in pair_texts(shape) for v in center] == pytest.approx(centers, abs=1e-3)
    saved = preview_case(name).as_dict()
    del saved["figure"]["triangles"][0]["part_labels"]  # الرسم المحفوظ قبل المفتاح
    del saved["figure"]["cuts"]
    for compact, expected in zip((False, True), hashes, strict=True):
        raw = pixels(render_graph(saved, compact)[0])[0]
        assert hashlib.sha256(raw).hexdigest()[:16] == expected


# --- القطع داخل المثلث، والمتوازيات والقواطع ---


def right_345() -> Triangle:
    return Triangle(("C", 0, 0), ("A", 4, 0), ("B", 0, 3)).mark_right_angle("C")


def scalene() -> Triangle:
    return Triangle(("A", 2, 4), ("B", 0, 0), ("C", 7, 0))


STRAIGHT = ((1, 3), (0, 0))
SLANT = ((4, 3), (6, 0))


def transversals(levels=(5, 3, 0), names=("ABC", "DEF")) -> Transversals:
    first, second = ((1, levels[0]), (0, 0)), ((4, levels[0]), (6, 0))
    return Transversals(levels, first, second, names)


def cut_figure(name: str):
    """شكل مثبت من كل نوع؛ القيم نفسها في utils/cutShapes.fixture.ts."""
    if name == "altitude":
        shape = right_345().add_altitude("C", "D").label_side("A", "D", "3.2").label_side("D", "B", "1.8")
        return shape.label_side("C", "D", "h").label_side("C", "A", "4")
    if name == "bisector":
        shape = scalene().add_bisector("A", "D").label_side("A", "B", "6").label_side("A", "C", "9")
        return shape.label_side("B", "D", "4").label_side("D", "C", "x")
    if name == "two":
        shape = transversals((3, 0), ("AB", "CD"))
        return shape.label_part("A", "B", "4").label_part("C", "D", "6")
    if name == "short":  # جزء أقصر من تسميته: تميل عن عمود قطعتها
        shape = (
            Triangle(("A", 0, 12), ("B", 0, -75), ("C", 30, 0)).mark_right_angle("C").add_altitude("C", "D")
        )
        return shape.label_side("A", "D", "12").label_side("D", "B", "75").label_side("C", "D", "2x+1")
    # narrow: شريط أضيق من تسميته خارج القاطع، فتنتقل إلى جانبه الآخر
    shape = transversals((5, 3.6, 0)) if name == "narrow" else transversals()
    shape.label_part("A", "B", "4").label_part("B", "C", "6")
    return shape.label_part("D", "E", "x").label_part("E", "F", "9")


# (الأبعاد، ثم النصوص بمراكزها: أسماء نقاط القطع وتسمياتها ثم أسماء رؤوس المثلث وتسميات أضلاعه)
CUT_LAYOUTS = {
    "altitude": (
        (186, 163),
        [("D", 80.24, 52.68), ("3.2", 131.9, 79.8), ("1.8", 59.9, 25.8), ("h", 59.52, 108.64)]
        + [("C", 11.16, 141.84), ("A", 175.38, 136.79), ("B", 14.41, 13.82), ("4", 92.0, 150.0)],
    ),
    "bisector": (
        (223, 158),
        [("D", 95.02, 139.86), ("4", 58.01, 144.86), ("x", 148.01, 144.86), ("A", 69.85, 13.28)]
        + [("B", 10.79, 134.17), ("C", 212.32, 131.83), ("6", 32.36, 69.25), ("9", 147.86, 62.5)],
    ),
    "two": (
        (188, 110),
        [("A", 39.37, 14.62), ("B", 16.29, 83.85), ("C", 124.15, 13.16), ("D", 170.31, 82.39)]
        + [("4", 21.97, 56.22), ("6", 154.08, 51.72)],
    ),
    "three": (
        (188, 162),
        [("A", 38.65, 14.09), ("B", 29.42, 60.25), ("C", 15.58, 129.48), ("D", 125.21, 13.3)]
        + [("E", 143.67, 59.46), ("F", 171.36, 128.69), ("4", 26.63, 40.18), ("6", 17.79, 103.3)]
        + [("x", 149.07, 39.28), ("9", 163.8, 100.31)],
    ),
    "short": (
        (117, 236),
        [("D", 21.0, 55.83), ("12", 15.42, 33.27), ("75", 16.0, 133.41), ("2x+1", 58.38, 76.94)]
        + [("A", 20.95, 13.2), ("B", 30.73, 222.78), ("C", 106.1, 51.1)],
    ),
    "narrow": (
        (188, 162),
        [("A", 38.65, 14.09), ("B", 32.19, 46.4), ("C", 15.58, 129.48), ("D", 125.21, 13.3)]
        + [("E", 138.13, 45.61), ("F", 171.36, 128.69), ("4", 58.52, 44.24), ("6", 19.17, 96.37)]
        + [("x", 110.1, 43.06), ("9", 161.03, 93.39)],
    ),
}
CUT_NAMES = list(CUT_LAYOUTS)
READABLE_CUTS = [name for name in CUT_NAMES if name != "short"]  # short يضيق في الحجم المصغّر


def cut_layout(name: str, side: float = TRIANGLE_SIDE, char_width: float = LABEL_CHAR_WIDTH) -> dict:
    figure = cut_figure(name).as_dict()["figure"]
    return triangle_layout(figure["triangles"], side, char_width, figure["cuts"])


def named_points(figure: dict) -> dict:
    vertices = [v for shape in figure["triangles"] for v in shape["vertices"]]
    return {p["name"]: (p["x"], p["y"]) for p in vertices + figure["cuts"]["points"]}


def cross(o, a, b) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


@pytest.mark.parametrize(("vertex", "ends"), [("A", "BC"), ("B", "AC")])
@pytest.mark.parametrize("kind", ["add_altitude", "add_bisector"])
def test_cut_point_is_on_the_opposite_side_and_obeys_its_law(kind, vertex, ends):
    at = named_points(getattr(scalene(), kind)(vertex, "D").as_dict()["figure"])
    p, q, point = at[ends[0]], at[ends[1]], at["D"]
    assert cross(p, q, point) == pytest.approx(0, abs=1e-2)
    assert math.dist(p, point) + math.dist(point, q) == pytest.approx(math.dist(p, q), abs=1e-3)
    if kind == "add_altitude":
        dot = (q[0] - p[0]) * (point[0] - at[vertex][0]) + (q[1] - p[1]) * (point[1] - at[vertex][1])
        assert dot == pytest.approx(0, abs=1e-2)
    else:  # نظرية المنصف
        assert math.dist(p, point) / math.dist(point, q) == pytest.approx(
            math.dist(at[vertex], p) / math.dist(at[vertex], q), rel=1e-3
        )


def test_altitude_splits_the_3_4_5_hypotenuse():
    at = named_points(right_345().add_altitude("C", "D").as_dict()["figure"])
    assert sorted(math.dist(at[end], at["D"]) for end in "AB") == pytest.approx([1.8, 3.2], abs=1e-4)


@pytest.mark.parametrize(
    "build",
    [
        lambda: tri("ABC", (0, 0), (4, 0), (6, 2)).add_altitude("A", "D"),  # منفرج: القدم خارج الضلع
        lambda: right_345().add_altitude("A", "D"),  # القدم على طرف الضلع
        lambda: scalene().add_altitude("A", "B"),
        lambda: scalene().add_bisector("A", "D").add_altitude("B", "D"),
        lambda: scalene().add_altitude("A", "d"),
        lambda: right_345().add_bisector("C", "D"),
        lambda: scalene().mark_angle("A").add_bisector("A", "D"),
        lambda: scalene().add_bisector("A", "D").mark_angle("A"),
        lambda: tri("ABC", (0, 0), (4, 0), (0, 3)).add_bisector("A", "D").mark_right_angle("A"),
        lambda: scalene().add_altitude("A", "D").add_bisector("A", "E"),
        lambda: scalene().add_altitude("A", "D").add_altitude("B", "E").add_altitude("C", "F"),
        lambda: scalene().label_side("B", "C", "7").add_altitude("A", "D").label_side("B", "D", "2"),
        lambda: scalene().add_altitude("A", "D").label_side("D", "C", "5").label_side("C", "B", "7"),
        # الشرطات كالتسمية: على الضلع كاملًا أو على جزأيه، لا الاثنين
        lambda: scalene().mark_congruent("B", "C").add_altitude("A", "D").mark_congruent("B", "D"),
        lambda: scalene().add_altitude("A", "D").mark_congruent("D", "C", 2).mark_congruent("C", "B"),
        lambda: scalene().add_altitude("A", "D").label_side("B", "E", "1"),
        lambda: scalene().add_altitude("A", "D").mark_parallel("B", "D"),
        lambda: TriangleFigure.separate(
            scalene().add_altitude("A", "D"), tri("EFG", (10, 0), (12, 0), (10, 2))
        ),
    ],
)
def test_cuts_reject_what_cannot_be_drawn(build):
    with pytest.raises(ValueError):
        build()


@pytest.mark.parametrize("name", ["two", "three"])
def test_transversal_points_are_collinear_parallel_and_proportional(name):
    figure = cut_figure(name).as_dict()["figure"]
    assert figure["triangles"] == []
    at = named_points(figure)
    first, second = ("AB", "CD") if name == "two" else ("ABC", "DEF")
    for chars in (first, second):
        for letter in chars[1:-1]:
            assert cross(at[chars[0]], at[chars[-1]], at[letter]) == pytest.approx(0, abs=1e-2)
    parallels = [s for s in figure["cuts"]["segments"] if s["arrows"]]
    assert len(parallels) == len(first) and len({s["arrows"] for s in parallels}) == 1
    for a, b, segment in zip(first, second, parallels, strict=True):
        (x0, y0), (x1, y1) = segment["ends"]
        assert at[a][1] == at[b][1] == y0 == y1
        assert x0 < min(at[a][0], at[b][0]) and max(at[a][0], at[b][0]) < x1
    # طاليس من الإحداثيات نفسها. بمتوازيين لكل قاطع جزء واحد، فلا نسبة تُقارن
    if name == "three":
        ratios = [math.dist(at[c[0]], at[c[1]]) / math.dist(at[c[1]], at[c[2]]) for c in (first, second)]
        assert ratios[0] == pytest.approx(ratios[1], rel=1e-3)


@pytest.mark.parametrize(
    "args",
    [
        ((3, 0), STRAIGHT, ((5, 3), (4, 0)), ("AB", "CD")),  # قاطعان متوازيان
        ((3, 0), STRAIGHT, ((4, 1), (6, 1)), ("AB", "CD")),  # قاطع يوازي المتوازيات
        ((3, 0), STRAIGHT, ((-1, 3), (3, 0)), ("AB", "CD")),  # يتقاطعان داخل الشريط
        ((3, 0), STRAIGHT, ((1, 3), (6, 0)), ("AB", "CD")),  # يتقاطعان على متوازٍ
        ((3, 0), STRAIGHT, SLANT, ("AB", "BD")),
        ((3, 0), STRAIGHT, SLANT, ("ABE", "CD")),
        ((0, 3), STRAIGHT, SLANT, ("AB", "CD")),
        ((3,), STRAIGHT, SLANT, ("A", "C")),
    ],
)
def test_transversals_reject_a_wrong_geometry(args):
    with pytest.raises(ValueError):
        Transversals(*args)


@pytest.mark.parametrize("args", [("A", "C"), ("A", "D"), ("A", "A"), ("A", "Z")])
def test_transversal_label_needs_two_consecutive_points(args):
    with pytest.raises(ValueError):
        transversals().label_part(*args, "1")


def test_congruent_parts_get_their_ticks():
    shape = scalene().add_bisector("A", "D").mark_congruent("B", "D", 2).mark_congruent("A", "D")
    figure = shape.as_dict()["figure"]
    assert figure["triangles"][0]["ticks"] == []
    layout = triangle_layout(figure["triangles"], TRIANGLE_SIDE, LABEL_CHAR_WIDTH, figure["cuts"])
    assert len(layout["cuts"]["ticks"]) == 3


def test_crossing_needs_a_point_inside_both_segments():
    assert _crosses((0, 0), (4, 4), (0, 4), (4, 0))
    assert not _crosses((0, 0), (4, 4), (2, 2), (4, 0))  # طرف واقع على الأخرى
    assert not _crosses((0, 0), (1, 1), (0, 4), (4, 0))  # لا تبلغها


def facing_pair() -> TriangleFigure:
    """مثلثان متجاوران، وتسمية ضلع الثاني المواجه للأول يضيق عنها الفراغ بينهما."""
    small = Triangle(("K", 0, 0), ("L", 0, -7), ("M", 7.9, -6.1))
    small.label_side("K", "L", "7").label_side("L", "M", "8").label_side("M", "K", "10")
    big = Triangle(("P", 17.6, 7.2), ("Q", 17.6, -13.8), ("R", 38.6, -14.2))
    big.label_side("P", "Q", "21").label_side("Q", "R", "21").label_side("R", "P", "30")
    return TriangleFigure.separate(small, big)


@pytest.mark.parametrize("side", [TRIANGLE_SIDE, TRIANGLE_SIDE_COMPACT])
@pytest.mark.parametrize("char_width", CHAR_WIDTHS)
def test_text_never_slides_past_a_neighbour_to_find_room(side, char_width):
    """كان النص ينزلق على شعاعه بلا حد، فيعبر المثلث المجاور ويقف وراءه كأنه تسميته."""
    shapes = [facing_pair(), *(cut_figure(name) for name in READABLE_CUTS)]
    for shape in shapes:
        figure = shape.as_dict()["figure"]
        layout = triangle_layout(figure["triangles"], side, char_width, figure["cuts"], strict=True)
        far = {text: reach for text, reach in text_gaps(figure, layout).items() if reach > TEXT_REACH}
        assert not far


def test_label_takes_the_other_side_of_its_part_when_its_band_is_too_narrow():
    layout = cut_layout("narrow", char_width=9)
    at = {text: center for text, center, _ in layout["cuts"]["names"] + layout["cuts"]["labels"]}
    assert at["B"][0] < at["4"][0] < at["x"][0] < at["E"][0]  # تسميتا الشريط الضيق بين القاطعين
    assert at["6"][0] < at["B"][0] and at["E"][0] < at["9"][0]  # وتسميتا الواسع خارجهما


def test_crowded_figure_is_refused_strictly_and_still_drawn():
    figure = transversals((5, 4, 0)).label_part("A", "B", "4").label_part("D", "E", "x").as_dict()["figure"]
    assert not texts_stay_close(figure)
    with pytest.raises(CrowdedError):
        triangle_layout(figure["triangles"], TRIANGLE_SIDE, LABEL_CHAR_WIDTH, figure["cuts"], strict=True)
    layout = triangle_layout(figure["triangles"], TRIANGLE_SIDE, LABEL_CHAR_WIDTH, figure["cuts"])
    boxes = [box for _, _, box in layout["cuts"]["names"] + layout["cuts"]["labels"]]
    assert len(boxes) == 8 and not any(boxes_overlap(a, b) for a, b in itertools.combinations(boxes, 2))
    assert all(texts_stay_close(cut_figure(name).as_dict()["figure"]) for name in READABLE_CUTS)
    assert not texts_stay_close(cut_figure("short").as_dict()["figure"])


@pytest.mark.parametrize("name", CUT_NAMES)
def test_cut_layout_is_the_pinned_one(name):
    layout = cut_layout(name, char_width=9)
    size, expected = CUT_LAYOUTS[name]
    texts = layout["cuts"]["names"] + layout["cuts"]["labels"]
    for shape in layout["shapes"]:
        texts += pair_texts(shape)
    assert (layout["width"], layout["height"]) == size
    assert [text for text, _, _ in texts] == [text for text, _, _ in expected]
    centers = [v for _, center, _ in texts for v in center]
    assert centers == pytest.approx([v for _, *center in expected for v in center], abs=0.01)


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize("name", CUT_NAMES)
def test_cut_texts_are_clear_of_each_other_and_of_every_line(name, compact):
    side = TRIANGLE_SIDE_COMPACT if compact else TRIANGLE_SIDE
    layout = cut_layout(name, side)
    cuts = layout["cuts"]
    sides = [s for shape in layout["shapes"] for s in itertools.combinations(shape["corners"], 2)]
    drawn = sides + [tuple(line) for line in cuts["lines"]]
    assert max(math.dist(*segment) for segment in drawn) == pytest.approx(side, abs=1e-2)

    paths = [p for _, p in cuts["squares"] + cuts["arcs"]] + cuts["ticks"] + cuts["parallels"]
    paths += [p for shape in layout["shapes"] for p in shape["squares"]]
    segments = drawn + [segment for path in paths for segment in itertools.pairwise(path)]
    boxes = [box for _, _, box in cuts["names"] + cuts["labels"]]
    boxes += [box for shape in layout["shapes"] for _, _, box in pair_texts(shape)]
    assert not any(boxes_overlap(a, b) for a, b in itertools.combinations(boxes, 2))
    assert not any(segment_hits_box(*segment, box) for segment in segments for box in boxes)
    width, height = layout["width"], layout["height"]
    assert all(0 <= x0 and 0 <= y0 and x1 <= width and y1 <= height for x0, y0, x1, y1 in boxes)
    assert all(0 <= x <= width and 0 <= y <= height for segment in segments for x, y in segment)


def test_altitude_square_sits_at_the_foot_and_bisector_arcs_at_its_vertex():
    altitude = cut_layout("altitude")["cuts"]
    ((vertex, square),) = altitude["squares"]
    foot = altitude["lines"][0][1]
    assert vertex == "D" and all(math.dist(point, foot) < 15 for point in square)

    bisector = cut_layout("bisector")
    arcs = bisector["cuts"]["arcs"]
    assert [vertex for vertex, _ in arcs] == ["A", "A"]
    apex = bisector["shapes"][0]["corners"][0]
    assert {round(math.dist(point, apex), 3) for _, path in arcs for point in path} == {14.0}
    assert len(cut_layout("two")["cuts"]["parallels"]) == 2
    assert len(cut_layout("three")["cuts"]["parallels"]) == 3


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_draws_the_altitude(compact):
    with_cut = right_345().add_altitude("C", "D").as_dict()
    png = render_graph(with_cut, compact)[0]
    assert png != render_graph(right_345().as_dict(), compact)[0]
    side = TRIANGLE_SIDE_COMPACT if compact else TRIANGLE_SIDE
    figure = with_cut["figure"]
    layout = triangle_layout(figure["triangles"], side, LABEL_CHAR_WIDTH, figure["cuts"])
    raw, stride = pixels(png)
    (x0, y0), (x1, y1) = layout["cuts"]["lines"][0]
    assert raw[round((y0 + y1) / 2 * K) * stride + 1 + round((x0 + x1) / 2 * K)] == 0


@pytest.mark.django_db
@pytest.mark.parametrize("name", CUT_NAMES)
def test_cut_figures_pass_through_the_part_schema_whole(loaded_courses, name):
    data = cut_figure(name).as_dict()
    assert data["kind"] == "triangle" and json.loads(json.dumps(data)) == data
    assert PartOut.model_validate(rendered_part(data)).model_dump(mode="json")["graph"] == filled(data)


# --- المستطيل: الأبعاد والقطر والإطار المظلل ونموذج المساحة ---

# أشكال مثبتة ومخططاتها (الأبعاد ثم النصوص بمراكزها)، يقرؤها هذا الاختبار وtriangleLayout.test.ts من ملف واحد
RECT_FIXTURE = Path(__file__).parents[3] / "frontend/src/utils/rectShapes.fixture.json"
RECT_NAMES = ["dims", "diagonal", "frame", "area2", "area3"]


def rect_figure(name: str) -> Rectangle:
    if name == "dims":
        shape = Rectangle(8, 5, "ABCD").label_side("A", "B", "8").label_side("A", "D", "5")
        return shape.mark_right_angles()
    if name == "diagonal":
        shape = Rectangle(6, 3).add_diagonal("A", "C", "√45")
        return shape.label_side("A", "B", "6").label_side("B", "C", "3")
    if name == "frame":
        shape = Rectangle(12, 9).label_side("A", "B", "12").label_side("A", "D", "9")
        return shape.add_inner(2, "frame", margin_text="x", width_text="8", height_text="5")
    if name == "area2":
        cells = {(0, 0): "x²", (1, 0): "3x", (0, 1): "2x", (1, 1): "?"}
        return Rectangle(8, 6).split([5, 3], [4, 2], ["x", "3"], ["x", "2"], cells, [(1, 1)])
    cells = {(0, 0): "x²", (1, 1): "12"}
    return Rectangle(12, 10).split(
        [5, 4, 3], [4, 3, 3], ["x", "4", "3"], ["x", "3", "2"], cells, [(0, 0), (2, 2)]
    )


def rect_layout(name: str, side: float = TRIANGLE_SIDE, char_width: float = LABEL_CHAR_WIDTH) -> dict:
    cuts = rect_figure(name).as_dict()["figure"]["cuts"]
    return triangle_layout([], side, char_width, cuts)


def rect_texts(layout: dict) -> list[tuple]:
    cuts = layout["cuts"]
    return cuts["names"] + cuts["labels"] + cuts["texts"]


def shoelace(ring) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1], strict=True))) / 2


@pytest.mark.parametrize(("width", "height"), [(8, 5), (3, 7), (2.5, 2.5)])
def test_rectangle_sides_angles_and_diagonal_match_its_dimensions(width, height):
    figure = Rectangle(width, height, "PQRS").add_diagonal("Q", "S").as_dict()["figure"]
    assert figure["triangles"] == []
    at = {v["name"]: (v["x"], v["y"]) for v in figure["cuts"]["vertices"]}
    ring = [at[n] for n in "PQRS"]
    sides = [math.dist(a, b) for a, b in zip(ring, ring[1:] + ring[:1], strict=True)]
    assert sides == pytest.approx([width, height, width, height])
    for i, (x, y) in enumerate(ring):
        (px, py), (nx, ny) = ring[i - 1], ring[(i + 1) % 4]
        assert (px - x) * (nx - x) + (py - y) * (ny - y) == pytest.approx(0, abs=1e-6)
    diagonal = figure["cuts"]["segments"][-1]["ends"]
    assert len(figure["cuts"]["segments"]) == 5
    assert math.dist(*diagonal) == pytest.approx(math.sqrt(width**2 + height**2), abs=1e-4)


@pytest.mark.parametrize("shade", ["frame", "inner"])
def test_inner_rectangle_and_the_shaded_area(shade):
    cuts = Rectangle(12, 9).add_inner(2, shade).as_dict()["figure"]["cuts"]
    inner = cuts["segments"][4:8]
    assert [math.dist(*s["ends"]) for s in inner] == pytest.approx([8, 5, 8, 5])
    (region,) = cuts["regions"]
    assert shoelace(region) == pytest.approx(12 * 9 - 8 * 5 if shade == "frame" else 8 * 5)
    assert Rectangle(12, 9).add_inner(2).as_dict()["figure"]["cuts"]["regions"] == []


@pytest.mark.parametrize(
    ("columns", "rows", "shaded"),
    [([5, 3], [4, 2], [(1, 1)]), ([5, 4, 3], [4, 3, 3], [(0, 0), (2, 2)]), ([7], [1, 2, 3], [])],
)
def test_area_model_cells_cover_the_rectangle(columns, rows, shaded):
    width, height = sum(columns), sum(rows)
    every = [(c, r) for r in range(len(rows)) for c in range(len(columns))]
    cuts = Rectangle(width, height).split(columns, rows, shaded=every).as_dict()["figure"]["cuts"]
    areas = [shoelace(region) for region in cuts["regions"]]
    assert areas == pytest.approx([columns[c] * rows[r] for c, r in every])
    assert sum(areas) == pytest.approx(width * height)
    xs = sorted({s["ends"][0][0] for s in cuts["segments"] if s["ends"][0][0] == s["ends"][1][0]})
    assert [b - a for a, b in itertools.pairwise(xs)] == pytest.approx(columns)
    some = Rectangle(width, height).split(columns, rows, shaded=shaded).as_dict()["figure"]["cuts"]
    assert some["regions"] == [cuts["regions"][every.index(cell)] for cell in shaded]


@pytest.mark.parametrize(
    "build",
    [
        lambda: Rectangle(0, 5),
        lambda: Rectangle(5, -1),
        lambda: Rectangle(math.inf, 1),
        lambda: Rectangle(8, 5, "ABCA"),
        lambda: Rectangle(8, 5, "ABC"),
        lambda: Rectangle(8, 5).label_side("A", "C", "7"),
        lambda: Rectangle(8, 5).label_side("A", "B", "س"),
        lambda: Rectangle(8, 5).label_side("A", "B", "x" * 11),
        lambda: Rectangle(8, 5).add_diagonal("A", "B"),
        lambda: Rectangle(8, 5).add_diagonal("A", "C").add_diagonal("B", "D"),
        lambda: Rectangle(8, 5).add_diagonal("A", "C").add_inner(1),
        lambda: Rectangle(8, 5).add_inner(1).add_diagonal("A", "C"),
        lambda: Rectangle(8, 5).add_diagonal("A", "C").split([8], [5]),
        lambda: Rectangle(8, 5).split([8], [5]).add_diagonal("A", "C"),
        lambda: Rectangle(8, 5).add_inner(1).split([8], [5]),
        lambda: Rectangle(8, 5).split([8], [5]).add_inner(1),
        lambda: Rectangle(8, 5).add_inner(2.5),
        lambda: Rectangle(8, 5).add_inner(0),
        lambda: Rectangle(8, 5).add_inner(1, "ring"),
        lambda: Rectangle(8, 5).add_inner(1, margin_text="س"),
        lambda: Rectangle(8, 5).split([5, 2], [5]),
        lambda: Rectangle(8, 5).split([8], [3, 3]),
        lambda: Rectangle(8, 5).split([2, 2, 2, 2], [5]),
        lambda: Rectangle(8, 5).split([9, -1], [5]),
        lambda: Rectangle(8, 5).split([5, 3], [5], ["x"]),
        lambda: Rectangle(8, 5).split([5, 3], [5], cells={(2, 0): "x"}),
        lambda: Rectangle(8, 5).split([5, 3], [5], shaded=[(0, 1)]),
        lambda: Rectangle(8, 5).split([5, 3], [5], cells={(0, 0): "x" * 11}),
        lambda: Rectangle(8, 5).split([5, 3], [5], cells={(0, 0): "س"}),
        lambda: Rectangle(100, 50).split([92, 8], [50], cells={(1, 0): "3x"}),  # أضيق من نصها
        lambda: Rectangle(100, 50).split([100], [42, 8], cells={(0, 1): "3"}),  # أقصر من صندوقه
        lambda: Rectangle(8, 5).label_side("D", "C", "8").split([5, 3], [5], ["x", "3"]),
        lambda: Rectangle(8, 5).split([8], [3, 2], row_texts=["x", "2"]).label_side("A", "D", "5"),
        lambda: Rectangle(0.000008, 0.000005),  # بُعدان موجبان يصيران صفرًا بعد التقريب
        lambda: Rectangle(100, 0.00004),
        lambda: Rectangle(100, 0.05),  # بُعد يضمحل أمام الآخر
        lambda: Rectangle(8, 5).add_inner(0.00004),  # هامش يصير صفرًا بعد التقريب
        lambda: Rectangle(100, 50).split([100.05, 0.01], [50]),  # حد داخلي يتجاوز البُعد ضمن سماحية المجموع
        lambda: Rectangle(100, 50).split([100], [50.02, 0.01]),
        lambda: Rectangle(100, 50).split([99.95, 0.01], [50]),  # جزء أخير يضمحل
    ],
)
def test_rectangle_rejects_what_cannot_be_drawn(build):
    with pytest.raises(ValueError):
        build()


@pytest.mark.parametrize(
    ("columns", "rows"),
    [([60.02, 40.01], [50]), ([59.99, 39.98], [20.01, 30.01]), ([30, 30.04, 40], [10, 15.02, 25])],
)
def test_split_within_tolerance_keeps_every_cell_inside_the_rectangle(columns, rows):
    """مجموع الأجزاء يخالف البُعد ضمن السماحية: الخلايا كلها موجبة الاتجاه وداخل المستطيل، ويُرسم الشكل."""
    cells = list(itertools.product(range(len(columns)), range(len(rows))))
    figure = Rectangle(100, 50).split(columns, rows, shaded=cells).as_dict()["figure"]
    regions = figure["cuts"]["regions"]
    assert len(regions) == len(cells)
    for (x0, y0), (x1, _), (_, y1), _ in regions:
        assert 0 <= x0 < x1 <= 100 and 0 <= y0 < y1 <= 50
    assert sum((x1 - x0) * (y1 - y0) for (x0, y0), (x1, _), (_, y1), _ in regions) == pytest.approx(5000)
    assert triangle_layout(figure["triangles"], TRIANGLE_SIDE, LABEL_CHAR_WIDTH, figure["cuts"])


@pytest.mark.parametrize("name", RECT_NAMES)
def test_rectangle_layout_is_the_pinned_one(name):
    pinned = json.loads(RECT_FIXTURE.read_text(encoding="utf-8"))[name]
    assert rect_figure(name).as_dict()["figure"]["cuts"] == pinned["cuts"]
    layout = rect_layout(name, char_width=9)
    texts = rect_texts(layout)
    assert [layout["width"], layout["height"]] == pinned["size"]
    assert [text for text, _, _ in texts] == [text for text, _, _ in pinned["texts"]]
    centers = [v for _, center, _ in texts for v in center]
    assert centers == pytest.approx([v for _, *center in pinned["texts"] for v in center], abs=0.01)


@pytest.mark.parametrize("side", [TRIANGLE_SIDE, TRIANGLE_SIDE_COMPACT])
@pytest.mark.parametrize("char_width", CHAR_WIDTHS)
@pytest.mark.parametrize("name", RECT_NAMES)
def test_rectangle_texts_are_clear_and_the_shape_is_true_to_scale(name, side, char_width):
    shape = rect_figure(name)
    layout = rect_layout(name, side, char_width)
    cuts = layout["cuts"]
    assert max(math.dist(*line) for line in cuts["lines"]) == pytest.approx(side, abs=1e-2)
    bottom, right = cuts["lines"][0], cuts["lines"][1]
    assert math.dist(*bottom) / math.dist(*right) == pytest.approx(shape.width / shape.height, rel=1e-4)

    boxes = [box for _, _, box in rect_texts(layout)]
    paths = [p for _, p in cuts["squares"]] + cuts["lines"]
    segments = [segment for path in paths for segment in itertools.pairwise(path)]
    assert not any(boxes_overlap(a, b) for a, b in itertools.combinations(boxes, 2))
    assert not any(segment_hits_box(*segment, box) for segment in segments for box in boxes)
    width, height = layout["width"], layout["height"]
    assert all(0 <= x0 and 0 <= y0 and x1 <= width and y1 <= height for x0, y0, x1, y1 in boxes)
    assert texts_stay_close(shape.as_dict()["figure"])


def test_unnamed_rectangle_draws_no_text_at_its_corners():
    assert rect_layout("diagonal")["cuts"]["names"] == []
    assert [text for text, _, _ in rect_layout("dims")["cuts"]["names"]] == ["A", "B", "C", "D"]


def test_text_pinned_to_a_point_may_not_be_crossed_by_a_line():
    figure = json.loads(json.dumps(rect_figure("area2").as_dict()["figure"]))
    assert texts_stay_close(figure)
    figure["cuts"]["texts"][0]["x"] = 5  # على خط التقسيم
    assert not texts_stay_close(figure)
    with pytest.raises(CrowdedError):
        triangle_layout([], TRIANGLE_SIDE, LABEL_CHAR_WIDTH, figure["cuts"], strict=True)
    assert triangle_layout([], TRIANGLE_SIDE, LABEL_CHAR_WIDTH, figure["cuts"])["cuts"]["texts"]


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_shades_under_the_lines_and_texts(compact, monkeypatch):
    shaded = rect_figure("frame").as_dict()
    plain = json.loads(json.dumps(shaded))
    plain["figure"]["cuts"]["regions"] = []
    png = render_graph(shaded, compact)[0]
    assert png != render_graph(plain, compact)[0]

    order = []
    for method in ("fill", "polyline", "text"):
        real = getattr(graph_png.Canvas, method)

        def spy(self, *args, _real=real, _method=method, **kwargs):
            order.append(_method)
            return _real(self, *args, **kwargs)

        monkeypatch.setattr(graph_png.Canvas, method, spy)
    render_graph(shaded, compact)
    assert order[0] == "fill" and order.count("fill") == 1
    raw, stride = pixels(png)
    # داخل الإطار رمادي، وداخل المستطيل الصغير أبيض
    (x0, _), (x1, _) = rect_layout("frame", TRIANGLE_SIDE_COMPACT if compact else TRIANGLE_SIDE)["cuts"][
        "lines"
    ][0]
    (_, y0), _ = rect_layout("frame", TRIANGLE_SIDE_COMPACT if compact else TRIANGLE_SIDE)["cuts"]["lines"][0]
    unit = (x1 - x0) / 12

    def level(x: float, y: float) -> int:
        return raw[round((y0 - y * unit) * K) * stride + 1 + round((x0 + x * unit) * K)]

    assert level(1, 4.5) == graph_png.SHADE and level(10.5, 6) == graph_png.SHADE
    assert level(8, 5.5) == 255


@pytest.mark.django_db
@pytest.mark.parametrize("name", RECT_NAMES)
def test_rectangle_passes_through_the_part_schema_whole(loaded_courses, name):
    data = rect_figure(name).as_dict()
    assert is_triangle(data) and json.loads(json.dumps(data)) == data
    assert PartOut.model_validate(rendered_part(data)).model_dump(mode="json")["graph"] == data


def test_other_shapes_carry_none_of_the_rectangle_keys():
    shapes = [right_triangle(), pair_figure("nested"), cut_figure("two"), cut_figure("altitude")]
    for shape in shapes:
        assert tuple(shape.as_dict()["figure"]["cuts"]) == OLD_CUT_KEYS


@pytest.mark.django_db
def test_figure_saved_before_the_rectangle_keys_opens_and_draws_the_same(loaded_courses):
    saved = cut_figure("altitude").as_dict()
    out = PartOut.model_validate(rendered_part(saved)).model_dump(mode="json")["graph"]
    assert out == filled(saved)
    for compact in (False, True):
        assert render_graph(out, compact)[0] == render_graph(saved, compact)[0]


# بصمات صيغ الشكل ببذرة 7، محسوبة على c9107e5 قبل باني المستطيل: المحفوظ قبله يبقى معروفًا
@pytest.mark.parametrize(
    ("variant", "fingerprint"),
    [
        ("similarity_criterion_from_figure", "ab5c53e4b7fa"),  # pragma: allowlist secret — بصمة 3.3
        ("similarity_statement_from_figure", "3aecfd989031"),  # pragma: allowlist secret — بصمة 3.4
        ("segment_from_parallel_figure", "0b403a8ca6a4"),  # pragma: allowlist secret — بصمة 3.5
    ],
)
def test_figure_variant_fingerprints_are_unchanged(variant, fingerprint):
    assert getattr(grade10_graph_problems, variant)(random.Random(7)).fingerprint == fingerprint


# ---- منطقة مظلّلة ومحور دوران ----

WINDOW = Window(-5, 5, -5, 5)


def test_region_is_a_closed_polygon_of_both_bounds_samples():
    graph = Graph(WINDOW).add_region(x, 0, 1, 4)
    (region,) = graph.regions
    assert region[0] == region[-1]
    assert len(region) == 2 * (graph_module.SAMPLES + 1) + 1
    top, bottom = region[: graph_module.SAMPLES + 1], region[graph_module.SAMPLES + 1 : -1]
    assert top[0] == (1.0, 1.0) and top[-1] == (4.0, 4.0)
    assert bottom[0] == (4.0, 0.0) and bottom[-1] == (1.0, 0.0)
    assert all(py == px for px, py in top) and all(py == 0 for _, py in bottom)


def test_two_regions_on_both_sides_of_a_meeting_point():
    graph = Graph(WINDOW).add_region(x, x**2, 0, 1).add_region(x**2, x, 1, 2)
    assert len(graph.regions) == 2
    assert len(graph.as_dict()["regions"]) == 2


def test_axis_is_horizontal_or_vertical_with_a_short_label():
    graph = Graph(WINDOW).add_axis("y", -2)
    assert graph.axes == [("y", -2.0, "y = −2")]
    assert graph.as_dict()["axes"] == [["y", -2.0, "y = −2"]]
    assert Graph(WINDOW).add_axis("x", 1.5).axes == [("x", 1.5, "x = 1.5")]
    assert Graph(WINDOW).add_axis("y", 0, "y = 0").axes == [("y", 0.0, "y = 0")]


@pytest.mark.parametrize(
    "call",
    [
        lambda g: g.add_region(x, 0, 2, 2),  # فترة فارغة
        lambda g: g.add_region(x, 0, -6, 1),  # الفترة خارج النافذة
        lambda g: g.add_region(x, x, 0, 3),  # حدان متطابقان
        lambda g: g.add_region(0, x, 1, 3),  # العلوي تحت السفلي
        lambda g: g.add_region(2 * x, 0, 1, 4),  # الحد يخرج من النافذة
        lambda g: g.add_region(1 / x, 0, -1, 1),  # غير معرَّف عند 0
        lambda g: g.add_axis("y", 6),
        lambda g: g.add_axis("x", -5.5),
        lambda g: g.add_axis("z", 1),
        lambda g: g.add_axis("y", 1, "محور الدوران"),  # حروف لا يرسمها Word
        lambda g: g.add_axis("y", 1, "y = 1 0 0 0 0"),  # أطول من التسمية القصيرة
    ],
)
def test_region_and_axis_reject_bad_input_in_arabic(call):
    with pytest.raises(ValueError, match="[؀-ۿ]"):
        call(Graph(WINDOW))


def test_as_dict_has_the_new_keys_only_when_used():
    plain = Graph(WINDOW).add_curve(x, -2, 2).as_dict()
    assert "regions" not in plain and "axes" not in plain
    assert list(Graph(WINDOW).add_region(x, 0, 1, 2).as_dict())[-1] == "regions"
    assert "regions" not in Graph(WINDOW).add_axis("y", 1).as_dict()


def _px(compact: bool, px: float, py: float, shift: tuple[float, float] = (0, 0)) -> tuple[float, float]:
    unit = COMPACT_UNIT if compact else 26
    return (
        (graph_png.PAD + shift[0] + (px - WINDOW.x_min) * unit) * K,
        (graph_png.PAD + shift[1] + (WINDOW.y_max - py) * unit) * K,
    )


def _shift(graph: dict, compact: bool) -> tuple[float, float]:
    return graph_png.rotation_layout(graph, compact)["shift"]


def _level_at(png: bytes, point: tuple[float, float]) -> int:
    raw, stride = pixels(png)
    return raw[round(point[1]) * stride + 1 + round(point[0])]


def _dark_in(png: bytes, box: tuple[float, float, float, float]) -> int:
    """عدد البكسلات الداكنة في صندوق ببكسل CSS."""
    raw, stride = pixels(png)
    left, top, right, bottom = (round(v * K) for v in box)
    return sum(
        raw[row * stride + 1 + col] < 128 for row in range(top, bottom + 1) for col in range(left, right + 1)
    )


def _level(png: bytes, compact: bool, px: float, py: float) -> int:
    raw, stride = pixels(png)
    cx, cy = _px(compact, px, py)
    return raw[round(cy) * stride + 1 + round(cx)]


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_shades_the_region_and_nothing_outside_it(compact):
    graph = Graph(WINDOW, label="").add_region(x, 0, 1, 4)
    png = render_graph(graph.as_dict(), compact)[0]
    assert _level(png, compact, 3.5, 1.5) == graph_png.SHADE  # داخل المنطقة
    assert _level(png, compact, 3.5, 3.9) == 255  # فوق الحد العلوي
    assert _level(png, compact, 0.5, 0.5) == 255  # يسار بداية الفترة
    assert _level(png, compact, 4.5, 0.5) == 255  # يمين نهاية الفترة
    assert _level(png, compact, 3.5, -0.5) == 255  # تحت المحور
    assert _level(png, compact, 3, 1.5) < graph_png.SHADE  # الشبكة فوق التظليل لا تحته
    plain = render_graph(Graph(WINDOW, label="").as_dict(), compact)[0]
    assert _level(plain, compact, 3.5, 1.5) == 255


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize(("kind", "at"), [("y", -2.5), ("x", 2.5)])
def test_word_png_draws_the_rotation_axis_at_its_value_with_its_label(compact, kind, at):
    plain = Graph(WINDOW, label="").as_dict()
    with_axis = Graph(WINDOW, label="").add_axis(kind, at).as_dict()
    png = render_graph(with_axis, compact)[0]
    base = render_graph(plain, compact)[0]
    shift = _shift(with_axis, compact)
    # على الخط (بين خطي الشبكة) حبر داكن، وبلا محور لا شيء
    assert _dark_runs(png, compact, kind, at, shift) and not _dark_runs(base, compact, kind, at)
    if kind == "y":
        assert _level_at(png, _px(compact, -3.5, at + 0.3, shift)) == 255  # لا يتعدى سمكه
    (label,) = graph_png.rotation_layout(with_axis, compact)["labels"]
    assert _dark_in(png, label["box"]) > 30  # التسمية مرسومة


def test_region_and_axis_pass_through_the_graph_schema_only_when_present():
    from apps.papers.api import GraphOut

    plain = Graph(WINDOW).add_curve(x, -2, 2).as_dict()
    drawn = Graph(WINDOW).add_region(x, 0, 1, 4).add_axis("y", -2).as_dict()
    out_plain = GraphOut.model_validate(plain).model_dump(mode="json")
    assert "regions" not in out_plain and "axes" not in out_plain
    out = GraphOut.model_validate(drawn).model_dump(mode="json")
    assert out["regions"] == drawn["regions"] and out["axes"] == drawn["axes"]


def _dark_runs(
    png: bytes, compact: bool, kind: str, at: float, shift: tuple[float, float] = (0, 0)
) -> list[float]:
    """أطوال القطع الداكنة (ببكسل CSS) على خط محور الدوران بين 0.5 و4.5 من الآخر: بعيدًا عن المحورين الإحداثيين."""
    raw, stride = pixels(png)
    start, end = (
        (_px(compact, 0.5, at, shift), _px(compact, 4.5, at, shift))
        if kind == "y"
        else (_px(compact, at, 0.5, shift), _px(compact, at, 4.5, shift))
    )
    steps = round(max(abs(end[0] - start[0]), abs(end[1] - start[1])))
    dark = []
    for i in range(steps + 1):
        cx = start[0] + (end[0] - start[0]) * i / steps
        cy = start[1] + (end[1] - start[1]) * i / steps
        dark.append(raw[round(cy) * stride + 1 + round(cx)] < 128)
    runs, length = [], 0
    for on in [*dark, False]:
        if on:
            length += 1
        elif length:
            runs.append(length / K)
            length = 0
    return runs


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize(("kind", "at"), [("y", -2.5), ("x", 2.5)])
def test_word_png_rotation_axis_is_dash_dot_unlike_a_curve(compact, kind, at):
    """قرار المالك 2026-12-08: شرطة ونقطة بنمط `ROTATION_DASH`، فلا يُخلط بمنحنى مصمت ولا بالمساعد المتقطع."""
    drawn = Graph(WINDOW, label="").add_axis(kind, at).as_dict()
    png = render_graph(drawn, compact)[0]
    runs = _dark_runs(png, compact, kind, at, _shift(drawn, compact))
    long, dot, gap = graph_png.ROTATION_DASH[0], graph_png.ROTATION_DASH[2], graph_png.ROTATION_DASH[1]
    width = graph_png.ROTATION_AXIS
    dashes = [r for r in runs if abs(r - (long + width)) <= 1.5]
    dots = [r for r in runs if abs(r - (dot + width)) <= 1.5]
    assert len(dashes) >= 2 and len(dots) >= 2, runs
    assert len(dashes) + len(dots) >= len(runs) - 2, runs  # الطرفان وحدهما قد يُقصّان
    assert max(runs) <= long + width + 1.5 and gap > width  # لا قطعة مصمتة أطول من الشرطة، والفجوة ظاهرة


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize(("kind", "at", "value"), [("y", -2.0, "-2"), ("x", 3.0, "3")])
def test_word_png_rotation_axis_passes_under_the_axis_numbers(compact, kind, at, value):
    """المحور عند قيمة صحيحة يمر تحت رقمها على المحور الإحداثي (هالة الرقم فوقه) فلا يشطبه."""
    plain_graph = Graph(WINDOW, label="").as_dict()
    drawn_graph = {**plain_graph, "axes": [[kind, at, ""]]}  # بلا تسمية فتبقى أبعاد الصورة
    before, stride = pixels(render_graph(plain_graph, compact)[0])
    after, _ = pixels(render_graph(drawn_graph, compact)[0])
    digit, below, beside = graph_png.TICK_LAYOUT[compact]
    size = digit * K
    origin = _px(compact, 0, 0)
    x0, baseline, anchor = (
        (origin[0] - beside * K, _px(compact, 0, -2)[1] + 4 * K, "end")
        if kind == "y"
        else (_px(compact, 3, 0)[0], origin[1] + below * K, "middle")
    )
    left, top, right, bottom = graph_png.text_box(value, x0, baseline, size, anchor)
    changed = [
        (row, col)
        for row in range(round(top) + 1, round(bottom) - 1)
        for col in range(round(left) + 1, round(right) - 1)
        if before[row * stride + 1 + col] != after[row * stride + 1 + col]
    ]
    assert not changed, (value, len(changed))


# ---- تسمية محور الدوران خارج الشبكة (متابعة #348) ----

LABEL_CASES = [
    ("y", 2.0),  # داخل النافذة
    ("x", 2.0),
    ("y", 5.0),  # x_max و y_max
    ("x", 5.0),
    ("y", -5.0),  # y_min
    ("x", -5.0),  # x_min
    ("y", 0.0),  # على المحور الإحداثي
    ("x", 0.0),
    ("y", 1.0),  # قرب المحور
    ("x", -1.0),
]


def _obstacles(compact: bool, shift: tuple[float, float]) -> list[tuple[float, float, float, float]]:
    """سهما المحورين واسماهما ببكسل CSS كما تضعها render_graph (من الشيفرة لا من rotation_layout)."""
    unit = COMPACT_UNIT if compact else 26
    sx = lambda v: graph_png.PAD + shift[0] + (v - WINDOW.x_min) * unit  # noqa: E731
    sy = lambda v: graph_png.PAD + shift[1] + (WINDOW.y_max - v) * unit  # noqa: E731
    above, below, width = graph_png.AXIS_NAME_ABOVE, graph_png.AXIS_NAME_BELOW, graph_png.AXIS_NAME_WIDTH
    return [
        (sx(5), sy(0) - 4.5, sx(5) + 10, sy(0) + 4.5),  # رأس سهم x إلى sx(x_max) + 10
        (sx(5) + 6, sy(0) - 8 - above, sx(5) + 6 + width, sy(0) - 8 + below),  # اسم x
        (sx(0) - 4.5, sy(5) - 10, sx(0) + 4.5, sy(5)),  # رأس سهم y إلى sy(y_max) − 10
        (sx(0) + 8, sy(5) - 4 - above, sx(0) + 8 + width, sy(5) - 4 + below),  # اسم y
    ]


def _separated(a, b, gap: float) -> bool:
    eps = 1e-9
    return (
        a[2] + gap <= b[0] + eps
        or b[2] + gap <= a[0] + eps
        or a[3] + gap <= b[1] + eps
        or b[3] + gap <= a[1] + eps
    )


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize(("kind", "at"), LABEL_CASES)
def test_word_png_rotation_label_sits_outside_the_grid_inside_the_image(compact, kind, at):
    graph = Graph(WINDOW, label="").add_axis(kind, at).as_dict()
    png, width, height = render_graph(graph, compact)
    layout = graph_png.rotation_layout(graph, compact)
    assert (width, height) == (layout["width"], layout["height"])
    shift = layout["shift"]
    (label,) = layout["labels"]
    digit = graph_png.TICK_LAYOUT[compact][0]
    # صندوق الهالة الذي يمحوه Canvas.text فعلًا، ثم الصندوق المحجوز الذي يحويه
    halo = graph_png.text_box(label["text"], label["x"], label["baseline"], digit, label["anchor"])
    box = label["box"]
    eps = 1e-6
    assert (
        box[0] <= halo[0] + eps
        and box[1] <= halo[1] + eps
        and halo[2] <= box[2] + eps
        and halo[3] <= box[3] + eps
    )
    # داخل الصورة بهامش، وخارج صندوق الشبكة بفجوة، وبعيد عن سهمي المحورين واسميهما بالفجوة نفسها
    gap = graph_png.ROTATION_LABEL_GAP
    assert box[0] >= 0 and box[1] >= 0 and box[2] <= width and box[3] <= height
    unit = COMPACT_UNIT if compact else 26
    grid = (
        graph_png.PAD + shift[0],
        graph_png.PAD + shift[1],
        graph_png.PAD + shift[0] + 10 * unit,
        graph_png.PAD + shift[1] + 10 * unit,
    )
    assert _separated(box, grid, gap)
    for obstacle in _obstacles(compact, shift):
        assert _separated(box, obstacle, gap), (box, obstacle)
    assert _dark_in(png, box) > 30  # التسمية مرسومة
    # القاعدة: الأفقي يمين الشبكة بمنتصفه الرأسي على الخط، والرأسي فوقها بمنتصفه الأفقي على الخط (قبل أي إزاحة عن السهمين)
    if kind == "y" and at in (2.0, -5.0):
        assert box[0] == grid[2] + gap
        assert (box[1] + box[3]) / 2 == pytest.approx(graph_png.PAD + shift[1] + (5 - at) * unit)
    if kind == "x" and at == 2.0 and not compact:  # في المصغّر يقارب اسم المحور y فيُزاح أعلى
        assert box[3] == grid[1] - gap
        assert (box[0] + box[2]) / 2 == pytest.approx(graph_png.PAD + shift[0] + (at + 5) * unit)


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_rotation_label_never_touches_the_curve_or_region_near_the_edge(compact):
    """الدوران حول y = 0 ومنطقة تنتهي عند x = 4 في نافذة x_max = 5: لا هالة تغطي حد المنطقة ولا المنحنى."""
    graph = Graph(WINDOW, label="").add_region(x, 0, 1, 4).add_curve(x, 0, 4).add_axis("y", 0)
    png = render_graph(graph.as_dict(), compact)[0]
    plain = render_graph(
        Graph(WINDOW, label="").add_region(x, 0, 1, 4).add_curve(x, 0, 4).as_dict(), compact
    )[0]
    shift = _shift(graph.as_dict(), compact)
    raw, stride = pixels(png)
    base, base_stride = pixels(plain)
    for px, py in ((4, 4), (3.5, 3.5), (4, 2), (3.9, 0)):
        cx, cy = _px(compact, px, py, shift)
        bx, by = _px(compact, px, py)
        assert raw[round(cy) * stride + 1 + round(cx)] == base[round(by) * base_stride + 1 + round(bx)]


def test_second_rotation_axis_is_rejected_in_arabic():
    graph = Graph(WINDOW).add_axis("y", 1)
    with pytest.raises(ValueError, match="[؀-ۿ]"):
        graph.add_axis("x", 1)
    assert graph.axes == [("y", 1.0, "y = 1")]


@pytest.mark.parametrize("compact", [False, True])
def test_graph_without_a_rotation_axis_keeps_its_size(compact):
    plain = Graph(WINDOW).add_curve(x, -2, 2).as_dict()
    unit = COMPACT_UNIT if compact else 26
    layout = graph_png.rotation_layout(plain, compact)
    assert (layout["width"], layout["height"], layout["shift"], layout["labels"]) == (
        10 * unit + 44,
        10 * unit + 44,
        (0, 0),
        [],
    )
    assert render_graph(plain, compact)[1:] == (10 * unit + 44, 10 * unit + 44)


# ---- اسما المحورين «حقيقي» و«تخيلي» (قرار المالك 2026-12-08، تمهيد رسم المستوى المركب) ----

NAMES = ("حقيقي", "تخيلي")


def _named(*, axis: tuple[str, float] | None = None, curve: bool = True) -> dict:
    graph = Graph(WINDOW, label="", axis_names=NAMES)
    if curve:
        graph.add_curve(x, -4, 4).add_dot(2, 2)
    if axis:
        graph.add_axis(*axis)
    return graph.as_dict()


def _name_boxes(graph: dict, compact: bool) -> list[tuple[float, float, float, float]]:
    return [item["box"] for item in graph_png.rotation_layout(graph, compact)["names"]]


def _ink_without_names(graph: dict, compact: bool, monkeypatch) -> set[tuple[int, int]]:
    """بكسلات الصورة التي تتغير بحذف رسم الاسمين وحده (الصورة نفسها بقياسها): حبرهما."""
    with_names, stride = pixels(render_graph(graph, compact)[0])
    with monkeypatch.context() as patch:
        patch.setattr(graph_png.Canvas, "outline_text", lambda *args: None)
        without, _ = pixels(render_graph(graph, compact)[0])
    return {
        (i // stride, i % stride - 1)
        for i, (a, b) in enumerate(zip(with_names, without, strict=True))
        if a != b
    }


def test_as_dict_adds_axis_names_only_when_set():
    assert "axis_names" not in Graph(WINDOW).add_curve(x, -2, 2).as_dict()
    assert Graph(WINDOW, axis_names=NAMES).as_dict()["axis_names"] == list(NAMES)
    assert list(Graph(WINDOW, axis_names=NAMES).add_axis("y", 1).as_dict())[-2:] == ["axes", "axis_names"]


@pytest.mark.parametrize(
    "names",
    [
        ("", "تخيلي"),
        ("حقيقي", "   "),
        ("حقيقي",),
        ("حقيقي", "تخيلي", "ثالث"),
        ("ا" * 13, "تخيلي"),  # أطول من الحد
        ("حقيقيييييي", "تخيلي"),  # أعرض مما يتسع في المصغّر
        ("حقيقي", "يً"),  # حركة لا يرسمها الخط
        ("حقيقي", "x☃"),  # رمز خارج الخط
    ],
)
def test_axis_names_reject_bad_input_in_arabic(names):
    with pytest.raises(ValueError, match="[؀-ۿ]"):
        Graph(WINDOW, axis_names=names)


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize("axis", [None, ("y", 2.0), ("x", 0.0), ("y", 0.0), ("x", 5.0), ("y", -5.0)])
def test_word_png_draws_the_axis_names_at_the_arrow_tips(compact, axis, monkeypatch):
    graph = _named(axis=axis)
    png, width, height = render_graph(graph, compact)
    layout = graph_png.rotation_layout(graph, compact)
    assert (width, height) == (layout["width"], layout["height"])
    shift = layout["shift"]
    unit = COMPACT_UNIT if compact else 26
    gap = graph_png.ROTATION_LABEL_GAP
    sx = lambda v: graph_png.PAD + shift[0] + (v - WINDOW.x_min) * unit  # noqa: E731
    sy = lambda v: graph_png.PAD + shift[1] + (WINDOW.y_max - v) * unit  # noqa: E731
    (horizontal, vertical) = _name_boxes(graph, compact)
    tip = 10  # رأس السهم يمتد 10 خارج الشبكة
    # عند رأسي السهمين: الأفقي يمين طرف السهم بمنتصفه على الخط، والرأسي فوق طرفه بمنتصفه على المحور
    assert horizontal[0] >= sx(5) + tip
    assert (horizontal[1] + horizontal[3]) / 2 == pytest.approx(sy(0))
    assert vertical[3] <= sy(5) - tip
    assert (vertical[0] + vertical[2]) / 2 == pytest.approx(sx(0))
    # الاسمان مرسومان، وحبرهما كله داخل صندوقيهما
    ink = _ink_without_names(graph, compact, monkeypatch)
    for box in (horizontal, vertical):
        inside = {(r, c) for r, c in ink if box[1] * K <= r <= box[3] * K and box[0] * K <= c <= box[2] * K}
        assert len(inside) > 100, box
    left, top, right, bottom = (
        min(c for _, c in ink),
        min(r for r, _ in ink),
        max(c for _, c in ink),
        max(r for r, _ in ink),
    )
    assert (
        left >= min(horizontal[0], vertical[0]) * K - 1 and right <= max(horizontal[2], vertical[2]) * K + 1
    )
    assert top >= vertical[1] * K - 1 and bottom <= horizontal[3] * K + 1
    for r, c in ink:
        assert any(
            b[1] * K - 1 <= r <= b[3] * K + 1 and b[0] * K - 1 <= c <= b[2] * K + 1
            for b in (horizontal, vertical)
        )
    # الصندوقان في الصورة وخارج الشبكة، ولا يتقاطعان مع سهمي المحورين ولا مع أرقامهما ولا مع تسمية الدوران
    grid = (sx(-5), sy(5), sx(5), sy(-5))
    arrows = [(sx(5), sy(0) - 4.5, sx(5) + 10, sy(0) + 4.5), (sx(0) - 4.5, sy(5) - 10, sx(0) + 4.5, sy(5))]
    digit = graph_png.TICK_LAYOUT[compact][0]
    below, beside = graph_png.TICK_LAYOUT[compact][1:]
    numbers = [
        graph_png.text_box(str(v), sx(v), sy(0) + below, digit, "middle") for v in range(-4, 5) if v != 0
    ] + [graph_png.text_box(str(v), sx(0) - beside, sy(v) + 4, digit, "end") for v in range(-4, 5) if v != 0]
    others = [b["box"] for b in layout["labels"]]
    for box in (horizontal, vertical):
        assert box[0] >= 0 and box[1] >= 0 and box[2] <= width and box[3] <= height
        for other in [*arrows, *numbers]:
            assert _separated(box, other, 0), (box, other)
        for other in others:
            assert _separated(box, other, gap), (box, other)
    assert _separated(horizontal, grid, gap) and _separated(vertical, grid, gap)
    assert _separated(horizontal, vertical, 0)


@pytest.mark.parametrize("compact", [False, True])
def test_the_image_grows_for_the_axis_names_only_and_the_legacy_drawing_is_unchanged(compact):
    unit = COMPACT_UNIT if compact else 26
    plain = Graph(WINDOW, label="").add_curve(x, -4, 4).as_dict()
    named = _named()
    layout = graph_png.rotation_layout(named, compact)
    assert layout["width"] > 10 * unit + 44 and layout["height"] > 10 * unit + 44
    assert render_graph(plain, compact)[1:] == (10 * unit + 44, 10 * unit + 44)
    # بلا اسمين لا x ولا y إلا القديمان: اسما المحورين لا يرسمان الحرفين
    assert graph_png.rotation_layout(plain, compact)["names"] == []


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize(("kind", "at"), LABEL_CASES)
def test_axis_names_never_touch_the_rotation_label(compact, kind, at):
    graph = _named(axis=(kind, at), curve=False)
    layout = graph_png.rotation_layout(graph, compact)
    (label,) = layout["labels"]
    gap = graph_png.ROTATION_LABEL_GAP
    for name in layout["names"]:
        assert _separated(label["box"], name["box"], gap), (label["box"], name["box"])
    png, width, height = render_graph(graph, compact)
    assert (width, height) == (layout["width"], layout["height"])
    assert _dark_in(png, label["box"]) > 30  # تسمية الدوران ما زالت مرسومة


def test_axis_names_pass_through_the_graph_schema_into_the_word_renderer():
    from apps.papers.api import GraphOut

    plain = Graph(WINDOW).add_curve(x, -2, 2).as_dict()
    named = _named()
    assert "axis_names" not in GraphOut.model_validate(plain).model_dump(mode="json")
    out = GraphOut.model_validate(named).model_dump(mode="json")
    assert out["axis_names"] == list(NAMES)
    assert render_graph(out)[0] == render_graph(named)[0]
    assert render_graph(out, True)[0] == render_graph(named, True)[0]
    assert render_graph(named)[0] != render_graph({k: v for k, v in named.items() if k != "axis_names"})[0]
    with pytest.raises(ValueError, match="[؀-ۿ]"):
        GraphOut.model_validate({**named, "axis_names": ["", "تخيلي"]})


# ---- القطع وتسميات النقاط وأقواس الزوايا (قرار المالك 2026-12-07، تمهيد صيغ الوحدتين 6 و7 من 12 علمي ف2) ----

LABEL_FIXTURE = Path(__file__).parents[3] / "frontend/src/utils/labelLayout.fixture.json"


def _rows(graph, compact: bool) -> list[bytes]:
    png = render_graph(graph.as_dict() if isinstance(graph, Graph) else graph, compact)[0]
    raw, stride = pixels(png)
    return [raw[r * stride + 1 : (r + 1) * stride] for r in range(len(raw) // stride)]


def _frame(graph: Graph, compact: bool):
    """(تحويل x، تحويل y) إلى بكسلات الصورة كما ترسم `render_graph` بعد إزاحة الاتساع."""
    d = graph.as_dict()
    dx, dy = graph_png.rotation_layout(d, compact)["shift"]
    unit = COMPACT_UNIT if compact else 26
    return (
        lambda v: (graph_png.PAD + dx + (v - d["window"][0]) * unit) * K,
        lambda v: (graph_png.PAD + dy + (d["window"][3] - v) * unit) * K,
    )


def _pixel(rows: list[bytes], px: float, py: float) -> int:
    return rows[round(py)][round(px)]


def _darker(drawn: list[bytes], bare: list[bytes], cx: float, cy: float, radius: float) -> int:
    """بكسلات أغمق من المرجع بأكثر من 60 درجة في مربع نصف ضلعه radius حول (cx, cy)."""
    return sum(
        1
        for r in range(max(round(cy - radius), 0), round(cy + radius))
        for c in range(max(round(cx - radius), 0), round(cx + radius))
        if bare[r][c] - drawn[r][c] > 60
    )


@pytest.mark.parametrize("written", [18.43, 18.4349488])
def test_arc_radius_stays_under_a_short_arm_written_with_a_rounded_angle(written):
    """السعة المقرّبة كما تكتبها الأسئلة لا تُسقط القطعة من ضلعي القوس: نصف القطر نصف أقصر ضلع لا من حافة النافذة."""
    arm = math.hypot(0.6, 0.2)
    d = Graph(WINDOW).add_segment((0, 0), (0.6, 0.2)).add_angle((0, 0), 0, written, "θ").as_dict()
    assert d["angles"][0][5] == pytest.approx(round(arm / 2, 4))


def test_segment_dot_label_and_angle_keys_exist_only_when_used():
    plain = Graph(WINDOW).add_dot(1, 1).as_dict()
    assert not {"segments", "dot_labels", "angles"} & plain.keys()
    drawn = (
        Graph(WINDOW)
        .add_segment((0, 0), (3, 1), arrow=True)
        .add_dot(3, 1, label="z₁")
        .add_angle((0, 0), 0, 18.43, "θ")
        .as_dict()
    )
    assert drawn["segments"] == [[0.0, 0.0, 3.0, 1.0, True, False]]
    assert drawn["dots"] == [[3.0, 1.0, True]]  # صف النقطة بلا تسمية: التسمية في مفتاح مستقل
    assert drawn["dot_labels"] == [[3.0, 1.0, "z₁"]]
    assert drawn["angles"][0][:5] == [0.0, 0.0, 0.0, 18.43, "θ"]
    assert 0 < drawn["angles"][0][5] < math.hypot(3, 1)


@pytest.mark.parametrize(
    "build",
    [
        lambda g: g.add_segment((0, 0), (9, 1)),  # طرف خارج النافذة
        lambda g: g.add_segment((6, 0), (1, 1)),
        lambda g: g.add_segment((2, 2), (2, 2)),  # قطعة صفرية
        lambda g: g.add_dot(1, 1, label="é"),  # محرف لا يُرسم
        lambda g: g.add_dot(1, 1, label="x" * 11),
        lambda g: g.add_dot(1, 1, label=" "),
        lambda g: g.add_dot(9, 1, label="z₁"),
        lambda g: g.add_angle((9, 0), 0, 30, "θ"),  # رأس خارج النافذة
        lambda g: g.add_angle((0, 0), 40, 40, "θ"),  # قوس صفري
        lambda g: g.add_angle((0, 0), 10, 370, "θ"),
        lambda g: g.add_angle((0, 0), 0, 30, "ω"),  # محرف لا يُرسم
    ],
)
def test_segment_dot_and_angle_reject_what_cannot_be_drawn(build):
    with pytest.raises(ValueError, match="[؀-ۿ]"):
        build(Graph(WINDOW))


def test_angle_arc_is_smaller_than_the_shortest_arm_and_stays_in_the_window():
    short = (
        Graph(WINDOW).add_segment((0, 0), (1, 0)).add_segment((0, 0), (0, 3)).add_angle((0, 0), 0, 90, "θ")
    )
    assert short.as_dict()["angles"][0][5] == 0.5  # نصف أقصر ضلع
    tiny = Graph(WINDOW).add_segment((0, 0), (0.3, 0)).add_angle((0, 0), 0, 90, "θ")
    with pytest.raises(ValueError, match="أقصر"):
        tiny.as_dict()
    edge = Graph(WINDOW).add_angle((4.9, 0), 0, 90, "θ")
    with pytest.raises(ValueError, match="أقصر|يخرج"):
        edge.as_dict()


def test_new_label_characters_are_allowed_and_drawn_in_every_output():
    for char in "₁₂θ":
        assert char in graph_module.LABEL_CHARS
        assert GLYPHS[char]  # صورة Word
    for text in ("z₁", "z₂", "θ", "3+2i", "-1-i", "−1−i"):
        Graph(WINDOW).add_dot(1, 1, label=text)


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_draws_the_segment_between_its_ends_and_the_arrow_at_the_end(compact):
    bare = _rows(Graph(WINDOW, label=""), compact)
    solid = Graph(WINDOW, label="").add_segment((-3, -4), (4, 3))
    arrow = Graph(WINDOW, label="").add_segment((-3, -4), (4, 3), arrow=True)
    fx, fy = _frame(solid, compact)
    rows = _rows(solid, compact)
    for t in (0.2, 0.3, 0.4, 0.8, 0.9):
        assert _pixel(rows, fx(-3 + 7 * t), fy(-4 + 7 * t)) < 60
    headed = _rows(arrow, compact)
    reach = 9 * K
    start, end = (fx(-3), fy(-4)), (fx(4), fy(3))
    # رأس السهم عند النهاية لا البداية، وبلا سهم الطرفان متقاربان
    assert _darker(headed, bare, *end, reach) > 1.5 * _darker(headed, bare, *start, reach)
    assert _darker(rows, bare, *end, reach) == pytest.approx(_darker(rows, bare, *start, reach), rel=0.2)


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_dashed_segment_has_gaps_and_solid_has_none(compact):
    solid = Graph(WINDOW, label="").add_segment((-4, 3), (4, 3))
    dashed = Graph(WINDOW, label="").add_segment((-4, 3), (4, 3), dashed=True)
    fx, fy = _frame(solid, compact)

    def dark_share(graph: Graph) -> float:
        rows = _rows(graph, compact)
        samples = [_pixel(rows, fx(-3.5 + 7 * i / 400), fy(3)) for i in range(401)]
        return sum(1 for v in samples if v < 60) / len(samples)

    assert dark_share(solid) > 0.98
    assert 0.35 < dark_share(dashed) < 0.75


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_draws_the_angle_arc_at_its_vertex_between_its_two_directions(compact):
    graph = Graph(WINDOW, label="").add_angle((0, 0), 30, 120, "θ")
    radius = graph.as_dict()["angles"][0][5] * (COMPACT_UNIT if compact else 26) * K
    fx, fy = _frame(graph, compact)
    rows, bare = _rows(graph, compact), _rows(Graph(WINDOW, label=""), compact)

    def on_circle(degrees: float) -> tuple[float, float]:
        return fx(0) + radius * math.cos(math.radians(degrees)), fy(0) - radius * math.sin(
            math.radians(degrees)
        )

    for degrees in (35, 45, 60, 75, 105, 115):
        assert _pixel(rows, *on_circle(degrees)) < 90
    for degrees in (150, 200, 230, 310, 340):  # خارج الاتجاهين: لا حبر جديد
        assert _pixel(rows, *on_circle(degrees)) == _pixel(bare, *on_circle(degrees))


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_draws_the_point_and_angle_labels_inside_their_boxes(compact):
    graph = (
        Graph(WINDOW, label="")
        .add_segment((0, 0), (3, 1))
        .add_dot(3, 1, label="z₁")
        .add_angle((0, 0), 0, 18.43, "θ")
    )
    d = graph.as_dict()
    layout = graph_png.rotation_layout(d, compact)
    rows = _rows(d, compact)
    no_text = _rows({k: v for k, v in d.items() if k not in ("dot_labels", "angles")}, compact)
    assert layout["dot_labels"] and layout["angle_labels"]
    for item in [*layout["dot_labels"], *layout["angle_labels"]]:
        left, top, right, bottom = (v * K for v in item["box"])
        found = sum(
            1
            for r in range(round(top), round(bottom))
            for c in range(round(left), round(right))
            if rows[r][c] < 60 <= no_text[r][c]
        )
        assert found > 15, item["text"]


def _scene_geometry(d: dict, compact: bool):
    """مستقلًّا عن `_place_labels`: صناديق التسميات، وخطوط الرسم (تُعيَّن كل بكسل CSS)، وصناديق الأرقام والأسهم والأسماء والنقاط."""
    layout = graph_png.rotation_layout(d, compact)
    x_min, x_max, y_min, y_max = d["window"]
    unit = COMPACT_UNIT if compact else 26
    dx, dy = layout["shift"]

    def ox(v: float) -> float:
        return graph_png.PAD + dx + (v - x_min) * unit

    def oy(v: float) -> float:
        return graph_png.PAD + dy + (y_max - v) * unit

    labels = [(i["text"], tuple(i["box"])) for i in [*layout["dot_labels"], *layout["angle_labels"]]]
    paths = [
        ("محور x", [(ox(x_min), oy(0)), (ox(x_max) + 10, oy(0))]),
        ("محور y", [(ox(0), oy(y_min)), (ox(0), oy(y_max) - 10)]),
    ]
    paths += [("منحنى", [(ox(a), oy(b)) for a, b in c]) for c in d.get("curves", [])]
    paths += [("قطعة", [(ox(a), oy(b)), (ox(c), oy(e))]) for a, b, c, e, _, _ in d.get("segments", [])]
    for vx, vy, start, end, _, radius in d.get("angles", []):
        paths.append(
            ("قوس", [(ox(a), oy(b)) for a, b in graph_module.arc_points(vx, vy, radius, start, end)])
        )
    digit, below, beside = graph_png.TICK_LAYOUT[compact]
    solids = [
        ("رقم x", graph_png.text_box(str(v), ox(v), oy(0) + below, digit, "middle"))
        for v in range(x_min + 1, x_max)
        if v
    ]
    solids += [
        ("رقم y", graph_png.text_box(str(v), ox(0) - beside, oy(v) + 4, digit, "end"))
        for v in range(y_min + 1, y_max)
        if v
    ]
    solids += [
        ("سهم x", (ox(x_max), oy(0) - 4.5, ox(x_max) + 10, oy(0) + 4.5)),
        ("سهم y", (ox(0) - 4.5, oy(y_max) - 10, ox(0) + 4.5, oy(y_max))),
    ]
    solids += [("اسم محور", tuple(n["box"])) for n in layout["names"]]
    solids += [
        ("رأس سهم", graph_png.head_box((ox(a), oy(b)), (ox(c), oy(e))))
        for a, b, c, e, arrow, _ in d.get("segments", [])
        if arrow
    ]
    solids += [
        ("نقطة", (ox(a) - 5.1, oy(b) - 5.1, ox(a) + 5.1, oy(b) + 5.1)) for a, b, _ in d.get("dots", [])
    ]
    return layout, labels, paths, solids


def _inside(box: tuple, px: float, py: float) -> bool:
    return box[0] < px < box[2] and box[1] < py < box[3]


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize("name", list(graph_scenes.BUILDERS))
def test_crowded_unit7_scene_labels_cross_no_number_line_arrow_name_or_other_label(name, compact):
    d = graph_scenes.BUILDERS[name]().as_dict()
    layout, labels, paths, solids = _scene_geometry(d, compact)
    assert len(labels) == len(d.get("dot_labels", [])) + len(d.get("angles", []))
    for (text, box), (other, other_box) in itertools.combinations(labels, 2):
        assert not graph_png._meets(box, other_box, 0), (text, other)
    for text, box in labels:
        assert 0 <= box[0] and 0 <= box[1] and box[2] <= layout["width"] and box[3] <= layout["height"], text
        for kind, solid in solids:
            assert not graph_png._meets(box, solid, 0), (text, kind)
        for kind, path in paths:
            for (x0, y0), (x1, y1) in zip(path, path[1:], strict=False):
                steps = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0)))
                assert not any(
                    _inside(box, x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps)
                    for i in range(steps + 1)
                ), (text, kind)


@pytest.mark.parametrize("compact", [False, True])
def test_crowded_scene_picture_is_as_large_as_the_layout_says(compact):
    d = graph_scenes.BUILDERS["parallelogram"]().as_dict()
    png, width, height = render_graph(d, compact)
    assert struct.unpack(">II", png[16:24]) == (round(width * K), round(height * K))


def test_a_label_with_no_free_place_is_an_explicit_error_not_a_silent_overlap(monkeypatch):
    graph = Graph(WINDOW).add_dot(1, 1, label="z₁")
    monkeypatch.setattr(graph_png, "LABEL_RINGS", ())
    with pytest.raises(ValueError, match="لا موضع خالٍ"):
        graph.as_dict()


def test_label_fixture_is_the_one_the_frontend_tests_read():
    expected = json.loads(json.dumps(graph_scenes.fixture(), ensure_ascii=False))
    assert json.loads(LABEL_FIXTURE.read_text(encoding="utf-8")) == expected


def test_arcs_at_one_vertex_have_distinct_radii_and_each_label_stays_near_its_own_arc():
    d = graph_scenes.BUILDERS["product"]().as_dict()
    radii = [angle[5] for angle in d["angles"]]
    assert radii[0] > radii[1] > 0 and radii[0] - radii[1] == pytest.approx(graph_module.ANGLE_STEP)
    for compact in (False, True):
        layout = graph_png.rotation_layout(d, compact)
        unit = COMPACT_UNIT if compact else 26
        dx, dy = layout["shift"]
        for angle, label in zip(d["angles"], layout["angle_labels"], strict=True):
            vx, vy, start, end, _, radius = angle
            cx, cy = (label["box"][0] + label["box"][2]) / 2, (label["box"][1] + label["box"][3]) / 2
            ox, oy = graph_png.PAD + dx + (vx + 5) * unit, graph_png.PAD + dy + (5 - vy) * unit
            heading = math.degrees(math.atan2(oy - cy, cx - ox))
            middle = start + (end - start) % 360 / 2
            assert abs((heading - middle + 180) % 360 - 180) <= graph_png.ANGLE_TURNS * 10 + 5, (
                compact,
                label["text"],
            )
            assert math.hypot(cx - ox, cy - oy) < radius * unit + 60  # قرب قوسها لا بعده


@pytest.mark.parametrize("name", ["polar_third_quadrant", "polar_fourth_quadrant"])
def test_arcs_wider_than_a_half_turn_keep_their_point_segment_and_label(name):
    d = graph_scenes.BUILDERS[name]().as_dict()
    assert d["angles"][0][3] > 180 and d["dot_labels"] and d["segments"]
    assert math.hypot(*d["segments"][0][2:4]) > 2 * d["angles"][0][5]


def test_new_keys_pass_through_the_graph_schema_and_the_old_graph_is_unchanged():
    from apps.papers.api import GraphOut

    plain = Graph(WINDOW).add_curve(x, -2, 2).as_dict()
    assert (
        not {"segments", "dot_labels", "angles"}
        & GraphOut.model_validate(plain).model_dump(mode="json").keys()
    )
    drawn = graph_scenes.BUILDERS["polar"]().as_dict()
    out = GraphOut.model_validate(drawn).model_dump(mode="json")
    assert out["segments"] == drawn["segments"] and out["dot_labels"] == drawn["dot_labels"]
    assert out["angles"] == drawn["angles"]
    assert render_graph(out)[0] == render_graph(drawn)[0]
    assert render_graph(out, True)[0] == render_graph(drawn, True)[0]
    for bad in (
        {**drawn, "dot_labels": [[2, 3, "é"]]},  # محرف لا يُرسم
        {**drawn, "angles": [[0, 0, 0, 56.31, "θ", 0]]},  # نصف قطر صفري
        {**drawn, "dot_labels": [[2, 3, "z₁"]] * 60},  # لا موضع خالٍ لكل هذه التسميات
        {**drawn, "segments": [[1, 1, 1, 1, False, False]]},  # قطعة صفرية: قسمة على صفر في العارض لولا الفحص
        {**drawn, "segments": [[0, 0, 9, 9, False, False]]},  # خارج النافذة
        {**drawn, "angles": [[0, 0, 5, 5, "θ", 0.5]]},  # قوس صفري
    ):
        with pytest.raises(ValueError, match="[؀-ۿ]"):
            GraphOut.model_validate(bad)
    # رأس القوس داخل النافذة ونصف قطره في حده، لكن القوس نفسه يخرج من الشبكة (قاعدة `Graph._angle_radius`)
    with pytest.raises(ValueError, match="قوس زاوية خارج النافذة"):
        GraphOut.model_validate({**drawn, "angles": [[4, 4, 0, 90, "θ", 3]]})


@pytest.mark.parametrize("compact", [False, True])
def test_an_unlabelled_graph_keeps_its_picture_size_with_the_label_code_present(compact):
    unit = COMPACT_UNIT if compact else 26
    layout = graph_png.rotation_layout(Graph(WINDOW, label="").add_curve(x, -4, 4).as_dict(), compact)
    assert (layout["width"], layout["height"], layout["shift"]) == (10 * unit + 44, 10 * unit + 44, (0, 0))
    assert layout["dot_labels"] == layout["angle_labels"] == []
