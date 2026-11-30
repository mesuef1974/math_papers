import json
import math
import random
import struct
import zlib

import pytest
import sympy as sp

from apps.curriculum.models import BlueprintItem
from apps.papers import services
from apps.papers.api import PartOut
from apps.papers.domain import graphs
from apps.papers.domain.generators import Problem
from apps.papers.domain.graphs import (
    LABEL_CHARS,
    Graph,
    NumberLine,
    Triangle,
    Window,
    is_triangle,
    value_at,
)
from apps.papers.word.graph_png import GLYPHS, K, render_graph, triangle_layout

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


@pytest.mark.django_db
def test_triangle_passes_through_the_part_schema_whole(loaded_courses):
    data = right_triangle().as_dict()
    assert PartOut.model_validate(rendered_part(data)).model_dump(mode="json")["graph"] == data
    saved = Graph(Window(-5, 5, -5, 5)).as_dict()
    out = PartOut.model_validate(rendered_part(saved)).model_dump(mode="json")["graph"]
    assert out["kind"] == "plane" and out["figure"] == {"triangles": []}


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_draws_the_triangle_with_equal_scale(compact):
    data = right_triangle().as_dict()
    png, width, height = render_graph(data, compact=compact)
    x_min, x_max, y_min, y_max = data["window"]
    assert png.startswith(b"\x89PNG")
    assert struct.unpack(">II", png[16:24]) == (width * K, height * K)
    assert width * (y_max - y_min) == height * (x_max - x_min)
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
def test_triangle_saved_before_arcs_opens_and_draws_unchanged(loaded_courses):
    data = right_triangle().as_dict()
    saved = json.loads(json.dumps(data))
    for key in ("arcs", "parallels"):
        del saved["figure"]["triangles"][0][key]
    assert PartOut.model_validate(rendered_part(saved)).model_dump(mode="json")["graph"] == data
    assert render_graph(saved)[0] == render_graph(data)[0]


def test_triangle_window_margin_follows_the_glyph_width(monkeypatch):
    labelled = plain_triangle().label_side("A", "B", "x + 10")
    narrow = labelled.as_dict()["window"]
    monkeypatch.setattr(graphs, "LABEL_CHAR_WIDTH", graphs.LABEL_CHAR_WIDTH * 2)
    wide = labelled.as_dict()["window"]
    assert wide[0] < narrow[0] and wide[1] > narrow[1]


@pytest.mark.parametrize("compact", [False, True])
def test_word_png_puts_the_triangle_sides_where_the_window_says(compact):
    data = plain_triangle().as_dict()
    png, width, height = render_graph(data, compact=compact)
    start = png.index(b"IDAT")
    (length,) = struct.unpack(">I", png[start - 4 : start])
    raw = zlib.decompress(png[start + 4 : start + 4 + length])
    x_min, _, _, y_max = data["window"]
    unit = 17 if compact else 26

    def pixel(px: float, py: float) -> int:
        row, col = round((y_max - py) * unit * K), round((px - x_min) * unit * K)
        return raw[row * (width * K + 1) + 1 + col]

    for point in ((0, 0), (4, 0), (0, 3), (2, 0), (0, 1.5), (2, 1.5)):
        assert pixel(*point) == 0, point
    assert pixel(4, 3) == 255 and pixel(1.3, 1) == 255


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


def test_arc_stays_inside_and_its_text_sits_past_it_on_the_bisector():
    place = {"A": (0.0, 200.0), "B": (200.0, 200.0), "C": (0.0, 0.0)}
    layout = triangle_layout({"arcs": [{"vertex": "A", "count": 3, "text": "x"}]}, place, 9, 10)
    assert [vertex for vertex, _ in layout["arcs"]] == ["A"] * 3
    points = [point for _, arc in layout["arcs"] for point in arc]
    assert all(px >= -1e-6 and py <= 200 + 1e-6 for px, py in points)
    px, py = dict(layout["labels"])["x"]
    assert px == pytest.approx(200 - py)
    assert math.dist((0, 200), (px, py)) > max(math.dist((0, 200), point) for point in points)


def test_congruent_ticks_and_parallel_arrows_part_ways_on_one_side():
    place = {"A": (0.0, 100.0), "B": (200.0, 100.0), "C": (0.0, 0.0)}
    shape = {"ticks": [{"side": ["B", "A"], "count": 3}], "parallels": [{"side": ["A", "B"], "count": 2}]}
    layout = triangle_layout(shape, place, 9, 10)
    ticks_end = max(point[0] for tick in layout["ticks"] for point in tick)
    assert ticks_end < min(point[0] for arrow in layout["parallels"] for point in arrow)
