"""صيغ رسم لأمثلة الوحدة 6 من الثاني عشر العلمي، الفصل الثاني، التي تمثيلها المعتمد «بياني» (قرار المالك 2026-12-07).

كل صيغة هنا تعرض المتجهات رسمًا معطى على شبكة مقياسها واحد على المحورين: القطعة المتجهة سهم بين نقطتين موسومتين
إحداثياهما صحيحان يُقرآن، والمتجه من الأصل سهم موسوم طرفه، والزاوية قوس عند رأسها بقياسها مكتوبًا بالدرجات في تسميته،
ومتوازي الأضلاع بسهمين من نقطة وضلعين متقطعين والقطر سهمًا، واتجاه الطائرة والقارب جغرافي بمحورين اسماهما «شرق» و«شمال»
وقوس زاويته من الشمال أو من الشرق أو الغرب. تُسجَّل بعد الصيغ الجبرية في `vector_problems.py`، فيبقى بند الصيغة الأولى لكل
مثال (بطاقة الخروج الافتراضية وتصحيح الصفوف القديمة) كما كان، ويأخذ الرسم أولًا ما بعدها.

الحقل `check` يحمل الرسم نفسه (`graph`) ومعه ما يذكره السؤال وحده (النص في `stem`)، فيقرأ الاختبار الأطراف والأقواس والتسميات
من الرسم ويحسب المطلوب بطريق غير طريق المولّد. السهم من المقدار والزاوية (6.1/4 و6.1/5 و6.2/4) طرفه مقرَّب لأربع منازل كالمنحنيات
والأقواس، فلا تختلف بصمة الصورة بآخر منزلة بين الأنظمة.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from typing import Any

import sympy as sp

from . import graph_scene
from .generators import Problem, tagged_wrongs
from .graph_scene import MIN_EXTENT, ORIGIN, at, draw_parallelogram, extent_for
from .graphs import Graph
from .integration_problems import retry
from .vector_problems import (
    NOT_SPECIAL,
    OBTUSE,
    STANDARD,
    TENTH,
    Made,
    Pairs,
    _plain,
    acos_deg,
    add,
    angle_pairs,
    angle_steps,
    angle_text,
    atan_deg,
    bold,
    combine,
    combo,
    coords,
    cos_deg,
    dec_par,
    decimal_text,
    decimal_vector,
    degrees,
    dot,
    fixed,
    given,
    heading_vector,
    ivec,
    magnitude_steps,
    make,
    norm,
    par,
    parallel,
    pick,
    point_text,
    rounded,
    scale,
    sin_deg,
    standard_angle,
    sub,
    tx,
    unit6,
    value_text,
    vec,
)

GEOGRAPHIC = ("شرق", "شمال")
HUNDRED = 100  # كم/س لوحدة الشبكة في اتجاه الطائرة


def scene(extent: int, draw: Callable[[Graph], None], axes: tuple[str, str] | None = None) -> dict | None:
    return graph_scene.scene(extent, draw, axes)


def finish(
    lesson: str,
    stem: str,
    made: Made,
    steps: tuple[str, ...],
    level: str,
    drawn: dict[str, Any],
    facts: dict[str, Any],
    mcq_stem: str = "",
) -> Problem:
    return graph_scene.finish(make, lesson, stem, made, steps, level, drawn, facts, mcq_stem)


def drawn_check(
    kind: str, value: Any, pairs: Pairs, digits: int | None = None, **facts: Any
) -> dict[str, Any]:
    return graph_scene.drawn_check(_plain, kind, value, pairs, digits, **facts)


def tip_of(length: float, angle: float) -> tuple[float, float]:
    """طرف سهم من الأصل بطول `length` وزاوية `angle` درجة من المحور الأفقي الموجب، مقرَّبًا لأربع منازل."""
    return round(length * cos_deg(angle), 4), round(length * sin_deg(angle), 4)


def area(u: tuple, v: tuple) -> int:
    """مساحة متوازي الأضلاع ضلعاه المتجهان (مطلق محدد مركباتهما): صغيرها رسم رفيع لا يُقرأ."""
    return abs(u[0] * v[1] - u[1] * v[0])


def heading_arc(g: Graph, leg: tuple[int, str, str, int], name: str = "") -> None:
    """قوس زاوية الاتجاه الجغرافي عند الأصل: من المحور الذي تُقاس منه الزاوية إلى السهم، بقياسها بالدرجات (ومعها اسم
    السهم إن وُجد فلا يلتبس قوس بسهم)."""
    _, start, toward, angle = leg
    label = f"{name}={angle}°" if name else f"{angle}°"
    base, heading = STANDARD[start], standard_angle(start, toward, angle) % 360
    if (heading - base) % 360 < 180:
        g.add_angle(ORIGIN, base, heading, label)
    else:
        g.add_angle(ORIGIN, heading, base, label)


# ---------------------------------------------------------------------------------------------------------------
# 6.1 المتجهات في المستوى الإحداثي


@unit6("6.1", example=1)
def segment_form_from_graph(rng: random.Random) -> Problem:
    """الصورة التركيبية لقطعة متجهة مرسومة سهمًا بين نقطتين موسومتين: إحداثيا النهاية ناقص إحداثيي البداية."""

    def build() -> tuple | None:
        a, d = ivec(rng, 2, -6, 6), ivec(rng, 2, -7, 7, nonzero=True)
        b = add(a, d)
        if max(map(abs, b)) > 8:
            return None
        pairs = (("direction", scale(-1, d)), ("swap", d[::-1]), ("formula", add(a, b)))
        made = pick(d, pairs, value_text)

        def draw(g: Graph) -> None:
            g.add_segment(at(a), at(b), arrow=True)
            g.add_dot(*at(a), label="A")
            g.add_dot(*at(b), label="B")

        drawn = scene(extent_for(a, b), draw)
        return (a, b, d, pairs, made, drawn) if made and drawn else None

    a, b, d, pairs, made, drawn = retry(build)
    steps = (
        f"من الشكل $A{coords(a)}$ و$B{coords(b)}$",
        "نطرح إحداثيي البداية من إحداثيي النهاية بالترتيب",
        f"$\\langle {b[0]}-{par(a[0])}, {b[1]}-{par(a[1])}\\rangle={vec(d)}$",
    )
    return finish(
        "6.1",
        "ما الصورة التركيبية للمتجه الممثَّل بالقطعة المستقيمة المتجهة من $A$ إلى $B$ في الشكل؟",
        made,
        steps,
        "K",
        drawn,
        drawn_check("drawn_vector_segment", d, pairs),
    )


@unit6("6.1", example=1)
def equivalent_segment_from_graph(rng: random.Random) -> Problem:
    """قطعتان متكافئتان لهما الصورة التركيبية نفسها: نهاية الثانية بدايتها مضافًا إليها مركبات الأولى المرسومة."""

    def build() -> tuple | None:
        a, c, d = ivec(rng, 2, -5, 5), ivec(rng, 2, -5, 5), ivec(rng, 2, -6, 6, nonzero=True)
        b, e = add(a, d), add(c, d)
        if a == c or c == b or max(map(abs, (*b, *e))) > 9:
            return None
        pairs = (("direction", sub(c, d)), ("swap", add(c, d[::-1])), ("concept", d))
        made = pick(e, pairs, point_text)

        def draw(g: Graph) -> None:
            g.add_segment(at(a), at(b), arrow=True)
            for name, point in (("A", a), ("B", b), ("C", c)):
                g.add_dot(*at(point), label=name)

        drawn = scene(extent_for(a, b, c), draw)
        return (a, b, c, d, e, pairs, made, drawn) if made and drawn else None

    a, b, c, d, e, pairs, made, drawn = retry(build)
    steps = (
        f"من الشكل $A{coords(a)}$ و$B{coords(b)}$ و$C{coords(c)}$",
        f"القطعتان متكافئتان، فلهما الصورة التركيبية نفسها: $\\langle {b[0]}-{par(a[0])}, {b[1]}-{par(a[1])}\\rangle"
        f"={vec(d)}$",
        f"$D=({c[0]}+{par(d[0])}, {c[1]}+{par(d[1])})={coords(e)}$",
    )
    return finish(
        "6.1",
        "القطعة المتجهة من $C$ إلى $D$ تكافئ القطعة المتجهة من $A$ إلى $B$ في الشكل. ما إحداثيا النقطة $D$؟",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_vector_equivalent", e, pairs),
    )


@unit6("6.1", example=4)
def components_from_arrow_with_angle(rng: random.Random) -> Problem:
    """المركبتان من مقدار السهم المكتوب في تسميته وقوس زاوية اتجاهه المنفرجة: $r\\cos\\theta$ و$r\\sin\\theta$."""

    def build() -> tuple | None:
        r, theta = rng.randint(4, 9), rng.choice(OBTUSE)
        x_, y_ = r * sp.cos(theta * sp.pi / 180), r * sp.sin(theta * sp.pi / 180)
        value = (rounded(x_, 2), rounded(y_, 2))
        pairs = (
            ("swap", (rounded(y_, 2), rounded(x_, 2))),
            ("sign", (rounded(-x_, 2), rounded(y_, 2))),
            ("concept", (rounded(r * sp.cos(theta), 2), rounded(r * sp.sin(theta), 2))),
        )
        made = pick(value, pairs, decimal_vector(2))
        px, py = tip_of(r, theta)

        def draw(g: Graph) -> None:
            g.add_segment(ORIGIN, (px, py), arrow=True)
            g.add_segment((px, py), (px, 0.0), dashed=True)
            g.add_segment((px, py), (0.0, py), dashed=True)
            g.add_angle(ORIGIN, 0, theta, f"{theta}°")
            g.add_dot(px, py, label=f"v={r}")

        drawn = scene(r + 1, draw)
        return (r, theta, value, pairs, made, drawn) if made and drawn else None

    r, theta, value, pairs, made, drawn = retry(build)
    steps = (
        f"من الشكل $|\\mathbf{{v}}|={r}$ وزاوية الاتجاه ${degrees(theta)}$",
        f"$x={r}\\cos {degrees(theta)}\\approx {fixed(value[0], 2)}$، وهي سالبة لأن الزاوية منفرجة",
        f"$y={r}\\sin {degrees(theta)}\\approx {fixed(value[1], 2)}$",
        f"الصورة التركيبية ${vec(value, lambda c: fixed(c, 2))}$",
    )
    return finish(
        "6.1",
        "يبيّن الشكل المتجه $\\mathbf{v}$ ومقداره وزاوية اتجاهه ومركبتيه. اكتب صورته التركيبية لأقرب جزء من مئة.",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_vector_polar", value, pairs, digits=2),
        mcq_stem="يبيّن الشكل المتجه $\\mathbf{v}$ ومقداره وزاوية اتجاهه ومركبتيه. "
        "ما صورته التركيبية لأقرب جزء من مئة؟",
    )


@unit6("6.1", example=5)
def velocity_from_heading_graph(rng: random.Random) -> Problem:
    """متجه سرعة طائرة من اتجاهها الجغرافي: قوس زاويتها من الشمال نحو الشرق أو الغرب، والمركبتان شرقًا وشمالًا."""

    def build() -> tuple | None:
        tens, angle, toward = rng.randint(2, 8), rng.choice(NOT_SPECIAL), rng.choice(["east", "west"])
        speed = HUNDRED * tens
        side = 1 if toward == "east" else -1
        vx, vy = heading_vector(speed, "north", toward, angle)
        value = (rounded(vx, 2), rounded(vy, 2))
        pairs = (
            ("concept", (side * rounded(speed * cos_deg(angle), 2), rounded(speed * sin_deg(angle), 2))),
            ("direction", (-value[0], value[1])),
            ("sign", (value[0], -value[1])),
        )
        made = pick(value, pairs, decimal_vector(2))
        leg = (speed, "north", toward, angle)
        px, py = round(vx / HUNDRED, 4), round(vy / HUNDRED, 4)

        def draw(g: Graph) -> None:
            g.add_segment(ORIGIN, (px, py), arrow=True)
            heading_arc(g, leg)
            g.add_dot(px, py, label="v")

        drawn = scene(max(MIN_EXTENT, tens + 1), draw, GEOGRAPHIC)
        return (speed, angle, toward, side, value, pairs, made, drawn) if made and drawn else None

    speed, angle, toward, side, value, pairs, made, drawn = retry(build)
    theta = 90 - side * angle
    steps = (
        "الشرق اتجاه $x$ الموجب والشمال اتجاه $y$ الموجب، والقوس يبيّن الزاوية مع الشمال",
        f"زاوية الاتجاه مع محور $x$ الموجب: ${degrees(90)}{'-' if side == 1 else '+'}{degrees(angle)}={degrees(theta)}$",
        f"$\\langle {speed}\\cos {degrees(theta)}, {speed}\\sin {degrees(theta)}\\rangle\\approx "
        f"{vec(value, lambda c: fixed(c, 2))}$",
    )
    return finish(
        "6.1",
        f"يبيّن الشكل مسار طائرة سرعتها ${speed}$ كم/س، ووحدة الشبكة ${HUNDRED}$ كم/س. "
        "ما متجه سرعتها لأقرب جزء من مئة؟",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_vector_heading", value, pairs, digits=2),
    )


@unit6("6.1", example=6)
def direction_angle_from_graph(rng: random.Random) -> Problem:
    """زاوية اتجاه سهم من الأصل تحت المحور السيني، يُقرأ طرفه: الربعان الثالث والرابع بالزاوية $360^\\circ$ ناقص."""

    def build() -> tuple | None:
        v = (rng.choice([k for k in range(-9, 10) if k]), -rng.randint(1, 9))
        if abs(v[0]) == abs(v[1]):
            return None
        calculator = acos_deg(sp.Integer(v[0]) / norm(v))
        value = rounded(360 - calculator, 1)
        reference = atan_deg(sp.Rational(abs(v[1]), abs(v[0])))
        mirror = 360 - reference if v[0] < 0 else 180 + reference
        # في الربع الرابع ما تعطيه الحاسبة هو الزاوية المرجعية نفسها، فالمشتت المفهومي زاوية الربع الثاني (180 ناقصها)
        concept = reference if v[0] < 0 else 180 - reference
        pairs = (
            ("direction", rounded(calculator, 1)),
            ("concept", rounded(concept, 1)),
            ("sign", rounded(mirror, 1)),
        )
        made = pick(value, pairs, angle_text)

        def draw(g: Graph) -> None:
            g.add_segment(ORIGIN, at(v), arrow=True)
            g.add_dot(*at(v), label="v")

        drawn = scene(extent_for(v), draw)
        return (v, calculator, value, pairs, made, drawn) if made and drawn else None

    v, calculator, value, pairs, made, drawn = retry(build)
    quadrant = "الثالث" if v[0] < 0 else "الرابع"
    steps = (
        f"طرف السهم $({v[0]}, {v[1]})$، فـ ${given('v', v)}$",
        magnitude_steps(v),
        f"$\\cos^{{-1}}\\dfrac{{{v[0]}}}{{{tx(norm(v))}}}\\approx {fixed(calculator, 1)}^\\circ$",
        f"{'المركبتان سالبتان' if v[0] < 0 else 'المركبة الأفقية موجبة والرأسية سالبة'}، فالمتجه في الربع {quadrant}: "
        f"$360^\\circ-{fixed(calculator, 1)}^\\circ\\approx {fixed(value, 1)}^\\circ$",
    )
    return finish(
        "6.1",
        f"يبيّن الشكل المتجه $\\mathbf{{v}}$ من نقطة الأصل. ما زاوية اتجاهه؟ {TENTH}",
        made,
        steps,
        "R",
        drawn,
        drawn_check("drawn_vector_direction", value, pairs, digits=1),
    )


# ---------------------------------------------------------------------------------------------------------------
# 6.2 العمليات على المتجهات


def combination_operands(rng: random.Random, low: int, high: int) -> tuple | None:
    """(u، v، p، q) متجهان غير صفريين وغير متوازيين وكميتان قياسيتان بقيمتين مطلقتين مختلفتين."""
    u, v = ivec(rng, 2, low, high), ivec(rng, 2, low, high)
    p, q = rng.choice([2, 3, 4, -2, -3]), rng.choice([1, 2, 3, -1, -2, -3])
    if not any(u) or not any(v) or parallel(u, v) or abs(p) == abs(q):
        return None
    return u, v, p, q


@unit6("6.2", example=2)
def linear_combination_from_graph(rng: random.Random) -> Problem:
    """تركيب خطي لسهمين من الأصل يُقرأ طرفاهما: كل مركبة تُضرب في الكمية القياسية ثم تُجمع المركبات المتناظرة."""

    def build() -> tuple | None:
        if (operands := combination_operands(rng, -5, 5)) is None:
            return None
        u, v, p, q = operands
        value = combine(((p, u), (q, v)))
        pairs = (
            ("sign", combine(((p, u), (-q, v)))),
            ("partial", combine(((1, u), (q, v)))),
            ("swap", combine(((q, u), (p, v)))),
        )
        made = pick(value, pairs, value_text)

        def draw(g: Graph) -> None:
            for name, point in (("u", u), ("v", v)):
                g.add_segment(ORIGIN, at(point), arrow=True)
                g.add_dot(*at(point), label=name)

        drawn = scene(extent_for(u, v), draw)
        return (u, v, p, q, value, pairs, made, drawn) if made and drawn else None

    u, v, p, q, value, pairs, made, drawn = retry(build)
    steps = (
        f"من الشكل ${given('u', u)}$ و${given('v', v)}$",
        f"${p}{bold('u')}={vec(scale(p, u))}$، و${combo(((q, 'v'),))}={vec(scale(q, v))}$",
        f"نجمع المركبات المتناظرة: ${vec(value)}$",
    )
    return finish(
        "6.2",
        f"يبيّن الشكل المتجهين $\\mathbf{{u}}$ و$\\mathbf{{v}}$ من نقطة الأصل. ما ${combo(((p, 'u'), (q, 'v')))}$؟",
        made,
        steps,
        "K",
        drawn,
        drawn_check("drawn_vector_combination", value, pairs),
    )


@unit6("6.2", example=2)
def linear_combination_graph_choice(rng: random.Random) -> Problem:
    """اختر الرسم الصحيح: سهم من الأصل طرفه التركيب الخطي بالمركبات."""

    def build() -> tuple | None:
        if (operands := combination_operands(rng, -2, 2)) is None:
            return None
        u, v, p, q = operands
        shown = (
            ("", combine(((p, u), (q, v)))),
            ("sign", combine(((p, u), (-q, v)))),
            ("partial", combine(((1, u), (q, v)))),
            ("swap", combine(((q, u), (p, v)))),
        )
        tips = [tip for _, tip in shown]
        if len(set(tips)) != 4 or not all(any(tip) for tip in tips) or max(map(abs, sum(tips, ()))) > 8:
            return None
        extent = extent_for(*tips)

        def option(tip: tuple) -> dict | None:
            def draw(g: Graph) -> None:
                g.add_segment(ORIGIN, at(tip), arrow=True)
                g.add_dot(*at(tip), label="w")

            return scene(extent, draw)

        drawings = tuple(option(tip) for tip in tips)
        return (u, v, p, q, shown, drawings) if all(drawings) else None

    u, v, p, q, shown, drawings = retry(build)
    wrong, kinds = tagged_wrongs("graph:0", *((kind, f"graph:{i}") for i, (kind, _) in enumerate(shown) if i))
    value = shown[0][1]
    steps = (
        f"${p}{bold('u')}={vec(scale(p, u))}$، و${combo(((q, 'v'),))}={vec(scale(q, v))}$",
        f"${combo(((p, 'u'), (q, 'v')))}={vec(value)}$، فطرف السهم من الأصل النقطة ${coords(value)}$",
    )
    stem = (
        f"إذا كان ${given('u', u)}$ و${given('v', v)}$، فأي الأشكال الآتية يمثل ${combo(((p, 'u'), (q, 'v')))}$ "
        "بسهم من نقطة الأصل؟"
    )
    return Problem(
        "6.2",
        stem,
        "graph:0",
        wrong,
        steps,
        "K",
        {
            **drawn_check("drawn_vector_combination_options", value, shown[1:]),
            "stem": stem,
            "options": list(drawings),
        },
        option_graphs=drawings,
        wrong_kinds=kinds,
        essay_ok=False,
    )


@unit6("6.2", example=3)
def parallelogram_vertex_from_graph(rng: random.Random) -> Problem:
    """طريقة متوازي الأضلاع: سهما $\\mathbf{u}$ و$\\mathbf{v}$ من النقطة $P$ والقطر سهمًا، ورأسه $Q$ يُقرأ إحداثياه."""

    def build() -> tuple | None:
        start, u, v = ivec(rng, 2, -3, 3), ivec(rng, 2, -4, 4), ivec(rng, 2, -4, 4)
        if not any(u) or not any(v) or area(u, v) < 6:
            return None
        first, second, value = add(start, u), add(start, v), add(start, u, v)
        pairs = (
            ("sign", add(start, sub(u, v))),
            ("partial", add(u, v)),
            ("direction", sub(start, add(u, v))),
        )
        made = pick(value, pairs, point_text)

        def draw(g: Graph) -> None:
            draw_parallelogram(g, start, first, second, value, ("u", "v", "Q"), "P")

        drawn = scene(extent_for(start, first, second, value), draw)
        return (start, u, v, first, second, value, pairs, made, drawn) if made and drawn else None

    start, u, v, first, second, value, pairs, made, drawn = retry(build)
    steps = (
        f"من الشكل $P{coords(start)}$ وطرفا السهمين ${coords(first)}$ و${coords(second)}$، فـ ${given('u', u)}$ و${given('v', v)}$",
        f"الرأس المقابل للنقطة $P$ طرف المجموع ${bold('u')}+{bold('v')}={vec(add(u, v))}$ مرسومًا من $P$",
        f"$({start[0]}+{par(u[0] + v[0])}, {start[1]}+{par(u[1] + v[1])})={coords(value)}$",
    )
    return finish(
        "6.2",
        "يبيّن الشكل المتجهين $\\mathbf{u}$ و$\\mathbf{v}$ مرسومين من النقطة $P$ ومتوازي الأضلاع المكمل بهما. "
        "ما إحداثيا الرأس $Q$ المقابل للنقطة $P$؟",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_vector_parallelogram", value, pairs),
    )


@unit6("6.2", example=4)
def boat_resultant_from_graph(rng: random.Random) -> Problem:
    """سرعة قارب يحرفه تيار: سهما السرعتين بقوسي اتجاهيهما الجغرافيين والمحصلة سهمًا، ومقدارها بنظرية فيثاغورس."""

    def build() -> tuple | None:
        boat = (rng.randint(6, 10), "north", rng.choice(["east", "west"]), rng.choice(NOT_SPECIAL))
        current = (
            rng.randint(2, 4),
            rng.choice(["east", "west"]),
            rng.choice(["north", "south"]),
            rng.choice(NOT_SPECIAL),
        )
        b, c = heading_vector(*boat), heading_vector(*current)
        total = add(b, c)
        value = rounded(math.hypot(*total), 1)
        pairs = (
            ("concept", sp.Integer(boat[0] + current[0])),
            ("formula", rounded(math.hypot(boat[0], current[0]), 1)),
            ("sign", rounded(math.hypot(*sub(b, c)), 1)),
        )
        made = pick(value, pairs, decimal_text(1))
        tips = [tuple(round(part, 4) for part in tip) for tip in (b, c, total)]

        def draw(g: Graph) -> None:
            for (name, tip), leg in zip((("b", tips[0]), ("c", tips[1])), (boat, current), strict=True):
                g.add_segment(ORIGIN, tip, arrow=True)
                heading_arc(g, leg, name)
                g.add_dot(*tip, label=name)
            g.add_segment(ORIGIN, tips[2], arrow=True)
            g.add_dot(*tips[2], label="b+c")

        drawn = scene(extent_for(*tips), draw, GEOGRAPHIC)
        return (boat, current, b, c, total, value, pairs, made, drawn) if made and drawn else None

    boat, current, b, c, total, value, pairs, made, drawn = retry(build)

    def show(w: tuple) -> str:
        return vec(w, lambda part: fixed(part, 2))

    steps = (
        "نجعل الشرق اتجاه $x$ الموجب والشمال اتجاه $y$ الموجب، ونحلل كل سرعة بزاوية اتجاهها مع محور $x$",
        f"القارب $\\approx {show(b)}$، والتيار $\\approx {show(c)}$",
        f"المحصلة: المجموع $\\approx {show(total)}$",
        f"مقدارها $\\approx\\sqrt{{{dec_par(total[0])}^2+{dec_par(total[1])}^2}}\\approx {fixed(value, 1)}$ كم/س",
    )
    return finish(
        "6.2",
        f"يبيّن الشكل سرعة قارب $\\mathbf{{b}}$ وسرعة تيار $\\mathbf{{c}}$ ومحصلتهما، وسرعتاهما ${boat[0]}$ و${current[0]}$ كم/س، "
        "ووحدة الشبكة $1$ كم/س. ما مقدار المحصلة لأقرب عُشر؟",
        made,
        steps,
        "R",
        drawn,
        drawn_check("drawn_vector_boat", value, pairs, digits=1),
    )


@unit6("6.2", example=5)
def difference_magnitude_from_graph(rng: random.Random) -> Problem:
    """الطرح جمع المعاكس: القطر من الأصل في متوازي أضلاع ضلعاه $\\mathbf{u}$ و$-\\mathbf{v}$ هو $\\mathbf{u}-\\mathbf{v}$."""

    def build() -> tuple | None:
        u, v = ivec(rng, 2, -5, 5), ivec(rng, 2, -5, 5)
        if not any(u) or not any(v) or area(u, v) < 6:
            return None
        negative, diff = scale(-1, v), sub(u, v)
        value = norm(diff)
        pairs = (
            ("sign", norm(add(u, v))),
            ("concept", sp.Abs(norm(u) - norm(v))),
            ("square", sp.Integer(dot(diff, diff))),
        )
        made = pick(value, pairs, value_text)

        def draw(g: Graph) -> None:
            draw_parallelogram(g, ORIGIN, u, negative, diff, ("u", "−v", "u−v"))

        drawn = scene(extent_for(u, negative, diff), draw)
        return (u, v, negative, diff, value, pairs, made, drawn) if made and drawn else None

    u, v, negative, diff, value, pairs, made, drawn = retry(build)
    steps = (
        f"من الشكل ${given('u', u)}$ و$-{bold('v')}={vec(negative)}$",
        f"${bold('u')}-{bold('v')}={bold('u')}+(-{bold('v')})={vec(diff)}$",
        f"$|{bold('u')}-{bold('v')}|=\\sqrt{{{par(diff[0])}^2+{par(diff[1])}^2}}={tx(value)}$",
    )
    return finish(
        "6.2",
        "يبيّن الشكل متوازي أضلاع ضلعاه $\\mathbf{u}$ و$-\\mathbf{v}$ من نقطة الأصل وقطره $\\mathbf{u}-\\mathbf{v}$. "
        f"ما $|{bold('u')}-{bold('v')}|$؟",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_vector_difference", value, pairs),
    )


# ---------------------------------------------------------------------------------------------------------------
# 6.3 الضرب القياسي


@unit6("6.3", example=3)
def angle_between_from_graph(rng: random.Random) -> Problem:
    """قياس الزاوية بين سهمين من الأصل يُقرأ طرفاهما: قسمة ضربهما القياسي على حاصل ضرب مقداريهما ثم معكوس جيب التمام."""

    def build() -> tuple | None:
        u, v = ivec(rng, 2, -6, 6), ivec(rng, 2, -6, 6)
        if not any(u) or not any(v) or parallel(u, v) or dot(u, v) == 0:
            return None
        product, lengths = dot(u, v), norm(u) * norm(v)
        theta = acos_deg(product / lengths)
        if not 15 < float(theta) < 165:
            return None
        value = rounded(theta, 1)
        pairs = angle_pairs(product, lengths, theta)
        made = pick(value, pairs, angle_text)
        first, second = (round(math.degrees(math.atan2(w[1], w[0])) % 360, 4) for w in (u, v))
        if (second - first) % 360 > 180:
            first, second = second, first

        def draw(g: Graph) -> None:
            for name, point in (("u", u), ("v", v)):
                g.add_segment(ORIGIN, at(point), arrow=True)
                g.add_dot(*at(point), label=name)
            g.add_angle(ORIGIN, first, second, "θ")

        drawn = scene(extent_for(u, v), draw)
        return (u, v, product, theta, value, pairs, made, drawn) if made and drawn else None

    u, v, product, theta, value, pairs, made, drawn = retry(build)
    steps = (f"من الشكل ${given('u', u)}$ و${given('v', v)}$", *angle_steps(u, v, product, theta))
    return finish(
        "6.3",
        f"يبيّن الشكل المتجهين $\\mathbf{{u}}$ و$\\mathbf{{v}}$ من نقطة الأصل والزاوية $\\theta$ بينهما. "
        f"ما قياس $\\theta$؟ {TENTH}",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_vector_angle", value, pairs, digits=1),
    )
