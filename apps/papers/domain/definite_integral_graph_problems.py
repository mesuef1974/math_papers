"""صيغ رسم لأمثلة الوحدة 5 من الثاني عشر العلمي، الفصل الثاني، التي تمثيلها المعتمد «بياني» (قرار المالك 2026-12-07).

كل صيغة هنا تعرض المنطقة المظلّلة أو المنحنيين أو منحنى الحل رسمًا معطى: المعادلات في السؤال، وحدود التكامل ونقاط
الالتقاء والرؤوس تُقرأ من الرسم على شبكة أعدادها صحيحة (النافذة بوحدة واحدة على المحورين فلا يشوّه نصف الدائرة).
تُسجَّل بعد صيغ النص في `definite_integral_problems.py`، فيبقى بند الصيغة الأولى لكل مثال (بطاقة الخروج الافتراضية
وتصحيح الصفوف القديمة) كما كان، ويأخذ الرسم أولًا ما بعدها. الحقل `check` يحمل الرسم نفسه (`graph`) والمناطق والمنحنيات
والنقاط ومحور الدوران، فيقرأ الاختبار المعطيات من الرسم ويقارنها بما في السؤال.
"""

from __future__ import annotations

import math
import random
from dataclasses import replace
from typing import Any

import sympy as sp

from .definite_integral_problems import (
    MEETING_REGIONS,
    ROOT_AND_LINE,
    Pairs,
    choices,
    dec,
    definite,
    limited_rhs,
    make,
    split_area_pairs,
    tv,
    unit5,
    wrong_values,
)
from .generators import Problem, x
from .graphs import Graph, Window
from .integration_problems import coef, retry, t, tx

X_LIMIT, Y_LIMIT = 12, 12  # أقصى امتداد للنافذة في كل جهة: شبكة تُقرأ على الشريحة والورقة

Region = tuple[Any, Any, Any, Any]  # (الحد العلوي، السفلي، البداية، النهاية)
Curve = tuple[Any, Any, Any]  # (التعبير، البداية، النهاية)


def sample_heights(expr: Any, lo: float, hi: float) -> list[float]:
    f = sp.lambdify(x, sp.sympify(expr), "math")
    found = []
    for i in range(61):
        try:
            found.append(float(f(lo + (hi - lo) * i / 60)))
        except (ValueError, ZeroDivisionError, OverflowError):
            continue
    return [v for v in found if math.isfinite(v)]


def window_for(xs: list[float], ys: list[float]) -> Window | None:
    """أصغر نافذة بأعداد صحيحة تحوي النقاط وهامشًا وحدةً واحدة، وNone إن اتسعت فوق ما تقرؤه الشبكة."""
    x0, x1 = min(-1, math.floor(min(xs)) - 1), max(1, math.ceil(max(xs)) + 1)
    y0, y1 = min(-1, math.floor(min(ys)) - 1), max(1, math.ceil(max(ys)) + 1)
    if max(-x0, x1) > X_LIMIT or max(-y0, y1) > Y_LIMIT:
        return None
    return Window(x0, x1, y0, y1)


def bound(expr: Any) -> Any:
    """حد منطقة: عدد ثابت يُعطى عددًا، وغيره تعبيرًا."""
    expr = sp.sympify(expr)
    return float(expr) if not expr.free_symbols else expr


def band(upper: Any, lower: Any, lo: Any, hi: Any) -> Region:
    """المنطقة بين تعبيرين على [lo، hi]: الأعلى عند منتصف الفترة حدّها العلوي."""
    mid = sp.Rational(lo + hi, 2)
    if (sp.sympify(upper) - sp.sympify(lower)).subs(x, mid) >= 0:
        return upper, lower, lo, hi
    return lower, upper, lo, hi


def scene(
    curves: list[Curve],
    regions: list[Region],
    dots: tuple[tuple[Any, Any], ...] = (),
    axis: tuple[str, float] | None = None,
    dashed: tuple[float, ...] = (),
    window: tuple[int, int, int, int] | None = None,
) -> Graph | None:
    """رسم المنحنيات ومناطقها المظلّلة ونقاطها ومحور دورانها بنافذة تحويها؛ None إن لم تتسع النافذة المسموحة."""
    xs = [float(v) for _, lo, hi in curves for v in (lo, hi)] + [
        float(v) for *_, lo, hi in regions for v in (lo, hi)
    ]
    ys = [0.0, *(float(py) for _, py in dots), *dashed]
    for expr, lo, hi in curves:
        ys += sample_heights(expr, float(lo), float(hi))
    xs += [float(px) for px, _ in dots]
    win = window_for(xs, ys) if window is None else Window(*window)
    if win is None:
        return None
    graph = Graph(win, label="")
    for expr, lo, hi in curves:
        graph.add_curve(sp.sympify(expr), float(lo), float(hi))
    for upper, lower, lo, hi in regions:
        graph.add_region(bound(upper), bound(lower), float(lo), float(hi))
    for level in dashed:
        graph.add_line(0, (0, level))
    for px, py in dots:
        graph.add_dot(float(px), float(py))
    if axis is not None:
        graph.add_axis(*axis)
    return graph


def finish(
    lesson: str,
    stem: str,
    made: Any,
    steps: tuple[str, ...],
    level: str,
    graph: Graph,
    check: dict[str, Any],
) -> Problem:
    """مسألة برسم معطى؛ `check` يحمل الرسم نفسه ليقرأ الاختبار منه المناطق والحدود."""
    shown = graph.as_dict()
    return replace(make(lesson, stem, made, steps, level, {**check, "graph": shown}), graph=shown)


def drawn_check(
    kind: str,
    regions: list[Region],
    curves: list[Curve],
    dots: tuple[tuple[Any, Any], ...],
    value: Any,
    pairs: Pairs,
    axis: tuple[str, float] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    return {
        "type": kind,
        "regions": regions,
        "curves": curves,
        "dots": dots,
        "axis": axis,
        "value": value,
        "wrongs": wrong_values(pairs),
        **extra,
    }


# ---------------------------------------------------------------------------------------------------------------
# 5.2 المساحة تحت منحنى


@unit5("5.2", example=1)
def semicircle_from_graph(rng: random.Random) -> Problem:
    """منطقة مظلّلة تحت نصف دائرة أو ربعها: المساحة مساحة الدائرة، وحدّاها مركزها وطرفاها يُقرآن من الرسم."""

    def build() -> tuple | None:
        r, c = rng.randint(1, 4), rng.randint(-2, 2)
        part = rng.choice(["half", "right", "left"])
        lo, hi = {"half": (c - r, c + r), "right": (c, c + r), "left": (c - r, c)}[part]
        half, quarter = sp.Rational(1, 2), sp.Rational(1, 4)
        share, other = (half, quarter) if part == "half" else (quarter, half)
        value = share * sp.pi * r**2
        pairs = (("concept", sp.pi * r**2), ("partial", other * sp.pi * r**2), ("square", share * sp.pi * r))
        made = choices(value, pairs)
        f = sp.sqrt(r**2 - (x - c) ** 2)
        dots = ((lo, 0), (hi, 0))
        graph = scene([(f, c - r, c + r)], [(f, 0, lo, hi)], dots)
        return (r, c, part, f, lo, hi, value, pairs, made, graph, dots) if made and graph else None

    r, c, part, f, lo, hi, value, pairs, made, graph, dots = retry(build)
    inner = tx((x - c) ** 2)
    body = rf"\sqrt{{{r * r}-{inner}}}"
    stem = f"يبيّن الشكل المنطقة المظلّلة تحت $y={body}$. أوجد مساحتها باستعمال مساحة الدائرة."
    steps = (
        rf"$y={body}$ نصف دائرة مركزها $({c},0)$ ونصف قطرها ${r}$، والمظلّل منها من $x={lo}$ إلى $x={hi}$",
        f"المساحة {'نصف' if part == 'half' else 'ربع'} مساحة الدائرة: ${tv(value)}$",
    )
    check = drawn_check(
        "drawn_semicircle", [(f, 0, lo, hi)], [(f, c - r, c + r)], dots, value, pairs, center=c, radius=r
    )
    return finish("5.2", stem, made, steps, "K", graph, check)


@unit5("5.2", example=2)
def area_under_parabola_from_graph(rng: random.Random) -> Problem:
    """منطقة مظلّلة فوق المحور السيني تحت قوة تربيعية: حدّا التكامل من حافتي التظليل، والمساحة تكامل محدد مباشر."""

    def build() -> tuple | None:
        a, c = rng.randint(1, 2), rng.randint(0, 3)
        p = rng.randint(-2, 1)
        q = rng.randint(p + 1, 2)
        f = a * x**2 + c
        prim = sp.integrate(f, x)
        value = prim.subs(x, q) - prim.subs(x, p)
        pairs = (
            ("coefficient", a * (q**3 - p**3) + c * (q - p)),
            ("concept", f.subs(x, q) - f.subs(x, p)),
            ("partial", prim.subs(x, q)),
        )
        made = choices(value, pairs)
        dots = ((p, 0), (q, 0))
        graph = scene([(f, p, q)], [(f, 0, p, q)], dots)
        return (f, prim, p, q, value, pairs, made, graph, dots) if made and graph else None

    f, prim, p, q, value, pairs, made, graph, dots = retry(build)
    stem = f"يبيّن الشكل المنطقة المظلّلة تحت المنحنى $y={tx(f)}$ وفوق المحور السيني. أوجد مساحتها."
    steps = (
        f"حدّا المنطقة من الرسم $x={p}$ و$x={q}$، والمنحنى فوق المحور السيني: $A={definite(f, p, q)}$",
        f"$=\\left[{tx(prim)}\\right]_{{{p}}}^{{{q}}}={tv(value)}$",
    )
    check = drawn_check("drawn_parabola_area", [(f, 0, p, q)], [(f, p, q)], dots, value, pairs)
    return finish("5.2", stem, made, steps, "K", graph, check)


@unit5("5.2", example=3)
def area_below_axis_from_graph(rng: random.Random) -> Problem:
    """منطقة مظلّلة كلها تحت المحور السيني: التكامل سالب، والمساحة قيمته المطلقة."""

    def build() -> tuple | None:
        a, r = rng.randint(1, 2), rng.randint(-3, 1)
        s = r + rng.randint(2, 4)
        p = rng.randint(r, s - 1)
        q = rng.randint(p + 1, s)
        f = sp.expand(a * (x - r) * (x - s))
        prim = sp.integrate(f, x)
        signed_value = prim.subs(x, q) - prim.subs(x, p)
        careless = a * x**3 - a * (r + s) * x**2 / 2 + a * r * s * x
        pairs = (
            ("sign", signed_value),
            ("partial", -prim.subs(x, q)),
            ("coefficient", -(careless.subs(x, q) - careless.subs(x, p))),
        )
        made = choices(-signed_value, pairs)
        dots = ((p, 0), (q, 0))  # حافتا التظليل لا صفرا المنحنى: النقطتان المعلَّمتان حدّا التكامل
        graph = scene([(f, r, s)], [(0, f, p, q)], dots)
        return (f, p, q, signed_value, pairs, made, graph, dots, r, s) if made and graph else None

    f, p, q, signed_value, pairs, made, graph, dots, r, s = retry(build)
    stem = f"يبيّن الشكل المنطقة المظلّلة بين المنحنى $y={tx(f)}$ والمحور السيني. أوجد مساحتها."
    steps = (
        f"المنطقة تحت المحور السيني من $x={p}$ إلى $x={q}$، فالتكامل سالب: ${definite(f, p, q)}={tv(signed_value)}$",
        f"المساحة القيمة المطلقة للتكامل: $A={tv(-signed_value)}$",
    )
    check = drawn_check("drawn_below_axis", [(0, f, p, q)], [(f, r, s)], dots, -signed_value, pairs)
    return finish("5.2", stem, made, steps, "A", graph, check)


@unit5("5.2", example=4)
def area_crossing_axis_from_graph(rng: random.Random) -> Problem:
    """منحنى يقطع المحور السيني داخل الفترة المظلّلة: تُجزّأ عند الصفر الذي يُقرأ من الرسم وتُجمع القيمتان المطلقتان."""

    def build() -> tuple | None:
        z = rng.randint(-1, 2)
        p, q = z - rng.randint(1, 2), z + rng.randint(1, 2)
        w = z + rng.choice([-3, -2, 2, 3])
        if p <= w <= q:
            return None
        f = sp.expand(rng.choice([-2, -1, 1, 2]) * (x - z) * (x - w))
        first, second, value, pairs = split_area_pairs(f, p, z, q)
        made = choices(value, pairs)
        dots = ((p, 0), (z, 0), (q, 0))  # حافتا التظليل وصفر المنحنى بينهما
        regions = [band(f, 0, p, z), band(f, 0, z, q)]
        graph = scene([(f, p, q)], regions, dots)
        return (
            (p, z, q, f, first, second, value, pairs, made, graph, dots, regions) if made and graph else None
        )

    p, z, q, f, first, second, value, pairs, made, graph, dots, regions = retry(build)
    stem = f"يبيّن الشكل المنطقة المظلّلة بين المنحنى $y={tx(f)}$ والمحور السيني. أوجد مساحتها."
    steps = (
        f"المنحنى يقطع المحور السيني عند $x={z}$ داخل المنطقة، فنجزّئ عنده",
        f"${definite(f, p, z)}={tv(first)}$ و${definite(f, z, q)}={tv(second)}$",
        rf"$A=\left|{tv(first)}\right|+\left|{tv(second)}\right|={tv(value)}$",
    )
    check = drawn_check("drawn_crossing_axis", regions, [(f, p, q)], dots, value, pairs)
    return finish("5.2", stem, made, steps, "R", graph, check)


@unit5("5.2", example=5)
def area_under_two_functions_from_graph(rng: random.Random) -> Problem:
    """منطقة في الربع الأول يحدها من أعلى منحنى ثم مستقيم: نقطة التقائهما من الرسم، وتُجزّأ عندها."""

    def build() -> tuple | None:
        shape, a, root, d = rng.choice(MEETING_REGIONS)
        s = root if shape == "power" else root**2
        f1, curve = (
            (a * x**2, tx(a * x**2)) if shape == "power" else (a * sp.sqrt(x), rf"{coef(a)}\sqrt{{x}}")
        )
        height = f1.subs(x, s)
        slope, z = height / d, s + d
        f2 = sp.expand(-slope * (x - z))
        under_curve = sp.integrate(f1, (x, 0, s))
        under_line = sp.integrate(f2, (x, s, z))
        value = under_curve + under_line
        pairs = (
            ("partial", under_curve),
            ("partial", sp.integrate(f2, (x, 0, z))),
            ("concept", sp.integrate(f2 - f1, (x, 0, s))),
        )
        made = choices(value, pairs)
        dots = ((s, height),)
        regions = [(f1, 0, 0, s), (f2, 0, s, z)]
        graph = scene([(f1, 0, s), (f2, s, z)], regions, dots)
        if not (made and graph):
            return None
        return f1, curve, f2, s, z, height, under_curve, under_line, value, pairs, made, graph, dots, regions

    f1, curve, f2, s, z, height, under_curve, under_line, value, pairs, made, graph, dots, regions = retry(
        build
    )
    stem = f"أوجد مساحة المنطقة المظلّلة المحصورة بين $y={curve}$ و$y={tx(f2)}$ والمحور السيني."
    steps = (
        f"يلتقي المنحنى والمستقيم عند $x={s}$ كما في الرسم، والمستقيم يقطع المحور السيني عند $x={z}$",
        f"$A={definite(f1, 0, s)}+{definite(f2, s, z)}={tv(under_curve)}+{tv(under_line)}={tv(value)}$",
    )
    check = drawn_check("drawn_two_functions", regions, [(f1, 0, s), (f2, s, z)], dots, value, pairs)
    return finish("5.2", stem, made, steps, "R", graph, check)


# ---------------------------------------------------------------------------------------------------------------
# 5.3 المساحة بين منحنيين


def between_equations(upper: sp.Expr, lower: sp.Expr) -> str:
    return f"$y={tx(upper)}$ و$y={tx(lower)}$"


@unit5("5.3", example=1)
def area_between_separate_curves_from_graph(rng: random.Random) -> Problem:
    """منحنيان لا يتقاطعان على الفترة المظلّلة: الأعلى يُرى في الرسم، والمساحة تكامل الفرق."""

    def build() -> tuple | None:
        beta = rng.randint(-1, 1)
        gamma = rng.randint(beta * beta // 4 + 1, beta * beta // 4 + 2)
        g = rng.choice([-2, -1, 1, 2]) * x + rng.randint(-2, 2)
        f = sp.expand(g + x**2 + beta * x + gamma)
        p = rng.randint(-2, 0)
        q = rng.randint(p + 1, 2)
        value = sp.integrate(f - g, (x, p, q))
        pairs = (
            ("sign", -value),
            ("partial", sp.integrate(f, (x, p, q))),
            ("formula", sp.integrate(f + g, (x, p, q))),
        )
        made = choices(value, pairs)
        dots = ((p, 0), (q, 0))
        graph = scene([(f, p, q), (g, p, q)], [(f, g, p, q)], dots)
        return (f, g, p, q, value, pairs, made, graph, dots) if made and graph else None

    f, g, p, q, value, pairs, made, graph, dots = retry(build)
    gap = sp.expand(f - g)
    stem = f"يبيّن الشكل المنطقة المظلّلة بين المنحنيين {between_equations(f, g)}. أوجد مساحتها."
    steps = (
        f"$f(x)-g(x)={tx(gap)}$ مميزه سالب فلا يتقاطعان، والأعلى $y={tx(f)}$ كما في الرسم، والحدّان $x={p}$ و$x={q}$",
        f"$A={definite(gap, p, q)}={tv(value)}$",
    )
    check = drawn_check("drawn_separate_curves", [(f, g, p, q)], [(f, p, q), (g, p, q)], dots, value, pairs)
    return finish("5.3", stem, made, steps, "K", graph, check)


@unit5("5.3", example=2)
def area_enclosed_by_two_curves_from_graph(rng: random.Random) -> Problem:
    """منطقة يحصرها منحنيان متقاطعان: الحدّان فاصلتا نقطتي الالتقاء المعيّنتين في الرسم."""

    def build() -> tuple | None:
        a, k = rng.randint(1, 2), rng.randint(1, 2)
        r = rng.randint(-2, 1)
        s = r + rng.randint(1, 3)
        lower = a * x**2 + rng.randint(-2, 2) * x + rng.randint(-3, 3)
        upper = sp.expand(lower - k * (x - r) * (x - s))
        value = sp.Rational(k * (s - r) ** 3, 6)
        pairs = (
            ("sign", -value),
            ("partial", sp.integrate(upper, (x, r, s))),
            ("coefficient", 2 * value),
        )
        made = choices(value, pairs)
        dots = ((r, lower.subs(x, r)), (s, lower.subs(x, s)))
        graph = scene([(upper, r - 1, s + 1), (lower, r - 1, s + 1)], [(upper, lower, r, s)], dots)
        return (upper, lower, r, s, value, pairs, made, graph, dots) if made and graph else None

    upper, lower, r, s, value, pairs, made, graph, dots = retry(build)
    stem = f"يبيّن الشكل المنطقة المظلّلة بين المنحنيين {between_equations(upper, lower)}. أوجد مساحتها."
    steps = (
        f"نقطتا الالتقاء في الرسم عند $x={r}$ و$x={s}$، والأعلى $y={tx(upper)}$",
        f"$A={definite(sp.expand(upper - lower), r, s)}={tv(value)}$",
    )
    check = drawn_check(
        "drawn_enclosed",
        [(upper, lower, r, s)],
        [(upper, r - 1, s + 1), (lower, r - 1, s + 1)],
        dots,
        value,
        pairs,
    )
    return finish("5.3", stem, made, steps, "A", graph, check)


@unit5("5.3", example=3)
def area_between_switching_curves_from_graph(rng: random.Random) -> Problem:
    """منحنيان يتبادلان موقعيهما داخل المنطقة المظلّلة: تُجزّأ عند نقطة التقاطع في الرسم."""

    def build() -> tuple | None:
        z = rng.randint(-1, 2)
        p, q = z - rng.randint(1, 2), z + rng.randint(1, 2)
        w = z + rng.choice([-3, -2, 2, 3])
        if p <= w <= q:
            return None
        gap = sp.expand(rng.choice([-1, 1]) * (x - z) * (x - w))
        g = rng.choice([-1, 1]) * x + rng.randint(-2, 2)
        f = sp.expand(g + gap)
        first, second, value, pairs = split_area_pairs(gap, p, z, q)
        made = choices(value, pairs)
        dots = ((z, g.subs(x, z)),)
        regions = [band(f, g, p, z), band(f, g, z, q)]
        graph = scene([(f, p, q), (g, p, q)], regions, dots)
        return (
            (f, g, gap, p, z, q, first, second, value, pairs, made, graph, dots, regions)
            if made and graph
            else None
        )

    f, g, gap, p, z, q, first, second, value, pairs, made, graph, dots, regions = retry(build)
    stem = f"يبيّن الشكل المنطقة المظلّلة بين المنحنيين {between_equations(f, g)}. أوجد مساحتها."
    steps = (
        f"يتقاطعان عند $x={z}$ كما في الرسم فيتبادلان موقعيهما",
        f"${definite(gap, p, z)}={tv(first)}$ و${definite(gap, z, q)}={tv(second)}$",
        rf"$A=\left|{tv(first)}\right|+\left|{tv(second)}\right|={tv(value)}$",
    )
    check = drawn_check("drawn_switching", regions, [(f, p, q), (g, p, q)], dots, value, pairs)
    return finish("5.3", stem, made, steps, "R", graph, check)


def composite_scene(
    curve: sp.Expr, line: sp.Expr, c: int, s: int, flip: bool
) -> tuple[Graph | None, list[Region], tuple, list[Curve], sp.Expr, sp.Expr]:
    """منطقة تحت منحنى ثم بينه وبين مستقيم يقطع المحور السيني عند c ويلتقي المنحنى عند s، وعند `flip` معكوسة في المحور
    الصادي (الربع الثاني). المناطق بترتيب فواصلها التصاعدي، ويعيد المنحنى والمستقيم كما رُسما."""
    height = curve.subs(x, s)
    if flip:
        curve, line = curve.subs(x, -x), sp.expand(line.subs(x, -x))
        c, s = -c, -s
        regions: list[Region] = [(curve, line, s, c), (curve, 0, c, 0)]
        curves: list[Curve] = [(curve, s, 0), (line, s, c)]
    else:
        regions = [(curve, 0, 0, c), (curve, line, c, s)]
        curves = [(curve, 0, s), (line, c, s)]
    dots = ((c, 0), (s, height))
    return scene(curves, regions, dots), regions, dots, curves, curve, line


def region_steps(regions: list[Region]) -> tuple[str, str]:
    """سطرا الحل لمناطق تُجمع: تكاملاتها ثم قيمها."""
    terms = [sp.expand(top - bottom) for top, bottom, _, _ in regions]
    shown = "+".join(definite(term, lo, hi) for term, (_, _, lo, hi) in zip(terms, regions, strict=True))
    areas = [sp.integrate(term, (x, lo, hi)) for term, (_, _, lo, hi) in zip(terms, regions, strict=True)]
    return f"$A={shown}$", f"${'+'.join(tv(a) for a in areas)}={tv(sum(areas))}$"


@unit5("5.3", example=4)
def composite_area_curve_line_axis_from_graph(rng: random.Random) -> Problem:
    """منطقة مظلّلة يحدها منحنى جذري ومستقيم والمحور السيني: تُقسم رأسيًا عند صفر المستقيم المقروء من الرسم."""

    def build() -> tuple | None:
        if rng.random() < 0.5:
            u, a, m = rng.choice([row for row in ROOT_AND_LINE if row[0] <= 3 and row[1] * row[0] < Y_LIMIT])
            s, c = u * u, u * u - a * u // m
            curve, line = a * sp.sqrt(x), sp.expand(m * (x - c))
        else:
            a, s, c = rng.choice(CHORDS)
            curve, line = a * x**2, sp.expand(sp.Rational(a * s * s, s - c) * (x - c))
        left = sp.integrate(curve, (x, 0, c))
        right = sp.integrate(curve - line, (x, c, s))
        value = left + right
        pairs = (
            ("partial", sp.integrate(curve, (x, 0, s))),
            ("concept", sp.integrate(curve - line, (x, 0, s))),
            ("partial", right),
        )
        made = choices(value, pairs)
        graph, regions, dots, curves, drawn_curve, drawn_line = composite_scene(
            curve, line, c, s, rng.random() < 0.5
        )
        if not (made and graph):
            return None
        return value, pairs, made, graph, regions, dots, curves, drawn_curve, drawn_line

    value, pairs, made, graph, regions, dots, curves, curve, line = retry(build)
    stem = f"أوجد مساحة المنطقة المظلّلة المحصورة بين $y={tx(curve)}$ و$y={tx(line)}$ والمحور السيني."
    steps = (
        f"المستقيم يقطع المحور السيني عند $x={dots[0][0]}$ ويلتقي بالمنحنى عند $x={dots[1][0]}$ كما في الرسم",
        *region_steps(regions),
    )
    check = drawn_check("drawn_composite", regions, curves, dots, value, pairs)
    return finish("5.3", stem, made, steps, "R", graph, check)


def _chords() -> tuple[tuple[sp.Rational, int, int], ...]:
    """(a، s، c): المستقيم من $(c,0)$ إلى $(s,as^2)$ بميل صحيح وارتفاع صحيح يتسع للشبكة، و$c\\ge s/2$ فيبقى تحت المنحنى."""
    rows = []
    for a in (*(sp.Rational(n, d) for n, d in ((1, 4), (1, 3), (1, 2), (2, 3), (3, 4), (3, 2))), 1, 2, 3):
        a = sp.Integer(a) if isinstance(a, int) else a
        for s in range(2, 7):
            height = a * s * s
            if height.q != 1 or height > Y_LIMIT - 1:
                continue
            rows += [(a, s, c) for c in range((s + 1) // 2, s) if height % (s - c) == 0]
    return tuple(rows)


CHORDS = _chords()


@unit5("5.3", example=5)
def area_by_subtracting_triangle_from_graph(rng: random.Random) -> Problem:
    """المنطقة المظلّلة تحت المنحنى ناقص مثلث قائم يقطعه المستقيم، ورؤوس المثلث نقاط في الرسم."""

    def build() -> tuple | None:
        a, s, c = rng.choice(CHORDS)
        curve = a * x**2
        height = a * s * s
        line = sp.expand(sp.Rational(height, s - c) * (x - c))
        under = sp.Rational(a * s**3, 3)
        triangle = sp.Rational(height * (s - c), 2)
        value = under - triangle
        pairs = (
            ("partial", under),
            ("formula", under - 2 * triangle),
            ("sign", under + triangle),
        )
        made = choices(value, pairs)
        flip = rng.random() < 0.5
        graph, regions, dots, curves, drawn_curve, drawn_line = composite_scene(curve, line, c, s, flip)
        if not (made and graph):
            return None
        return (
            s,
            c,
            height,
            under,
            triangle,
            value,
            pairs,
            made,
            graph,
            regions,
            dots,
            curves,
            drawn_curve,
            drawn_line,
            flip,
        )

    s, c, height, under, triangle, value, pairs, made, graph, regions, dots, curves, curve, line, flip = (
        retry(build)
    )
    stem = f"أوجد مساحة المنطقة المظلّلة المحصورة بين $y={tx(curve)}$ و$y={tx(line)}$ والمحور السيني."
    span = (-s, 0) if flip else (0, s)
    corner = f"({-s if flip else s},{height})"
    steps = (
        f"المستقيم يقطع المحور السيني عند $x={dots[0][0]}$ ويلتقي بالمنحنى عند ${corner}$ كما في الرسم",
        f"المساحة تحت المنحنى: ${definite(curve, *span)}={tv(under)}$",
        rf"نطرح المثلث القائم: $\dfrac{{1}}{{2}}\cdot{s - c}\cdot{height}={tv(triangle)}$، فإن $A={tv(value)}$",
    )
    check = drawn_check("drawn_chord_triangle", regions, curves, dots, value, pairs)
    return finish("5.3", stem, made, steps, "A", graph, check)


# ---------------------------------------------------------------------------------------------------------------
# 5.4 الحجوم الدورانية: رسمها ثنائي الأبعاد، المنطقة المظلّلة ومحور الدوران موسومًا


AXIS = ("y", 0)


@unit5("5.4", example=1)
def volume_under_root_from_graph(rng: random.Random) -> Problem:
    """دوران المنطقة المظلّلة تحت منحنى جذري حول المحور السيني: حدّاها من الرسم، والمقطع دائرة نصف قطرها $y$."""

    def build() -> tuple | None:
        k, p = rng.randint(2, 6), rng.randint(0, 2)
        q = p + rng.randint(1, 4)
        f = sp.sqrt(k * x)
        value = sp.pi * sp.Rational(k * (q * q - p * p), 2)
        pairs = (
            ("partial", value / sp.pi),
            ("formula", 2 * value),
            ("coefficient", k * value),
        )
        made = choices(value, pairs)
        dots = ((p, 0), (q, 0))
        graph = scene([(f, p, q)], [(f, 0, p, q)], dots, AXIS)
        return (k, p, q, f, value, pairs, made, graph, dots) if made and graph else None

    k, p, q, f, value, pairs, made, graph, dots = retry(build)
    curve = rf"\sqrt{{{k}x}}"
    steps = (
        rf"$V=\pi\int_{{{p}}}^{{{q}}} \left({curve}\right)^{{2}}\,dx=\pi\int_{{{p}}}^{{{q}}} {k}x\,dx$",
        rf"$=\pi\left[{tx(sp.Rational(k, 2) * x**2)}\right]_{{{p}}}^{{{q}}}={tv(value)}$",
    )
    stem = f"تدور المنطقة المظلّلة تحت $y={curve}$ حول المحور السيني. أوجد حجم المجسم الناتج."
    check = drawn_check(
        "drawn_volume_root", [(f, 0, p, q)], [(f, p, q)], dots, value, pairs, AXIS, volume=True
    )
    return finish("5.4", stem, made, steps, "K", graph, check)


@unit5("5.4", example=2)
def volume_under_line_from_graph(rng: random.Random) -> Problem:
    """دوران المنطقة المظلّلة تحت مستقيم: حدّا التكامل من حافتي التظليل، وتكامل مربع دالة خطية."""

    def build() -> tuple | None:
        m, p = rng.choice([-2, -1, 1, 2]), rng.randint(0, 2)
        q = p + rng.randint(1, 3)
        low = max(1, 1 - m * p, 1 - m * q)
        line = m * x + rng.randint(low, low + 3)
        value = sp.pi * sp.integrate(line**2, (x, p, q))
        pairs = (
            ("square", sp.pi * sp.integrate(line, (x, p, q))),
            ("partial", value / sp.pi),
            ("formula", sp.pi * sp.integrate(line, (x, p, q)) ** 2),
        )
        made = choices(value, pairs)
        dots = ((p, 0), (q, 0))
        graph = scene([(line, p, q)], [(line, 0, p, q)], dots, AXIS)
        return (line, p, q, value, pairs, made, graph, dots) if made and graph else None

    line, p, q, value, pairs, made, graph, dots = retry(build)
    steps = (
        rf"$V=\pi\int_{{{p}}}^{{{q}}} \left({tx(line)}\right)^{{2}}\,dx=\pi{definite(sp.expand(line**2), p, q)}$",
        f"$={tv(value)}$",
    )
    stem = f"تدور المنطقة المظلّلة تحت المستقيم $y={tx(line)}$ حول المحور السيني. أوجد حجم المجسم الناتج."
    check = drawn_check(
        "drawn_volume_line", [(line, 0, p, q)], [(line, p, q)], dots, value, pairs, AXIS, volume=True
    )
    return finish("5.4", stem, made, steps, "A", graph, check)


@unit5("5.4", example=3)
def volume_parabola_between_roots_from_graph(rng: random.Random) -> Problem:
    """دوران المنطقة المظلّلة بين قطع مكافئ والمحور السيني: الحدّان مقطعاه السينيان المعيّنان في الرسم."""

    def build() -> tuple | None:
        k, r = rng.choice([1, -1, 2, -2]), rng.randint(-3, 1)
        s = r + rng.randint(2, 4)
        f = sp.expand(k * (x - r) * (x - s))
        value = sp.pi * sp.Rational(k * k * (s - r) ** 5, 30)
        pairs = (
            ("square", sp.pi * abs(sp.integrate(f, (x, r, s)))),
            ("partial", value / sp.pi),
            ("coefficient", 2 * value),
        )
        made = choices(value, pairs)
        dots = ((r, 0), (s, 0))
        regions = [band(f, 0, r, s)]
        graph = scene([(f, r, s)], regions, dots, AXIS)
        return (f, r, s, value, pairs, made, graph, dots, regions) if made and graph else None

    f, r, s, value, pairs, made, graph, dots, regions = retry(build)
    steps = (
        f"المقطعان السينيان في الرسم $x={r}$ و$x={s}$",
        rf"$V=\pi{definite(sp.expand(f**2), r, s)}={tv(value)}$",
    )
    stem = f"تدور المنطقة المظلّلة بين $y={tx(f)}$ والمحور السيني حول المحور السيني. أوجد حجم المجسم الناتج."
    check = drawn_check("drawn_volume_parabola", regions, [(f, r, s)], dots, value, pairs, AXIS, volume=True)
    return finish("5.4", stem, made, steps, "R", graph, check)


@unit5("5.4", example=4)
def cone_volume_from_graph(rng: random.Random) -> Problem:
    """مثلث قائم مظلّل رأساه على المحور السيني وقائمته ارتفاعه: يدور فيُنتج مخروطًا، ونصف قطره وارتفاعه من الرسم."""

    def build() -> tuple | None:
        h, r = rng.randint(2, 9), rng.randint(1, 6)
        line = sp.Rational(r, h) * x
        value = sp.pi * sp.Rational(r * r * h, 3)
        pairs = (
            ("formula", 3 * value),
            ("swap", sp.pi * sp.Rational(r * h * h, 3)),
            ("coefficient", sp.pi * sp.Rational(r * r * h, 2)),
        )
        made = choices(value, pairs)
        dots = ((h, 0), (h, r))
        graph = scene([(line, 0, h)], [(line, 0, 0, h)], dots, AXIS)
        return (h, r, line, value, pairs, made, graph, dots) if made and graph else None

    h, r, line, value, pairs, made, graph, dots = retry(build)
    steps = (
        f"رؤوس المثلث من الرسم $(0,0)$ و$({h},0)$ و$({h},{r})$، فالوتر على $y={tx(line)}$",
        rf"$V=\pi\int_{{0}}^{{{h}}} \left({tx(line)}\right)^{{2}}\,dx={tv(value)}$، وهي $\dfrac{{1}}{{3}}\pi r^{{2}}h$",
    )
    stem = "يدور المثلث المظلّل في الشكل حول المحور السيني. أوجد حجم المجسم الناتج."
    check = drawn_check(
        "drawn_cone", [(line, 0, 0, h)], [(line, 0, h)], dots, value, pairs, AXIS, volume=True
    )
    return finish("5.4", stem, made, steps, "A", graph, check)


# ---------------------------------------------------------------------------------------------------------------
# 5.5 التكامل والتغير الكلي


@unit5("5.5", example=2)
def net_gain_until_rates_meet_from_graph(rng: random.Random) -> Problem:
    """منحنيا معدلين متناقص ومتزايد يلتقيان في نقطة بالرسم: صافي الربح تكامل الفرق بينهما حتى الالتقاء."""

    def build() -> tuple | None:
        q, s, r, end = rng.randint(1, 3), rng.randint(1, 2), rng.randint(1, 4), rng.randint(2, 4)
        quadratic = rng.random() < 0.5
        cost = r + s * t**2 if quadratic else r + s * t
        income = (r + q * end + s * end**2 if quadratic else r + (q + s) * end) - q * t
        value = sp.integrate(income - cost, (t, 0, end))
        pairs = (
            ("partial", sp.integrate(income, (t, 0, end))),
            ("formula", (income - cost).subs(t, 0) * end),
            ("swap", sp.integrate(cost, (t, 0, end))),
        )
        made = choices(value, pairs)
        more, less = income.subs(t, x), cost.subs(t, x)
        dots = ((end, more.subs(x, end)),)
        regions = [(more, less, 0, end)]
        graph = scene([(more, 0, end), (less, 0, end)], regions, dots)
        return (
            (income, cost, more, less, end, value, pairs, made, graph, dots, regions)
            if made and graph
            else None
        )

    income, cost, more, less, end, value, pairs, made, graph, dots, regions = retry(build)
    stem = (
        f"يبيّن الشكل معدلي الإيراد $I(t)={tx(income)}$ والكلفة $C(t)={tx(cost)}$ بالألف ريال سنويًا. "
        "أوجد صافي الربح حتى يتساوى المعدلان."
    )
    steps = (
        f"يلتقي المنحنيان في الرسم عند $t={end}$، فهي مدة الجدوى",
        f"صافي الربح ${definite(sp.expand(income - cost), 0, end, 't')}={tv(value)}$ ألف ريال",
    )
    check = drawn_check("drawn_rates_meet", regions, [(more, 0, end), (less, 0, end)], dots, value, pairs)
    return finish("5.5", stem, made, steps, "R", graph, check)


# ---------------------------------------------------------------------------------------------------------------
# 5.6 المعادلات التفاضلية


GROWTH_SCALES = (4, 5, 6, 8)  # الحد الأقصى M بوحدات الشبكة
GROWTH_RATES = tuple(sp.Rational(n, 10) for n in (2, 3, 4, 5))


@unit5("5.6", example=5)
def limited_growth_from_graph(rng: random.Random) -> Problem:
    """نمو محدود: الحد الأقصى مستقيم أفقي متقطع والقيمة الابتدائية نقطة على المحور الصادي في الرسم، والمطلوب الحل."""

    def build() -> tuple | None:
        k, top = rng.choice(GROWTH_RATES), rng.choice(GROWTH_SCALES)
        y0 = rng.randint(1, top - 2)
        solution = top - (top - y0) * sp.exp(-k * t)
        flipped, ignored, unlimited = (
            top - (top - y0) * sp.exp(k * t),
            top - top * sp.exp(-k * t),
            y0 * sp.exp(k * t),
        )
        pairs = (("sign", flipped), ("partial", ignored), ("concept", unlimited))
        texts = {
            solution: f"$y={top}-{top - y0}e^{{{dec(-k)}t}}$",
            flipped: f"$y={top}-{top - y0}e^{{{dec(k)}t}}$",
            ignored: f"$y={top}-{top}e^{{{dec(-k)}t}}$",
            unlimited: f"$y={coef(y0)}e^{{{dec(k)}t}}$",
        }
        made = choices(solution, pairs, texts.__getitem__)
        curve = solution.subs(t, x)
        graph = scene([(curve, 0, 8)], [], ((0, y0),), None, (top,), window=(-1, 9, -1, top + 1))
        return (k, top, y0, solution, pairs, made, graph) if made and graph else None

    k, top, y0, solution, pairs, made, graph = retry(build)
    stem = rf"يبيّن الشكل حل $\dfrac{{dy}}{{dt}}={dec(k)}\left(M-y\right)$ والمستقيم المتقطع $y=M$. أوجد $y$ بدلالة $t$."
    steps = (
        f"من الرسم: $M={top}$ والنقطة $(0,{y0})$ على المنحنى، فالمعادلة ${limited_rhs(k, top)}$ و$y(0)={y0}$",
        rf"نفصل: $\dfrac{{dy}}{{{top}-y}}={dec(k)}\,dt$، فإن ${top}-y=Ae^{{{dec(-k)}t}}$ و$A={top - y0}$",
        made[0],
    )
    check = {
        "type": "drawn_limited_growth",
        "k": k,
        "M": top,
        "y0": y0,
        "y": solution.subs(t, x),
        "wrongs": [w.subs(t, x) for w in wrong_values(pairs)],
        "texts": {"answer": made[0], "wrong": list(made[1])},
    }
    return finish("5.6", stem, made, steps, "A", graph, check)
