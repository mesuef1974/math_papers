"""كل جواب يُتحقق منه عدديًا بطريقة مستقلة عن طريقة بنائه، عبر بذور كثيرة."""

import cmath
import copy
import dataclasses
import functools
import itertools
import math
import operator
import random
import re
from fractions import Fraction

import mpmath
import pytest
import sympy as sp
from sympy.parsing.sympy_parser import (
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from apps.curriculum.courses import DEFAULT_COURSE, GRADE10_SLUG, GRADE12_S2_SLUG
from apps.papers.domain.figure_layout import (
    boxes_overlap,
    segment_hits_box,
    texts_stay_close,
    triangle_layout,
)
from apps.papers.domain.generators import (
    ERROR_KINDS,
    ERROR_SPOTTING,
    NO_LIMIT,
    REGISTRY,
    Problem,
    available_lessons,
    skill_example,
    x,
    y,
)
from apps.papers.domain.grade10_graph_problems import NOT_SIMILAR, READABLE_TRIES, readable
from apps.papers.domain.grade10_problems import CRITERIA, SHADOW_SCENES
from apps.papers.domain.graphs import (
    LABEL_CHAR_WIDTH,
    LABEL_CHARS,
    LABEL_LENGTH,
    TRIANGLE_SIDE,
    TRIANGLE_SIDE_COMPACT,
    Transversals,
    arc_points,
    value_at,
)
from apps.papers.domain.normal_graph_problems import (
    CHOICE_CASES,
    GIVEN_CASES,
    MIN_WIDTH,
    UNITS_NO_DISTRACTORS,
    legible,
    shade,
    shaded_standard_area,
    shaded_standard_area_choice,
    unit_option_pool,
    units_shaded_area,
    units_shaded_choice,
)
from apps.papers.domain.normal_graph_problems import POINTS as NORMAL_POINTS
from apps.papers.domain.probability_problems import half_up
from apps.papers.tests.figure_texts import TEXT_REACH, text_gaps

SEEDS = range(120)
ALL = [(lesson, fn) for (_, lesson), fns in REGISTRY.items() for fn in fns]
IDS = [fn.__name__ for _, fn in ALL]
TOL = 1e-6


def number(expr, at):
    return float(sp.N(expr.subs(x, at), 40))


def fn(expr):
    return sp.lambdify(x, expr, "mpmath")


def assert_limit(c):
    h = sp.Rational(1, 10**7)
    at = c["at"]
    if at == sp.oo:
        estimate = number(c["expr"], sp.Integer(10) ** 9)
    else:
        estimate = (number(c["expr"], at + h) + number(c["expr"], at - h)) / 2
    assert estimate == pytest.approx(float(c["value"]), abs=1e-5)


def assert_derivative(c):
    mpmath.mp.dps = 40
    got = mpmath.diff(fn(c["f"]), mpmath.mpf(int(c["at"])), c.get("order", 1))
    assert float(got) == pytest.approx(float(c["value"]), abs=TOL)


def assert_function(c):
    mpmath.mp.dps = 40
    points = (0.3, 0.7, 1.3) if c.get("positive") else (-0.4, 0.3, 0.7)
    f = fn(c["f"])
    for point in points:
        got = mpmath.diff(f, mpmath.mpf(point), c["order"])
        want = float(sp.N(c["d"].subs(x, sp.Float(point, 40))))
        assert float(got) == pytest.approx(want, rel=1e-6, abs=TOL)


def assert_implicit(c):
    F = sp.lambdify((x, y), c["F"], "mpmath")
    mpmath.mp.dps = 40
    p, q = c["point"]
    assert c["F"].subs({x: p, y: q}) == 0
    h = mpmath.mpf(10) ** -8
    near = [mpmath.findroot(lambda v, s=s: F(p + s, v), q) for s in (h, -h)]
    assert float((near[0] - near[1]) / (2 * h)) == pytest.approx(float(c["value"]), abs=1e-5)


PROBE_POINTS = (-2.7, -1.35, -0.55, 0.45, 1.3, 2.35, 3.6, 4.4, 5.3)
CHECKED_POINTS = 4  # نقاط تكفي لتمييز الدالة الأصلية، والاشتقاق العددي بدقة 40 رقمًا بطيء
# التعبير يُترجم إلى دالة mpmath مرة واحدة لا عند كل نقطة: الترجمة أغلى من التقييم، وبها كان فحص صيغ التكامل يتجاوز زمن CI
mp_fn = functools.lru_cache(maxsize=1024)(fn)


def real_points(*exprs):
    """أول `CHECKED_POINTS` نقطة فحص تكون فيها كل التعابير معرَّفة حقيقية: يسقط ما خارج المجال (الجذر، اللوغاريتم، الأقطاب)."""
    mpmath.mp.dps = 40
    found, fns = [], [mp_fn(e) for e in exprs]
    for point in PROBE_POINTS:
        try:
            values = [f(mpmath.mpf(point)) for f in fns]
        except (ZeroDivisionError, ValueError):
            continue
        if all(mpmath.isfinite(v) and mpmath.im(v) == 0 and abs(v) < 1e12 for v in values):
            found.append(point)
            if len(found) == CHECKED_POINTS:
                break
    return found


def derivative_is(prim, integrand, points, order=1):
    """مشتقة prim من الرتبة order تساوي integrand عدديًا في كل النقاط، بالاشتقاق العددي لا الرمزي."""
    f, g = mp_fn(prim), mp_fn(integrand)
    return all(abs(mpmath.diff(f, mpmath.mpf(p), order) - g(mpmath.mpf(p))) < 1e-8 for p in points)


def assert_antiderivative(c):
    points = real_points(c["f"], c["F"])
    assert len(points) >= 3, points
    assert derivative_is(c["F"], c["f"], points, c.get("order", 1))
    for wrong in c.get("wrongs", ()):
        assert not derivative_is(wrong, c["f"], real_points(c["f"], wrong), c.get("order", 1)), wrong


def satisfies(prim, c):
    points = real_points(c["f"], prim)
    return (
        len(points) >= 3
        and derivative_is(prim, c["f"], points, c.get("order", 1))
        and all(
            abs(mpmath.diff(mp_fn(prim), mpmath.mpf(int(at)), k) - value) < 1e-8
            for k, at, value in c["conditions"]
        )
    )


def assert_initial_value(c):
    """الجواب دالة أصلية (أو أصلية الأصلية) تحقق الشروط كلها، وكل مشتتّ يخالف المشتقة أو شرطًا."""
    assert satisfies(c["F"], c)
    for wrong in c.get("wrongs", ()):
        assert not satisfies(wrong, c), wrong


def decomposes(c, a, b):
    """البسط على $(x-r)(x-s)$ يساوي $A/(x-r)+B/(x-s)$ في نقاط الفحص."""
    r, s = c["roots"]
    whole = c["top"] / ((x - r) * (x - s))
    parts = a / (x - r) + b / (x - s)
    points = real_points(whole)
    f, g = mp_fn(whole), mp_fn(parts)
    return len(points) >= 3 and all(abs(f(mpmath.mpf(p)) - g(mpmath.mpf(p))) < 1e-9 for p in points)


def assert_partial_fraction(c):
    assert decomposes(c, c["A"], c["B"])
    for a, b in c["wrongs"]:
        assert not decomposes(c, a, b), (a, b)


def assert_motion(c):
    mpmath.mp.dps = 40
    velocity = sp.lambdify(sp.Symbol("t", real=True), c["v"], "mpmath")
    travelled = mpmath.quad(velocity, [0, c["T"]])
    assert float(c["s0"] + travelled) == pytest.approx(float(c["value"]), abs=TOL)


# الوحدة 5 من الثاني عشر ف2 (التكامل المحدد وتطبيقاته): كل قيمة تُحسب من معطيات السؤال بالتربيع العددي، مقسومًا عند
# أصفار ونقاط تغيّر يجدها الفحص بمسح الفترة، لا عند ما بناه المولّد؛ والحلول تُعوَّض في معادلتها التفاضلية.
QUAD_DPS = 15
SCAN = 200  # نقاط مسح الفترة بحثًا عن تغيّر الإشارة
WIDE = 30  # نصف عرض النافذة التي تُبحث فيها نقاط الالتقاء والمقاطع غير المعطاة
ODE_POINTS = (-0.3, -0.15, 0.1, 0.2, 0.35, 0.5)
mp_fn2 = functools.lru_cache(maxsize=256)(lambda expr: sp.lambdify((x, y), expr, "mpmath"))


def mpv(value):
    return mpmath.mpf(sp.N(value, 40))


def integral(f, a, b, breaks=()):
    """$\\int_a^b f$ عدديًا، مقسومًا عند ما يقع من breaks داخل الفترة (ويصح $b<a$)."""
    mpmath.mp.dps = QUAD_DPS
    a, b = mpv(a), mpv(b)
    inside = sorted((mpmath.mpf(p) for p in breaks if min(a, b) < p < max(a, b)), reverse=b < a)
    return mpmath.re(mpmath.quad(f, [a, *inside, b]))


def zeros_in(h, low, high, count=SCAN):
    """أصفار h في [low، high] من مسح بـ count نقطة: الصفر في نقطة المسح نفسها، أو جذر مضبوط بين نقطتين تتغير بينهما الإشارة."""
    mpmath.mp.dps = QUAD_DPS
    low, high = mpv(low), mpv(high)
    grid = [low + (high - low) * i / count for i in range(count + 1)]
    values = [mpmath.re(h(p)) for p in grid]
    found = []
    for (p, hp), (q, hq) in itertools.pairwise(zip(grid, values, strict=True)):
        if hp == 0:
            found.append(p)
        elif hp * hq < 0:
            found.append(mpmath.findroot(h, (p, q), solver="anderson"))
    if values[-1] == 0:
        found.append(grid[-1])
    return found


def assert_numeric(got, c, tol=1e-9):
    """القيمة المحسوبة تساوي الجواب، وكل مشتتّ يبتعد عنها."""
    assert abs(got - mpv(c["value"])) < tol, (float(got), c["value"])
    for wrong in c["wrongs"]:
        assert abs(got - mpv(wrong)) > 1e-6, wrong


def assert_definite(c):
    """$\\int_a^b f$ (والدالة ذات القاعدتين تُقيَّم بقاعدة موضع النقطة) مضافًا إليه plus (موقع أو سرعة ابتدائية)."""
    if "rules" in c:
        rules = [(mp_fn(rule), lo, hi) for rule, lo, hi in c["rules"]]

        def f(v):
            return next(g(v) for g, lo, hi in rules if (lo is None or v >= lo) and (hi is None or v < hi))

        breaks = [mpv(edge) for _, lo, hi in c["rules"] for edge in (lo, hi) if edge is not None]
    else:
        f, breaks = mp_fn(c["f"]), []
    assert_numeric(c.get("plus", 0) + integral(f, c["a"], c["b"], breaks), c)


def assert_integral_properties(c):
    """دالة كثيرة حدود تحقق المعطيات تُبنى بمجهول حر يُثبَّت بقيمتين: المطلوب واحد بالقيمتين إن حددته المعطيات
    (ويساوي الجواب)، ومختلف إن لم تحدده (والجواب أن المعطيات لا تكفي)."""
    names = {name for name, *_ in c["facts"]} | {name for _, name, *_ in c["target"]}

    def moments(size, lo, hi):  # $\int_{lo}^{hi} x^i\,dx$ لكل $i<size$
        return [(sp.Rational(hi) ** (i + 1) - sp.Rational(lo) ** (i + 1)) / (i + 1) for i in range(size)]

    def integral_of(coefficients, lo, hi):  # تكامل كثيرة الحدود بمعاملاتها
        return sum(a * m for a, m in zip(coefficients, moments(len(coefficients), lo, hi), strict=True))

    found = []
    for free in (0, 1):
        functions = {}
        for name in names:
            facts = [(lo, hi, v) for owner, lo, hi, v in c["facts"] if owner == name]
            size = len(facts) + 1
            rows = [moments(size, lo, hi) for lo, hi, _ in facts] + [[0] * (size - 1) + [1]]
            functions[name] = sp.Matrix(rows).LUsolve(sp.Matrix([*(v for *_, v in facts), free]))
        found.append(sum(k * integral_of(functions[name], lo, hi) for k, name, lo, hi in c["target"]))
    if c["value"] is None:
        assert found[0] != found[1]
    else:
        assert found[0] == found[1] == c["value"]
        assert c["value"] not in c["wrongs"]


def assert_integral_function(c):
    """$F(x)=\\int_{lower}^{upper} f$ بالتربيع العددي، ومشتقتها بفرق مركزي، تساوي الجواب وتخالف كل مشتتّ."""
    lower, upper, f = mp_fn(c["lower"]), mp_fn(c["upper"]), mp_fn(c["f"])
    points = real_points(c["f"], c["answer"], *c["wrongs"])
    assert len(points) >= 3, points
    # فرق مركزي بخمس نقاط: خطؤه من رتبة $h^4$، وخطأ التقريب بدقة QUAD_DPS نحو $10^{-11}$
    step = mpmath.mpf(10) ** -4

    def accumulated(p):
        return integral(f, lower(p), upper(p))

    def change(p, h):
        return accumulated(p + h) - accumulated(p - h)

    for point in points:
        p = mpmath.mpf(point)
        slope = (8 * change(p, step) - change(p, 2 * step)) / (12 * step)
        scale = max(1, abs(slope))
        assert abs(slope - mp_fn(c["answer"])(p)) < 1e-7 * scale, point
        c["slopes"] = [*c.get("slopes", []), (p, slope, scale)]
    for wrong in c["wrongs"]:
        assert any(abs(slope - mp_fn(wrong)(p)) > 1e-5 * scale for p, slope, scale in c["slopes"]), wrong
    del c["slopes"]


def absolute_area(h, a, b):
    """$\\int_a^b |h|$: تكامل كل جزء بين أصفار h قيمةً مطلقة."""
    cuts = [mpv(a), *zeros_in(h, a, b), mpv(b)]
    return sum(abs(integral(h, lo, hi)) for lo, hi in itertools.pairwise(cuts) if hi > lo)


def assert_area(c):
    """المساحة بين f وg على [a،b]: $\\int|f-g|$ مقسومًا عند تقاطعهما."""
    f, g = mp_fn(c["f"]), mp_fn(c["g"])
    assert_numeric(absolute_area(lambda v: f(v) - g(v), c["a"], c["b"]), c)


def assert_enclosed(c):
    """منطقة يحصرها منحنيان: نقاط التقائهما من مسح نافذة واسعة، والمساحة بين أولاها وآخرها."""
    f, g = mp_fn(c["f"]), mp_fn(c["g"])

    def gap(v):
        return f(v) - g(v)

    meets = zeros_in(gap, -WIDE, WIDE, 12 * SCAN)
    assert len(meets) >= 2, meets
    assert_numeric(absolute_area(gap, meets[0], meets[-1]), c)


def assert_region(c):
    """منطقة تحت أدنى المنحنيات العليا وفوق أعلى السفلى على [a،b]، مغلقة عند الطرفين (ارتفاعها صفر)، والتكامل
    مقسوم عند تقاطع كل منحنيين."""
    curves = [mp_fn(e) for e in (*c["top"], *c["bottom"])]
    tops, bottoms = curves[: len(c["top"])], curves[len(c["top"]) :]

    def height(v):
        return min(f(v) for f in tops) - max(f(v) for f in bottoms)

    mpmath.mp.dps = QUAD_DPS
    assert abs(height(mpv(c["a"]))) < 1e-12 and abs(height(mpv(c["b"]))) < 1e-12
    cuts = {mpv(c["a"]), mpv(c["b"])}
    for f, g in itertools.combinations(curves, 2):
        cuts |= set(zeros_in(lambda v, f=f, g=g: f(v) - g(v), c["a"], c["b"]))
    edges = sorted(cuts)
    area = sum(
        integral(lambda v: max(0, height(v)), lo, hi) for lo, hi in itertools.pairwise(edges) if hi > lo
    )
    assert_numeric(area, c)


def assert_volume(c):
    """$\\pi\\int_a^b f^2$، والحدّان حين لا يُعطيان المقطعان السينيان الأول والأخير من مسح نافذة واسعة."""
    f = mp_fn(c["f"])
    if c["a"] is None:
        roots = zeros_in(f, -WIDE, WIDE, 12 * SCAN)
        assert len(roots) >= 2, roots
        a, b = roots[0], roots[-1]
    else:
        a, b = c["a"], c["b"]
    assert_numeric(mpmath.pi * integral(lambda v: f(v) ** 2, a, b), c)


def assert_net_change(c):
    """الحصيلة حتى يلتقي المعدلان: أول التقاء موجب من المسح، ثم $\\int_0^T$ للفرق."""
    more, less = mp_fn(c["more"]), mp_fn(c["less"])

    def gap(v):
        return more(v) - less(v)

    assert gap(0) > 0
    meet = zeros_in(gap, 0, 100, 4 * SCAN)[0]
    assert_numeric(integral(gap, 0, meet), c)


def assert_free_fall(c):
    """السرعة والارتفاع بتكاملين عدديين من التسارع: الارتفاع صفر عند T وموجب قبله، والجواب السرعة عند T."""
    mpmath.mp.dps = QUAD_DPS
    acc, v0, h0, end = mpv(c["acc"]), mpv(c["v0"]), mpv(c["h0"]), mpv(c["T"])

    def velocity(s):
        return v0 + mpmath.quad(lambda _: acc, [0, s])

    def height(s):
        return h0 + mpmath.quad(velocity, [0, s])

    assert abs(height(end)) < 1e-9
    assert all(height(end * share) > 0 for share in (0.25, 0.5, 0.75, 0.95))
    assert_numeric(velocity(end), c)


def assert_displacement_from_acceleration(c):
    """$v(s)=v_0+\\int_0^s a$ عدديًا، والإزاحة $\\int_0^T v$."""
    acc, v0 = mp_fn(c["acc"]), mpv(c["v0"])

    def velocity(s):
        return v0 + mpmath.quad(acc, [0, s])

    assert_numeric(integral(velocity, 0, c["T"]), c)


def solves(c, solution):
    """الحل يحقق المعادلة $y'=f(x,y)$ في نقاط قرب $x_0$ (بالاشتقاق العددي) والشرط $y(x_0)=y_0$."""
    mpmath.mp.dps = 40
    rhs, f = mp_fn2(c["rhs"]), mp_fn(solution)
    points = []
    for point in ODE_POINTS:
        try:
            value = f(mpmath.mpf(point))
        except (ZeroDivisionError, ValueError):
            continue
        if mpmath.isfinite(value) and mpmath.im(value) == 0 and abs(value) < 1e9:
            points.append(mpmath.mpf(point))
    if len(points) < 3:
        return False
    fits = all(abs(mpmath.diff(f, p) - rhs(p, f(p))) < 1e-8 * max(1, abs(rhs(p, f(p)))) for p in points)
    return fits and abs(f(mpv(c["x0"])) - mpv(c["y0"])) < 1e-12


def assert_ode(c):
    """الجواب حل يحقق المعادلة والشرط وكل مشتتّ يخالف أحدهما؛ ومع at القيمة عند at من الحل الذي تحقق."""
    assert solves(c, c["y"])
    if "at" in c:
        assert_numeric(mp_fn(c["y"])(mpv(c["at"])), c)
    else:
        for wrong in c["wrongs"]:
            assert not solves(c, wrong), wrong


def assert_implicit_ode(c):
    """الحل العام الضمني $G(x,y)=C$: على كل منحنى منه $G_x+G_y\\,y'=0$ حين $y'$ هو الطرف الأيمن، و$G_y\\ne 0$."""
    grid = [(px, py) for px in (-1.4, 0.6, 1.7) for py in (0.8, 1.9, 2.6)]

    def flow(G):
        return sp.lambdify((x, y), sp.diff(G, x) + sp.diff(G, y) * c["rhs"], "mpmath")

    mpmath.mp.dps = 30
    along, slope = flow(c["G"]), sp.lambdify((x, y), sp.diff(c["G"], y), "mpmath")
    assert all(abs(along(px, py)) < 1e-12 and abs(slope(px, py)) > 1e-6 for px, py in grid)
    for wrong in c["wrongs"]:
        assert any(abs(flow(wrong)(px, py)) > 1e-6 for px, py in grid), wrong


# صيغ الوحدة 5 برسم معطى (5.2 إلى 5.6، قرار المالك 2026-12-07): المعطيات من السؤال ومن الرسم نفسه (`graph` كما في
# `as_dict`: مضلعات المناطق المظلّلة بعيّنات حديها، والمنحنيات، والنقاط، ومحور الدوران)، فيتحقق الفحص أن الرسم يطابق
# المعطيات (حدّا كل منطقة وحداها العلوي والسفلي على تعابير السؤال، والنقاط على المنحنيات، والمحور عند قيمته)، ثم
# يحسب المطلوب بالتربيع العددي من التعابير ويقارنه بمساحة المضلع المرسوم (المساحة) أو بمجموع أقراص عيّناته (الحجم).
DRAWN_RELATIVE = 5e-3  # فرق المضلع المرسوم (240 عيّنة لكل حد) عن التكامل الدقيق
ON_CURVE = 0.02  # بعد النقطة عن المنحنى المرسوم المقبول


def region_sides(poly):
    """حدّا المنطقة المرسومة: عيّنات العلوي من اليسار، والسفلي بالترتيب نفسه."""
    half = (len(poly) - 1) // 2
    return poly[:half], poly[half : 2 * half][::-1]


def polygon_area(poly):
    return abs(sum(xa * yb - xb * ya for (xa, ya), (xb, yb) in itertools.pairwise(poly))) / 2


def curves_at(graph, px, py):
    """عدد المنحنيات المرسومة التي تمر بالنقطة."""
    return sum(abs(v - py) < ON_CURVE for v in value_at(graph, px))


def drawn_scene(c):
    """يتحقق أن الرسم يطابق معطيات check، ويعيد (مجموع المساحات، مجموع الأحجام) محسوبتين من التعابير بالتربيع العددي."""
    graph, axis = c["graph"], c["axis"]
    assert len(graph["regions"]) == len(c["regions"])
    assert [(a[0], a[1]) for a in graph.get("axes", [])] == ([(axis[0], float(axis[1]))] if axis else [])
    area = volume = mpmath.mpf(0)
    for poly, (top, bottom, lo, hi) in zip(graph["regions"], c["regions"], strict=True):
        tops, bottoms = region_sides(poly)
        assert tops[0][0] == pytest.approx(float(lo)) and tops[-1][0] == pytest.approx(float(hi))
        ft, fb = mp_fn(sp.sympify(top)), mp_fn(sp.sympify(bottom))
        for (px, py), (qx, qy) in zip(tops, bottoms, strict=True):
            assert px == qx
            # الجذر شديد الميل قرب الصفر، فالفاصلة المقرّبة لأربع منازل تُزيح القيمة قليلًا
            assert py == pytest.approx(float(mpmath.re(ft(px))), abs=5e-3)
            assert qy == pytest.approx(float(mpmath.re(fb(px))), abs=5e-3)
        part = integral(lambda v, ft=ft, fb=fb: ft(v) - fb(v), lo, hi)
        assert part > 0
        assert polygon_area(poly) == pytest.approx(float(part), rel=DRAWN_RELATIVE, abs=2e-3)
        area += part
        if axis:
            level = float(axis[1])
            discs = [
                math.pi * abs((ty - level) ** 2 - (by - level) ** 2)
                for (_, ty), (_, by) in zip(tops, bottoms, strict=True)
            ]
            sampled = sum(
                (a + b) / 2 * (tops[i + 1][0] - tops[i][0])
                for i, (a, b) in enumerate(itertools.pairwise(discs))
            )
            exact = mpmath.pi * integral(
                lambda v, ft=ft, fb=fb: abs((ft(v) - level) ** 2 - (fb(v) - level) ** 2), lo, hi
            )
            assert sampled == pytest.approx(float(exact), rel=DRAWN_RELATIVE)
            volume += exact
    for expr, lo, hi in c["curves"]:
        f, seen = mp_fn(sp.sympify(expr)), 0
        for i in range(1, 9):
            px = float(lo) + (float(hi) - float(lo)) * i / 9
            want = float(mpmath.re(f(px)))
            seen += any(abs(v - want) < ON_CURVE for v in value_at(graph, px))
        assert seen >= 6, (expr, seen)
    shown = {(round(px, 6), round(py, 6)) for px, py, _ in graph["dots"]}
    assert shown == {(round(float(px), 6), round(float(py), 6)) for px, py in c["dots"]}
    for px, py in c["dots"]:
        assert py == 0 or curves_at(graph, float(px), float(py)) >= 1, (px, py)
    return area, volume


def assert_drawn_area(c):
    area, _ = drawn_scene(c)
    assert_numeric(area, c)
    return area


def adjoining(c):
    """مناطق متجاورة: نهاية كل منطقة بداية التالية."""
    assert all(a[3] == b[2] for a, b in itertools.pairwise(c["regions"]))


def assert_drawn_semicircle(c):
    """المظلّل تحت نصف دائرة مركزها ونصف قطرها المعلومان: عيّنات الحد العلوي على الدائرة، والمساحة جزء من مساحتها."""
    area = assert_drawn_area(c)
    (_, bottom, lo, hi), center, radius = c["regions"][0], c["center"], c["radius"]
    assert bottom == 0 and (hi - lo) in (radius, 2 * radius) and center in (lo, hi, lo + radius)
    assert all(
        abs((px - center) ** 2 + py**2 - radius**2) < 2e-3
        for px, py in region_sides(c["graph"]["regions"][0])[0]
    )
    assert abs(area / (math.pi * radius**2) - (0.5 if hi - lo == 2 * radius else 0.25)) < 1e-9


def assert_drawn_parabola_area(c):
    """منطقة فوق المحور السيني: الحد السفلي المحور، والحدّان نقطتان على المحور في الرسم."""
    assert_drawn_area(c)
    ((top, bottom, lo, hi),) = c["regions"]
    assert bottom == 0 and {px for px, _ in c["dots"]} == {lo, hi}
    assert all(py >= 0 for _, py in region_sides(c["graph"]["regions"][0])[0])


def assert_drawn_below_axis(c):
    """منطقة كلها تحت المحور: حدّها العلوي المحور والتكامل سالب، فالمساحة قيمته المطلقة. النقطتان المعلَّمتان حافتا
    التظليل على المحور، فمن يكامل بينهما يكامل على المنطقة نفسها."""
    area = assert_drawn_area(c)
    ((top, bottom, lo, hi),) = c["regions"]
    signed = integral(mp_fn(bottom), lo, hi)
    assert top == 0 and signed < 0 and abs(signed + area) < 1e-9
    assert sorted(tuple(d) for d in c["dots"]) == [(lo, 0), (hi, 0)]


def assert_drawn_crossing_axis(c):
    """المنحنى يقطع المحور عند النقطة المرسومة داخل الفترة: منطقتان متجاورتان على جانبيها، والمساحة تكامل المطلق.
    النقاط المعلَّمة على المحور حافتا التظليل وصفر المنحنى بينهما."""
    area = assert_drawn_area(c)
    adjoining(c)
    ((curve, lo, hi),) = c["curves"]
    f = mp_fn(curve)
    (left, ly), (zx, zy), (right, ry) = sorted(tuple(d) for d in c["dots"])
    assert (left, right) == (lo, hi) and ly == zy == ry == 0
    assert abs(f(zx)) < 1e-9 and c["regions"][0][3] == zx
    assert lo < zx < hi
    assert abs(area - absolute_area(f, lo, hi)) < 1e-9


def assert_drawn_two_functions(c):
    """منحنى ثم مستقيم يلتقيان عند نقطة الرسم: منطقتان متجاورتان تحت كل منهما حتى المحور السيني."""
    assert_drawn_area(c)
    adjoining(c)
    ((px, py),) = c["dots"]
    assert curves_at(c["graph"], float(px), float(py)) == 2
    assert [r[1] for r in c["regions"]] == [0, 0] and c["regions"][0][3] == px
    assert c["regions"][1][0] == c["curves"][1][0]


def assert_drawn_separate_curves(c):
    """منحنيان مرسومان لا يتقاطعان على الفترة المظلّلة: الفرق موجب فيها كلها، وحدّاها نقطتان على المحور."""
    assert_drawn_area(c)
    ((top, bottom, lo, hi),) = c["regions"]
    gap = mp_fn(sp.sympify(top) - sp.sympify(bottom))
    assert min(gap(mpv(lo) + (mpv(hi) - mpv(lo)) * i / 40) for i in range(41)) > 0
    assert {px for px, _ in c["dots"]} == {lo, hi}


def assert_drawn_enclosed(c):
    """منحنيان يتقاطعان في نقطتين مرسومتين: حدّا المنطقة فاصلتاهما، والأعلى بينهما العلوي."""
    assert_drawn_area(c)
    ((top, bottom, lo, hi),) = c["regions"]
    assert {px for px, _ in c["dots"]} == {lo, hi}
    assert all(curves_at(c["graph"], float(px), float(py)) == 2 for px, py in c["dots"])
    gap = mp_fn(sp.sympify(top) - sp.sympify(bottom))
    assert gap(mpv(lo)) == 0 and gap(mpv(hi)) == 0 and gap(mpv(lo + hi) / 2) > 0


def assert_drawn_switching(c):
    """منحنيان يتبادلان موقعيهما عند نقطة تقاطع مرسومة: منطقتان متجاورتان حدّهما العلوي مختلف على جانبيها."""
    assert_drawn_area(c)
    adjoining(c)
    ((px, py),) = c["dots"]
    assert curves_at(c["graph"], float(px), float(py)) == 2 and c["regions"][0][3] == px
    assert c["regions"][0][0] != c["regions"][1][0]


def drawn_composite_shape(c):
    """منطقة تحت منحنى ثم بينه وبين مستقيم يقطع المحور عند النقطة الأولى ويلتقي المنحنى عند الثانية."""
    area = assert_drawn_area(c)
    adjoining(c)
    (zx, zy), (mx, my) = sorted(c["dots"], key=lambda d: d[1])
    curve, line = c["curves"][0][0], c["curves"][1][0]
    assert zy == 0 and abs(mp_fn(sp.sympify(line))(zx)) < 1e-9
    assert curves_at(c["graph"], float(mx), float(my)) == 2
    assert c["regions"][0][3] == zx
    assert sp.sympify(c["regions"][0][0]) == sp.sympify(curve)
    return area, zx, mx, my


def assert_drawn_composite(c):
    assert_numeric(drawn_composite_shape(c)[0], c)


def assert_drawn_chord_triangle(c):
    """المساحة تحت المنحنى بعد حدّي الرسم ناقص مثلث قائم رأساه النقطتان المرسومتان وزاويته القائمة على المحور السيني."""
    area, zx, mx, my = drawn_composite_shape(c)
    under = integral(mp_fn(sp.sympify(c["curves"][0][0])), *sorted((0, mx)))
    triangle = abs(mx - zx) * my / 2
    assert abs(under - triangle - area) < 1e-9
    assert_numeric(under - triangle, c)


def assert_drawn_volume(c):
    """دوران المنطقة المظلّلة حول محور الدوران المرسوم: حجم مجموع الأقراص من التعابير."""
    area, volume = drawn_scene(c)
    assert c["axis"] == ("y", 0) and volume > 0
    assert_numeric(volume, c)
    return volume


def assert_drawn_volume_root(c):
    assert_drawn_volume(c)
    assert all(py >= 0 for _, py in region_sides(c["graph"]["regions"][0])[0])


def assert_drawn_volume_line(c):
    assert_drawn_volume(c)
    ((top, bottom, lo, hi),) = c["regions"]
    assert bottom == 0 and {px for px, _ in c["dots"]} == {lo, hi}
    assert min(mp_fn(sp.sympify(top))(v) for v in (mpv(lo), mpv(hi))) > 0


def assert_drawn_volume_parabola(c):
    """الحدّان مقطعا القطع السينيان المرسومان، والمنطقة بين القطع والمحور فوقه أو تحته."""
    assert_drawn_volume(c)
    ((top, bottom, lo, hi),) = c["regions"]
    f = mp_fn(sp.sympify(c["curves"][0][0]))
    assert {px for px, _ in c["dots"]} == {lo, hi} and abs(f(lo)) < 1e-9 and abs(f(hi)) < 1e-9


def assert_drawn_cone(c):
    """رأسا المثلث المرسومان على خط التماس: الارتفاع والنصف قطر من النقطتين، والحجم $\\frac13\\pi r^2h$ يساوي حجم
    الأقراص المحسوب من الرسم (لا قيمة المولّد)."""
    volume = assert_drawn_volume(c)
    (hx, _), (_, radius) = c["dots"][0], c["dots"][1]
    assert c["dots"][0][0] == c["dots"][1][0] and c["dots"][0][1] == 0
    assert abs(mpmath.pi * radius**2 * hx / 3 - volume) < 1e-9


def assert_drawn_rates_meet(c):
    """المعدلان المرسومان يلتقيان عند النقطة المعيّنة: حد المنطقة، والإيراد فوق الكلفة قبلها، والصافي تكامل الفرق."""
    assert_drawn_area(c)
    ((more, less, lo, hi),) = c["regions"]
    ((px, py),) = c["dots"]
    assert lo == 0 and hi == px and curves_at(c["graph"], float(px), float(py)) == 2
    gap = mp_fn(sp.sympify(more) - sp.sympify(less))
    assert abs(gap(mpv(px))) < 1e-9 and all(gap(mpv(px) * i / 10) > 0 for i in range(10))


def assert_drawn_limited_growth(c):
    """الحد الأقصى والقيمة الابتدائية يُقرآن من الرسم (المستقيم الأفقي المتقطع ونقطة المحور الصادي) ويحققان المعادلة
    $y'=k(M-y)$: الجواب حل، والمنحنى المرسوم هو الحل، وكل مشتتّ ليس حلًّا لها."""
    graph = c["graph"]
    ((x0, y0, _),) = graph["dots"]
    (line,) = graph["lines"]
    top = line[0][1]
    assert x0 == 0 and line[0][1] == line[1][1] and (top, y0) == (c["M"], c["y0"]) and y0 < top
    read = {"rhs": c["k"] * (top - y), "x0": 0, "y0": y0}
    assert solves(read, c["y"])
    for wrong in c["wrongs"]:
        assert not solves(read, wrong), wrong
    solution = mp_fn(c["y"])
    for px in (0.5, 1.5, 3, 4.5, 6, 7.5):
        assert any(abs(v - float(solution(px))) < ON_CURVE for v in value_at(graph, px))
    assert abs(graph["curves"][0][-1][1] - top) < top * 0.35
    assert len(graph["axes"] if "axes" in graph else []) == 0


# الوحدة 6 من الثاني عشر ف2 (المتجهات): المعطيات كما كُتبت في السؤال، والحساب هنا بطريق غير طريق المولّد: الزاوية من
# atan2 (والمولّد بمعكوس جيب التمام أو الظل وربع المتجه)، والمركبتان من المقدار والزاوية بـ cmath.rect، والضرب القياسي
# بمتطابقة الاستقطاب، والاتجاه الجغرافي «زاوية من محور نحو آخر» بمتجهي وحدة المحورين (والمولّد بزاوية الاتجاه مع الشرق)،
# ومتجه الوحدة والمتجه بمقدار معلوم والمتجه العمودي بخواصها لا بقسمة. القيمة المقرَّبة تُقبل بنصف وحدة من منزلتها،
# وكل مشتتّ يبعد عن القيمة المحسوبة نصف وحدة على الأقل (والمضبوط بـ 1e-6).
AXIS_UNITS = {"north": (0, 1), "east": (1, 0), "south": (0, -1), "west": (-1, 0)}


def fv(value):
    return float(sp.N(value, 30))


def floats(values):
    return tuple(fv(p) for p in values)


def leg_vector(speed, start, toward, angle):
    """«angle درجة من start نحو toward»: جيب تمام الزاوية على المحور الأول وجيبها على الثاني."""
    turn = math.radians(angle)
    return tuple(
        speed * (math.cos(turn) * p + math.sin(turn) * q)
        for p, q in zip(AXIS_UNITS[start], AXIS_UNITS[toward], strict=True)
    )


def resolved(c):
    """المتجه الذي يسأل عنه السؤال: معطى، أو تركيب خطي من معطيات، أو مجموع سرعات باتجاهاتها الجغرافية."""
    if "terms" in c:
        size = len(c["terms"][0][1])
        return tuple(sum(k * fv(u[i]) for k, u in c["terms"]) for i in range(size))
    if "legs" in c:
        return tuple(map(sum, zip(*(leg_vector(*leg) for leg in c["legs"]), strict=True)))
    return floats(c["vector"])


def vector_tolerances(c):
    """(قبول الجواب، أدنى بعد للمشتتّ): مضبوط، أو نصف وحدة من منزلة التقريب."""
    if c["digits"] is None:
        return 1e-9, 1e-6
    half = 0.5 * 10 ** -c["digits"]
    return half + 1e-9, half - 1e-9


def as_floats(value):
    return floats(value) if isinstance(value, list) else (fv(value),)


def assert_vector_value(got, c):
    """الجواب يطابق المحسوب (عددًا أو مركبات)، وكل مشتتّ يبعد عنه؛ والمشتتّ متجهًا لجواب عددي يخالفه بنوعه."""
    accept, apart = vector_tolerances(c)
    got = got if isinstance(got, tuple) else (got,)
    value = as_floats(c["value"])
    assert len(value) == len(got), (got, c["value"])
    assert max(abs(g - v) for g, v in zip(got, value, strict=True)) <= accept, (got, c["value"])
    for wrong in c["wrongs"]:
        found = as_floats(wrong)
        assert len(found) != len(got) or max(abs(g - w) for g, w in zip(got, found, strict=True)) >= apart, (
            wrong
        )


def cross_size(u, v):
    if len(u) == 2:
        return abs(u[0] * v[1] - u[1] * v[0])
    return math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def assert_vector(c):
    """جواب متجه أو نقطة: المركبات من المعطيات، أو خاصية يحققها الجواب وحده (الوحدة والمقدار المعلوم والتعامد)."""
    if c["op"] in ("unit", "with_magnitude", "perpendicular"):
        base = floats(c["vector"])
        size = c.get("size", 1)

        def holds(w):
            w = as_floats(w)
            product = sum(a * b for a, b in zip(w, base, strict=True))
            if c["op"] == "perpendicular":
                return abs(product) < 1e-9
            # المقدار |size| والضرب القياسي size·|base|: موازٍ للأصل باتجاهه (أو بعكسه للسالب)
            return abs(math.hypot(*w) - abs(size)) < 1e-9 and abs(product - size * math.hypot(*base)) < 1e-9

        assert holds(c["value"]), c["value"]
        for wrong in c["wrongs"]:
            assert not holds(wrong), wrong
        return
    if c["op"] == "segment":
        got = tuple(b - a for a, b in zip(floats(c["start"]), floats(c["end"]), strict=True))
    elif c["op"] == "endpoint":  # القطعة من C إلى الجواب تكافئ القطعة من A إلى B
        got = tuple(
            s + (b - a) for a, b, s in zip(floats(c["A"]), floats(c["B"]), floats(c["C"]), strict=True)
        )
    elif c["op"] == "parallelogram":  # الانتقال من طرف u المرسوم من P إلى الرأس المقابل هو v
        tip = tuple(p + a for p, a in zip(floats(c["P"]), floats(c["u"]), strict=True))
        got = tuple(t + b for t, b in zip(tip, floats(c["v"]), strict=True))
    elif c["op"] == "polar":
        point = cmath.rect(c["r"], math.radians(c["angle"]))
        got = (point.real, point.imag)
    else:  # combination و heading
        got = resolved(c)
    assert_vector_value(got, c)


def assert_vector_scalar(c):
    """جواب عددي: مقدار أو زاوية أو ضرب قياسي أو مسافة، أو قيمة مجهول تجعل المتجهين متعامدين."""
    op = c["op"]
    if op == "perpendicular_k":
        k = sp.Symbol("k")

        def residual(value):
            return sum(sp.sympify(a).subs(k, value) * b for a, b in zip(c["u"], c["v"], strict=True))

        assert residual(c["value"]) == 0, c["value"]
        for wrong in c["wrongs"]:
            assert residual(wrong) != 0, wrong
        return
    if op == "distance":
        got = math.dist(floats(c["start"]), floats(c["end"]))
    elif op == "magnitude":
        got = math.hypot(*resolved(c))
    elif op == "direction":
        v = resolved(c)
        got = math.degrees(math.atan2(v[1], v[0])) % 360
    elif op == "dot":
        u, v = floats(c["u"]), floats(c["v"])
        total = math.hypot(*(a + b for a, b in zip(u, v, strict=True)))
        gap = math.hypot(*(a - b for a, b in zip(u, v, strict=True)))
        got = (total**2 - gap**2) / 4
    elif op == "angle":
        u, v = floats(c["u"]), floats(c["v"])
        got = math.degrees(math.atan2(cross_size(u, v), sum(a * b for a, b in zip(u, v, strict=True))))
    elif op == "axis_angle":
        v, axis = resolved(c), c["axis"]
        got = math.degrees(math.atan2(math.hypot(*(p for i, p in enumerate(v) if i != axis)), v[axis]))
    elif op == "heading_component":
        east, north = resolved(c)
        got = c["hours"] * {"north": north, "east": east, "west": -east}[c["axis"]]
    elif op == "third_angle":  # متجه وحدة بجيبي تمام الزاويتين المعطاتين والثالث بإشارته، وزاويته مع محور z
        ca, cb = math.cos(math.radians(c["alpha"])), math.cos(math.radians(c["beta"]))
        cz = c["sense"] * math.sqrt(1 - ca**2 - cb**2)
        got = math.degrees(math.atan2(math.hypot(ca, cb), cz))
    assert_vector_value(got, c)


# الوحدة 7 من الثاني عشر ف2 (الأعداد المركبة): المعطيات كما كُتبت في السؤال، والحساب هنا بحساب Python المركّب و`cmath`
# لا بطريق المولّد (التوزيع وإبدال $i^2$ والضرب في المرافق ونظرية ديموافر وقاعدة الجذور): الحلول والمجاهيل بالتعويض، والجذور
# بأن قوتها تعطي العدد وبشرط موضعها، والصورة القطبية بـ `cmath.rect`. القيمة المقرَّبة تُقبل بنصف وحدة من منزلتها، وكل مشتتّ
# يبعد عن المحسوب نصف وحدة على الأقل (والمضبوط بـ 1e-6)، أو لا يحقق المعادلة أو الشرط.
def cnum(pair):
    return complex(fv(pair[0]), fv(pair[1]))


def polar_number(r, angle, unit):
    return cmath.rect(fv(r), math.radians(fv(angle)) if unit == "deg" else fv(angle))


def complex_answer(value, c):
    """الجواب عددًا مركبًا بصورته: number وpoint جزءان، وpolar مقياس وسعة بوحدة السؤال."""
    if c["form"] == "polar":
        return polar_number(value[0], value[1], c["unit"])
    return cnum(value)


def given_number(c, key):
    """عدد معطى في السؤال: جزءان، أو {r, angle} بالصورة القطبية بوحدة السؤال."""
    value = c[key]
    if isinstance(value, dict):
        return polar_number(value["r"], value["angle"], c["unit"])
    return cnum(value)


def complex_expected(c):
    op = c["op"]
    if op == "sqrt":
        return cmath.sqrt(-c["n"])
    if op == "root_product":
        return cmath.sqrt(-c["a"]) * cmath.sqrt(-c["b"])
    if op in ("add", "sub", "mul", "div"):
        u, v = given_number(c, "z1"), given_number(c, "z2")
        return {"add": u + v, "sub": u - v, "mul": u * v, "div": u / v}[op]
    if op == "power":
        return given_number(c, "z") ** c["n"]
    if op == "conjugate":
        return given_number(c, "z").conjugate()
    if op == "identity":  # تحويل الصورة: العدد نفسه
        return given_number(c, "z")
    raise AssertionError(op)


def complex_holds(c):
    """شرط الجواب حين يُعرف بخاصيته: مجهولان يحققان التساوي، وحلول تحقق المعادلة، وجذر يحقق القوة وموضعه."""
    op = c["op"]
    if op == "equal":
        right = cnum(c["right"])

        def holds(v):
            x0, y0 = fv(v[0]), fv(v[1])
            p, q = (row[0] * x0 + row[1] * y0 + row[2] for row in (c["real"], c["imag"]))
            return abs(complex(p, q) - right) < 1e-9

        return holds
    if op == "quadratic":
        a, b, k = c["coefficients"]

        def holds(v):
            roots = [cnum(w) for w in v]
            return abs(roots[0] - roots[1]) > 1e-9 and all(abs(a * w * w + b * w + k) < 1e-9 for w in roots)

        return holds
    if (
        op == "root"
    ):  # قوة الجذر تعطي العدد، وموضعه كما يشترط السؤال (سعته بين زاويتين أو ربعه أو مرافق جذر معطى)
        base, n = given_number(c, "z"), c["n"]

        def holds(v):
            w = complex_answer(v, c)
            if abs(w**n - base) > 1e-9 * max(1.0, abs(base)):
                return False
            if "conjugate_of" in c:
                return abs(w - given_number(c, "conjugate_of").conjugate()) <= 1e-9
            if "between" in c:
                low, high = c["between"]
                return low < math.degrees(cmath.phase(w)) % 360 < high
            if "quadrant" in c:
                sx, sy = {1: (1, 1), 2: (-1, 1), 3: (-1, -1), 4: (1, -1)}[c["quadrant"]]
                return w.real * sx > 1e-9 and w.imag * sy > 1e-9
            return True

        return holds
    return None


def assert_complex(c):
    """جواب عدد مركب (أو نقطة أو صورة قطبية أو حلول أو مجهولان) من المعطيات بطريق غير طريق المولّد."""
    holds = complex_holds(c)
    if holds is not None:
        assert holds(c["value"]), c["value"]
        for wrong in c["wrongs"]:
            assert not holds(wrong), wrong
        return
    expected = complex_expected(c)
    accept, apart = vector_tolerances(c)

    def gap(value):
        got = complex_answer(value, c)
        return max(abs(got.real - expected.real), abs(got.imag - expected.imag))

    assert gap(c["value"]) <= accept, (c["value"], expected)
    for wrong in c["wrongs"]:
        assert gap(wrong) >= apart, wrong
    if c.get("principal"):  # السعة في الدورة الأولى كما يشترط السؤال
        turn = 360 if c["unit"] == "deg" else 2 * math.pi
        assert 0 <= fv(c["value"][1]) < turn, c["value"]


def assert_complex_scalar(c):
    """جواب عددي: مقياس أو مسافة بـ abs على حساب Python المركّب، أو جزء مجهول يحقق مقياسًا أو مسافة وشرط إشارته."""
    op = c["op"]
    if op in ("modulus_unknown", "distance_unknown"):

        def holds(value):
            k = fv(value)
            if op == "modulus_unknown":
                known = fv(c["known"])
                number = complex(k, known) if c["unknown"] == "real" else complex(known, k)
                return abs(abs(number) - c["modulus"]) < 1e-9 and k * c["sign"] > 0
            other = cnum(c["z2"])
            return (
                abs(abs(complex(fv(c["real"]), k) - other) - c["distance"]) < 1e-9
                and (k - other.imag) * c["sign"] > 0
            )

        assert holds(c["value"]), c["value"]
        for wrong in c["wrongs"]:
            assert not holds(wrong), wrong
        return
    if op == "modulus":
        got = abs(given_number(c, "z"))
    elif op == "product_modulus":
        got = abs(given_number(c, "z1") * given_number(c, "z2"))
    elif op == "factor_modulus":  # مقياس العامل الآخر من قسمة العددين المعطيين لا من قسمة مقياسيهما
        got = abs(given_number(c, "product") / given_number(c, "z1"))
    elif op == "distance":
        got = abs(given_number(c, "z1") - given_number(c, "z2"))
    else:
        raise AssertionError(op)
    assert_vector_value(got, c)


# صيغ رسم الوحدة 7 (المستوى المركب، قرار المالك 2026-12-07): المعطيات من الرسم نفسه (`graph` كما في `as_dict`: النقاط
# وتسمياتها والقطع وأسهمها والأقواس وزواياها والدائرة) ومن نص السؤال وحده، ثم الحساب المركّب بـ `cmath` لا بما بناه المولّد.
UNIT7_AXES = ["حقيقي", "تخيلي"]
ORDINAL_WORDS = {"الثالثة": 3, "الرابعة": 4, "الخامسة": 5, "السادسة": 6, "الثامنة": 8, "العاشرة": 10}
QUADRANT_WORDS = {"الأول": 1, "الثاني": 2, "الثالث": 3, "الرابع": 4}


def plane_of(graph, names=UNIT7_AXES):
    """نافذة مربعة مقياسها واحد على المحورين واسما المحورين `names` (المستوى المركب «حقيقي» و«تخيلي» افتراضًا، وNone
    للمستوى الإحداثي بـ x وy بلا مفتاح)."""
    x0, x1, y0, y1 = graph["window"]
    assert (x0, y0) == (-x1, -y1) and x1 == y1, graph["window"]
    assert graph.get("axis_names") == (list(names) if names else None)


def labelled(graph):
    """{التسمية: العدد} للنقاط الموسومة، إحداثياها صحيحان إن طُلب."""
    return {label: complex(px, py) for px, py, label in graph["dot_labels"]}


def whole(number):
    assert number.real == int(number.real) and number.imag == int(number.imag), number


def segments_of(graph, arrow=None, dashed=None):
    return [
        ((x0, y0), (x1, y1))
        for x0, y0, x1, y1, a, d in graph["segments"]
        if (arrow is None or a == arrow) and (dashed is None or d == dashed)
    ]


def arc_of(graph, label, vertex=(0, 0)):
    """(بداية، نهاية) قوس موسوم عند `vertex` بالدرجات بعكس عقارب الساعة."""
    arcs = [a for a in graph["angles"] if a[4] == label]
    assert len(arcs) == 1, (label, graph["angles"])
    vx, vy, start, end, _, _ = arcs[0]
    assert (vx, vy) == vertex
    return start, end


def arc_end(graph, label):
    """نهاية قوس موسوم عند الأصل بالدرجات، وبدايته المحور الحقيقي الموجب."""
    start, end = arc_of(graph, label)
    assert start == 0
    return end


def parse_standard(text):
    """العدد بالصورة القياسية $a+bi$ من نص السؤال (جزآه صحيحان)."""
    found = re.fullmatch(r"(-?\d+)([+-])(\d*)i", text)
    assert found, text
    return complex(int(found[1]), (1 if found[2] == "+" else -1) * int(found[3] or 1))


def phase_degrees(number):
    return math.degrees(cmath.phase(number)) % 360


def assert_drawn_complex_point(c):
    graph = c["graph"]
    plane_of(graph)
    shown = labelled(graph)
    assert list(shown) == ["z"] and len(graph["dots"]) == 1
    whole(shown["z"])
    assert_vector_value((shown["z"].real, shown["z"].imag), c)


def assert_drawn_complex_conjugate_options(c):
    shown = parse_standard(re.search(r"العدد \$([^$]+)\$", c["stem"])[1])
    assert cnum(c["z"]) == shown
    points = []
    for option in c["options"]:
        plane_of(option)
        assert len(option["dots"]) == 1 and list(labelled(option)) == ["A"]
        points.append(labelled(option)["A"])
    assert points[0] == shown.conjugate()
    assert all(p != shown.conjugate() for p in points[1:])
    assert len(set(points)) == len(points)
    assert cnum(c["value"]) == shown.conjugate()


def assert_drawn_complex_modulus(c):
    graph = c["graph"]
    plane_of(graph)
    shown = labelled(graph)["z"]
    assert list(labelled(graph)) == ["z"]
    assert segments_of(graph) == [((0, 0), (shown.real, shown.imag))] and not segments_of(graph, arrow=True)
    assert_vector_value(abs(shown), c)


def assert_parallelogram_drawing(graph, names, base=None, axes=UNIT7_AXES):
    """ضلعان بسهمين من نقطة البداية (الأصل، أو الموسومة `base`) ومتقطعان يكملان متوازي الأضلاع والقطر سهم؛ تُعاد
    الرؤوس الثلاثة موسومةً بأسمائها."""
    plane_of(graph, axes)
    shown = labelled(graph)
    first, second, vertex = (shown[name] for name in names)
    assert sorted(shown) == sorted([*names, *([base] if base else [])])
    start = shown[base] if base else 0j
    assert ((first - start) * (second - start).conjugate()).imag != 0  # الضلعان ليسا على استقامة واحدة
    assert vertex == first + second - start
    point = lambda number: (number.real, number.imag)  # noqa: E731
    assert sorted(segments_of(graph, arrow=True)) == sorted(
        [(point(start), point(first)), (point(start), point(second)), (point(start), point(vertex))]
    )
    sides = {frozenset(s) for s in segments_of(graph, dashed=True)}
    assert sides == {frozenset((point(first), point(vertex))), frozenset((point(second), point(vertex)))}
    return first, second, vertex


def assert_drawn_complex_parallelogram_sum(c):
    first, second, _ = assert_parallelogram_drawing(c["graph"], ("z₁", "z₂", "z₁+z₂"))
    total = first + second
    assert_vector_value((total.real, total.imag), c)


def assert_drawn_complex_parallelogram_difference(c):
    z1, minus_z2, _ = assert_parallelogram_drawing(c["graph"], ("z₁", "−z₂", "z₁−z₂"))
    gap = z1 - (-minus_z2)  # الرأس الثاني المرسوم هو $-z_2$
    assert_vector_value((gap.real, gap.imag), c)


def assert_drawn_complex_distance(c):
    graph = c["graph"]
    plane_of(graph)
    shown = labelled(graph)
    assert sorted(shown) == ["z₁", "z₂"]
    ends = {frozenset(s) for s in segments_of(graph)}
    assert ends == {frozenset(((shown["z₁"].real, shown["z₁"].imag), (shown["z₂"].real, shown["z₂"].imag)))}
    assert not segments_of(graph, arrow=True) and not segments_of(graph, dashed=True)
    assert_vector_value(abs(shown["z₁"] - shown["z₂"]), c)


def assert_polar_value(c, expected):
    """الصورة القطبية (مقياس، سعة بالراديان في الدورة الأولى) تعطي العدد المحسوب، وكل مشتتّ يعطي غيره."""
    r, theta = (fv(v) for v in c["value"])
    assert abs(cmath.rect(r, theta) - expected) < 1e-9, (c["value"], expected)
    assert 0 <= theta < 2 * math.pi
    for wrong in c["wrongs"]:
        assert abs(cmath.rect(fv(wrong[0]), fv(wrong[1])) - expected) >= 1e-6, wrong


def assert_drawn_complex_polar(c):
    graph = c["graph"]
    plane_of(graph)
    shown = labelled(graph)["z"]
    assert list(labelled(graph)) == ["z"] and shown != 0
    whole(shown)
    assert segments_of(graph) == [((0, 0), (shown.real, shown.imag))]
    assert arc_end(graph, "θ") == pytest.approx(phase_degrees(shown), abs=1e-6)  # القوس سعة النقطة نفسها
    assert_polar_value(c, shown)


def assert_drawn_complex_product(c):
    graph = c["graph"]
    plane_of(graph)
    shown = labelled(graph)
    assert sorted(shown) == ["z₁", "z₂"]
    for name, arc in (("z₁", "θ₁"), ("z₂", "θ₂")):
        whole(shown[name])
        assert arc_end(graph, arc) == pytest.approx(phase_degrees(shown[name]), abs=1e-6)
    assert sorted(segments_of(graph)) == sorted(
        ((0, 0), (shown[n].real, shown[n].imag)) for n in ("z₁", "z₂")
    )
    assert_polar_value(c, shown["z₁"] * shown["z₂"])


def assert_drawn_complex_power(c):
    graph = c["graph"]
    plane_of(graph)
    shown = labelled(graph)["z"]
    assert list(labelled(graph)) == ["z"]
    whole(shown)
    assert segments_of(graph) == [((0, 0), (shown.real, shown.imag))]
    assert arc_end(graph, f"{round(phase_degrees(shown))}°") == pytest.approx(phase_degrees(shown), abs=1e-6)
    n = int(re.search(r"z\^\{(\d+)\}", c["stem"])[1])
    assert c["n"] == n
    got = shown**n
    assert_vector_value((got.real, got.imag), c)


def circle_dots(graph, radius):
    """نقاط الجذور: كلها على دائرة مرسومة مركزها الأصل ونصف قطرها `radius` (العيّنات مقرَّبة لأربع منازل)."""
    assert len(graph["curves"]) == 1
    ring = graph["curves"][0]
    assert ring[0] == ring[-1]
    assert all(abs(math.hypot(px, py) - radius) < 1e-3 for px, py in ring)
    return [complex(px, py) for px, py, _ in graph["dots"]]


def assert_drawn_complex_negative_root(c):
    graph = c["graph"]
    plane_of(graph)
    big = int(re.search(r"العدد \$-(\d+)\$", c["stem"])[1])
    n = ORDINAL_WORDS[re.search(r"من الرتبة (\S+)،", c["stem"])[1]]
    quarter = QUADRANT_WORDS[re.search(r"في الربع (\S+):", c["stem"])[1]]
    given = int(re.search(r"\\theta=(\d+)\^\\circ", c["stem"])[1])  # السعة المكتوبة في السؤال
    assert c["quadrant"] == quarter
    radius = round(big ** (1 / n))
    assert radius**n == big  # نصف قطر الدائرة مقياس الجذر، وهو مقروء
    roots = circle_dots(graph, radius)
    assert len(roots) == n
    assert all(abs(w**n + big) < 1e-9 * big for w in roots)  # كل نقطة جذر للعدد السالب
    assert sorted(round(phase_degrees(w), 6) for w in roots) == pytest.approx(
        sorted((180 + 360 * k) / n % 360 for k in range(n))
    )
    root = labelled(graph)["w"]
    assert list(labelled(graph)) == ["w"]
    signs = {1: (1, 1), 2: (-1, 1), 3: (-1, -1), 4: (1, -1)}[quarter]

    def inside(w):  # داخل الربع لا على محوره (الجذر على محور يقارب صفرًا بخطأ الفاصلة)
        return w.real * signs[0] > 1e-9 and w.imag * signs[1] > 1e-9

    assert inside(root)  # الجذر الموسوم في الربع الذي يذكره السؤال
    assert sum(1 for w in roots if inside(w)) == 1  # وهو الوحيد فيه
    degrees = arc_end(graph, "θ")
    assert degrees == pytest.approx(phase_degrees(root), abs=1e-6) == pytest.approx(given, abs=1e-6)
    assert segments_of(graph) == [((0, 0), (root.real, root.imag))]
    expected = cmath.rect(radius, math.radians(degrees))  # الجذر من سعة قوسه ونصف قطر دائرته
    assert_vector_value((expected.real, expected.imag), c)


def assert_drawn_complex_unity_options(c):
    n = int(re.search(r"z\^\{(\d+)\}", c["stem"])[1])

    def holds(option):
        plane_of(option)
        points = circle_dots(option, 1) if option["curves"][0][0][0] == 1 else None
        if points is None:  # دائرة بنصف قطر آخر
            return False
        return (
            len(points) == n
            and len({(round(p.real, 6), round(p.imag, 6)) for p in points}) == n
            and all(abs(p**n - 1) < 5e-3 for p in points)
        )

    assert c["n"] == n
    assert holds(c["options"][0])
    assert not any(holds(option) for option in c["options"][1:])
    assert len({tuple(map(tuple, o["dots"])) for o in c["options"]}) == len(c["options"])


# صيغ رسم الوحدة 6 (المتجهات في المستوى، قرار المالك 2026-12-07): المعطيات من الرسم نفسه (الأسهم وأطرافها والقطع المتقطعة
# والأقواس وزواياها والتسميات) ومن نص السؤال وحده، ثم الحساب بطريق غير طريق المولّد: الزاوية من atan2 (`cmath.phase`)،
# والمركبتان من المقدار والزاوية بـ `cmath.rect`، والاتجاه الجغرافي بمتجهي وحدة محوريه (`leg_vector`)، ورؤوس متوازي الأضلاع
# مجموعًا أو فرقًا من الرسم.
GEOGRAPHIC_AXES = ("شرق", "شمال")


def tip_of_label(graph, label):
    shown = labelled(graph)
    assert label in shown, (label, shown)
    return shown[label]


def point_of(number):
    return (number.real, number.imag)


def assert_arrows_from_origin(graph, labels):
    """لكل تسمية سهم من الأصل إلى نقطتها بلا سهم آخر، وأطرافها كلها نقاط موسومة."""
    shown = labelled(graph)
    assert sorted(shown) == sorted(labels)
    assert sorted(segments_of(graph, arrow=True)) == sorted((((0, 0), point_of(shown[n]))) for n in labels)
    return shown


def coefficient(text):
    return {"": 1, "+": 1, "-": -1}.get(text) or int(text)


def parse_combination(text):
    """$p\\mathbf{u}+q\\mathbf{v}$ من نص السؤال: (p، q)."""
    found = re.fullmatch(r"(-?\d*)\\mathbf\{u\}([+-]\d*)\\mathbf\{v\}", text)
    assert found, text
    return coefficient(found[1]), coefficient(found[2])


def parse_operand(stem, name):
    """$\\mathbf{u}=\\langle a, b\\rangle$ من نص السؤال."""
    found = re.search(rf"\\mathbf\{{{name}\}}=\\langle (-?\d+), (-?\d+)\\rangle", stem)
    assert found, (name, stem)
    return int(found[1]), int(found[2])


def assert_drawn_vector_segment(c):
    graph = c["graph"]
    plane_of(graph, None)
    shown = labelled(graph)
    assert sorted(shown) == ["A", "B"]
    whole(shown["A"])
    whole(shown["B"])
    assert (
        segments_of(graph) == [(point_of(shown["A"]), point_of(shown["B"]))] == segments_of(graph, arrow=True)
    )
    got = shown["B"] - shown["A"]
    assert_vector_value(point_of(got), c)


def assert_drawn_vector_equivalent(c):
    graph = c["graph"]
    plane_of(graph, None)
    shown = labelled(graph)
    assert sorted(shown) == ["A", "B", "C"]
    for point in shown.values():
        whole(point)
    assert (
        segments_of(graph) == [(point_of(shown["A"]), point_of(shown["B"]))] == segments_of(graph, arrow=True)
    )
    got = shown["C"] + (shown["B"] - shown["A"])  # القطعة من C إلى D تكافئ القطعة من A إلى B
    assert_vector_value(point_of(got), c)


def assert_drawn_vector_polar(c):
    graph = c["graph"]
    plane_of(graph, None)
    ((label, tip),) = labelled(graph).items()
    r = int(re.fullmatch(r"v=(\d+)", label)[1])  # المقدار في تسمية الطرف
    assert segments_of(graph, arrow=True) == [((0, 0), point_of(tip))]
    (arc,) = graph["angles"]
    assert (arc[0], arc[1], arc[2]) == (0, 0, 0)  # القوس من المحور السيني الموجب
    theta = int(re.fullmatch(r"(\d+)°", arc[4])[1])
    assert arc[3] == theta and 90 < theta < 180  # الزاوية منفرجة وقوسها قياسها
    expected = cmath.rect(r, math.radians(theta))
    assert abs(tip - expected) < 2e-4, (tip, expected)  # الطرف يطابق المقدار والزاوية المكتوبين
    sides = {frozenset(s) for s in segments_of(graph, dashed=True)}
    assert sides == {  # المركبتان قطعتان متقطعتان: إسقاطا السهم على المحورين
        frozenset((point_of(tip), (tip.real, 0.0))),
        frozenset((point_of(tip), (0.0, tip.imag))),
    }
    assert_vector_value(point_of(expected), c)


def assert_drawn_vector_heading(c):
    graph = c["graph"]
    plane_of(graph, GEOGRAPHIC_AXES)
    tip = tip_of_label(graph, "v")
    assert list(labelled(graph)) == ["v"] and segments_of(graph, arrow=True) == [((0, 0), point_of(tip))]
    speed = int(re.search(r"سرعتها \$(\d+)\$ كم/س", c["stem"])[1])
    unit = int(re.search(r"وحدة الشبكة \$(\d+)\$ كم/س", c["stem"])[1])
    (arc,) = graph["angles"]
    angle = int(re.fullmatch(r"(\d+)°", arc[4])[1])
    assert (arc[0], arc[1]) == (0, 0) and arc[3] - arc[2] == angle
    toward = {arc[3]: "east", arc[2]: "west"}[90]  # القوس بين الشمال والسهم: السهم قبله شرق الشمال وبعده غربه
    expected = leg_vector(speed, "north", toward, angle)
    assert tip.real * unit == pytest.approx(expected[0], abs=0.01)
    assert tip.imag * unit == pytest.approx(expected[1], abs=0.01)
    assert_vector_value(expected, c)


def assert_drawn_vector_direction(c):
    graph = c["graph"]
    plane_of(graph, None)
    tip = tip_of_label(graph, "v")
    assert list(labelled(graph)) == ["v"]
    whole(tip)
    assert segments_of(graph, arrow=True) == [((0, 0), point_of(tip))] and tip.imag < 0 and tip.real != 0
    assert_vector_value(phase_degrees(tip), c)


def assert_drawn_vector_combination(c):
    graph = c["graph"]
    plane_of(graph, None)
    shown = assert_arrows_from_origin(graph, ["u", "v"])
    for tip in shown.values():
        whole(tip)
    p, q = parse_combination(re.search(r"ما \$(.+?)\$؟", c["stem"])[1])
    got = p * shown["u"] + q * shown["v"]
    assert_vector_value(point_of(got), c)


def assert_drawn_vector_combination_options(c):
    stem = c["stem"]
    p, q = parse_combination(re.search(r"يمثل \$(.+?)\$ بسهم", stem)[1])
    (ux, uy), (vx, vy) = parse_operand(stem, "u"), parse_operand(stem, "v")
    want = (p * ux + q * vx, p * uy + q * vy)
    tips = []
    for option in c["options"]:
        plane_of(option, None)
        tip = assert_arrows_from_origin(option, ["w"])["w"]
        tips.append(point_of(tip))
    assert tips[0] == want
    assert all(tip != want for tip in tips[1:]) and len(set(tips)) == len(tips)
    assert_vector_value(want, c)


def assert_drawn_vector_parallelogram(c):
    first, second, vertex = assert_parallelogram_drawing(c["graph"], ("u", "v", "Q"), base="P", axes=None)
    for point in labelled(c["graph"]).values():
        whole(point)
    assert_vector_value(point_of(vertex), c)  # الرأس المقابل لـ P طرف المجموع، مقروء من الرسم


def assert_drawn_vector_boat(c):
    graph = c["graph"]
    plane_of(graph, GEOGRAPHIC_AXES)
    stem = c["stem"]
    speeds = {
        n: int(v)
        for n, v in zip("bc", re.search(r"وسرعتاهما \$(\d+)\$ و\$(\d+)\$ كم/س", stem).groups(), strict=True)
    }
    assert re.search(r"ووحدة الشبكة \$1\$ كم/س", stem), stem  # طول السهم سرعته بالكيلومتر لكل ساعة
    shown = assert_arrows_from_origin(graph, ["b", "c", "b+c"])
    headings = {}
    for vx, vy, start, end, label, _ in graph["angles"]:
        name, degrees_ = re.fullmatch(r"([bc])=(\d+)°", label).groups()
        assert (vx, vy) == (0, 0) and (end - start) % 360 == int(degrees_)
        axis, heading = sorted((start % 360, end % 360), key=lambda a: a % 90 != 0)  # المحور ثم اتجاه السهم
        assert axis % 90 == 0 and heading % 90 != 0
        assert axis == 90 if name == "b" else axis in (0, 180)  # القارب من الشمال والتيار من الشرق أو الغرب
        headings[name] = heading
        assert abs(shown[name]) == pytest.approx(speeds[name], abs=1e-3)  # طول السهم سرعته بوحدة الشبكة
        assert phase_degrees(shown[name]) == pytest.approx(heading, abs=0.01)  # واتجاهه ما يبيّنه قوسه
    assert sorted(headings) == ["b", "c"]
    assert abs(shown["b+c"] - shown["b"] - shown["c"]) < 3e-4  # المحصلة سهم المجموع
    total = sum(cmath.rect(speeds[n], math.radians(headings[n])) for n in "bc")
    assert_vector_value(abs(total), c)


def assert_drawn_vector_difference(c):
    first, second, vertex = assert_parallelogram_drawing(c["graph"], ("u", "−v", "u−v"), axes=None)
    for point in labelled(c["graph"]).values():
        whole(point)
    assert_vector_value(abs(first + second), c)  # $|\mathbf{u}+(-\mathbf{v})|$ من طرفي الضلعين المرسومين


def assert_drawn_vector_angle(c):
    graph = c["graph"]
    plane_of(graph, None)
    shown = assert_arrows_from_origin(graph, ["u", "v"])
    for tip in shown.values():
        whole(tip)
    start, end = arc_of(graph, "θ")
    span = (end - start) % 360
    assert 0 < span < 180
    assert sorted(phase_degrees(t) for t in shown.values()) == pytest.approx(
        sorted((start % 360, end % 360)), abs=1e-3
    )
    u, v = shown["u"], shown["v"]
    theta = math.degrees(math.atan2(abs((u.conjugate() * v).imag), (u.conjugate() * v).real))
    assert span == pytest.approx(theta, abs=1e-3)  # القوس يحصر الزاوية بين السهمين
    assert_vector_value(theta, c)


# صيغ رسم الوحدة 8 (المساحة تحت المنحنى الطبيعي 8.4/2 و8.4/4، قرار المالك 2026-12-07): المنحنى والمناطق المظلّلة وحدّاها
# من الرسم نفسه (`graph` كما في `as_dict`) ومن نص السؤال وحده، والاحتمال بالدالة التراكمية في mpmath لا بالجدول.
NORMAL_AXES = ["z", "f"]
NORMAL_WINDOW = [-4, 4, -1, 5]
NORMAL_EDGE = 4
MIN_VISIBLE_HEIGHT = (
    1.0  # أقل ارتفاع للمنطقة المظلّلة عند أقرب نقطة منها إلى الصفر (من 6 وحدات في ارتفاع النافذة)
)
CURVE_TOLERANCE = 3e-4  # عيّنات المنحنى مقرَّبة لأربع منازل في x وy، وميله حتى 2.5
TABLE_TOLERANCE = 3e-4  # تقريب مدخلات الجدول (ثلاث وحدات من المنزلة الرابعة)
OTHER_REGION_GAP = 0.01  # أقل فرق بين احتمال منطقة مشتتة والجواب
LARGE_UNITS = {"م": 100, "كجم": 1000, "لتر": 1000, "دقيقة": 60}  # الوحدة الكبرى بوحدات التوزيع الصغرى


def normal_curve_constant(graph):
    """النافذة واسما المحورين، والمنحنى $k\\varphi(z)$ بثابت واحد قمته على الشبكة؛ يعيد $k$ من القمة المرسومة."""
    assert graph["window"] == NORMAL_WINDOW and graph.get("axis_names") == NORMAL_AXES
    (curve,) = graph["curves"]
    assert (curve[0][0], curve[-1][0]) == (-NORMAL_EDGE, NORMAL_EDGE)
    peak = dict(map(tuple, curve))[0.0]
    assert peak == int(peak) and 0 < peak <= NORMAL_WINDOW[3] - 1, peak  # القمة عدد صحيح على الشبكة
    k = peak * math.sqrt(2 * math.pi)
    assert all(abs(py - k * float(mpmath.npdf(px))) < CURVE_TOLERANCE for px, py in curve)
    return k


def drawn_regions(graph):
    """(الحد الأدنى، الحد الأعلى) لكل منطقة مظلّلة، بعد التحقق من أن حدّها العلوي على المنحنى والسفلي على المحور."""
    k = normal_curve_constant(graph)
    found = []
    for polygon in graph["regions"]:
        half = (len(polygon) - 1) // 2
        tops, bottoms = polygon[:half], polygon[half:-1][::-1]
        assert polygon[-1] == polygon[0] and len(tops) == len(bottoms) > 2
        assert max(top_y for _, top_y in tops) >= MIN_VISIBLE_HEIGHT  # شريحة أرق من ذلك لا تُرى في الصورة
        assert tops[-1][0] - tops[0][0] >= float(MIN_WIDTH), (tops[0][0], tops[-1][0])  # وأضيق من ذلك لا تُرى
        for (top_x, top_y), (bottom_x, bottom_y) in zip(tops, bottoms, strict=True):
            assert top_x == bottom_x and bottom_y == 0
            assert abs(top_y - k * float(mpmath.npdf(top_x))) < CURVE_TOLERANCE
        found.append((tops[0][0], tops[-1][0]))
    return sorted(found)


def region_probability(regions):
    """احتمال المناطق بالدالة التراكمية؛ حافة النافذة مالانهاية فالذيل منطقة إليها."""
    total = mpmath.mpf(0)
    for low, high in regions:
        lo = -mpmath.inf if low <= -NORMAL_EDGE else low
        hi = mpmath.inf if high >= NORMAL_EDGE else high
        total += mpmath.ncdf(hi) - mpmath.ncdf(lo)
    return float(total)


def assert_normal_answer(c, exact):
    value = c["value"]
    assert abs(value * 1e4 - round(value * 1e4)) < 1e-6  # أربع منازل ثابتة
    assert abs(value - exact) <= TABLE_TOLERANCE, (value, exact)
    assert len({value, *c["wrongs"]}) == 4
    for wrong in c["wrongs"]:
        assert abs(wrong - exact) > TABLE_TOLERANCE, (wrong, exact)


def assert_options_against(c, want):
    """الشكل الأول منطقته المطلوبة بحدّيها، والباقي مناطق مختلفة احتمالها يخالف الجواب."""
    options = [drawn_regions(option) for option in c["options"]]
    assert len(options) == 4 and len({repr(o) for o in options}) == 4
    for option, found in zip(
        c["options"], options, strict=True
    ):  # كل حد منتهٍ في كل خيار معلَّم على المحور فيُقرأ
        finite = {v for region in found for v in region if abs(v) < NORMAL_EDGE}
        assert {dot[0] for dot in option["dots"]} == finite, (found, option["dots"])
    assert options[0] == want, (options[0], want)
    exact = region_probability(want)
    for other in options[1:]:
        assert abs(region_probability(other) - exact) > OTHER_REGION_GAP, (other, want)


def assert_drawn_normal_shaded(c):
    graph, stem = c["graph"], c["stem"]
    ((low, high),) = regions = drawn_regions(graph)
    finite = [v for v in (low, high) if abs(v) < NORMAL_EDGE]
    assert finite and all(v == int(v) for v in finite)  # حدّان صحيحان يُقرآن من الرسم
    assert sorted(graph["dots"]) == sorted([float(v), 0.0, True] for v in finite)  # معلَّمان على المحور
    right, left = high == NORMAL_EDGE, low == -NORMAL_EDGE
    assert not (right and left)
    assert ("يمين النقطة" in stem) == right and ("يسار النقطة" in stem) == left
    assert ("بين النقطتين" in stem) == (not right and not left) and len(finite) == 2 - (right or left)
    assert_normal_answer(c, region_probability(regions))


def stated_event(stem):
    """المنطقة التي يذكرها سؤال «اختر الشكل» بالرمز $P(\\dots)$ كما كُتب."""
    if found := re.search(r"أن تقل \$Z\$ عن \$(-?[\d.]+)\$", stem):
        return [(-NORMAL_EDGE, float(found[1]))]
    if found := re.search(r"أن تزيد \$Z\$ على \$(-?[\d.]+)\$", stem):
        return [(float(found[1]), NORMAL_EDGE)]
    if found := re.search(r"أن تقع \$Z\$ بين \$(-?[\d.]+)\$ و\$(-?[\d.]+)\$", stem):
        return [(float(found[1]), float(found[2]))]
    if found := re.search(r"P\((-?[\d.]+)<Z<(-?[\d.]+)\)", stem):
        return [(float(found[1]), float(found[2]))]
    if found := re.search(r"P\(Z<(-?[\d.]+)\)", stem):
        return [(-NORMAL_EDGE, float(found[1]))]
    found = re.search(r"P\(Z>(-?[\d.]+)\)", stem)
    return [(float(found[1]), NORMAL_EDGE)]


def unit_event(stem):
    """(المناطق بالدرجات المعيارية، حدّاها) من وسط التوزيع وانحرافه وقيمتين بالوحدة الكبرى في السؤال بعد توحيد الوحدات."""
    mu, var = map(int, re.search(r"X\\sim N\((\d+), (\d+)\)", stem).groups())
    sigma = math.isqrt(var)
    assert sigma * sigma == var
    found = re.search(
        r"(?:تكون بين ([\d.]+) و([\d.]+)|تقل عن ([\d.]+) أو تزيد على ([\d.]+)) (\S+?)(?:\. |؟)", stem
    )
    tails = found[3] is not None
    scale = LARGE_UNITS[found[5]]
    zs = [(float(v) * scale - mu) / sigma for v in (found[3] or found[1], found[4] or found[2])]
    assert all(abs(z - round(z)) < 1e-9 for z in zs), zs  # درجتان صحيحتان تُقرآن من الرسم
    low, high = (round(z) for z in zs)
    return ([(-NORMAL_EDGE, low), (high, NORMAL_EDGE)] if tails else [(low, high)]), (low, high)


def assert_drawn_normal_options(c):
    assert_options_against(c, stated_event(c["stem"]))


def assert_drawn_normal_units_shaded(c):
    graph = c["graph"]
    want, (low, high) = unit_event(c["stem"])
    regions = drawn_regions(graph)
    assert regions == want, (regions, want)
    assert sorted(graph["dots"]) == sorted([float(v), 0.0, True] for v in (low, high))
    assert_normal_answer(c, region_probability(regions))


def assert_drawn_normal_units_options(c):
    assert_options_against(c, unit_event(c["stem"])[0])


def assert_random_variable(c):
    """قيم المتغير الممكنة من معطاه في السؤال: عدد من 0 إلى n مجموعة تُعدّ فهو منفصل، وقياس يملأ فترة فهو متصل."""
    space = c["space"]
    truth = ("list", 0, space["n"]) if space["kind"] == "count" else ("interval", space["low"], space["high"])

    def holds(option):
        shape, low, high, verdict = option
        return (shape, low, high) == truth and verdict == ("discrete" if shape == "list" else "continuous")

    assert holds(c["value"]), c["value"]
    for wrong in c["wrongs"]:
        assert not holds(wrong), wrong


def table_k(space):
    """k الذي يجعل مجموع احتمالات الجدول 1، والاحتمال المكتوب بدلالته [«k»، المعامل، الثابت]."""
    probs = space["probs"]
    coef = sum(p[1] for p in probs if isinstance(p, list))
    const = sum((p[2] if isinstance(p, list) else Fraction(p)) for p in probs)
    return (1 - const) / coef if coef else None


def discrete_outcomes(space):
    """(قيمة X، احتمالها) لكل ناتج من معطيات السؤال بالعدّ لا بقاعدة الضرب: كل تسلسلات السحب (مع الإرجاع أو دونه)،
    أو كل تركيبات النجاح والإخفاق لمحاولات مستقلة، أو صفوف الجدول بعد حل k."""
    kind = space["kind"]
    if kind == "draws":
        items, n = space["items"], space["draws"]
        seqs = list(
            itertools.product(items, repeat=n) if space["replace"] else itertools.permutations(items, n)
        )
        statistic = space["statistic"]
        for seq in seqs:
            value = seq[0] if statistic[0] == "value" else sum(1 for item in seq if item == statistic[1])
            yield value, Fraction(1, len(seqs))
    elif kind == "independent":
        probs = [Fraction(p) for p in space["probs"]]
        for hits in itertools.product((1, 0), repeat=len(probs)):
            yield sum(hits), math.prod((p if h else 1 - p) for p, h in zip(probs, hits, strict=True))
    elif kind == "table":
        k = table_k(space)
        for value, p in zip(space["values"], space["probs"], strict=True):
            yield value, (k * p[1] + p[2] if isinstance(p, list) else Fraction(p))
    elif kind == "formula":  # P(X=x)=k·w(x): الصيغة من نص السؤال، وk من مجموع الاحتمالات
        weights = [
            Fraction(int(sp.sympify(space["weight"]).subs(sp.Symbol("x"), v))) for v in space["values"]
        ]
        for value, w in zip(space["values"], weights, strict=True):
            yield value, w / sum(weights)
    else:
        raise AssertionError(kind)


def space_k(space):
    if space["kind"] == "formula":
        return 1 / sum(
            Fraction(int(sp.sympify(space["weight"]).subs(sp.Symbol("x"), v))) for v in space["values"]
        )
    return table_k(space)


EVENTS = {"eq": operator.eq, "ge": operator.ge, "le": operator.le, "gt": operator.gt, "lt": operator.lt}


def discrete_expected(c):
    """المطلوب من التوزيع المعدود: احتمال حدث أو التوزيع كله أو k، أو التوقع والتباين بـ $E(X^2)-E(X)^2$ (لا
    بجدول الانحرافات)، والتحويل الخطي بتوزيع $aX+b$ نفسه."""
    dist = {}
    for value, p in discrete_outcomes(c["space"]):
        dist[value] = dist.get(value, Fraction(0)) + p
    return distribution_answer(dist, c)


def distribution_answer(dist, c):
    """المطلوب في c["ask"] من توزيع {قيمة: احتمال} مجموعه 1."""
    assert sum(dist.values()) == 1 and all(0 <= p <= 1 for p in dist.values()), dist
    op, *args = c["ask"]
    if op in EVENTS:
        return sum((p for value, p in dist.items() if EVENTS[op](value, args[0])), Fraction(0))
    if op == "between":
        return sum((p for value, p in dist.items() if args[0] <= value <= args[1]), Fraction(0))
    if op == "dist":
        return tuple(dist.get(value, Fraction(0)) for value in args[0])
    if op == "k":
        return space_k(c["space"])
    a, b = (args[0], args[1]) if op.startswith("lin_") else (1, 0)
    moved = {}
    for value, p in dist.items():
        moved[a * value + b] = moved.get(a * value + b, Fraction(0)) + p
    mean = sum(value * p for value, p in moved.items())
    variance = sum(value * value * p for value, p in moved.items()) - mean * mean
    return {"E": mean, "lin_E": mean, "Var": variance, "lin_Var": variance, "SD": math.sqrt(variance)}[op]


def discrete_agrees(expected, got, digits):
    if isinstance(expected, tuple):
        return len(got) == len(expected) and all(
            discrete_agrees(e, g, digits) for e, g in zip(expected, got, strict=True)
        )
    if digits is None:
        return Fraction(got) == expected
    return abs(float(got) - float(expected)) <= 0.5 * 10**-digits + 1e-12


def assert_expected(expected, c):
    assert discrete_agrees(expected, c["value"], c["digits"]), (expected, c["value"])
    for wrong in c["wrongs"]:
        assert not discrete_agrees(expected, wrong, c["digits"]), (expected, wrong)


def assert_discrete(c):
    """الجواب من فضاء التجربة المعدود يطابق القيمة المضبوطة (أو المقرَّبة بنصف وحدة من منزلتها)، ولا يطابقها مشتتّ."""
    assert_expected(discrete_expected(c), c)


def binomial_distribution(n, p):
    """توزيع عدد النجاحات: لعدد محاولات صغير بعدّ كل تسلسلات النجاح والإخفاق ($2^n$) وضرب احتمالاتها، لا بالتوافيق؛
    ولعدد كبير بالتوافيق (مسار غير $np$ و$npq$ في التوقع والتباين)."""
    p = Fraction(p)
    if n > 12:
        return {k: math.comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(n + 1)}
    dist = {}
    for hits in itertools.product((1, 0), repeat=n):
        k = sum(hits)
        dist[k] = dist.get(k, Fraction(0)) + p**k * (1 - p) ** (n - k)
    return dist


def assert_binomial(c):
    assert_expected(distribution_answer(binomial_distribution(c["space"]["n"], c["space"]["p"]), c), c)


def assert_binomial_setup(c):
    """سبب الحكم من معطيات التجربة: عدد المحاولات معلوم أم لا، ونواتج المحاولة، وثبات احتمال النجاح بعدّ الكرات بعد
    سحب حمراء (مع الإرجاع أو دونه)."""
    space = c["space"]
    draw = space["draw"]
    constant = True
    if draw is not None:
        red, total = draw["success"], draw["total"]
        after = (red, total) if draw["replace"] else (red - 1, total - 1)
        constant = Fraction(*after) == Fraction(red, total)
    if space["trials"] is None:
        reason = "not_fixed"
    elif space["outcomes"] != 2:
        reason = "many_outcomes"
    elif not constant:
        reason = "changing_p"
    else:
        reason = "binomial"
    assert c["value"] == reason, (c["value"], reason)
    assert reason not in c["wrongs"]


def normal_probability(mu, sigma, low, high):
    """$P(low<X<high)$ بدالة التوزيع التراكمي في mpmath (لا جدول ولا `statistics`)، وNone لما لا حد له."""
    below = mpmath.ncdf(high, mu, sigma) if high is not None else mpmath.mpf(1)
    above = mpmath.ncdf(low, mu, sigma) if low is not None else mpmath.mpf(0)
    return float(below - above)


def assert_normal(c):
    """التوزيع الطبيعي من معطيات السؤال: الوسط والتباين ومعامل تحويل وحدة السؤال إلى وحدة التوزيع.

    فترة القاعدة التجريبية بعدد الانحرافات الذي تعطي نسبته الدالة التراكمية الدقيقة، والنسبة المئوية بنصف نقطة
    مئوية من الدقيقة (القاعدة التجريبية تقريب)، والاحتمال بثلاث وحدات من منزلته الرابعة (تقريب مدخلات الجدول)،
    والقيمة من احتمالها بالبحث الثنائي على الدالة التراكمية لا بالجدول، بتسامح يغطي فرق درجة الجدول؛ وكل مشتتّ خارج
    التسامح."""
    space, ask = c["space"], c["ask"]
    mu, var, scale = space["mu"], space["var"], space["scale"]
    sigma = math.isqrt(var)
    assert sigma * sigma == var
    kind = ask[0]
    if kind == "interval":
        (k,) = (k for k in (1, 2, 3) if abs(100 * normal_probability(0, 1, -k, k) - float(ask[1])) < 0.5)
        expected = (mu - k * sigma, mu + k * sigma)
        assert tuple(c["value"]) == expected, (c["value"], expected)
        for wrong in c["wrongs"]:  # ولا فترة مشتتّة تضم النسبة المطلوبة تقريبًا فتكون جوابًا آخر
            assert tuple(wrong) != expected
            covered = 100 * normal_probability(mu, sigma, *(float(v) for v in wrong))
            assert abs(covered - float(ask[1])) >= 0.5, (wrong, covered)
        return
    if kind == "inverse":
        target = float(ask[1]) if ask[2] == "lt" else 1 - float(ask[1])
        low, high = mu - 10 * sigma, mu + 10 * sigma
        for _ in range(100):
            middle = (low + high) / 2
            low, high = (middle, high) if mpmath.ncdf(middle, mu, sigma) < target else (low, middle)
        exact, tolerance = low, 0.01 * sigma + 0.5 * 10 ** -c["digits"] + 1e-9
    else:
        bounds = [None if v is None else float(v) * scale for v in ask[1:]]
        inside = normal_probability(mu, sigma, *bounds)
        exact, tolerance = {
            "pct": (100 * inside, 0.6),
            "prob": (inside, 3e-4),
            "outside": (1 - inside, 3e-4),
        }[kind]
    assert abs(float(c["value"]) - exact) <= tolerance, (c["value"], exact)
    for wrong in c["wrongs"]:
        assert abs(float(wrong) - exact) > tolerance, (wrong, exact)


def samples(low, high, count=801):
    low, high = float(low), float(high)
    return [low + (high - low) * i / (count - 1) for i in range(count)]


def assert_monotonic(c):
    d = sp.lambdify(x, sp.diff(c["f"], x))
    p, q = c["p"], c["q"]
    inner, outer = d((p + q) / 2), d(q + 1)
    assert inner * outer < 0 and d(p - 1) * outer > 0
    assert (inner > 0) == c["inner_increasing"]
    assert c["answer_inner"] == (c["ask"] == (inner > 0))


def assert_local(c):
    f, at = sp.lambdify(x, c["f"]), c["at"]
    assert f(at) == pytest.approx(float(c["value"]))
    sides = (f(at - 0.01), f(at + 0.01))
    assert all(v < f(at) for v in sides) if c["max"] else all(v > f(at) for v in sides)


def assert_absolute(c):
    f = sp.lambdify(x, c["f"])
    values = [f(v) for v in samples(c["low"], c["high"])]
    assert (max(values) if c["max"] else min(values)) == pytest.approx(float(c["value"]), abs=1e-3)


def assert_inflection(c):
    d2, at = sp.lambdify(x, sp.diff(c["f"], x, 2)), c["at"]
    assert d2(at - 1) * d2(at + 1) < 0
    assert number(c["f"], at) == pytest.approx(float(c["value"]))


def assert_concavity(c):
    d2 = sp.lambdify(x, sp.diff(c["f"], x, 2))
    side = c["at"] + (1 if c["right_side"] else -1)
    assert (d2(side) > 0) == c["up"]


def assert_optimum(c):
    f = sp.lambdify(x, c["f"])
    values = [f(v) for v in samples(c["low"], c["high"], 4001)]
    best = max(values) if c["max"] else min(values)
    assert best == pytest.approx(float(c["value"]), rel=1e-3)
    assert f(float(c["arg"])) == pytest.approx(float(c["value"]))


def assert_turning(c):
    """الدالة تتزايد حتى النقطة ثم تتناقص بعدها على المجال كله، فأكبر قيمها عندها (من القيم لا من المشتقة)."""
    f = sp.lambdify(x, c["f"])
    xs = samples(c["low"], c["high"], 2001)
    values = [f(v) for v in xs]
    peak = max(range(len(xs)), key=values.__getitem__)
    assert xs[peak] == pytest.approx(float(c["at"]), abs=(c["high"] - c["low"]) / 1000)
    assert 0 < peak < len(xs) - 1
    assert all(a < b for a, b in zip(values[:peak], values[1 : peak + 1], strict=False))
    assert all(a > b for a, b in zip(values[peak:], values[peak + 1 :], strict=False))


def assert_surface(c):
    """المساحة من الهندسة مباشرة: الارتفاع من الحجم، ثم القواعد والأوجه الأربعة."""
    s = sp.lambdify(x, c["S"])
    for side in (0.5, 1.0, 2.5, 7.0):
        height = c["volume"] / side**2
        direct = (2 if c["closed"] else 1) * side**2 + 4 * side * height
        assert s(side) == pytest.approx(direct)


def assert_one_sided(c):
    left, right = c["left"].subs(x, c["at"]), c["right"].subs(x, c["at"])
    assert (left == right) == (c["value"] is not None)
    if c["value"] is not None:
        assert left == c["value"]


def assert_continuity(c):
    assert c["left"].subs(x, c["at"]) == c["right"].subs(x, c["at"])


def assert_average(c):
    f = sp.lambdify(x, c["f"])
    assert (f(c["b"]) - f(c["a"])) / (c["b"] - c["a"]) == pytest.approx(float(c["value"]))


def assert_graph_limit(c):
    """الجواب يُقرأ من الرسم المرسوم فعلًا: المنحنيات قرب c والنقاط المغلقة."""
    graph, at, eps = c["graph"], c["at"], 1e-3
    left = value_at(graph, at - eps)
    right = value_at(graph, at + eps)
    assert len(left) == 1 and len(right) == 1
    assert left[0] == pytest.approx(c["left"], abs=0.01) and right[0] == pytest.approx(c["right"], abs=0.01)
    closed = [py for px, py, is_closed in graph["dots"] if is_closed and px == at]
    expected = {
        "both": f"${c['left']}$" if c["left"] == c["right"] else NO_LIMIT,
        "left": f"${c['left']}$",
        "right": f"${c['right']}$",
        "value": f"${int(closed[0])}$" if closed else "غير معرفة",
    }[c["ask"]]
    assert c["answer"] == expected


def one(graph, px):
    values = value_at(graph, px)
    return values[0] if len(values) == 1 else None


def assert_graph_discontinuity(c):
    graph, at = c["graph"], c["at"]
    if c["kind"] == "infinite":
        assert at in graph["asymptotes"]
        near = [v for s in (-0.03, 0.03) for v in value_at(graph, at + s)]
        assert all(abs(v) > 3 for v in near)
        return
    left, right = one(graph, at - 1e-3), one(graph, at + 1e-3)
    assert left == pytest.approx(c["left"], abs=0.01) and right == pytest.approx(c["right"], abs=0.01)
    if c["kind"] == "jump":
        assert c["left"] != c["right"]
    else:
        assert c["left"] == c["right"]
        assert [at, c["left"], False] in [list(d) for d in graph["dots"]]
        assert not any(closed and py == c["left"] for px, py, closed in graph["dots"] if px == at)


def assert_graph_tangent(c):
    graph, at = c["graph"], c["at"]
    (x0, y0), (x1, y1) = graph["lines"][0]
    assert (y1 - y0) / (x1 - x0) == pytest.approx(c["value"])
    h = 0.5
    slope = (one(graph, at + h) - one(graph, at - h)) / (2 * h)
    assert slope == pytest.approx(c["value"], abs=0.02)
    assert one(graph, at) == pytest.approx(c["y"], abs=0.01)


def sign_at(graph, px):
    value = one(graph, px)
    assert value is not None and abs(value) > 1e-6
    return value > 0


def assert_graph_sign(c):
    graph, p, q = c["graph"], c["p"], c["q"]
    inner = sign_at(graph, (p + q) / 2)
    assert sign_at(graph, q + 0.5) != inner and sign_at(graph, p - 0.5) != inner
    assert c["answer_inner"] == (c["positive"] == inner)


def sign_changes(graph):
    xs = [-4.93 + 0.05 * i for i in range(197)]
    signs = [(px, v > 0) for px in xs if (v := one(graph, px)) is not None and abs(v) > 1e-4]
    found = {"max": [], "min": []}
    for (xa, sa), (xb, sb) in zip(signs, signs[1:], strict=False):
        if sa != sb:
            found["max" if sa else "min"].append(round((xa + xb) / 2))
    return found


def assert_graph_extremum(c):
    found = sign_changes(c["graph"])["max" if c["max"] else "min"]
    assert c["answer"] == (f"$x={found[0]}$" if found else "لا توجد")


def assert_graph_concavity(c):
    graph, h = c["graph"], c["h"]
    assert one(graph, h - 1) == pytest.approx(one(graph, h + 1), abs=0.01)
    rising_right = one(graph, h + 1) > one(graph, h + 0.5)
    expected = {
        "inflection": f"$x={h}$",
        "up": rf"$({h},\infty)$" if rising_right else rf"$(-\infty,{h})$",
        "down": rf"$(-\infty,{h})$" if rising_right else rf"$({h},\infty)$",
    }[c["ask"]]
    assert c["answer"] == expected


def assert_graph_options(c):
    """الخيار الأول يوافق إشارة f′ المرسومة في كل نقطة، وكل خيار آخر يخالفها في نقطة على الأقل."""
    xs = [-4.5 + 0.25 * i for i in range(37)]

    def agrees(option):
        mismatches = 0
        for px in xs:
            d, a, b = one(c["graph"], px), one(option, px - 0.05), one(option, px + 0.05)
            if None in (d, a, b) or abs(d) < 0.3:
                continue
            mismatches += (b > a) != (d > 0)
        return mismatches == 0

    first, *others = c["options"]
    assert agrees(first)
    assert not any(agrees(option) for option in others)


def assert_continuity_bool(c):
    at = c["at"]
    left, right = c["left"].subs(x, at), c["right"].subs(x, at)
    assert (left == right) == c["continuous"]


def assert_continuity2(c):
    """والثابتان يحددهما شرطا الاتصال تحديدًا وحيدًا: معامل $x$ في الطرفين مجهول، فلا تكون نقطة اتصال عند الصفر
    (حيث يتحقق الاتصال لأي معامل)."""
    p, q = c["p"], c["q"]
    assert c["left"].subs(x, p) == c["mid"].subs(x, p)
    assert c["mid"].subs(x, q) == c["right"].subs(x, q)
    unknown = sp.Symbol("unknown")
    for at, side in ((p, c["left"]), (q, c["right"])):
        condition = sp.Eq(unknown * at + side.subs(x, 0), c["mid"].subs(x, at))
        assert sp.solve(condition, unknown) == [sp.diff(side, x)], (at, side)


def assert_differentiable(c):
    at = c["at"]
    assert c["left"].subs(x, at) == c["right"].subs(x, at)
    mpmath.mp.dps = 30
    h = mpmath.mpf(10) ** -10
    left_d = (fn(c["left"])(at) - fn(c["left"])(at - h)) / h
    right_d = (fn(c["right"])(at + h) - fn(c["right"])(at)) / h
    assert (abs(left_d - right_d) < 1e-6) == c["answer"]


def assert_avg_instant(c):
    f = sp.lambdify(x, c["f"])
    average = (f(c["b"]) - f(c["a"])) / (c["b"] - c["a"])
    assert float(mpmath.diff(fn(c["f"]), float(c["point"]))) == pytest.approx(average)
    assert c["a"] < c["point"] < c["b"]


def assert_tangent(c):
    mpmath.mp.dps = 30
    at = c["at"]
    assert float(mpmath.diff(fn(c["f"]), at)) == pytest.approx(float(c["slope"]), abs=TOL)
    assert number(c["f"], at) == pytest.approx(float(c["slope"] * at + c["intercept"]))


def assert_zeros(c):
    """المشتقة تنعدم عند النقاط المعطاة، ولا تتغير إشارتها في الفترة إلا عندها."""
    mpmath.mp.dps = 30
    d = fn(sp.diff(c["f"], x))
    for point in c["points"]:
        assert abs(float(d(float(point)))) < 1e-9
    xs = samples(c["low"], c["high"], 3001)
    signs = [float(d(v)) > 0 for v in xs if abs(float(d(v))) > 1e-9]
    changes = sum(a != b for a, b in zip(signs, signs[1:], strict=False))
    assert changes == len(c["points"])


def assert_implicit_expr(c):
    """نقطة على المنحنى عدديًا، ثم ميل المنحنى بالفروق مقارنة بالعبارة."""
    a, b, k = c["a"], c["b"], c["c"]
    x0 = mpmath.sqrt(k / a) / 3
    upper = lambda v: mpmath.sqrt((k - a * v**2) / b)  # noqa: E731
    y0 = upper(x0)
    h = mpmath.mpf(10) ** -8
    slope = (upper(x0 + h) - upper(x0 - h)) / (2 * h)
    assert float(c["expr"].subs({x: x0, y: y0})) == pytest.approx(float(slope), abs=1e-6)


def assert_shape_signs(c):
    """الدالة الشاهدة تحقق الإشارتين على الفترة كلها عدديًا."""
    mpmath.mp.dps = 30
    f = fn(c["f"])
    for v in samples(c["low"] + 0.01, c["high"] - 0.01, 101):
        assert (float(mpmath.diff(f, v, 1)) > 0) == c["increasing"]
        assert (float(mpmath.diff(f, v, 2)) > 0) == c["up"]


def assert_second_derivative_test(c):
    f, at = sp.lambdify(x, c["f"]), c["at"]
    mpmath.mp.dps = 30
    assert abs(float(mpmath.diff(fn(c["f"]), at, 1))) < 1e-9
    sides = (f(at - 0.5), f(at + 0.5))
    assert all(v < f(at) for v in sides) if c["max"] else all(v > f(at) for v in sides)


def assert_sketch_summary(c):
    f, d2 = sp.lambdify(x, c["f"]), sp.lambdify(x, sp.diff(c["f"], x, 2))
    for at, is_max in ((c["max_at"], True), (c["min_at"], False)):
        sides = (f(at - 0.05), f(at + 0.05))
        assert all(v < f(at) for v in sides) if is_max else all(v > f(at) for v in sides)
    t = c["inflection"]
    assert d2(t - 0.5) * d2(t + 0.5) < 0 and abs(d2(t)) < 1e-9


def assert_graph_shape(c):
    """في الفترة: إشارة f′ المرسومة وميلها يوافقان الشكل؛ وخارجها مباشرة يختل أحدهما."""
    graph = c["graph"]
    low, high = c["low"], 5 if c["high"] is None else c["high"]

    def fits(px):
        value, before, after = one(graph, px), one(graph, px - 0.05), one(graph, px + 0.05)
        if None in (value, before, after):
            return None  # المنحنى مقصوص خارج النافذة هنا
        return (value > 0) == c["increasing"] and (after > before) == c["up"]

    verdicts = [v for px in samples(low + 0.1, high - 0.1, 41) if (v := fits(px)) is not None]
    assert len(verdicts) >= 5 and all(verdicts)
    assert fits(low - 0.2) is False
    if c["high"] is not None:
        assert fits(high + 0.2) is False


def assert_value(c):
    """قيمة الدالة عند النقطة: المنحنى يمر بالنقطة المعطاة، أو التعويض يعطي الجواب."""
    assert number(c["f"], c["at"]) == pytest.approx(float(c["value"]))


def assert_parabola_shape(c):
    """اتجاه الفتحة والاتساع من قيم الدالة نفسها مقارنةً بقيم x² عند النقطة ذاتها."""
    answer, at_two = c["answer"], number(c["f"], 2)
    assert ("الأعلى" in answer) == (at_two > number(c["f"], 0))
    assert ("أضيق" in answer) == (abs(at_two) > 4)
    assert ("الأعلى" in answer) != ("الأسفل" in answer) and ("أضيق" in answer) != ("أوسع" in answer)


def assert_parabola_monotone(c):
    rising_right = number(c["f"], 2) > number(c["f"], 1)
    assert rising_right != (number(c["f"], -1) > number(c["f"], -2))
    assert c["answer"] == ("$x>0$" if rising_right == c["increasing"] else "$x<0$")


def assert_vertex(c):
    """الرأس من التماثل: قيم متساوية على بعدين متساويين عن محور التماثل، وقيمة الرأس طرف لها."""
    h, k = c["vertex"]
    assert number(c["f"], h) == pytest.approx(float(k))
    sides = [number(c["f"], h + d) - k for d in (-3, -1, sp.Rational(1, 2), 1, 3)]
    assert sides[0] == pytest.approx(sides[4]) and sides[1] == pytest.approx(sides[3])
    assert all(v > 0 for v in sides) or all(v < 0 for v in sides)


def assert_vertex_point(c):
    assert_vertex(c)
    px, py = c["point"]
    assert number(c["f"], px) == pytest.approx(float(py))


def assert_translation(c):
    """موضع أصغر قيمة للدالة المزاحة يحدد اتجاهي الإزاحة ومقداريهما كما في النص."""
    values = {px: number(c["g"], px) for px in range(-10, 11)}
    h = min(values, key=values.__getitem__)
    k = round(values[h])
    for px in (-2, 0, 3):
        assert number(c["g"], px + h) - k == pytest.approx(px * px)
    text = c["text"]
    assert ("اليمين" in text) == (h > 0) and ("اليسار" in text) == (h < 0)
    assert ("الأعلى" in text) == (k > 0) and ("الأسفل" in text) == (k < 0)
    for size in (abs(h), abs(k)):
        assert {1: "وحدة واحدة", 2: "وحدتين"}.get(size, f"${size}$ وحدات") in text


def assert_table_rule(c):
    """كثيرة حدود الاستكمال عبر نقاط الجدول هي ax² (بلا حد خطي ولا ثابت)، وقيمتها عند النقطة المطلوبة."""
    poly = sp.expand(sp.interpolate(list(zip(c["xs"], c["values"])), x))
    a = poly.coeff(x, 2)
    assert sp.expand(poly - a * x**2) == 0 and a != 0
    assert c["answer"] == f"$a={sp.latex(a)}$، و$f({c['at']})={sp.latex(poly.subs(x, c['at']))}$"


def shift_words(steps):
    return {1: "وحدة واحدة", 2: "وحدتين"}.get(steps, f"${steps}$ وحدات")


def assert_vertical_shift(c):
    """الفرق g(x)−f(x) ثابت في كل النقاط وهو مقدار الإزاحة الرأسية، والرأس (0,k)."""
    diffs = {round(number(c["g"], px) - number(c["f"], px), 9) for px in (-3, -1, 0, 2, 5)}
    assert len(diffs) == 1
    k = int(diffs.pop())
    answer = c["answer"]
    assert ("الأعلى" in answer) == (k > 0) and ("الأسفل" in answer) == (k < 0)
    assert shift_words(abs(k)) in answer and f"$(0,{k})$" in answer


def assert_horizontal_shift(c):
    """المشتقة تنعدم عند h وحده، وg(h+d)=f(d) لكل d، فالإزاحة أفقية مقدارها |h| بلا إزاحة رأسية."""
    (h,) = sp.solve(sp.diff(c["g"], x), x)
    for d in (-2, 0, 1, 3):
        assert number(c["g"], h + d) == pytest.approx(number(c["f"], d))
    answer = c["answer"]
    assert ("اليمين" in answer) == (h > 0) and ("اليسار" in answer) == (h < 0)
    assert shift_words(abs(h)) in answer and f"$({h},0)$" in answer


def assert_mirror_point(c):
    """المقطع y ونظيره على ارتفاع واحد، ومنتصفهما على محور التماثل الذي تنعدم عنده المشتقة."""
    px, py = c["point"]
    axis = sp.solve(sp.diff(c["f"], x), x)
    assert px != 0 and axis == [sp.Rational(px, 2)]
    assert number(c["f"], 0) == pytest.approx(float(py)) and number(c["f"], px) == pytest.approx(float(py))
    assert f"$(0,{py})$" in c["answer"] and f"$({px},{py})$" in c["answer"]


def assert_standard_features(c):
    answer = c["answer"]
    assert f"هو ${round(number(c['f'], 0))}$" in answer
    assert ("الأعلى" in answer) == (number(c["f"], 1000) > 0)
    assert ("الأعلى" in answer) != ("الأسفل" in answer)


def assert_parabola_extreme(c):
    at, value = c["at"], float(c["value"])
    assert number(c["f"], at) == pytest.approx(value)
    sides = [number(c["f"], at + d) for d in (-2, -0.5, 0.5, 2)]
    is_max = all(v < value for v in sides)
    assert is_max or all(v > value for v in sides)
    assert c["answer"] == f"قيمة {'عظمى' if is_max else 'صغرى'} تساوي ${c['value']}$"


def assert_compare_maxima(c):
    """القيمة العظمى للدالة الأولى من قيمها على شبكة تمر بالرأس، ثم المقارنة بالثانية."""
    f = sp.lambdify(x, c["f"])
    top = max(f(v) for v in samples(c["low"], c["high"], 1201))
    name = "f" if top > c["other"] else "g"
    assert c["answer"] == f"الدالة ${name}$، والفرق ${round(abs(top - c['other']))}$"
    assert abs(top - c["other"]) >= 1


def real_roots(expr):
    """الجذور الحقيقية المختلفة بعزل الجذور الدقيق في sympy، لا بالطريقة التي بُنيت بها المعادلة."""
    return sorted(float(sp.N(root)) for root in set(sp.Poly(expr, x).real_roots()))


def assert_roots(c):
    want = sorted({float(sp.N(root)) for root in c["roots"]})
    got = real_roots(c["f"])
    assert len(got) == len(want) and got == pytest.approx(want, abs=TOL)


def assert_solution_count(c):
    """عدد الحلول من عزل الجذور، والمميز من الفرق بين الجذرين المركبين: a²(r₁-r₂)²."""
    assert len(real_roots(c["f"])) == c["count"]
    if "discriminant" in c:
        poly = sp.Poly(c["f"], x)
        first, second = poly.all_roots()
        value = complex(sp.N(poly.LC() ** 2 * (first - second) ** 2))
        assert value.real == pytest.approx(c["discriminant"]) and abs(value.imag) < TOL


def assert_sign_change(c):
    low, high = c["low"], c["high"]
    assert high == low + 1 and number(c["f"], low) * number(c["f"], high) < 0
    assert sum(low < root < high for root in real_roots(c["f"])) == 1


def assert_approx_root(c):
    """الحل الموجب الوحيد يُقرَّب إلى الجواب المكتوب بجزء من عشرة."""
    positive = [root for root in real_roots(c["f"]) if root > 0]
    assert len(positive) == 1 and abs(positive[0] - c["value"]) <= 0.05 + TOL


def assert_rectangle(c):
    assert c["width"] > 0 and c["length"] - c["width"] == c["extra"]
    assert c["width"] * c["length"] == c["area"]


def assert_factored_axis(c):
    assert_roots(c)
    for d in (1, 2.5):
        assert number(c["f"], c["axis"] + d) == pytest.approx(number(c["f"], c["axis"] - d))


def assert_factored_point(c):
    assert_roots(c)
    px, py = c["point"]
    assert number(c["f"], px) == pytest.approx(float(py))


def assert_radical(c):
    """قيمة المقدار الأصلي تساوي الصورة المبسطة عدديًا، والمجذور بلا عامل مربع كامل."""
    square, coefficient, radicand = (sp.sympify(c[key]) for key in ("square", "coefficient", "radicand"))
    for at in (2, 3):
        simplified = number(coefficient, at) * math.sqrt(number(radicand, at))
        assert math.sqrt(number(square, at)) == pytest.approx(simplified)
    free = int(radicand.subs(x, 1))
    assert free > 1 and all(free % (d * d) for d in range(2, math.isqrt(free) + 1))
    assert sp.degree(radicand, x) <= 1


def assert_perfect_square(c):
    """ثلاثية الحدود مربع كامل: تنعدم عند نصف معامل x بإشارة معكوسة، وتساوي مربع البعد عنه."""
    f, at = x**2 + c["b"] * x + c["c"], -sp.Rational(c["b"], 2)
    assert number(f, at) == pytest.approx(0, abs=TOL)
    assert number(f, at + 1) == pytest.approx(1) and number(f, at - 2) == pytest.approx(4)


def denominators(c):
    """جداء مقامات طرفي المعادلة النسبية كما كُتبت، قبل أي اختصار."""
    return sp.denom(sp.together(c["lhs"])) * sp.denom(sp.together(c["rhs"]))


def assert_rational_equation(c):
    """الحلول جذور بسط الفرق بين الطرفين بعد اختصاره؛ وغير المقبول يُعدِم مقامًا ويحقق المعادلة بلا مقامات."""
    numerator, _ = sp.fraction(sp.cancel(sp.together(c["lhs"] - c["rhs"])))
    want = sorted(float(value) for value in c["solutions"])
    assert real_roots(numerator) == pytest.approx(want, abs=TOL)
    for value in c["solutions"]:
        assert denominators(c).subs(x, value) != 0
        assert number(c["lhs"] - c["rhs"], value) == pytest.approx(0, abs=TOL)
    extraneous = c.get("extraneous", ())
    for value in extraneous:
        assert denominators(c).subs(x, value) == 0
    if "cleared" in c:
        every = sorted(float(value) for value in (*c["solutions"], *extraneous))
        assert real_roots(c["cleared"]) == pytest.approx(every, abs=TOL)


def assert_excluded_values(c):
    assert real_roots(denominators(c)) == pytest.approx(sorted(float(v) for v in c["values"]), abs=TOL)


def assert_work_rate(c):
    """مجموع معدّلي العمل المنفردين يساوي معدّل العمل معًا، والنسبة بين المدتين كما في النص."""
    first, second = c["times"]
    assert first > 0 and second > 0 and c["answer"] in c["times"]
    assert 1 / first + 1 / second == pytest.approx(1 / c["together"])
    if "ratio" in c:
        assert first == c["ratio"] * second


def assert_system(c):
    """حلول النظام من حلّال sympy لا من طريقة البناء: الأزواج الحقيقية المختلفة وعددها."""
    found = sorted(
        {
            (float(sp.N(px)), float(sp.N(py)))
            for px, py in sp.solve(c["equations"], [x, y])
            if sp.im(px) == 0 and sp.im(py) == 0
        }
    )
    if "count" in c:
        assert len(found) == c["count"]
    if "solutions" in c:
        want = sorted((float(px), float(py)) for px, py in c["solutions"])
        assert len(found) == len(want)
        for got, expected in zip(found, want, strict=True):
            assert got == pytest.approx(expected, abs=TOL)


COMPARE = {"<": operator.lt, ">": operator.gt, "<=": operator.le, ">=": operator.ge}


def horner(expr, at):
    value = Fraction(0)
    for coefficient in sp.Poly(expr, x).all_coeffs():
        value = value * at + Fraction(int(coefficient.p), int(coefficient.q))
    return value


def in_piece(at, piece):
    low, high, closed_low, closed_high = piece
    above = low is None or at > low or (closed_low and at == low)
    below = high is None or at < high or (closed_high and at == high)
    return above and below


def assert_inequality(c):
    """على شبكة كثيفة تضم الأطراف: الانتماء إلى الفترات المكتوبة يساوي تحقق الشروط كلها بحساب كسري تام."""
    for step in range(-60, 61):
        at = Fraction(step, 4)
        holds = all(COMPARE[op](horner(expr, at), 0) for expr, op in c["conditions"])
        assert holds == any(in_piece(at, piece) for piece in c["pieces"]), at


def assert_circle(c):
    """نقاط تبعد عن المركز طول نصف القطر تحقق المعادلة، والمركز لا يحققها، والنقاط المعطاة على الدائرة."""
    (h, k), length = c["center"], math.sqrt(c["radius2"])

    def value(px, py):
        return float(c["equation"].subs({x: px, y: py}))

    for degrees in range(0, 360, 40):
        angle = math.radians(degrees)
        assert value(h + length * math.cos(angle), k + length * math.sin(angle)) == pytest.approx(0, abs=TOL)
    assert value(h, k) == pytest.approx(-c["radius2"])
    given = c.get("points", ())
    for px, py in given:
        assert math.hypot(px - h, py - k) == pytest.approx(length)
    if c.get("diameter"):
        (x1, y1), (x2, y2) = given
        assert ((x1 + x2) / 2, (y1 + y2) / 2) == (h, k)
        assert math.dist((x1, y1), (x2, y2)) == pytest.approx(2 * length)


def assert_circle_position(c):
    (h, k), (px, py) = c["center"], c["point"]
    distance, length = math.hypot(px - h, py - k), math.sqrt(c["radius2"])
    if math.isclose(distance, length, abs_tol=TOL):
        assert c["position"] == "on"
    else:
        assert c["position"] == ("inside" if distance < length else "outside")


def exact(value):
    value = sp.nsimplify(value)
    return Fraction(int(value.p), int(value.q))


def side_lengths(a, b, c):
    return sorted((math.dist(a, b), math.dist(b, c), math.dist(c, a)))


def from_sas(first, second, degrees):
    """رؤوس مثلث من ضلعين وزاويتهما المحصورة."""
    angle = math.radians(degrees)
    return (0.0, 0.0), (first, 0.0), (second * math.cos(angle), second * math.sin(angle))


def from_sss(a, b, c):
    """رؤوس مثلث من أضلاعه الثلاثة، ويفشل إن خالفت متباينة المثلث."""
    assert a + b > c and b + c > a and a + c > b
    px = (a * a + c * c - b * b) / (2 * a)
    return (0.0, 0.0), (float(a), 0.0), (px, math.sqrt(c * c - px * px))


def from_asa(alpha, beta):
    """رؤوس مثلث من زاويتين وضلعهما المشترك بطول واحد."""
    gamma = 180 - alpha - beta
    assert gamma > 0
    side = math.sin(math.radians(beta)) / math.sin(math.radians(gamma))
    return (
        (0.0, 0.0),
        (1.0, 0.0),
        (side * math.cos(math.radians(alpha)), side * math.sin(math.radians(alpha))),
    )


def assert_same_shape(one, two):
    """مثلثان متشابهان: النسب بين أضلاعهما مرتّبةً متساوية."""
    ratios = [q / p for p, q in zip(side_lengths(*one), side_lengths(*two), strict=True)]
    assert ratios == pytest.approx([ratios[0]] * 3)


def assert_criterion(c):
    """المعطى من نوع المبرهنة المذكورة فعلًا، ويُنتج مثلثين متشابهين عند بنائهما هندسيًا."""
    first, second = c["first"], c["second"]
    if c["kind"] == "AA":
        assert "sides" not in first and sorted(first["angles"]) == sorted(second["angles"])
        assert_same_shape(from_asa(*first["angles"]), from_asa(*second["angles"]))
    elif c["kind"] == "SSS":
        assert "angles" not in first and "angle" not in first
        factors = {Fraction(q, p) for p, q in zip(first["sides"], second["sides"], strict=True)}
        assert len(factors) == 1
        assert_same_shape(from_sss(*first["sides"]), from_sss(*second["sides"]))
    else:
        assert "angles" not in first and len(first["sides"]) == 2
        (p, q), (big_p, big_q) = first["sides"], second["sides"]
        assert Fraction(big_p, p) == Fraction(big_q, q) and first["angle"] == second["angle"]
        assert_same_shape(from_sas(p, q, first["angle"]), from_sas(big_p, big_q, second["angle"]))


def assert_similar_sides(c):
    ratios = {exact(q) / exact(p) for p, q in zip(c["first"], c["second"], strict=True)}
    assert len(ratios) == 1
    if "perimeter" in c:
        assert exact(c["perimeter"][1]) / exact(c["perimeter"][0]) == ratios.pop()


def assert_similar_algebra(c):
    first, second, small, large = c["proportion"]
    assert sp.solve(first * large - second * small, x) == [c["x"]]
    assert second.subs(x, c["x"]) == c["value"] and first.subs(x, c["x"]) > 0 and c["value"] > 0


def assert_proportion(c):
    (h, s), (big_h, big_s) = c["pairs"]
    assert big_h == c["value"] and exact(h) / exact(s) == exact(big_h) / exact(big_s)
    assert math.atan2(h, s) == pytest.approx(math.atan2(big_h, big_s))


def right_triangle(first, second):
    """C عند الأصل وA وB على المحورين، وD أسفل العمود من C على الوتر؛ أطوال القطع من الإحداثيات."""
    a, b, origin = (first, 0.0), (0.0, second), (0.0, 0.0)
    along = ((origin[0] - a[0]) * (b[0] - a[0]) + (origin[1] - a[1]) * (b[1] - a[1])) / math.dist(a, b) ** 2
    d = (a[0] + along * (b[0] - a[0]), a[1] + along * (b[1] - a[1]))
    return a, b, origin, d


def assert_altitude(c):
    first, second = c["legs"]
    a, b, origin, d = right_triangle(first, second)
    measured = {
        "AC": first,
        "BC": second,
        "AB": math.dist(a, b),
        "AD": math.dist(a, d),
        "DB": math.dist(d, b),
        "CD": math.dist(origin, d),
    }
    assert measured[c["asked"]] == pytest.approx(float(c["value"]))
    for name, value in c.get("given", {}).items():
        assert measured[name] == pytest.approx(float(value))


def assert_similar_right_proportion(c):
    """أطوال الشكل من الإحداثيات: المعطى والمطلوب صحيحان، ونسب ACD وCBD متساوية (تشابه المثلثين)."""
    first, second = c["legs"]
    a, b, origin, d = right_triangle(first, second)
    measured = {
        "AC": first,
        "BC": second,
        "AD": math.dist(a, d),
        "DB": math.dist(d, b),
        "CD": math.dist(origin, d),
    }
    for name, value in c["given"].items():
        assert measured[name] == pytest.approx(float(value))
    assert measured[c["asked"]] == pytest.approx(float(c["value"]))
    ratio = measured["AC"] / measured["BC"]
    assert measured["AD"] / measured["CD"] == pytest.approx(ratio)
    assert measured["CD"] / measured["DB"] == pytest.approx(ratio)


def assert_geometric_mean(c):
    """مثلث قائم ساقاه من قطعتي الوتر: العمود النازل عليه يقسمه إلى القطعتين، وطوله هو الجواب."""
    first, second = c["parts"]
    legs = math.sqrt(first * (first + second)), math.sqrt(second * (first + second))
    a, b, origin, d = right_triangle(*legs)
    assert math.dist(a, d) == pytest.approx(first) and math.dist(d, b) == pytest.approx(second)
    assert math.dist(origin, d) == pytest.approx(float(c["value"]))


def assert_similarity_statement(c):
    """القائمة في الرأس الثالث، والترتيب المذكور يعطي نسبًا متساوية، وكل ترتيب خاطئ لا يعطيها."""
    first, second = c["legs"]
    a, b, origin, d = right_triangle(first, second)
    name_a, name_b, name_c, name_d = c["names"]
    points = {name_a: a, name_b: b, name_c: origin, name_d: d}
    base = (name_a, name_b, name_c)

    def ratios(order):
        return [
            math.dist(points[order[i]], points[order[(i + 1) % 3]])
            / math.dist(points[base[i]], points[base[(i + 1) % 3]])
            for i in range(3)
        ]

    right = ratios(c["answer"])
    assert right == pytest.approx([right[0]] * 3)
    for order in c["wrong"]:
        assert sorted(order) == sorted(c["answer"])
        assert ratios(order) != pytest.approx([ratios(order)[0]] * 3)


def triangle_with_parallel(ad, db, ae, ec, degrees=52):
    """مثلث ABC فيه D وE بالأطوال المعطاة؛ يرجع النقاط A وB وC وD وE."""
    a, b = (0.0, 0.0), (float(ad + db), 0.0)
    angle = math.radians(degrees)
    c = ((ae + ec) * math.cos(angle), (ae + ec) * math.sin(angle))
    d, e = (float(ad), 0.0), (ae * math.cos(angle), ae * math.sin(angle))
    return a, b, c, d, e


def cross(u, v):
    return u[0] * v[1] - u[1] * v[0]


def assert_de_parallel_to_bc(b, c, d, e):
    assert cross((e[0] - d[0], e[1] - d[1]), (c[0] - b[0], c[1] - b[1])) == pytest.approx(0, abs=1e-9)


def assert_parallel_division(c):
    """نبني المثلث بالأطوال الأربعة (منها الجواب)؛ يصح الجواب فقط إن وازى DE القطعة BC."""
    values = {**c["values"], "AC": c["values"]["AE"] + c["values"]["EC"]}
    assert values[c["asked"]] == c["value"]
    _, b, cc, d, e = triangle_with_parallel(*(values[n] for n in ("AD", "DB", "AE", "EC")))
    assert_de_parallel_to_bc(b, cc, d, e)


def assert_midsegment(c):
    """D وE منتصفا ضلعين في مثلث عام: DE يوازي BC وطوله نصفه."""
    a, b, cc = (0.0, 0.0), (7.0, 1.0), (2.0, 5.0)
    factor = c["base"] / math.dist(b, cc)
    a, b, cc = (tuple(factor * v for v in p) for p in (a, b, cc))
    d, e = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), ((a[0] + cc[0]) / 2, (a[1] + cc[1]) / 2)
    assert_de_parallel_to_bc(b, cc, d, e)
    assert math.dist(d, e) == pytest.approx(c["mid"])
    assert (c["mid"] if c["asked"] == "DE" else c["base"]) == c["value"]


def assert_medial_perimeter(c):
    a, b, cc = from_sss(*c["sides"])
    mids = [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) for p, q in ((a, b), (b, cc), (cc, a))]
    perimeter = sum(math.dist(mids[i], mids[(i + 1) % 3]) for i in range(3))
    assert perimeter == pytest.approx(c["value"])


def assert_parallel_algebra(c):
    """المعادلة الناتجة من التناسب لها حلّ وحيد هو x، وبالأطوال الناتجة يوازي DE القطعة BC."""
    ad, db, ae, ec = c["proportion"]
    assert sp.solve(ad * ec - db * ae, x) == [c["x"]]
    at = [sp.sympify(value).subs(x, c["x"]) for value in (ad, db, ae, ec)]
    assert min(at) > 0 and at[0] + at[1] == c["total"]
    _, b, cc, d, e = triangle_with_parallel(*(float(value) for value in at))
    assert_de_parallel_to_bc(b, cc, d, e)


def assert_transversals(c):
    """ثلاثة مستقيمات أفقية بمسافتين متناسبتين مع القطعتين الأوليين؛ القاطع الثاني يقطعها بالنسبة نفسها."""
    p, q = c["first"]
    heights = (p / (p + q), q / (p + q))
    parts = tuple(height * c["total"] for height in heights)
    assert parts == pytest.approx(c["second"]) and sum(c["second"]) == c["total"]


def assert_table_limit(c):
    """غير معرفة عند النقطة (المقام صفر)، وقيم الجهتين القريبة تقترب من النهاية."""
    assert c["bottom"].subs(x, c["at"]) == 0
    f = c["top"] / c["bottom"]
    for h in (sp.Rational(1, 10**4), sp.Rational(-1, 10**4)):
        assert number(f, c["at"] + h) == pytest.approx(float(c["value"]), abs=1e-3)


def side_values(expr, at, side):
    h = sp.Rational(1, 10**6)
    return {
        "-": [number(expr, at - h)],
        "+": [number(expr, at + h)],
        "both": [number(expr, at - h), number(expr, at + h)],
    }[side]


def assert_infinite_side(c):
    """قيم قريبة جدًا من النقطة تكبر بلا حد، وإشاراتها تعيّن +∞ أو −∞ أو عدم الوجود."""
    values = side_values(c["expr"], c["at"], c["side"])
    assert all(abs(v) > 1e5 for v in values)
    signs = {1 if v > 0 else -1 for v in values}
    expected = NO_LIMIT if len(signs) == 2 else (r"$+\infty$" if signs == {1} else r"$-\infty$")
    assert c["answer"] == expected


def assert_removable(c):
    """النهاية عند النقطة القابلة للإزالة تساوي القيمة، والقطب الآخر لانهائي."""
    assert_limit({"expr": c["expr"], "at": c["at"], "value": c["value"]})
    assert all(abs(v) > 1e5 for v in side_values(c["expr"], c["pole"], "both"))


def assert_discontinuities(c):
    """الأصفار الحقيقية للمقام عدديًا هي النقاط المذكورة، والبسط معرف ومتصل عندها."""
    roots = sorted(float(r) for r in sp.Poly(c["bottom"], x).nroots() if abs(sp.im(r)) < 1e-12)
    assert roots == pytest.approx(sorted(c["points"]))
    assert all(math.isfinite(number(c["top"], p)) for p in c["points"])


def assert_implicit_second(c):
    """y عدديًا من العلاقة قرب النقطة ثم فرق مركزي ثانٍ، مستقل عن الاشتقاق الضمني."""
    F = sp.lambdify((x, y), c["F"], "mpmath")
    mpmath.mp.dps = 40
    p, q = c["point"]
    assert c["F"].subs({x: p, y: q}) == 0
    h = mpmath.mpf(10) ** -6
    near = [mpmath.findroot(lambda v, s=s: F(p + s, v), q) for s in (h, 0, -h)]
    second = (near[0] - 2 * near[1] + near[2]) / h**2
    assert float(second) == pytest.approx(float(c["value"]), abs=1e-4)


def cell_slopes(graph):
    """اتجاه المنحنى المرسوم في كل خلية [i, i+1] من −5 إلى 5: +1 أو −1 أو 0."""
    result = []
    for i in range(-5, 5):
        a, b = one(graph, i + 0.3), one(graph, i + 0.7)
        assert a is not None and b is not None
        result.append(0 if abs(b - a) < 1e-6 else (1 if b > a else -1))
    return result


def assert_graph_runs(c):
    """الفترات تُقرأ من الرسم: خلايا متتالية بالاتجاه المسؤول عنه تُدمج في فترة مفتوحة."""
    want = {"up": 1, "down": -1, "flat": 0}[c["kind"]]
    slopes, runs, start = cell_slopes(c["graph"]), [], None
    for i, s in enumerate([*cell_slopes(c["graph"]), None]):
        if s == want and start is None:
            start = i - 5
        elif s != want and start is not None:
            runs.append((start, i - 5))
            start = None
    assert slopes
    # «و» بين الفترتين (الكتاب ص 150)
    text = " و".join(f"$({a},{b})$" for a, b in runs) if runs else "لا توجد"
    assert c["answer"] == text


def assert_graph_corners(c):
    """القيم القصوى المحلية عند الرؤوس التي يتغير عندها اتجاه المنحنى المرسوم، وعند طرفي الفترة [−5, 5]
    (تعريف الكتاب ص 154): الطرف الأيسر عظمى إن هبط المنحنى بعده، والأيمن عظمى إن صعد قبله."""
    slopes = cell_slopes(c["graph"])
    assert len(slopes) == 10 and 0 not in slopes
    found = [
        i - 4
        for i, (a, b) in enumerate(zip(slopes, slopes[1:], strict=False))
        if (a > 0 > b if c["max"] else a < 0 < b)
    ]
    if (slopes[0] < 0) == c["max"]:
        found.insert(0, -5)
    if (slopes[-1] > 0) == c["max"]:
        found.append(5)
    assert c["answer"] == (" و".join(f"$x={p}$" for p in found) if found else "لا توجد")


def assert_critical_dne(c):
    """الدالة معرفة عند النقطة، والمشتقة تكبر بلا حد قربها، ولا تنعدم في مكان آخر."""
    at = c["at"]
    assert math.isfinite(number(c["f"], at))
    h, delta = sp.Rational(1, 10**12), sp.Rational(1, 10**9)
    for side in (1, -1):
        p = at + side * delta
        slope = (number(c["f"], p + h) - number(c["f"], p - h)) / (2 * float(h))
        assert abs(slope) > 300
    mpmath.mp.dps = 30
    f = fn(c["f"])
    for v in samples(at - 6, at + 6, 121):
        if abs(v - at) > 0.05:
            assert abs(float(mpmath.diff(f, v))) > 1e-6


def assert_monotone_pieces(c):
    """إشارة المشتقة عدديًا واحدة على جهتي النقطة الخارجة عن المجال، فتُشتق منها الإجابة."""
    pole = c["pole"]
    mpmath.mp.dps = 30
    f = fn(c["f"])
    signs = {float(mpmath.diff(f, v)) > 0 for v in samples(pole - 8, pole + 8, 161) if abs(v - pole) > 0.05}
    assert len(signs) == 1
    assert abs(number(c["f"], pole + sp.Rational(1, 10**6))) > 1e4
    both = rf"$(-\infty,{pole})$ و$({pole},\infty)$"
    assert c["answer"] == (both if signs == {c["ask_up"]} else "لا توجد")


def assert_extrema(c):
    """قيم الدالة على شبكة: كل نقطة مصنفة كما يقول الجواب، ولا قيمة قصوى محلية خارج النقاط المذكورة."""
    f = sp.lambdify(x, c["f"], "math")
    xs = [p for p, _ in c["points"]]
    grid = [min(xs) - 4 + 0.25 * i for i in range(int((max(xs) - min(xs) + 8) / 0.25) + 1)]
    values = [f(v) for v in grid]
    found = {}
    for i in range(1, len(grid) - 1):
        if values[i] > values[i - 1] and values[i] > values[i + 1]:
            found[round(grid[i], 6)] = "max"
        elif values[i] < values[i - 1] and values[i] < values[i + 1]:
            found[round(grid[i], 6)] = "min"
    for p, kind in c["points"]:
        assert found.get(float(p), "none") == kind, (p, kind, found)
    assert set(found) <= {float(p) for p in xs}


def assert_absolute_line(c):
    """قيم على مدى واسع: القيمة المطلوبة أقصى ما تبلغه الدالة، أو الدالة تتجاوز كل حد عند الطرفين."""
    f = sp.lambdify(x, c["f"], "math")
    values = [f(v) for v in samples(-6, 6, 12001)]
    if c["value"] is None:
        far = [f(-30), f(30)]
        assert all((v > max(values)) if c["max"] else (v < min(values)) for v in far)
        assert c["answer"] == "لا توجد"
    else:
        best = max(values) if c["max"] else min(values)
        assert best == pytest.approx(float(c["value"]), abs=1e-6)
        assert all((f(v) <= best + 1e-9) if c["max"] else (f(v) >= best - 1e-9) for v in (-30, 30, -100, 100))


def assert_concave_set(c):
    """إشارة f'' عدديًا داخل الفترات المذكورة توافق التقعر المطلوب، وخارجها تخالفه."""
    mpmath.mp.dps = 30
    low, high = (float(v) for v in c["domain"])
    bounds = [(max(float(a), low), min(float(b), high)) for a, b in c["intervals"]]
    edges = [e for pair in bounds for e in pair]
    f = fn(c["f"])
    for v in samples(low, high, 241)[1:-1]:
        if any(abs(v - e) < 0.02 for e in edges):
            continue
        d2 = float(mpmath.diff(f, v, 2))
        if abs(d2) < 1e-9:
            continue
        inside = any(a < v < b for a, b in bounds)
        assert (d2 > 0) == (c["up"] if inside else not c["up"]), v


def assert_inflections(c):
    """f'' تغيّر إشارتها عند كل نقطة مذكورة وحدها، وقيمة الدالة هناك كما في الجواب."""
    mpmath.mp.dps = 30
    f = fn(c["f"])
    d2 = lambda v: float(mpmath.diff(f, v, 2))  # noqa: E731
    xs = samples(c["around"] - 8, c["around"] + 8, 641)
    signs = [d2(v) > 0 for v in xs]
    changes = [round((a + b) / 2) for a, b, s, t in zip(xs, xs[1:], signs, signs[1:], strict=False) if s != t]
    assert changes == [p for p, _ in c["points"]]
    for p, height in c["points"]:
        assert number(c["f"], p) == pytest.approx(float(height))


def curve_matches(graph, f, tol=0.05):
    """المنحنى المرسوم يوافق f في كل نقطة مقروءة، ويوجد ما يكفي من النقاط للمقارنة."""
    seen = 0
    for i in range(-27, 28):
        px = i / 4
        py = one(graph, px)
        if py is None:
            continue
        if abs(py - float(f.subs(x, px))) > tol:
            return False
        seen += 1
    return seen >= 4


def assert_g10_graph_rule(c):
    assert curve_matches(c["graph"], c["f"])
    assert c["answer"] == c["text"]


def assert_g10_graph_choice(c):
    first, *others = c["options"]
    assert curve_matches(first, c["f"])
    assert not any(curve_matches(other, c["f"]) for other in others)


def assert_g10_graph_vertex(c):
    graph, h, k = c["graph"], c["h"], c["k"]
    assert one(graph, h) == pytest.approx(k, abs=0.05)
    assert one(graph, h - 1) == pytest.approx(one(graph, h + 1), abs=0.05)
    assert c["answer"] == c["text"]


def drawn_signs(graph):
    return [one(graph, i / 10 + 0.05) for i in range(-69, 69)]


def assert_g10_graph_roots(c):
    graph = c["graph"]
    for root in c["roots"]:
        assert one(graph, root) == pytest.approx(0, abs=0.05)
        assert one(graph, root - 0.5) * one(graph, root + 0.5) < 0
    values = [v for v in drawn_signs(graph) if v is not None]
    assert sum((a > 0) != (b > 0) for a, b in zip(values, values[1:], strict=False)) == 2


def assert_g10_graph_root_count(c):
    values = [v for v in drawn_signs(c["graph"]) if v is not None]
    changes = sum((a > 0) != (b > 0) for a, b in zip(values, values[1:], strict=False))
    touching = changes == 0 and min(abs(v) for v in values) < 0.01
    assert c["count"] == (1 if touching else changes)
    assert c["answer"] == c["text"]


def assert_g10_graph_system(c):
    for px, py in c["points"]:
        values = value_at(c["graph"], px)
        assert len(values) == 2, (px, values)
        assert values == pytest.approx([py, py], abs=0.05)


def dots_on_curve(graph):
    """كل نقطة معلَّمة تقع على منحنى مرسوم: ما يعيّنه الطالب هو ما يمر به الرسم."""
    return all(any(abs(v - py) < 0.05 for v in value_at(graph, px)) for px, py, _ in graph["dots"])


def assert_g10_draw_vertex(c):
    graph, h, k = c["graph"], c["h"], c["k"]
    assert curve_matches(graph, c["f"]) and dots_on_curve(graph)
    assert one(graph, h) == pytest.approx(k, abs=0.05)
    drawn = [v for i in range(-27, 28) if (v := one(graph, i / 4)) is not None]
    assert (min(drawn) if c["up"] else max(drawn)) == pytest.approx(k, abs=0.05)


def assert_g10_draw_axis(c):
    graph, axis = c["graph"], c["axis"]
    assert curve_matches(graph, c["f"]) and dots_on_curve(graph)
    assert number(sp.diff(c["f"], x), axis) == pytest.approx(0)
    (left, height), (right, same) = c["points"]
    assert left + right == 2 * axis and height == same
    assert one(graph, left) == pytest.approx(one(graph, right), abs=0.05)


def drawn_crossings(graph):
    values = [(i / 10 + 0.05, v) for i in range(-69, 69) if (v := one(graph, i / 10 + 0.05)) is not None]
    return [
        round((p + q) / 2) for (p, a), (q, b) in zip(values, values[1:], strict=False) if (a > 0) != (b > 0)
    ]


def assert_g10_draw_solve(c):
    graph = c["graph"]
    assert curve_matches(graph, c["f"]) and dots_on_curve(graph)
    assert drawn_crossings(graph) == sorted(c["roots"])
    assert all(number(c["f"], root) == pytest.approx(0) for root in c["roots"])


def assert_g10_draw_intercepts(c):
    graph, (r1, r2) = c["graph"], sorted(c["roots"])
    assert curve_matches(graph, c["f"]) and dots_on_curve(graph)
    assert [px for px, py, _ in graph["dots"] if py == 0] == [r1, r2]
    middle = (r1 + r2) / 2
    assert one(graph, middle - 1) == pytest.approx(one(graph, middle + 1), abs=0.05)
    assert (middle, pytest.approx(number(c["f"], middle))) in [(px, py) for px, py, _ in graph["dots"]]


def assert_g10_draw_system(c):
    graph = c["graph"]
    assert len(graph["curves"]) == 2 and dots_on_curve(graph)
    for px, py in c["points"]:
        assert value_at(graph, px) == pytest.approx([py, py], abs=0.05)
        assert number(c["f"], px) == pytest.approx(py) == number(c["line"], px)
    assert sorted(px for px, _, _ in graph["dots"]) == sorted(px for px, _ in c["points"])
    assert sp.degree(c["line"], x) == 1 and sp.degree(c["f"], x) == 2


def circle_read_from(graph):
    """(h، k، r) من نقاط المنحنى وحدها: منتصف المدى الأفقي والرأسي، مع التحقق أنه دائرة مغلقة."""
    (curve,) = graph["curves"]
    assert curve[0] == curve[-1]
    xs, ys = [p[0] for p in curve], [p[1] for p in curve]
    h, k = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    r = (max(xs) - min(xs)) / 2
    for px, py in curve:
        assert ((px - h) ** 2 + (py - k) ** 2) ** 0.5 == pytest.approx(r, abs=0.001)
    # تحيط بالمركز كله: نقاط في الأرباع الأربعة حوله
    assert {(px > h, py > k) for px, py in curve} == {(a, b) for a in (True, False) for b in (True, False)}
    assert all(abs(v - round(v)) < 0.001 for v in (h, k, r))
    return round(h), round(k), round(r)


def written_equation(text):
    """(h، k، r²) من نص المعادلة القياسية «$(x-h)^2+(y-k)^2=r^2$»."""
    left, right = text.strip("$").split("=")
    equation = sp.expand(sp.sympify(left.replace("^", "**"), locals={"x": x, "y": sp.Symbol("y")}))
    y_symbol = sp.Symbol("y")
    h, k = -equation.coeff(x, 1) / 2, -equation.coeff(y_symbol, 1) / 2
    return h, k, int(right)


def assert_g10_graph_circle(c):
    h, k, r = circle_read_from(c["graph"])
    assert c["answer"] == f"المركز $({h},{k})$، وطول نصف القطر ${r}$" == c["text"]
    assert [(px, py) for px, py, _ in c["graph"]["dots"]] == [(h, k)]


def assert_g10_graph_circle_equation(c):
    h, k, r = circle_read_from(c["graph"])
    assert written_equation(c["answer"]) == (h, k, r * r)
    assert c["answer"] == c["text"]


def assert_g10_graph_circle_choice(c):
    shown = [circle_read_from(option) for option in c["options"]]
    assert len(set(shown)) == 4
    matching = [(h, k, r * r) == written_equation(c["equation"]) for h, k, r in shown]
    assert matching == [True, False, False, False]


def assert_g10_draw_circle(c):
    h, k, r = circle_read_from(c["graph"])
    assert (h, k, r * r) == written_equation(c["equation"])
    marked = {(px, py) for px, py, _ in c["graph"]["dots"]}
    assert marked == {(h, k), (h - r, k), (h + r, k), (h, k - r), (h, k + r)}


def assert_g10_graph_inequality(c):
    holds = {"<": operator.lt, ">": operator.gt, "<=": operator.le, ">=": operator.ge}[c["op"]]
    for i in range(-27, 28):
        px = i / 4
        py = one(c["graph"], px)
        if py is None or abs(py) < 0.05:
            continue
        inside = any(
            (low is None or px > low) and (high is None or px < high) for low, high, _, _ in c["pieces"]
        )
        assert holds(py, 0) == inside, (px, py, c["pieces"])


def written_inequality(text):
    """(العبارة، المقارنة) من نص المتباينة المكتوب في السؤال."""
    left, op = re.fullmatch(r"\$(.*?)(\\le|\\ge|<|>) 0\$", text).groups()
    rules = (*standard_transformations, implicit_multiplication_application)
    expr = parse_expr(
        left.replace("^{2}", "**2").replace("^2", "**2"), local_dict={"x": x}, transformations=rules
    )
    return expr, {"<": operator.lt, ">": operator.gt, "\\le": operator.le, "\\ge": operator.ge}[op]


def line_matches(graph, inequality):
    """كل نقطة اختبار داخل فترات الرسم تحقق المتباينة وكل نقطة خارجها لا تحققها، والأطراف بحسب الإغلاق."""
    expr, holds = written_inequality(inequality)
    points = [i / 4 for i in range(-28, 29)] + [-100, 100]
    return all(
        holds(float(expr.subs(x, px)), 0)
        == any(
            (low is None or px > low or (closed_low and px == low))
            and (high is None or px < high or (closed_high and px == high))
            for low, high, closed_low, closed_high in graph["intervals"]
        )
        for px in points
    )


def written_intervals(graph):
    """ترميز الفترات كما يُقرأ من الرسم."""
    texts = []
    for low, high, closed_low, closed_high in graph["intervals"]:
        start = "-\\infty" if low is None else int(low)
        end = "\\infty" if high is None else int(high)
        left, right = ("[" if closed_low else "]"), ("]" if closed_high else "[")
        texts.append(rf"الفترة $\left{left}{start},{end}\right{right}$")
    return " أو ".join(texts)


def assert_g10_line_read(c):
    assert line_matches(c["graph"], c["inequality"])
    assert c["answer"] == written_intervals(c["graph"])


def assert_g10_line_choice(c):
    options = c["options"]
    assert len({str(option["intervals"]) for option in options}) == 4
    assert [line_matches(option, c["inequality"]) for option in options] == [True, False, False, False]


def assert_g10_line_draw(c):
    assert line_matches(c["graph"], c["inequality"])


# ---- أشكال 3.3 إلى 3.5: الجواب يُقرأ من إحداثيات figure ومقارنتها بالتسميات، لا من نص الحل ----


def figure_points(graph):
    figure = graph["figure"]
    vertices = [v for shape in figure["triangles"] for v in shape["vertices"]] + figure["cuts"]["points"]
    return {v["name"]: (v["x"], v["y"]) for v in vertices}


def figure_labels(graph):
    """(الطرفان، النص) لكل ضلع أو جزء مسمّى."""
    figure = graph["figure"]
    labels = [item for s in figure["triangles"] for item in s["labels"] + s["part_labels"]]
    return [(tuple(item["side"]), item["text"]) for item in labels + figure["cuts"]["labels"]]


def length_of(graph, ends):
    points = figure_points(graph)
    return math.dist(points[ends[0]], points[ends[1]])


def angle_at(points, vertex, first, second):
    (vx, vy), (ax, ay), (bx, by) = points[vertex], points[first], points[second]
    u, v = (ax - vx, ay - vy), (bx - vx, by - vy)
    return math.degrees(math.atan2(abs(cross(u, v)), u[0] * v[0] + u[1] * v[1]))


def near(value):
    return pytest.approx(float(value), rel=1e-3, abs=1e-3)


def label_value(text, at=None):
    expr = parse_expr(
        text.replace("−", "-"),
        transformations=(*standard_transformations, implicit_multiplication_application),
        local_dict={"x": x},
    )
    return float(expr if at is None else expr.subs(x, at))


def assert_drawn_to_scale(graph, unknown):
    """كل تسمية (عددًا أو تعبيرًا في x بقيمته) هي طول قطعتها في الرسم بالمقياس نفسه."""
    labels = figure_labels(graph)
    assert labels
    for ends, text in labels:
        assert length_of(graph, ends) == near(label_value(text, unknown)), (ends, text)


def answers_in(c):
    return [int(n) for n in re.findall(r"=(\d+)", c["answer"])]


def unknown_side(graph):
    (found,) = [ends for ends, text in figure_labels(graph) if text == "x"]
    return found


def assert_x_is_the_answer(c):
    (value,) = answers_in(c)
    assert length_of(c["graph"], unknown_side(c["graph"])) == near(value)
    assert_drawn_to_scale(c["graph"], value)
    return value


def vertex_names(shape):
    return [v["name"] for v in shape["vertices"]]


def sorted_sides(graph, shape):
    names = vertex_names(shape)
    return sorted(length_of(graph, (names[i], names[i - 1])) for i in range(3))


def similar_in_figure(graph):
    one, two = (sorted_sides(graph, shape) for shape in graph["figure"]["triangles"])
    ratios = [q / p for p, q in zip(one, two, strict=True)]
    return ratios == pytest.approx([ratios[0]] * 3, rel=1e-3)


def assert_g10_figure_criterion(c):
    graph = c["graph"]
    points = figure_points(graph)
    shapes = graph["figure"]["triangles"]

    def arc_angles(shape):
        names = vertex_names(shape)
        return {
            arc["count"]: angle_at(points, arc["vertex"], *(n for n in names if n != arc["vertex"]))
            for arc in shape["arcs"]
        }

    labelled = [[(item["side"], int(item["text"])) for item in shape["labels"]] for shape in shapes]
    for side, value in labelled[0] + labelled[1]:
        assert length_of(graph, side) == near(value)
    first, second = (arc_angles(shape) for shape in shapes)
    if not labelled[0]:  # أقواس الزوايا وحدها
        assert sorted(first) == [1, 2] and all(first[n] == near(second[n]) for n in first)
        criterion = CRITERIA["AA"]
    else:
        one, two = (sorted(value for _, value in side) for side in labelled)
        proportional = len({Fraction(q, p) for p, q in zip(one, two, strict=True)}) == 1
        if len(one) == 3:
            assert not first and not second
            criterion = CRITERIA["SSS"]
        else:  # ضلعان، والقوس على الزاوية المحصورة بينهما
            assert first[1] == near(second[1])
            for shape in shapes:
                assert all(shape["arcs"][0]["vertex"] in item["side"] for item in shape["labels"])
            criterion = CRITERIA["SAS"]
        if not proportional:
            criterion = NOT_SIMILAR
    assert c["answer"] == criterion
    assert similar_in_figure(graph) == (criterion != NOT_SIMILAR)


def assert_g10_figure_similar(c):
    assert_x_is_the_answer(c)
    assert similar_in_figure(c["graph"])


def assert_g10_figure_crossed(c):
    graph = c["graph"]
    assert_g10_figure_similar(c)
    points = figure_points(graph)
    first, second = graph["figure"]["triangles"]
    (shared,) = set(vertex_names(first)) & set(vertex_names(second))
    arms = [[n for n in vertex_names(shape) if n != shared] for shape in (first, second)]
    # الزاويتان المعلَّمتان متطابقتان، وكذلك المتقابلتان بالرأس
    marked = [
        angle_at(points, v, shared, *(n for n in arm if n != v))
        for shape, arm in zip((first, second), arms, strict=True)
        for v in [shape["arcs"][0]["vertex"]]
    ]
    assert marked[0] == near(marked[1])
    assert angle_at(points, shared, *arms[0]) == near(angle_at(points, shared, *arms[1]))


def assert_g10_figure_shadow(c):
    graph = c["graph"]
    assert_x_is_the_answer(c)
    assert similar_in_figure(graph)
    points = figure_points(graph)
    for shape in graph["figure"]["triangles"]:
        (foot,) = shape["right_angles"]
        assert angle_at(points, foot, *(n for n in vertex_names(shape) if n != foot)) == near(90)


def right_with_altitude(c):
    """(الأطوال من الرسم، a، b، c، d) بعد التحقق من القائمة وتعامد العمود."""
    graph = c["graph"]
    a, b, apex, d = c["names"]
    points = figure_points(graph)
    assert graph["figure"]["triangles"][0]["right_angles"] == [apex]
    assert angle_at(points, apex, a, b) == near(90) and angle_at(points, d, apex, b) == near(90)
    assert length_of(graph, (a, d)) + length_of(graph, (d, b)) == near(length_of(graph, (a, b)))
    return (lambda p, q: length_of(graph, (p, q))), a, b, apex, d


def assert_g10_figure_leg(c):
    length, a, b, apex, d = right_with_altitude(c)
    assert_x_is_the_answer(c)
    end = next(n for n in unknown_side(c["graph"]) if n != apex)
    assert length(end, apex) ** 2 == near(length(end, d) * length(a, b))


def assert_g10_figure_altitude(c):
    length, a, b, apex, d = right_with_altitude(c)
    assert_x_is_the_answer(c)
    assert set(unknown_side(c["graph"])) == {apex, d}
    assert length(apex, d) ** 2 == near(length(a, d) * length(d, b))


def assert_g10_figure_statement(c):
    """الترتيب المذكور يطابق تناظر الزوايا المحسوبة من الإحداثيات."""
    right_with_altitude(c)
    points = figure_points(c["graph"])
    base = c["names"][:3]
    order = re.search(r"triangle (\w{3})", c["answer"]).group(1)
    for i in range(3):
        own = angle_at(points, order[i], order[i - 1], order[i - 2])
        assert own == near(angle_at(points, base[i], base[i - 1], base[i - 2])), (order, i)


def parts_in_figure(c):
    """DE يوازي BC ويقسم الضلعين بنسبة واحدة."""
    graph = c["graph"]
    a, b, cc, d, e = c["names"]
    points = figure_points(graph)
    assert_de_parallel_to_bc_loosely(points, b, cc, d, e)
    length = {
        name: length_of(graph, ends)
        for name, ends in (("AD", (a, d)), ("DB", (d, b)), ("AE", (a, e)), ("EC", (e, cc)))
    }
    assert length["AD"] / length["DB"] == near(length["AE"] / length["EC"])
    assert length["AD"] + length["DB"] == near(length_of(graph, (a, b)))
    return length


def assert_de_parallel_to_bc_loosely(points, b, c, d, e):
    de = (points[e][0] - points[d][0], points[e][1] - points[d][1])
    bc = (points[c][0] - points[b][0], points[c][1] - points[b][1])
    assert cross(de, bc) / (math.hypot(*de) * math.hypot(*bc)) == pytest.approx(0, abs=1e-4)


def assert_g10_figure_parallel(c):
    parts_in_figure(c)
    assert_x_is_the_answer(c)
    assert len(figure_labels(c["graph"])) == 4


def assert_g10_figure_parallel_algebra(c):
    length = parts_in_figure(c)
    unknown, whole = answers_in(c)
    assert_drawn_to_scale(c["graph"], unknown)
    assert sum("x" in text for _, text in figure_labels(c["graph"])) == 2
    assert length["AD"] + length["DB"] == near(whole)


def assert_g10_figure_midsegment(c):
    graph = c["graph"]
    length = parts_in_figure(c)
    a, b, cc, d, e = c["names"]
    assert length["AD"] == near(length["DB"]) and length["AE"] == near(length["EC"])
    assert length_of(graph, (d, e)) == near(length_of(graph, (b, cc)) / 2)
    assert_x_is_the_answer(c)
    figure = graph["figure"]
    ticks = [item for shape in figure["triangles"] for item in shape["ticks"]] + figure["cuts"]["ticks"]
    marked = {count: [length_of(graph, t["side"]) for t in ticks if t["count"] == count] for count in (1, 2)}
    assert len(ticks) == 4 and all(pair == [near(pair[0])] * 2 for pair in marked.values())


def assert_g10_figure_transversals(c):
    graph = c["graph"]
    first, second = c["names"]
    points = figure_points(graph)
    for left, right in zip(first, second, strict=True):
        assert points[left][1] == near(points[right][1])
    ratios = []
    for p, q, r in (first, second):
        assert length_of(graph, (p, q)) + length_of(graph, (q, r)) == near(length_of(graph, (p, r)))
        ratios.append(length_of(graph, (p, q)) / length_of(graph, (q, r)))
    assert ratios[0] == near(ratios[1])
    assert_x_is_the_answer(c)
    assert len(figure_labels(graph)) == 4


FIGURE_CHECKS = {
    "g10_figure_criterion": assert_g10_figure_criterion,
    "g10_figure_similar": assert_g10_figure_similar,
    "g10_figure_crossed": assert_g10_figure_crossed,
    "g10_figure_shadow": assert_g10_figure_shadow,
    "g10_figure_leg": assert_g10_figure_leg,
    "g10_figure_altitude": assert_g10_figure_altitude,
    "g10_figure_statement": assert_g10_figure_statement,
    "g10_figure_parallel": assert_g10_figure_parallel,
    "g10_figure_parallel_algebra": assert_g10_figure_parallel_algebra,
    "g10_figure_midsegment": assert_g10_figure_midsegment,
    "g10_figure_transversals": assert_g10_figure_transversals,
}


CHECKS = {
    **FIGURE_CHECKS,
    "g10_line_read": assert_g10_line_read,
    "g10_line_choice": assert_g10_line_choice,
    "g10_line_draw": assert_g10_line_draw,
    "rational_equation": assert_rational_equation,
    "excluded_values": assert_excluded_values,
    "work_rate": assert_work_rate,
    "system": assert_system,
    "inequality": assert_inequality,
    "circle": assert_circle,
    "circle_position": assert_circle_position,
    "criterion": assert_criterion,
    "similar_sides": assert_similar_sides,
    "similar_algebra": assert_similar_algebra,
    "proportion": assert_proportion,
    "altitude": assert_altitude,
    "geometric_mean": assert_geometric_mean,
    "similar_right_proportion": assert_similar_right_proportion,
    "similarity_statement": assert_similarity_statement,
    "parallel_division": assert_parallel_division,
    "midsegment": assert_midsegment,
    "medial_perimeter": assert_medial_perimeter,
    "parallel_algebra": assert_parallel_algebra,
    "transversals": assert_transversals,
    "roots": assert_roots,
    "solution_count": assert_solution_count,
    "sign_change": assert_sign_change,
    "approx_root": assert_approx_root,
    "rectangle": assert_rectangle,
    "factored_axis": assert_factored_axis,
    "factored_point": assert_factored_point,
    "radical": assert_radical,
    "perfect_square": assert_perfect_square,
    "value": assert_value,
    "parabola_shape": assert_parabola_shape,
    "parabola_monotone": assert_parabola_monotone,
    "vertex": assert_vertex,
    "vertex_point": assert_vertex_point,
    "translation": assert_translation,
    "table_rule": assert_table_rule,
    "vertical_shift": assert_vertical_shift,
    "horizontal_shift": assert_horizontal_shift,
    "mirror_point": assert_mirror_point,
    "standard_features": assert_standard_features,
    "parabola_extreme": assert_parabola_extreme,
    "compare_maxima": assert_compare_maxima,
    "shape_signs": assert_shape_signs,
    "second_derivative_test": assert_second_derivative_test,
    "sketch_summary": assert_sketch_summary,
    "graph_shape": assert_graph_shape,
    "continuity_bool": assert_continuity_bool,
    "continuity2": assert_continuity2,
    "differentiable": assert_differentiable,
    "avg_instant": assert_avg_instant,
    "tangent": assert_tangent,
    "zeros": assert_zeros,
    "implicit_expr": assert_implicit_expr,
    "graph_limit": assert_graph_limit,
    "graph_discontinuity": assert_graph_discontinuity,
    "graph_tangent": assert_graph_tangent,
    "graph_sign": assert_graph_sign,
    "graph_extremum": assert_graph_extremum,
    "graph_concavity": assert_graph_concavity,
    "graph_options": assert_graph_options,
    "limit": assert_limit,
    "derivative": assert_derivative,
    "function": assert_function,
    "implicit": assert_implicit,
    "monotonic": assert_monotonic,
    "local": assert_local,
    "absolute": assert_absolute,
    "inflection": assert_inflection,
    "concavity": assert_concavity,
    "optimum": assert_optimum,
    "turning": assert_turning,
    "surface": assert_surface,
    "one_sided": assert_one_sided,
    "continuity": assert_continuity,
    "average": assert_average,
    "table_limit": assert_table_limit,
    "infinite_side": assert_infinite_side,
    "removable": assert_removable,
    "discontinuities": assert_discontinuities,
    "implicit_second": assert_implicit_second,
    "graph_runs": assert_graph_runs,
    "graph_corners": assert_graph_corners,
    "critical_dne": assert_critical_dne,
    "monotone_pieces": assert_monotone_pieces,
    "extrema": assert_extrema,
    "absolute_line": assert_absolute_line,
    "g10_graph_rule": assert_g10_graph_rule,
    "g10_graph_choice": assert_g10_graph_choice,
    "g10_graph_vertex": assert_g10_graph_vertex,
    "g10_graph_roots": assert_g10_graph_roots,
    "g10_graph_root_count": assert_g10_graph_root_count,
    "g10_graph_system": assert_g10_graph_system,
    "g10_graph_inequality": assert_g10_graph_inequality,
    "g10_draw_vertex": assert_g10_draw_vertex,
    "g10_draw_axis": assert_g10_draw_axis,
    "g10_draw_solve": assert_g10_draw_solve,
    "g10_draw_intercepts": assert_g10_draw_intercepts,
    "g10_draw_system": assert_g10_draw_system,
    "g10_graph_circle": assert_g10_graph_circle,
    "g10_graph_circle_equation": assert_g10_graph_circle_equation,
    "g10_graph_circle_choice": assert_g10_graph_circle_choice,
    "g10_draw_circle": assert_g10_draw_circle,
    "concave_set": assert_concave_set,
    "inflections": assert_inflections,
    "antiderivative": assert_antiderivative,
    "initial_value": assert_initial_value,
    "motion": assert_motion,
    "partial_fraction": assert_partial_fraction,
    "definite": assert_definite,
    "integral_properties": assert_integral_properties,
    "integral_function": assert_integral_function,
    "area": assert_area,
    "enclosed": assert_enclosed,
    "region": assert_region,
    "volume": assert_volume,
    "net_change": assert_net_change,
    "free_fall": assert_free_fall,
    "displacement_from_acceleration": assert_displacement_from_acceleration,
    "ode": assert_ode,
    "implicit_ode": assert_implicit_ode,
    "drawn_semicircle": assert_drawn_semicircle,
    "drawn_parabola_area": assert_drawn_parabola_area,
    "drawn_below_axis": assert_drawn_below_axis,
    "drawn_crossing_axis": assert_drawn_crossing_axis,
    "drawn_two_functions": assert_drawn_two_functions,
    "drawn_separate_curves": assert_drawn_separate_curves,
    "drawn_enclosed": assert_drawn_enclosed,
    "drawn_switching": assert_drawn_switching,
    "drawn_composite": assert_drawn_composite,
    "drawn_chord_triangle": assert_drawn_chord_triangle,
    "drawn_volume_root": assert_drawn_volume_root,
    "drawn_volume_line": assert_drawn_volume_line,
    "drawn_volume_parabola": assert_drawn_volume_parabola,
    "drawn_cone": assert_drawn_cone,
    "drawn_rates_meet": assert_drawn_rates_meet,
    "drawn_limited_growth": assert_drawn_limited_growth,
    "vector": assert_vector,
    "vector_scalar": assert_vector_scalar,
    "complex": assert_complex,
    "complex_scalar": assert_complex_scalar,
    "drawn_complex_point": assert_drawn_complex_point,
    "drawn_complex_conjugate_options": assert_drawn_complex_conjugate_options,
    "drawn_complex_modulus": assert_drawn_complex_modulus,
    "drawn_complex_parallelogram_sum": assert_drawn_complex_parallelogram_sum,
    "drawn_complex_parallelogram_difference": assert_drawn_complex_parallelogram_difference,
    "drawn_complex_distance": assert_drawn_complex_distance,
    "drawn_complex_polar": assert_drawn_complex_polar,
    "drawn_complex_product": assert_drawn_complex_product,
    "drawn_complex_power": assert_drawn_complex_power,
    "drawn_complex_negative_root": assert_drawn_complex_negative_root,
    "drawn_complex_unity_options": assert_drawn_complex_unity_options,
    "drawn_vector_segment": assert_drawn_vector_segment,
    "drawn_vector_equivalent": assert_drawn_vector_equivalent,
    "drawn_vector_polar": assert_drawn_vector_polar,
    "drawn_vector_heading": assert_drawn_vector_heading,
    "drawn_vector_direction": assert_drawn_vector_direction,
    "drawn_vector_combination": assert_drawn_vector_combination,
    "drawn_vector_combination_options": assert_drawn_vector_combination_options,
    "drawn_vector_parallelogram": assert_drawn_vector_parallelogram,
    "drawn_vector_boat": assert_drawn_vector_boat,
    "drawn_vector_difference": assert_drawn_vector_difference,
    "drawn_vector_angle": assert_drawn_vector_angle,
    "drawn_normal_shaded": assert_drawn_normal_shaded,
    "drawn_normal_options": assert_drawn_normal_options,
    "drawn_normal_units_shaded": assert_drawn_normal_units_shaded,
    "drawn_normal_units_options": assert_drawn_normal_units_options,
    "random_variable": assert_random_variable,
    "discrete": assert_discrete,
    "binomial": assert_binomial,
    "binomial_setup": assert_binomial_setup,
    "normal": assert_normal,
}


DRAWN_COMPLEX = [fn for _, fn in ALL if fn.__module__.endswith("complex_graph_problems")]


def test_every_complex_drawing_has_its_own_check_type():
    """لكل صيغة رسم من الوحدة 7 نوع فحص `drawn_complex_*` مستقل، ورسمها باسمي المحورين «حقيقي» و«تخيلي»."""
    assert len(DRAWN_COMPLEX) == 11
    kinds = [fn(random.Random(0)).check["type"] for fn in DRAWN_COMPLEX]
    assert len(set(kinds)) == len(kinds) and all(k.startswith("drawn_complex_") for k in kinds)
    for fn in DRAWN_COMPLEX:
        problem = fn(random.Random(1))
        for drawing in (problem.graph, *problem.option_graphs):
            if drawing:
                assert drawing["axis_names"] == UNIT7_AXES


def contradicted(check):
    """الفحص نفسه برسم يخالف السؤال: يُبدَّل الخيار الصحيح بأول مشتتّ، أو يُزاح قوس، أو تُزاح نقطة موسومة."""
    broken = dict(check)
    if "options" in check:
        options = list(check["options"])
        options[0], options[1] = options[1], options[0]
        broken["options"] = options
    else:
        drawing = copy.deepcopy(check["graph"])
        if drawing.get("angles"):
            drawing["angles"][0][3] = (drawing["angles"][0][3] + 45) % 360
        elif drawing.get("regions"):  # تُزاح المنطقة المظلّلة وحدها فيفارق حدّها العلوي المنحنى
            drawing["regions"][0] = [[px + 1, py] for px, py in drawing["regions"][0]]
        else:  # لا قوس: تُزاح نقطة موسومة إلى موضع آخر
            drawing["dot_labels"][-1][0] += 1
        broken["graph"] = drawing
    return broken


@pytest.mark.parametrize("generator", DRAWN_COMPLEX, ids=[fn.__name__ for fn in DRAWN_COMPLEX])
def test_complex_checks_reject_a_drawing_that_contradicts_the_question(generator):
    """الفحص يقرأ الرسم فعلًا: ينقل أحد الرسم (نقطة أو قوس أو خيار) فيفشل، لا يمرّ لأن الجواب نفسه صحيح."""
    check = generator(random.Random(2)).check
    CHECKS[check["type"]](check)  # سليمة قبل العبث
    with pytest.raises(AssertionError):
        CHECKS[check["type"]](contradicted(check))


DRAWN_VECTOR = [fn for _, fn in ALL if fn.__module__.endswith("vector_graph_problems")]
GEOGRAPHIC_FORMS = {"velocity_from_heading_graph", "boat_resultant_from_graph"}
# المثال الذي تقيسه كل صيغة رسم من الوحدة 6 (الأمثلة البيانية التسعة)
DRAWN_VECTOR_EXAMPLES = {
    ("6.1", 1): {"segment_form_from_graph", "equivalent_segment_from_graph"},
    ("6.1", 4): {"components_from_arrow_with_angle"},
    ("6.1", 5): {"velocity_from_heading_graph"},
    ("6.1", 6): {"direction_angle_from_graph"},
    ("6.2", 2): {"linear_combination_from_graph", "linear_combination_graph_choice"},
    ("6.2", 3): {"parallelogram_vertex_from_graph"},
    ("6.2", 4): {"boat_resultant_from_graph"},
    ("6.2", 5): {"difference_magnitude_from_graph"},
    ("6.3", 3): {"angle_between_from_graph"},
}


def test_every_vector_drawing_has_its_own_check_type():
    """لكل صيغة رسم من الوحدة 6 نوع فحص `drawn_vector_*` مستقل، ورسمها بمقياس واحد، واسما محوريها الافتراضيان إلا في
    المثالين الجغرافيين («شرق» و«شمال»)، ولكل مثال من الأمثلة التسعة صيغة منها."""
    assert len(DRAWN_VECTOR) == 11
    kinds = [fn(random.Random(0)).check["type"] for fn in DRAWN_VECTOR]
    assert len(set(kinds)) == len(kinds) and all(k.startswith("drawn_vector_") for k in kinds)
    for fn in DRAWN_VECTOR:
        problem = fn(random.Random(1))
        names = list(GEOGRAPHIC_AXES) if fn.__name__ in GEOGRAPHIC_FORMS else None
        for drawing in (problem.graph, *problem.option_graphs):
            if drawing:
                plane_of(drawing, names)
    by_example = {}
    for lesson, fn in ALL:
        if fn.__module__.endswith("vector_graph_problems"):
            by_example.setdefault((lesson, skill_example(GRADE12_S2_SLUG, lesson, fn.__name__)), set()).add(
                fn.__name__
            )
    assert by_example == DRAWN_VECTOR_EXAMPLES


@pytest.mark.parametrize("generator", DRAWN_VECTOR, ids=[fn.__name__ for fn in DRAWN_VECTOR])
def test_vector_checks_reject_a_drawing_that_contradicts_the_question(generator):
    """الفحص يقرأ الرسم فعلًا: ينقل أحد الرسم (نقطة أو قوس أو خيار) فيفشل، لا يمرّ لأن الجواب نفسه صحيح."""
    check = generator(random.Random(2)).check
    CHECKS[check["type"]](check)  # سليمة قبل العبث
    with pytest.raises(AssertionError):
        CHECKS[check["type"]](contradicted(check))


DRAWN_NORMAL = [fn for _, fn in ALL if fn.__module__.endswith("normal_graph_problems")]
# المثال الذي تقيسه كل صيغة رسم من الوحدة 8 (المثالان البيانيان)
DRAWN_NORMAL_EXAMPLES = {
    ("8.4", 2): {"shaded_standard_area", "shaded_standard_area_choice"},
    ("8.4", 4): {"units_shaded_area", "units_shaded_choice"},
}


def test_every_normal_drawing_has_its_own_check_type():
    """لكل صيغة رسم من الوحدة 8 نوع فحص `drawn_normal_*` مستقل، ومنحناها كثافة معيارية بنافذة صحيحة تحوي $[-4, 4]$
    واسما محورها «z» و«f»، ولكل من المثالين البيانيين صيغتان منها."""
    assert len(DRAWN_NORMAL) == 4
    kinds = [fn(random.Random(0)).check["type"] for fn in DRAWN_NORMAL]
    assert len(set(kinds)) == len(kinds) and all(k.startswith("drawn_normal_") for k in kinds)
    for fn in DRAWN_NORMAL:
        problem = fn(random.Random(1))
        drawings = [d for d in (problem.graph, *problem.option_graphs) if d]
        assert drawings and (problem.graph is None) == bool(problem.option_graphs)
        for drawing in drawings:
            normal_curve_constant(drawing)
    by_example = {}
    for lesson, fn in ALL:
        if fn.__module__.endswith("normal_graph_problems"):
            by_example.setdefault((lesson, skill_example(GRADE12_S2_SLUG, lesson, fn.__name__)), set()).add(
                fn.__name__
            )
    assert by_example == DRAWN_NORMAL_EXAMPLES


@pytest.mark.parametrize("generator", DRAWN_NORMAL, ids=[fn.__name__ for fn in DRAWN_NORMAL])
def test_normal_checks_read_the_drawing_across_seeds(generator):
    """الفحص يجتاز على بذور كثيرة، ويفشل برسم يخالف السؤال (منطقة مزاحة أو خيار مبدَّل)."""
    for seed in range(40):
        CHECKS[generator(random.Random(seed)).check["type"]](generator(random.Random(seed)).check)
    check = generator(random.Random(2)).check
    with pytest.raises(AssertionError):
        CHECKS[check["type"]](contradicted(check))


def test_a_hairline_region_fails_the_drawn_check():
    """ناتج #365 للبذرة 47: $X\\sim N(420, 1600)$ بين 0.42 و0.46 كجم، فدرجتاه 0 و1، ومشتتّ القسمة على التباين فيه منطقة
    من 0 إلى 0.03 كما رسمها #365 (يُبنى بصيغته من المعطيات). قمتها 4 فيجتاز فحص الارتفاع ويفشله فحص العرض وحده،
    والمولّد يرفضها، وناتج البذرة نفسها الآن يجتاز الفحص."""
    s, za, zb = 40, Fraction(0), Fraction(1)
    hairline = ((half_up(za / s, 2), half_up(zb / s, 2)),)
    assert hairline == ((Fraction(0), Fraction(3, 100)),)
    assert not legible(hairline)
    with pytest.raises(AssertionError, match=r"\(0\.0, 0\.03\)"):
        drawn_regions(shade(hairline))
    problem = units_shaded_choice(random.Random(47))
    CHECKS[problem.check["type"]](problem.check)


def reached(generator, wanted, limit=4000):
    """المناطق (مرتبة، بحدود عددية) التي ولّدتها `generator` من بين `wanted` على بذور متتالية، وتتوقف حين تكتمل."""
    wanted = {tuple((float(a), float(b)) for a, b in regions) for regions in wanted}
    found, kinds = set(), set()
    for seed in range(limit):
        problem = generator(random.Random(seed))
        found.add(tuple(drawn_regions(problem.graph or problem.option_graphs[0])))
        kinds.update(problem.wrong_kinds)
        if wanted <= found and seed >= 600:
            break
    return wanted - found, kinds


def unit_cases():
    """كل فترة أو ذيلين حدّاهما من نقاط الرسم ومقروءان، كما يولّدهما المثال 4."""
    cases = []
    for a, b in itertools.combinations(NORMAL_POINTS, 2):
        for regions in (((a, b),), ((-NORMAL_EDGE_F, a), (b, NORMAL_EDGE_F))):
            if legible(regions):
                cases.append(regions)
    return cases


NORMAL_EDGE_F = Fraction(NORMAL_EDGE)


def test_every_listed_normal_case_is_generated():
    """كل حالة مدرجة تُولَّد (أو محذوفة صراحة بسببها): الحالات الـ21 للخيارات، وحالات الرسم المعطى، وحالات المثال 4."""
    assert reached(shaded_standard_area_choice, [regions for _, regions in CHOICE_CASES])[0] == set()
    assert reached(shaded_standard_area, [regions for _, regions, _ in GIVEN_CASES])[0] == set()
    # ومنها المناطق التي مساحتها قرب 0.5 أو 1 فتتلاصق فيها مشتتات الجدول: $P(Z<0)$ و$P(Z>0)$ و$P(-3<Z<3)$ وأخواتها
    given = {regions for _, regions, _ in GIVEN_CASES}
    for low, high in ((-4, 0), (-4, 3), (-3, 0), (-3, 3), (-3, 4), (0, 3), (0, 4)):
        assert ((Fraction(low), Fraction(high)),) in given, (low, high)
    listed = [regions for regions in unit_cases() if regions not in UNITS_NO_DISTRACTORS]
    assert reached(units_shaded_area, listed)[0] == set()
    assert reached(units_shaded_choice, unit_cases())[0] == set()


@pytest.mark.parametrize("tails", [True, False], ids=["tails", "between"])
def test_every_listed_distractor_kind_of_the_unit_options_appears(tails):
    """مشتتّات «اختر الشكل» للمثال 4 تُختار من قائمتها كلها لا من أولها: كل نوع في قائمة الفرع (مقروءة من مصدرها
    `unit_option_pool`) يظهر في مسائل ذلك الفرع وحده."""
    listed = {kind for kind, _ in unit_option_pool(tails, Fraction(-1), Fraction(1), 10)}
    seen = set()
    for seed in range(1500):
        problem = units_shaded_choice(random.Random(seed))
        if (len(drawn_regions(problem.option_graphs[0])) == 2) == tails:
            seen.update(problem.wrong_kinds)
        if seen == listed:
            break
    assert seen == listed, listed - seen


DRAWN_UNIT5 = [
    (lesson, fn)
    for lesson, fn in ALL
    if fn.__module__.endswith("definite_integral_graph_problems") and fn.__name__.endswith("_from_graph")
]


def stem_curves(stem):
    """المعادلات $y=...$ و$I(t)=...$ و$C(t)=...$ المكتوبة في نص السؤال: (تعابير في $x$، وأسماء ثوابت تُرسم مستقيمًا
    كـ $y=M$). ما سواهما خطأ صريح لا يُسقط بصمت."""
    rules = (*standard_transformations, implicit_multiplication_application)
    found, named = [], []
    for text in re.findall(r"\$(?:y|I\(t\)|C\(t\))=([^$]*)\$", stem):
        s = text.replace(r"\left", "").replace(r"\right", "").replace(r"\,", " ")
        s = re.sub(r"\^\{([^{}]*)\}", r"**(\1)", s)
        s = re.sub(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}", r"((\1)/(\2))", s)
        s = re.sub(r"\\sqrt\{([^{}]*)\}", r"sqrt(\1)", s)
        s = s.replace(r"\cdot", "*").replace("{", "(").replace("}", ")")
        expr = parse_expr(s, local_dict={"x": x, "t": x, "sqrt": sp.sqrt}, transformations=rules)
        if expr.free_symbols <= {x}:
            found.append(expr)
        else:
            assert isinstance(expr, sp.Symbol), f"معادلة في السؤال لا تُقرأ تعبيرًا في x ولا ثابتًا مسمّى: {text}"
            named.append(str(expr))
    return found, named


# صيغ يُقرأ منحناها من الرسم وحده ولا يُكتب في السؤال، بسببها
READ_FROM_DRAWING = {
    "cone_volume_from_graph": "الوتر يُقرأ من رأسي المثلث المرسومين، والسؤال يصف المثلث لا معادلته",
}


def same_curve(first, second, lo, hi):
    return all(
        abs(first(lo + (hi - lo) * i / 6) - second(lo + (hi - lo) * i / 6)) < 1e-9 for i in range(1, 6)
    )


@pytest.mark.parametrize(("lesson", "generator"), DRAWN_UNIT5, ids=[fn.__name__ for _, fn in DRAWN_UNIT5])
def test_drawn_unit5_stem_and_check_describe_the_same_drawing(lesson, generator):
    """الرسم في المسألة هو الرسم في check، والمعادلات المكتوبة في السؤال هي المنحنيات المرسومة في الاتجاهين: كل معادلة
    في السؤال مرسومة، وكل منحنى في check مكتوب في السؤال إلا ما يُقرأ من الرسم بسببه (`READ_FROM_DRAWING`). ومعطيات
    النمو المحدود (المعامل والحد الأقصى) تُقرأ من السؤال والرسم وتطابق check."""
    for seed in range(30):
        problem = generator(random.Random(seed))
        c = problem.check
        assert problem.graph is not None and problem.graph == c["graph"]
        written, named = stem_curves(problem.stem)
        drawn = [(mp_fn(sp.sympify(e)), float(lo), float(hi)) for e, lo, hi in c.get("curves", ())]
        for expr in written:
            f = mp_fn(expr)
            assert any(same_curve(f, g, lo, hi) for g, lo, hi in drawn), (seed, problem.stem)
        if generator.__name__ not in READ_FROM_DRAWING:
            for g, lo, hi in drawn:
                assert any(same_curve(mp_fn(e), g, lo, hi) for e in written), (seed, problem.stem)
        if c["type"] == "drawn_limited_growth":
            rate = re.search(r"\\dfrac\{dy\}\{dt\}=([\d.]+)\\left\(M-y\\right\)", problem.stem)
            assert rate and sp.Rational(rate.group(1)) == c["k"], (seed, problem.stem)
            ((start, end),) = c["graph"]["lines"]
            assert named == ["M"] and start[1] == end[1] == c["M"], (seed, problem.stem)
        else:
            assert not named and drawn, (seed, problem.stem)


@pytest.mark.parametrize(("lesson", "generator"), ALL, ids=IDS)
def test_answers_are_correct(lesson, generator):
    for seed in SEEDS:
        problem = generator(random.Random(seed))
        CHECKS[problem.check["type"]](problem.check)


# معامل الواحد مكتوبًا قبل رمز («$+1u$» و«$-1x$» و«$=1a$» و«$-1\sin$» و«$-1(x+1)$») أو أس الواحد («$\cos^{1}$»)؛ والواحد
# عددًا في جداء أعداد («$1(0.2)$» و«$1(\frac{1}{4})$») أو قبل علاقة أو فاصل مقبول (قرار المالك 2026-12-07)
_KEEPS_ONE = (
    r"frac|dfrac|tfrac|cdot|times|leq?|geq?|neq?|approx|quad|qquad|pm|mp|right|left|text|circ|end|rangle|ldots|cdots"
    r"|dots|div|to|in|lt|gt|mathrm|[,;:!%|\\\s{}()\[\]]"
)
UNIT_COEFFICIENT = re.compile(
    r"(?<![\d.\w{^_])1(?=[a-zA-Z]|\\(?!" + _KEEPS_ONE + r")|\((?:\\[a-zA-Z]++|[^()a-zA-Z\\])*[a-zA-Z])"
    # أس الواحد على رمز أو دالة أو قوس فيه رمز؛ لا على عدد في تعويض قاعدة («$(0.75)^{1}$» و«$e^{1}$») ولا حدّ تكامل
    r"|(?:\\[a-zA-Z]+|(?<![\\a-zA-Z])[a-df-zA-Z]|\([^()]*[a-zA-Z][^()]*\))\^(?:\{1\}|1(?![\d./]))"
)


def test_unit_coefficient_pattern():
    for bad in (
        "u^{3/2}+1u^{1/2}",
        "y=-1x^3",
        "=1a-3",
        r"(-1\sin(x))",
        "-1(x + 1)",
        r"2\cos^{1}(x)",
        "+1t",
        r"2(x^{2} + 3)^{1}\cdot 2x",
    ):
        assert UNIT_COEFFICIENT.search(bad), bad
    for good in (
        "0(0.2)+1(0.2)",
        r"1(\frac{1}{4})",
        r"x=-1\pm\sqrt{3}",
        "x^{-1}",
        "x^{1/2}",
        "a_1x",
        "0.1x",
        "21x",
        "x=1",
        r"\int_{-1}^{1} f(x)\,dx",
        r"{}_{5}C_{4}(0.25)^{4}(0.75)^{1}",
        "200-10e^{1}",
    ):
        assert not UNIT_COEFFICIENT.search(good), good


@pytest.mark.parametrize(("lesson", "generator"), ALL, ids=IDS)
def test_no_unit_coefficient_is_written(lesson, generator):
    """المعامل ±1 قبل رمز يُكتب إشارته وحدها في السؤال والبدائل والخطوات (`signed_coefficient` و`coefficient`)."""
    for seed in SEEDS:
        problem = generator(random.Random(seed))
        texts = [problem.stem, problem.mcq_stem, problem.answer, *problem.wrong, *problem.steps]
        found = [f for t in texts for f in re.findall(r"\$[^$]*\$", t) if UNIT_COEFFICIENT.search(f)]
        assert not found, (seed, found[0])


@pytest.mark.parametrize(("lesson", "generator"), ALL, ids=IDS)
def test_problem_shape(lesson, generator):
    for seed in SEEDS:
        problem = generator(random.Random(seed))
        text = " ".join([problem.stem, problem.answer, *problem.wrong, *problem.steps])
        assert problem.lesson == lesson
        assert problem.level in {"K", "A", "R"}
        assert problem.steps
        assert text.count("$") % 2 == 0, text
        assert not any(bad in text for bad in ("zoo", "nan", "None"))
        if problem.mcq_ok:
            assert len(set(problem.wrong)) == 3, (seed, problem.answer, problem.wrong)
            assert problem.answer not in problem.wrong
        if problem.answer_graph is not None:  # «مثّل بيانيًا»: شبكة فارغة للطالب، والمنحنى في رسم الإجابة وحده
            assert problem.graph is not None and not problem.graph["curves"] and not problem.graph["dots"]
            assert problem.graph["window"] == problem.answer_graph["window"]
            assert not problem.graph.get("intervals")
            assert_graph_in_window(problem.answer_graph)
        elif problem.graph is not None:
            assert_graph_in_window(problem.graph)
        for option in problem.option_graphs:
            assert_graph_in_window(option)
        assert problem.mcq_ok or problem.essay_ok


FIGURE_VARIANTS = (
    "similarity_criterion_from_figure",
    "missing_side_from_figure",
    "missing_side_in_crossed_triangles",
    "height_from_shadow_figure",
    "similarity_statement_from_figure",
    "leg_from_projection_figure",
    "altitude_mean_from_figure",
    "segment_from_parallel_figure",
    "parallel_find_x_from_figure",
    "midsegment_from_figure",
    "transversals_from_figure",
)


def drawn_texts(layout):
    """صناديق كل النصوص المرسومة (أسماء الرؤوس والنقاط وتسميات الأضلاع والزوايا)."""
    groups = [layout["cuts"], *layout["shapes"]]
    return [
        item[-1]
        for group in groups
        for key in ("names", "labels", "angle_labels")
        for item in group.get(key, [])
    ]


def drawn_lines(layout):
    """كل قطعة مستقيمة مرسومة: الأضلاع والقطع والعلامات."""
    paths = []
    for shape in layout["shapes"]:
        paths += shape["outline"] + shape["squares"] + shape["parallels"] + shape["ticks"]
        paths += [points for _, points in shape["arcs"]]
    cuts = layout["cuts"]
    paths += cuts["lines"] + cuts["ticks"] + cuts["parallels"]
    paths += [points for _, points in cuts["squares"] + cuts["arcs"]]
    return [line for path in paths for line in itertools.pairwise(path)]


@pytest.mark.parametrize("name", FIGURE_VARIANTS)
def test_figure_variant_is_true_to_scale_and_readable_over_200_seeds(name):
    ((lesson, generator),) = [(lesson, fn) for lesson, fn in ALL if fn.__name__ == name]
    for seed in range(200):
        problem = generator(random.Random(seed))
        graph = problem.graph
        assert problem.lesson == lesson and graph["kind"] == "triangle"
        CHECKS[problem.check["type"]](problem.check)
        assert problem.check["graph"] is graph and problem.check["answer"] == problem.answer
        assert problem.mcq_ok != problem.essay_ok
        for _, text in figure_labels(graph):
            assert len(text) <= LABEL_LENGTH and set(text) <= LABEL_CHARS, text
        assert "X" not in figure_points(graph)  # مجهول الرسم x
        figure = graph["figure"]
        assert texts_stay_close(figure), seed
        for side in (TRIANGLE_SIDE, TRIANGLE_SIDE_COMPACT):
            layout = triangle_layout(figure["triangles"], side, LABEL_CHAR_WIDTH, figure["cuts"])
            far = {text: reach for text, reach in text_gaps(figure, layout).items() if reach > TEXT_REACH}
            assert not far, (seed, side)
            overlapping = [
                pair for pair in itertools.combinations(drawn_texts(layout), 2) if boxes_overlap(*pair)
            ]
            assert not overlapping, (seed, side)
            crossed_out = [
                box
                for box in drawn_texts(layout)
                for line in drawn_lines(layout)
                if segment_hits_box(*line, box)
            ]
            assert not crossed_out, (seed, side)


SAMPLE_PROBLEM = Problem("3.5", "س", "ج", (), (), "K")


def labelled_transversals(middle: float) -> dict:
    """ثلاثة متوازيات وقاطعان بأجزاء مسمّاة؛ middle ارتفاع المتوازي الأوسط من 5."""
    shape = Transversals((5, middle, 0), ((1, 5), (0, 0)), ((4, 5), (6, 0)), ("ABC", "DEF"))
    shape.label_part("A", "B", "4").label_part("B", "C", "6").label_part("D", "E", "x").label_part(
        "E", "F", "9"
    )
    return shape.as_dict()


def test_figure_variant_is_drawn_again_until_it_reads():
    """الشكل المزدحم يُعاد توليده، وما لا يُقرأ أبدًا خطأ صريح لا رسم يضلّل."""
    crowded, clear = labelled_transversals(4), labelled_transversals(3)
    assert texts_stay_close(clear["figure"]) and not texts_stay_close(crowded["figure"])
    drawn = iter([crowded, crowded, clear])
    problem = readable(lambda rng: dataclasses.replace(SAMPLE_PROBLEM, graph=next(drawn)))(random.Random(0))
    assert problem.graph is clear and next(drawn, None) is None
    tries = []
    with pytest.raises(RuntimeError):
        readable(lambda rng: tries.append(1) or dataclasses.replace(SAMPLE_PROBLEM, graph=crowded))(
            random.Random(0)
        )
    assert len(tries) == READABLE_TRIES


def test_shadow_figure_text_agrees_with_its_nouns_and_solves_for_the_drawn_x():
    for target, its, known, known_its in SHADOW_SCENES:
        for noun, pronoun in ((target, its), (known, known_its)):
            head = noun.split()[0]
            assert pronoun == ("ها" if head.endswith("ة") or head == "عصا" else "ه"), noun
    (generator,) = [fn for _, fn in ALL if fn.__name__ == "height_from_shadow_figure"]
    seen = set()
    for seed in range(120):
        problem = generator(random.Random(seed))
        (scene,) = [
            scene
            for scene in SHADOW_SCENES
            if f"ارتفاع {scene[2]} وطول ظلّ{scene[3]} في المثلث الأصغر" in problem.stem
            and f"ارتفاع {scene[0]} وطول ظلّ{scene[1]} في المثلث الأكبر" in problem.stem
        ]
        seen.add(scene)
        # الرسم يسمّي الارتفاع x، فالحل به لا بمجهول آخر
        assert problem.answer.startswith("$x=") and problem.steps[-1] == f"إذن {problem.answer}."
        assert "y" not in "".join(problem.steps) and "{x}" in problem.steps[1]
    assert seen == set(SHADOW_SCENES)


def test_figure_criterion_shows_every_answer_and_names_change_with_the_seed():
    (generator,) = [fn for _, fn in ALL if fn.__name__ == "similarity_criterion_from_figure"]
    problems = [generator(random.Random(seed)) for seed in range(200)]
    assert {p.answer for p in problems} == {*CRITERIA.values(), NOT_SIMILAR}
    assert len({tuple(figure_points(p.graph)) for p in problems}) > 5


def solution_set(expr):
    """الحلول الحقيقية لمعادلة الخطوة (عبارتها = 0) بجذور عددية، لا بالطريقة التي بُنيت بها الخطوة."""
    found = []
    for root in sp.Poly(expr, x).nroots(n=30):
        value = complex(root)
        if abs(value.imag) < TOL and not any(abs(value.real - seen) < TOL for seen in found):
            found.append(value.real)
    return sorted(found)


def same_solutions(one, two):
    return len(one) == len(two) and one == pytest.approx(two, abs=TOL)


def assert_error_spotting(item):
    """الخطوة n صحيحة إن حفظت حلول ما قبلها (والمعادلة المعطاة قبل الأولى): الموسومة وحدها تغيّرها."""
    c = item.check
    truth = solution_set(c["given"])
    chain = [c["given"], *c["steps"]]
    assert len(c["steps"]) == len(item.steps) and 1 <= item.wrong_step <= len(item.steps)
    for n in range(1, len(chain)):
        kept = same_solutions(solution_set(chain[n]), solution_set(chain[n - 1]))
        assert kept == (n != item.wrong_step), (n, item.wrong_step, item.steps)
    # التصحيح يتبع ما قبل الخطوة الخاطئة ويعيد حلول المعادلة المعطاة، وهي الجواب المكتوب؛ والمعروض ينتهي بغيره
    assert same_solutions(solution_set(c["fixed"]), solution_set(chain[item.wrong_step - 1]))
    assert same_solutions(solution_set(c["fixed"]), truth)
    assert same_solutions(sorted(float(sp.N(root)) for root in c["roots"]), truth)
    assert not same_solutions(solution_set(chain[-1]), truth)
    assert item.correct_step != item.steps[item.wrong_step - 1]


def true_average_rate(c):
    f = c["f"]
    return ((f.subs(x, c["b"]) - f.subs(x, c["a"])) / (c["b"] - c["a"]),)


def true_leading_coefficient(c):
    """معامل القطع الذي رأسه vertex ويمرّ بـ point، بحل معادلة التعويض لا بقواعد الخطوات."""
    (h, k), (p, q), a = c["vertex"], c["point"], sp.Symbol("a")
    return tuple(sp.solve(a * (p - h) ** 2 + k - q, a))


def true_vertex(c):
    (h,) = sp.solve(sp.diff(c["f"], x), x)
    return (h, c["f"].subs(x, h))


def true_simplified_radical(c):
    """(المعامل، المجذور) لأبسط صورة للجذر التربيعي للعدد المعطى، بتبسيط sympy لا بخطوات المولّد."""
    coefficient, surd = sp.sqrt(c["square"]).as_coeff_Mul()
    return (coefficient, surd**2)


def true_discriminant_count(c):
    """(المميز، عدد الحلول الحقيقية المختلفة) من كثيرة الحدود نفسها."""
    poly = sp.Poly(c["f"], x)
    return (poly.discriminant(), len(set(poly.real_roots())))


def true_system_points(c):
    """نقطتا تقاطع المستقيم والقطع المكافئ (x₁، y₁، x₂، y₂) تصاعديًا، بحل النظام نفسه."""
    found = sorted(sp.solve(c["equations"], [x, y]))
    return tuple(value for point in found for value in point)


def true_inequality_solution(c):
    """(الجذر الأصغر، الأكبر، هل الحل بينهما، هل ينتمي الجذران) من مجموعة حل المتباينة نفسها."""
    relation = {"<": sp.Lt, ">": sp.Gt, "<=": sp.Le, ">=": sp.Ge}[c["op"]](c["f"], 0)
    solved = sp.solveset(relation, x, sp.S.Reals)
    low, high = sorted(sp.Poly(c["f"], x).real_roots())
    return (low, high, int(bool(solved.is_subset(sp.Interval(low, high)))), int(low in solved))


def true_circle_through_point(c):
    """(المركز، مربع المسافة بينه وبين النقطة) بهندسة sympy."""
    center = sp.Point(*c["center"])
    return (*c["center"], center.distance(sp.Point(*c["point"])) ** 2)


def true_similar_perimeter(c):
    """محيط المثلث المشابه: كل ضلع من تناسبه مع الضلع المعلوم، بحل التناسب لا بمعامل الخطوات."""
    side = sp.Symbol("side")
    return (sum(sp.solve(side * c["base"][0] - c["big"] * s, side)[0] for s in c["base"]),)


def true_leg_from_segments(c):
    """طول الساق من إحداثيات الشكل: ارتفاع C يجعل الزاوية عندها قائمة."""
    ad, db = c["segments"]
    h = sp.Symbol("h", positive=True)
    a, b, apex = sp.Matrix([0, 0]), sp.Matrix([ad + db, 0]), sp.Matrix([ad, h])
    (height,) = sp.solve((a - apex).dot(b - apex), h)
    end = a if c["leg"] == "AC" else b
    return ((end - apex).subs(h, height).norm(),)


def true_parallel_side(c):
    """AC من تناسب الجزء إلى الكل: AD/AB = AE/AC."""
    side = sp.Symbol("side")
    return tuple(sp.solve(c["AD"] * side - c["AE"] * (c["AD"] + c["DB"]), side))


VALUE_TRUTHS = {
    "similar_perimeter": true_similar_perimeter,
    "leg_from_segments": true_leg_from_segments,
    "parallel_side": true_parallel_side,
    "system_points": true_system_points,
    "inequality_solution": true_inequality_solution,
    "circle_through_point": true_circle_through_point,
    "average_rate": true_average_rate,
    "leading_coefficient": true_leading_coefficient,
    "vertex": true_vertex,
    "simplified_radical": true_simplified_radical,
    "discriminant_count": true_discriminant_count,
}


def rule_values(rule, known):
    """قيم خطوة من قاعدتها وقيم الخطوات التي قبلها (الرمز s<خطوة>_<موضع>)."""
    at = {sp.Symbol(f"s{i}_{j}"): value for i, row in enumerate(known, 1) for j, value in enumerate(row)}
    return tuple(sp.sympify(expr).subs(at) for expr in rule)


def same_values(one, two):
    return len(one) == len(two) and [float(v) for v in one] == pytest.approx([float(v) for v in two], abs=TOL)


def assert_value_chain(item):
    """الخطوة n صحيحة إن طابقت قاعدتها مطبَّقةً على القيم المعروضة قبلها: الموسومة وحدها تخالفها."""
    c = item.check
    shown, rules = c["steps"], c["rules"]
    truth = VALUE_TRUTHS[c["quantity"]](c)
    assert len(shown) == len(rules) == len(item.steps) and 1 <= item.wrong_step <= len(item.steps)
    for n in range(1, len(rules) + 1):
        follows = same_values(shown[n - 1], rule_values(rules[n - 1], shown[: n - 1]))
        assert follows == (n != item.wrong_step), (n, item.wrong_step, item.steps)
    # التصحيح قاعدة الخطوة على ما قبلها، وإكمال الحل منه بالقواعد يبلغ الجواب المحسوب من المعطيات مباشرة
    known = list(shown[: item.wrong_step - 1])
    assert same_values(c["fixed"], rule_values(rules[item.wrong_step - 1], known))
    known.append(c["fixed"])
    for rule in rules[item.wrong_step :]:
        known.append(rule_values(rule, known))
    assert same_values(known[-1], truth)
    assert not same_values(shown[-1], truth)
    assert item.correct_step != item.steps[item.wrong_step - 1]


SPOTTING = [(lesson, fn) for (_, lesson), fns in ERROR_SPOTTING.items() for fn in fns]
SPOTTING_CHECKS = {"error_spotting": assert_error_spotting, "error_spotting_values": assert_value_chain}


@pytest.mark.parametrize("lesson", ["1.1", "1.2", "1.3"])
def test_error_spotting_covers_every_lesson_of_grade10_unit_one(lesson):
    assert ERROR_SPOTTING.get((GRADE10_SLUG, lesson)), lesson


@pytest.mark.parametrize("lesson", ["2.1", "2.2", "2.3", "2.6"])
def test_error_spotting_covers_first_lessons_of_grade10_unit_two(lesson):
    assert ERROR_SPOTTING.get((GRADE10_SLUG, lesson)), lesson


@pytest.mark.parametrize("lesson", ["2.7", "2.8", "2.9", "2.10"])
def test_error_spotting_covers_last_lessons_of_grade10_unit_two(lesson):
    assert ERROR_SPOTTING.get((GRADE10_SLUG, lesson)), lesson


@pytest.mark.parametrize("lesson", ["3.3", "3.4", "3.5"])
def test_error_spotting_covers_every_lesson_of_grade10_unit_three(lesson):
    assert ERROR_SPOTTING.get((GRADE10_SLUG, lesson)), lesson


def test_error_spotting_has_a_grade10_variant_outside_the_paper_registry():
    """صيغ «اكتشف الخطأ» في سجلّها وحده: لا تدخل اختيار الأوراق ولا بصمة الصيغ القائمة."""
    assert any(course == GRADE10_SLUG for course, _ in ERROR_SPOTTING)
    registered = {fn for fns in REGISTRY.values() for fn in fns}
    assert not registered & {fn for _, fn in SPOTTING}


@pytest.mark.parametrize(("lesson", "generator"), SPOTTING, ids=[fn.__name__ for _, fn in SPOTTING])
def test_error_spotting_plants_exactly_one_wrong_step(lesson, generator):
    seen = set()
    for seed in SEEDS:
        item = generator(random.Random(seed))
        SPOTTING_CHECKS[item.check["type"]](item)
        seen.add((item.wrong_step, item.error_kind))
        text = " ".join([item.stem, item.answer, item.correct_step, *item.steps])
        assert item.lesson == lesson and item.level in {"K", "A", "R"}
        assert item.error_kind in ERROR_KINDS
        assert text.count("$") % 2 == 0, text
        assert not any(bad in text for bad in ("zoo", "nan", "None"))
        # لا يتكرر طرف متتاليًا («AB=16=16»): الزلّة تُظهر ما أخذه الطالب لا الرقم مرتين
        assert not re.search(r"=([^=$]+)=\1(?=\$)", text), text
        again = generator(random.Random(seed))
        assert again == item and str(again.check) == str(item.check), seed
    # الخطأ يتنقل بين الخطوات والأنواع، فلا يُحفظ موضعه
    assert len({step for step, _ in seen}) >= 3 and len({kind for _, kind in seen}) >= 3, seen


def test_error_spotting_rejects_a_malformed_item():
    item = SPOTTING[0][1](random.Random(0))
    for change in (
        {"error_kind": "غير معتمد"},
        {"wrong_step": 0},
        {"wrong_step": len(item.steps) + 1},
        {"correct_step": item.steps[item.wrong_step - 1]},
    ):
        with pytest.raises(ValueError):
            dataclasses.replace(item, **change)


def assert_graph_in_window(graph):
    x_min, x_max, y_min, y_max = graph["window"]
    if graph.get("kind") == "number_line":
        assert graph["intervals"], "خط أعداد بلا فترات"
        for low, high, _, _ in graph["intervals"]:
            assert all(v is None or x_min < v < x_max for v in (low, high))
        return
    if graph.get("kind") == "triangle":
        for px, py in figure_points(graph).values():
            assert x_min <= px <= x_max and y_min <= py <= y_max
        return
    margin = (y_max - y_min) * 0.021
    # رسم المستوى المركب (الوحدة 7) نقاط وقطع وأقواس، ورسم المتجهات (الوحدة 6) أسهم وقطع: لا منحنى فيهما، وما سواهما
    # منحنى لا بد منه
    assert graph["curves"] or (graph["dots"] and (graph.get("axis_names") or graph.get("segments"))), (
        "رسم بلا منحنى"
    )
    for curve in graph["curves"]:
        for px, py in curve:
            assert x_min <= px <= x_max and y_min - margin <= py <= y_max + margin
    for px, py, _ in graph["dots"]:
        assert x_min <= px <= x_max and y_min <= py <= y_max
    for x0, y0, x1, y1, _, _ in graph.get("segments", []):
        for px, py in ((x0, y0), (x1, y1)):
            assert x_min <= px <= x_max and y_min <= py <= y_max, ("طرف قطعة خارج النافذة", px, py)
    for vx, vy, start, end, _, radius in graph.get("angles", []):
        for px, py in arc_points(vx, vy, radius, start, end):
            assert x_min <= px <= x_max and y_min <= py <= y_max, ("قوس خارج النافذة", px, py)


@pytest.mark.parametrize(
    "name",
    [
        "inequality_interval_from_number_line",
        "number_line_of_quadratic_inequality",
        "draw_solution_on_number_line",
    ],
)
def test_number_line_check_reads_the_inequality_written_in_the_question(name):
    (generator,) = [fn for _, fn in ALL if fn.__name__ == name]
    for seed in SEEDS:
        problem = generator(random.Random(seed))
        assert problem.check["inequality"] in problem.stem


@pytest.mark.parametrize("course", [DEFAULT_COURSE, GRADE12_S2_SLUG])
def test_every_lesson_has_easy_and_higher_order_variants(course):
    from apps.papers.domain.generators import lesson_levels

    for lesson in available_lessons(course):
        levels = set(lesson_levels(lesson, course=course)) | set(lesson_levels(lesson, "mcq", course=course))
        assert {"K", "A", "R"} <= levels, (lesson, levels)


def test_every_tested_lesson_has_a_generator():
    tested = "1.1 1.2 1.3 1.4 2.1 2.2 2.3 2.4 2.5 2.6 2.7 2.8 2.9 3.1 3.2 3.3 3.4 3.5"
    assert available_lessons() == set(tested.split())


def test_grade12_second_semester_has_generators_for_units_four_to_eight():
    """الوحدة 4 (التكامل غير المحدود) ثم 5 (التكامل المحدد وتطبيقاته) ثم 6 (المتجهات) ثم 7 (الأعداد المركبة) ثم 8
    (المتغيرات العشوائية والتوزيعات الاحتمالية)؛ دروس الوحدات بعدها تُضاف هنا مع صيغها."""
    unit_four = {"4.1", "4.2", "4.3", "4.4", "4.5"}
    unit_five = {"5.1", "5.2", "5.3", "5.4", "5.5", "5.6"}
    unit_six = {"6.1", "6.2", "6.3", "6.4"}
    unit_seven = {"7.1", "7.2", "7.3", "7.4"}
    unit_eight = {"8.1", "8.2", "8.3", "8.4"}
    assert available_lessons(GRADE12_S2_SLUG) == unit_four | unit_five | unit_six | unit_seven | unit_eight


@pytest.mark.parametrize("course", [DEFAULT_COURSE, GRADE12_S2_SLUG])
def test_twenty_question_worksheet_for_every_lesson_and_level(course):
    """ورقة عمل من 20 مسألة بلا تكرار ممكنة لكل درس وكل مستوى متاح."""
    from apps.papers.domain.generators import generate, lesson_levels

    for lesson in available_lessons(course):
        for level in lesson_levels(lesson, course=course):
            rng, used = random.Random(0), set()
            for _ in range(20):
                used.add(generate(lesson, rng, "essay", used, level, course=course).key)
            assert len(used) == 20, (lesson, level)


@pytest.mark.parametrize("lesson", ["1.1", "1.2", "1.3", "2.1", "2.2", "2.5", "2.6", "2.8", "2.9", "2.10"])
def test_grade10_graphed_lessons_have_a_drawn_variant(lesson):
    drawn = [
        fn
        for fn in REGISTRY[(GRADE10_SLUG, lesson)]
        if (p := fn(random.Random(0))).graph is not None or p.option_graphs
    ]
    assert drawn, f"الدرس {lesson} بلا صيغة برسم"


def test_second_derivative_stem_asks_for_the_first_test_exactly_where_it_fails():
    """قرار المالك 2026-12-05: حين تنعدم f″ عند قيمة حرجة لا يحكم الاختبار الثاني وحده، فالسؤال يطلب الأول حيث يفشل؛
    وحين لا تنعدم عند أي قيمة حرجة يبقى السؤال بالاختبار الثاني وحده. يُحسب من الدالة في الفحص لا من فرع المولّد."""
    (generator,) = [fn for _, fn in ALL if fn.__name__ == "second_derivative_test"]
    both = set()
    for seed in range(40):
        problem = generator(random.Random(seed))
        f = problem.check["f"]
        critical = sp.solve(sp.diff(f, x), x)
        fails = any(sp.diff(f, x, 2).subs(x, c) == 0 for c in critical)
        asks_first = "واختبار المشتقة الأولى حيث يفشل" in problem.stem
        assert asks_first == fails, (seed, problem.stem)
        assert problem.stem.startswith("استعمل اختبار المشتقة الثانية")
        both.add(fails)
    assert both == {True, False}


def test_motion_stems_name_the_units_of_position_and_time():
    """قرار المالك 2026-12-05 (السكون اللحظي): كل سؤال حركة بدالة الموضع $s(t)$ يذكر وحدة الموضع ووحدة الزمن."""
    motion = [fn for _, fn in ALL if "جسم" in (p := fn(random.Random(0))).stem and "s(t)" in p.stem]
    assert "motion_at_rest" in {fn.__name__ for fn in motion} and len(motion) >= 5
    for fn in motion:
        for seed in range(10):
            stem = fn(random.Random(seed)).stem
            assert re.search("بالأمتار|بالسنتيمتر", stem), (fn.__name__, stem)
            assert re.search("ثانية|بالثواني", stem), (fn.__name__, stem)


def test_monotonic_distractors_are_not_the_answer_in_other_brackets():
    """قرار المالك 2026-12-05: الدالة المرسومة متصلة، فالفترات نفسها مغلقة أو نصف مغلقة صحيحة أيضًا ولا تكون مموّهًا.
    كل صيغ فترات التزايد والتناقص (الدرس 3.1)."""
    unify = str.maketrans("[]", "()")
    variants = [fn for lesson, fn in ALL if lesson == "3.1"]
    assert {"monotonic_from_piecewise_graph", "monotonic_intervals"} <= {fn.__name__ for fn in variants}
    for fn in variants:
        for seed in range(40):
            problem = fn(random.Random(seed))
            same = [w for w in problem.wrong if w.translate(unify) == problem.answer.translate(unify)]
            assert not same, (fn.__name__, seed, problem.answer, same)


def test_corner_graph_counts_the_interval_ends_and_offers_the_corners_alone_as_a_distractor():
    """تعريف الكتاب (ص 154، قرار المالك 2026-12-05): طرف الفترة [−5, 5] قيمة قصوى محلية، والرؤوس وحدها بلا الطرف
    مموّه (كما في بنك الأسئلة المرجحة: «$x=-5$ و$x=2$» صحيح و«$x=2$» وحده مموّه)."""
    (generator,) = [fn for _, fn in ALL if fn.__name__ == "extrema_from_corner_graph"]
    with_end = 0
    for seed in range(60):
        problem = generator(random.Random(seed))
        points = re.findall(r"\$x=(-?\d+)\$", problem.answer)
        ends = [p for p in points if p in ("-5", "5")]
        if ends:
            with_end += 1
            corners = " و".join(f"$x={p}$" for p in points if p not in ends) or "لا توجد"
            assert corners in problem.wrong, (seed, problem.answer, problem.wrong)
            assert problem.wrong_kinds[problem.wrong.index(corners)] == "partial"
    assert with_end >= 30


VECTOR_GRAPH_FORMS = [fn for _, fn in ALL if fn.__module__.endswith("vector_graph_problems")]


@pytest.mark.parametrize("generator", VECTOR_GRAPH_FORMS, ids=lambda fn: fn.__name__)
def test_vector_graph_steps_bracket_negative_numbers(generator):
    """لا قوة لعدد سالب بلا قوسين («{-4.26^2») ولا «+-» في خطوات صيغ رسم المتجهات: العدد السالب يُكتب بين قوسين."""
    for seed in SEEDS:
        steps = " ".join(str(step) for step in generator(random.Random(seed)).steps)
        assert not re.search(r"(?:^|[{(\s=])-\d+(?:\.\d+)?\^", steps) and "+-" not in steps, (
            generator.__name__,
            seed,
            steps,
        )


def test_direction_angle_from_graph_reaches_both_quadrants():
    """زاوية الاتجاه تحت المحور السيني تأتي في الربعين الثالث والرابع عبر البذور، لا في أحدهما وحده."""
    (generator,) = [fn for fn in VECTOR_GRAPH_FORMS if fn.__name__ == "direction_angle_from_graph"]
    signs = set()
    for seed in range(60):
        (px, _, label) = generator(random.Random(seed)).check["graph"]["dot_labels"][0]
        assert label == "v"
        signs.add(px > 0)
    assert signs == {True, False}
