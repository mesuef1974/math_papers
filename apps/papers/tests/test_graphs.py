import math
import struct
import zlib

import pytest
import sympy as sp

from apps.papers.domain.graphs import Graph, NumberLine, Window, value_at
from apps.papers.word.graph_png import K, render_graph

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
