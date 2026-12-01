"""صيغ العاشر ذات الرسم: قراءة القطع المكافئ (ومعه المستقيم) والدائرة من تمثيلها البياني، واختيار الرسم الصحيح،
و«مثّل بيانيًا» (السؤال بشبكة إحداثية فارغة يرسم عليها الطالب، ورسم الإجابة answer_graph في مفتاح الحل وحده).
ومعها خط الأعداد لمجموعات حل المتباينات التربيعية (2.9) بالأنماط الثلاثة نفسها.

الأعداد تُختار بحيث تقع النقاط المقروءة (الرأس، المقطعان، نقاط التقاطع) على خطوط الشبكة. الحقل check يحمل
الرسم نفسه، فالاختبار يقرأ الجواب من النقاط المرسومة لا من معادلة البناء. الخيار الأول من option_graphs هو الصحيح.
"""

from __future__ import annotations

import functools
import math
import random
from collections.abc import Callable, Sequence
from fractions import Fraction
from typing import Any

import sympy as sp

from .figure_layout import texts_stay_close
from .generators import Problem, choose, m, nz, tagged_wrongs, tex, variant, x
from .grade10_problems import (
    CRITERIA,
    G10,
    HALF,
    LETTER_SETS,
    NAMES,
    OP_NAMES,
    OP_TEX,
    OTHERS_KINDS,
    PROJECTION_SHAPES,
    RIGHT_NAMES,
    SHADOW_SCENES,
    altitude_mean_steps,
    center_and_radius,
    circle,
    criterion_data,
    criterion_reason,
    inequality_solution,
    lead,
    leg_steps,
    legs_for_angle,
    linear_label,
    midsegment_steps,
    midsegment_values,
    opening,
    other_flags,
    pair_of_triangles,
    parallel_algebra_steps,
    parallel_algebra_values,
    parallel_steps,
    parallel_values,
    product,
    proportion_steps,
    right_triangle_values,
    shadow_steps,
    shadow_values,
    similar_sides_steps,
    similar_sides_values,
    solution_flags,
    solution_wrongs,
    solutions,
    solved_inequality,
    square_product_parts,
    statement_sequence,
    statement_steps,
    transversal_values,
    triangle,
    two_roots,
    vertex_form,
    wrong_orders,
)
from .graphs import Graph, NumberLine, Transversals, Triangle, TriangleFigure, Window

WINDOW = Window(-7, 7, -7, 7)
LOW, HIGH = WINDOW.x_min, WINDOW.x_max
GIVEN = "يبيّن الشكل التمثيل البياني للدالة $f$."
WHICH = "أي التمثيلات البيانية الآتية يمثّل الدالة"
DRAW = "مثّل بيانيًا الدالة"
DRAWN = "نعيّن النقاط ونصل بينها بمنحنى أملس، فنحصل على التمثيل البياني في الشكل."
OPTIONS = ("graph:1", "graph:2", "graph:3")
# المسافة بين المقطعين ومعاملات x² التي تُبقي الرأس داخل النافذة وعلى نصف مربع على الأكثر
SPANS: dict[int, tuple[Any, ...]] = {2: (1, 2), 4: (1, HALF), 6: (HALF,)}
DISCRIMINANT = {
    2: "المميّز موجب، وللمعادلة حلّان حقيقيان",
    1: "المميّز صفر، وللمعادلة حل حقيقي واحد",
    0: "المميّز سالب، وليس للمعادلة حل حقيقي",
}


# (المعامل، إحداثي x لنقطة شبكية على المنحنى داخل النافذة)
COEFFICIENT_POINTS = (
    (sp.Rational(1, 4), 2),
    (sp.Rational(1, 4), 4),
    (sp.Rational(1, 3), 3),
    (HALF, 2),
    (sp.Rational(3, 4), 2),
    (1, 1),
    (1, 2),
    (sp.Rational(3, 2), 2),
    (2, 1),
    (3, 1),
)


def grid() -> dict[str, Any]:
    """شبكة فارغة يرسم عليها الطالب: نسخة لكل مسألة، فتعديل رسم جزء لا يسري إلى غيره."""
    return Graph(WINDOW, label="").as_dict()


def plot(*functions: sp.Expr, dots: tuple[tuple[Any, Any], ...] = ()) -> dict[str, Any]:
    graph = Graph(WINDOW, label="f" if len(functions) == 1 else "")
    for f in functions:
        graph.add_curve(f, LOW, HIGH)
    for px, py in dots:
        graph.add_dot(float(px), float(py))
    return graph.as_dict()


def rule(a: Any, h: int, k: int) -> sp.Expr:
    return a * (x - h) ** 2 + k


def roots_parabola(rng: random.Random) -> tuple[Any, int, int, sp.Expr]:
    """(a، r₁، r₂، الدالة): مقطعان صحيحان ورأس إحداثيه x صحيح."""
    span = rng.choice(list(SPANS))
    r1 = rng.randint(-5, 5 - span)
    a = rng.choice(SPANS[span]) * rng.choice([1, -1])
    return a, r1, r1 + span, a * (x - r1) * (x - r1 - span)


def point(px: Any, py: Any) -> str:
    return f"$({tex(px)},{tex(py)})$"


@variant("1.1", G10, example=2)
def coefficient_from_graph(rng: random.Random) -> Problem:
    a, px = rng.choice(COEFFICIENT_POINTS)
    sign = rng.choice([1, -1])
    a, px = sp.sympify(a * sign), px * rng.choice([1, -1])
    py = a * px**2
    graph = plot(a * x**2, dots=((0, 0), (px, py)))
    answer = m(a)
    wrong, kinds = tagged_wrongs(
        a, ("sign", -a), ("square", py / px), ("formula", 1 / a), ("coefficient", py)
    )
    return Problem(
        "1.1",
        f"{GIVEN} إذا كانت $f(x)=ax^2$، فما قيمة $a$؟",
        answer,
        wrong,
        (
            f"يمر التمثيل البياني بالنقطة {point(px, py)}.",
            f"بالتعويض: ${tex(py)}=a({px})^2$، إذن $a={tex(a)}$.",
        ),
        "A",
        {"type": "g10_graph_rule", "graph": graph, "f": a * x**2, "answer": answer, "text": answer},
        graph=graph,
        wrong_kinds=kinds,
    )


@variant("1.2", G10, example=3)
def vertex_form_rule_from_graph(rng: random.Random) -> Problem:
    a = rng.choice([1, 2, HALF]) * rng.choice([1, -1])
    step = 2 if abs(a) == HALF else 1
    h, k = nz(rng, -4, 4), nz(rng, -4, 4)
    px, py = h + step, k + a * step**2
    graph = plot(rule(a, h, k), dots=((h, k), (px, py)))
    answer = f"$f(x)={vertex_form(a, h, k)}$"
    wrong, kinds = tagged_wrongs(
        answer,
        ("sign", f"$f(x)={vertex_form(a, -h, k)}$"),
        ("direction", f"$f(x)={vertex_form(-a, h, k)}$"),
        ("swap", f"$f(x)={vertex_form(a, k, h)}$"),
        ("sign", f"$f(x)={vertex_form(a, h, -k)}$"),
    )
    what = "قاعدة الدالة $f$ بصيغة الرأس"
    return Problem(
        "1.2",
        f"{GIVEN} اكتب {what}.",
        answer,
        wrong,
        (
            f"الرأس {point(h, k)}، فتكون $f(x)=a(x-h)^2+k$ حيث $h={h}$ و$k={k}$.",
            f"بتعويض النقطة {point(px, py)} نجد $a={tex(a)}$.",
            f"إذن {answer}.",
        ),
        "A",
        {"type": "g10_graph_rule", "graph": graph, "f": rule(a, h, k), "answer": answer, "text": answer},
        graph=graph,
        wrong_kinds=kinds,
        mcq_stem=f"{GIVEN} {choose(what)}",
    )


def graph_choice(
    lesson: str,
    stem: str,
    graphs: tuple[dict[str, Any], ...],
    check: dict[str, Any],
    kinds: tuple[str, ...],
    steps: tuple[str, ...],
    level: str,
) -> Problem:
    """«اختر الرسم الصحيح»: أربعة رسوم أولها الصحيح، وkinds أنواع أخطاء الثلاثة الأخرى."""
    wrong, tagged = tagged_wrongs("graph:0", *zip(kinds, OPTIONS, strict=True))
    return Problem(
        lesson,
        stem,
        "graph:0",
        wrong,
        steps,
        level,
        check | {"options": graphs},
        option_graphs=graphs,
        wrong_kinds=tagged,
        essay_ok=False,
    )


def option_problem(
    lesson: str,
    shown: str,
    functions: tuple[sp.Expr, ...],
    kinds: tuple[str, ...],
    steps: tuple[str, ...],
    level: str,
) -> Problem:
    """«أي رسم يمثّل الدالة»: functions أربع دوال أولها الصحيحة، وkinds أنواع أخطاء الثلاث الأخرى."""
    return graph_choice(
        lesson,
        f"{WHICH} $f(x)={shown}$؟",
        tuple(plot(f) for f in functions),
        {"type": "g10_graph_choice", "f": functions[0]},
        kinds,
        steps,
        level,
    )


@variant("1.2", G10, example=3)
def graph_of_vertex_form(rng: random.Random) -> Problem:
    a, h, k = rng.choice([-1, 1]), nz(rng, -3, 3), nz(rng, -3, 3)
    return option_problem(
        "1.2",
        vertex_form(a, h, k),
        (rule(a, h, k), rule(a, -h, k), rule(a, h, -k), rule(-a, h, k)),
        ("sign", "sign", "direction"),
        (f"الرأس {point(h, k)}.", f"معامل المربع ${a}$، فيفتح القطع المكافئ إلى {opening(a)}."),
        "K",
    )


def standard_choice(lesson: str, rng: random.Random, level: str, complete: bool) -> Problem:
    a = 1 if complete else rng.choice([-1, 1])
    h, k = nz(rng, -3, 3), nz(rng, -3, 3)
    f = sp.expand(rule(a, h, k))
    shape = (
        f"بإكمال المربع: $f(x)={vertex_form(a, h, k)}$، فالرأس {point(h, k)}."
        if complete
        else f"محور التماثل $x={h}$ والرأس {point(h, k)}."
    )
    return option_problem(
        lesson,
        tex(f),
        (rule(a, h, k), rule(a, -h, k), rule(a, h, -k), rule(-a, h, k)),
        ("sign", "sign", "direction"),
        (shape, f"معامل $x^2$ هو ${a}$، فيفتح القطع المكافئ إلى {opening(a)}."),
        level,
    )


@variant("1.3", G10, example=2)
def graph_of_standard_form(rng: random.Random) -> Problem:
    return standard_choice("1.3", rng, "A", complete=False)


@variant("2.5", G10, example=4)
def graph_after_completing_square(rng: random.Random) -> Problem:
    return standard_choice("2.5", rng, "A", complete=True)


@variant("1.3", G10, example=2)
def vertex_and_axis_from_graph(rng: random.Random) -> Problem:
    a, h, k = rng.choice([-2, -1, 1, 2]), nz(rng, -4, 4), nz(rng, -4, 4)
    graph = plot(rule(a, h, k), dots=((h, k),))

    def described(vx: int, vy: int, axis: str) -> str:
        return f"الرأس {point(vx, vy)} ومحور التماثل ${axis}$"

    answer = described(h, k, f"x={h}")
    wrong, kinds = tagged_wrongs(
        answer,
        ("sign", described(-h, k, f"x={-h}")),
        ("swap", described(k, h, f"x={k}")),
        ("concept", described(h, k, f"y={k}")),
        ("sign", described(h, -k, f"x={h}")),
    )
    return Problem(
        "1.3",
        f"{GIVEN} حدّد إحداثيي الرأس ومعادلة محور التماثل.",
        answer,
        wrong,
        (
            f"الرأس هو النقطة {'العليا' if a < 0 else 'الدنيا'} في المنحنى: {point(h, k)}.",
            f"محور التماثل المستقيم الرأسي المار بالرأس: $x={h}$.",
        ),
        "K",
        {"type": "g10_graph_vertex", "graph": graph, "h": h, "k": k, "answer": answer, "text": answer},
        graph=graph,
        wrong_kinds=kinds,
    )


@variant("2.1", G10, example=1)
def solutions_read_from_graph(rng: random.Random) -> Problem:
    _, r1, r2, f = roots_parabola(rng)
    graph = plot(f, dots=((r1, 0), (r2, 0)))
    answer = solutions(r1, r2)
    wrong, kinds = solution_wrongs(answer, r1, r2)
    return Problem(
        "2.1",
        f"{GIVEN} ما حلول المعادلة $f(x)=0$؟",
        answer,
        wrong,
        (
            "حلول المعادلة $f(x)=0$ هي الإحداثيات $x$ لنقاط تقاطع التمثيل البياني مع المحور $x$.",
            f"المقطعان $x$ هما ${r1}$ و${r2}$، إذن {answer}.",
        ),
        "K",
        {"type": "g10_graph_roots", "graph": graph, "roots": (r1, r2), "answer": answer, "text": answer},
        graph=graph,
        wrong_kinds=kinds,
    )


@variant("2.2", G10, example=5)
def factored_form_from_graph(rng: random.Random) -> Problem:
    a, r1, r2, f = roots_parabola(rng)
    graph = plot(f, dots=((r1, 0), (r2, 0), ((r1 + r2) // 2, f.subs(x, (r1 + r2) // 2))))

    def written(c: Any, p: int, q: int) -> str:
        return f"$f(x)={lead(c)}{product(p, q)}$"

    answer = written(a, r1, r2)
    wrong, kinds = tagged_wrongs(
        answer,
        ("sign", written(a, -r1, -r2)),
        ("direction", written(-a, r1, r2)),
        ("sign", written(a, -r1, r2)),
        ("sign", written(a, r1, -r2)),
        ("sign", written(-a, -r1, -r2)),
    )
    middle = (r1 + r2) // 2
    what = "قاعدة الدالة $f$ بالصيغة التحليلية"
    return Problem(
        "2.2",
        f"{GIVEN} اكتب {what}.",
        answer,
        wrong,
        (
            f"المقطعان $x$ هما ${r1}$ و${r2}$، فتكون $f(x)=a{product(r1, r2)}$.",
            f"بتعويض الرأس {point(middle, f.subs(x, middle))} نجد $a={tex(sp.sympify(a))}$.",
            f"إذن {answer}.",
        ),
        "A",
        {"type": "g10_graph_rule", "graph": graph, "f": f, "answer": answer, "text": answer},
        graph=graph,
        wrong_kinds=kinds,
        mcq_stem=f"{GIVEN} {choose(what)}",
    )


@variant("2.6", G10, example=4)
def discriminant_sign_from_graph(rng: random.Random) -> Problem:
    count = rng.choice([0, 1, 2])
    a, h = rng.choice([-1, 1]), rng.randint(-4, 4)
    size = rng.choice([1, 4])
    k = 0 if count == 1 else (-a * size if count == 2 else a * size)
    graph = plot(rule(a, h, k))
    answer = DISCRIMINANT[count]
    wrong = (
        *(text for n, text in DISCRIMINANT.items() if n != count),
        "المميّز سالب، وللمعادلة حلّان حقيقيان",
    )
    touches = {0: "لا يقطع المحور $x$", 1: "يمسّ المحور $x$ في نقطة واحدة", 2: "يقطع المحور $x$ في نقطتين"}
    return Problem(
        "2.6",
        f"{GIVEN} ماذا تستنتج عن مميّز المعادلة $f(x)=0$ وعدد حلولها الحقيقية؟",
        answer,
        wrong,
        (f"التمثيل البياني {touches[count]}.", f"إذن {answer}."),
        "A",
        {
            "type": "g10_graph_root_count",
            "graph": graph,
            "count": count,
            "answer": answer,
            "text": DISCRIMINANT[count],
        },
        graph=graph,
        wrong_kinds=("concept", "concept", "concept"),
    )


def drawn_system(rng: random.Random) -> tuple[sp.Expr, sp.Expr, tuple[int, int], tuple[int, int]]:
    """(القطع المكافئ، المستقيم، نقطتا التقاطع): النقطتان والرأس داخل النافذة على خطوط الشبكة."""
    while True:
        a, slope, shift = rng.choice([-1, 1]), rng.choice([-2, -1, 1, 2]), rng.randint(-3, 3)
        p = rng.randint(-4, 2)
        q = p + rng.choice([2, 3, 4])
        y1, y2 = slope * p + shift, slope * q + shift
        line = slope * x + shift
        f = sp.expand(line + a * (x - p) * (x - q))
        vertex = sp.solve(sp.diff(f, x), x)[0]
        # النقطتان والرأس داخل النافذة، والإحداثيان مختلفان حتى يكون خطأ التبديل بديلًا حقيقيًا
        if max(abs(y1), abs(y2), abs(f.subs(x, vertex))) <= 6 and (p, q) != (y1, y2) and abs(vertex) <= 6:
            return f, line, (p, y1), (q, y2)


@variant("2.8", G10, example=2)
def system_solutions_from_graph(rng: random.Random) -> Problem:
    f, line, (p, y1), (q, y2) = drawn_system(rng)
    graph = plot(f, line, dots=((p, y1), (q, y2)))

    def pair(first: tuple[int, int], second: tuple[int, int]) -> str:
        return f"{point(*first)} و{point(*second)}"

    answer = pair((p, y1), (q, y2))
    wrong, kinds = tagged_wrongs(
        answer,
        ("swap", pair((y1, p), (y2, q))),
        ("sign", pair((-p, y1), (-q, y2))),
        ("sign", pair((p, -y1), (q, -y2))),
        ("nearby", pair((p, y1 + 1), (q, y2 + 1))),
    )
    return Problem(
        "2.8",
        "يبيّن الشكل التمثيل البياني لنظام من معادلة خطية وأخرى تربيعية. ما حل النظام؟",
        answer,
        wrong,
        (
            "حل النظام نقاط تقاطع المستقيم مع القطع المكافئ.",
            f"يتقاطعان في {answer}.",
        ),
        "K",
        {
            "type": "g10_graph_system",
            "graph": graph,
            "points": ((p, y1), (q, y2)),
            "answer": answer,
            "text": answer,
        },
        graph=graph,
        wrong_kinds=kinds,
    )


@variant("2.9", G10, example=2)
def inequality_read_from_graph(rng: random.Random) -> Problem:
    a, r1, r2, f = roots_parabola(rng)
    op = rng.choice(list(OP_TEX))
    graph = plot(f, dots=((r1, 0), (r2, 0)))
    answer, intervals, pieces, others = solved_inequality(1 if a > 0 else -1, r1, r2, op)
    above = op in (">", ">=")
    return Problem(
        "2.9",
        f"{GIVEN} ما حل المتباينة $f(x){OP_TEX[op]} 0$؟",
        answer,
        others,
        (
            f"المتباينة تحوي الرمز «{OP_NAMES[op]}»، فنحدّد الجزء من المنحنى الذي يقع "
            f"{'فوق' if above else 'تحت'} المحور $x$.",
            f"المقطعان $x$ هما ${r1}$ و${r2}$.",
            f"إذن حل المتباينة {answer}، أي {intervals}.",
        ),
        "K",
        {"type": "g10_graph_inequality", "graph": graph, "op": op, "pieces": pieces},
        graph=graph,
        wrong_kinds=OTHERS_KINDS,
    )


# ---- «مثّل بيانيًا»: السؤال بشبكة فارغة، ورسم الإجابة في المفتاح وحده ----


def drawing(
    lesson: str,
    stem: str,
    answer: str,
    steps: tuple[str, ...],
    check: dict[str, Any],
    graph: dict[str, Any],
    blank: dict[str, Any] | None = None,
) -> Problem:
    """سؤال مقالي يُطلب فيه الرسم على blank (الشبكة الإحداثية الفارغة إن لم يُعطَ): لا خيارات، ورسم الإجابة
    يحمله check كذلك فيُفحص عدديًا."""
    return Problem(
        lesson,
        stem,
        answer,
        (),
        steps,
        "A",
        check | {"graph": graph},
        mcq_ok=False,
        graph=blank or grid(),
        answer_graph=graph,
    )


def parabola_summary(a: Any, h: int, k: int) -> str:
    return f"قطع مكافئ رأسه {point(h, k)} ومحور تماثله $x={h}$ ويفتح إلى {opening(a)}"


def mirrored(left: int, right: int, height: Any) -> str:
    return (
        f"نقطتان متماثلتان حول المحور: $f({left})=f({right})={tex(height)}$، "
        f"أي {point(left, height)} و{point(right, height)}."
    )


@variant("1.2", G10, example=3)
def draw_vertex_form(rng: random.Random) -> Problem:
    a = rng.choice([1, 2, HALF]) * rng.choice([1, -1])
    step = 2 if abs(a) == HALF else 1
    h, k = nz(rng, -4, 4), nz(rng, -4, 4)
    side = k + a * step**2
    f = rule(a, h, k)
    graph = plot(f, dots=((h, k), (h - step, side), (h + step, side)))
    return drawing(
        "1.2",
        f"{DRAW} $f(x)={vertex_form(a, h, k)}$.",
        parabola_summary(a, h, k),
        (
            f"الصيغة $f(x)=a(x-h)^2+k$ حيث $h={h}$ و$k={k}$، فالرأس {point(h, k)} ومحور التماثل $x={h}$.",
            f"$a={tex(sp.sympify(a))}$، فيفتح القطع المكافئ إلى {opening(a)}.",
            mirrored(h - step, h + step, side),
            DRAWN,
        ),
        {"type": "g10_draw_vertex", "f": f, "h": h, "k": k, "up": a > 0},
        graph,
    )


@variant("1.3", G10, example=2)
def draw_standard_form(rng: random.Random) -> Problem:
    a, h, k = rng.choice([-1, 1]), nz(rng, -3, 3), nz(rng, -3, 3)
    f = sp.expand(rule(a, h, k))
    b = f.coeff(x, 1)
    side = k + a
    graph = plot(f, dots=((h, k), (h - 1, side), (h + 1, side)))
    return drawing(
        "1.3",
        f"{DRAW} $f(x)={tex(f)}$.",
        parabola_summary(a, h, k),
        (
            rf"محور التماثل $x=-\dfrac{{b}}{{2a}}=-\dfrac{{{tex(b)}}}{{2({a})}}={h}$.",
            f"الرأس: $f({h})={k}$، أي {point(h, k)}، ومعامل $x^2$ هو ${a}$ فيفتح القطع المكافئ إلى {opening(a)}.",
            mirrored(h - 1, h + 1, side),
            DRAWN,
        ),
        {"type": "g10_draw_axis", "f": f, "axis": h, "points": ((h - 1, side), (h + 1, side))},
        graph,
    )


def intercepts_drawing(lesson: str, rng: random.Random, kind: str, factored: bool) -> Problem:
    a, r1, r2, f = roots_parabola(rng)
    middle = (r1 + r2) // 2
    top = f.subs(x, middle)
    graph = plot(f, dots=((r1, 0), (r2, 0), (middle, top)))
    if factored:
        stem = f"{DRAW} $f(x)={lead(a)}{product(r1, r2)}$ مستعملًا مقطعيها $x$."
        answer = f"قطع مكافئ مقطعاه $x$ هما ${r1}$ و${r2}$ ورأسه {point(middle, top)}"
        steps = (
            f"من الصيغة التحليلية: المقطعان $x$ هما ${r1}$ و${r2}$.",
            f"محور التماثل في منتصف المسافة بينهما: $x={middle}$، والرأس {point(middle, top)}.",
            DRAWN,
        )
    else:
        standard = tex(sp.expand(f))
        stem = f"حُلّ المعادلة ${standard}=0$ بالتمثيل البياني."
        answer = solutions(r1, r2)
        steps = (
            f"نمثّل الدالة $f(x)={standard}$ بيانيًا: رأسها {point(middle, top)}.",
            DRAWN,
            f"يقطع التمثيل البياني المحور $x$ عند ${r1}$ و${r2}$، إذن {answer}.",
        )
    return drawing(lesson, stem, answer, steps, {"type": kind, "f": f, "roots": (r1, r2)}, graph)


@variant("2.1", G10, example=1)
def solve_equation_by_graphing(rng: random.Random) -> Problem:
    return intercepts_drawing("2.1", rng, "g10_draw_solve", factored=False)


@variant("2.2", G10, example=5)
def draw_factored_form(rng: random.Random) -> Problem:
    return intercepts_drawing("2.2", rng, "g10_draw_intercepts", factored=True)


@variant("2.8", G10, example=2)
def solve_system_by_graphing(rng: random.Random) -> Problem:
    f, line, first, second = drawn_system(rng)
    graph = plot(f, line, dots=(first, second))
    answer = f"{point(*first)} و{point(*second)}"
    return drawing(
        "2.8",
        f"حُلّ النظام $y={tex(f)}$ و$y={tex(line)}$ بالتمثيل البياني.",
        answer,
        (
            "نمثّل القطع المكافئ والمستقيم في المستوى الإحداثي نفسه، كما في الشكل.",
            f"يتقاطعان في {answer}، وهما حلّا النظام.",
        ),
        {"type": "g10_draw_system", "f": f, "line": line, "points": (first, second)},
        graph,
    )


# ---- 2.10: الدائرة في المستوى الإحداثي (مركز ونصف قطر صحيحان، والدائرة كاملة داخل النافذة) ----

SHOWN_CIRCLE = "يبيّن الشكل دائرة في المستوى الإحداثي ومركزها."
# بلا 2: عنده يساوي خطأ «2r» خطأ «r²» فيغيب أحدهما عن الخيارات
READ_RADII = (3, 4, 5)


def circle_plot(h: int, k: int, r: int, marked: tuple[tuple[int, int], ...] = ()) -> dict[str, Any]:
    """الدائرة ومركزها المعيَّن، ومعهما النقاط التي يعيّنها الطالب عند رسمها."""
    graph = Graph(WINDOW, label="").add_circle((h, k), r)
    for px, py in ((h, k), *marked):
        graph.add_dot(px, py)
    return graph.as_dict()


def drawn_circle(rng: random.Random, radii: tuple[int, ...], widest: int = 0) -> tuple[int, int, int]:
    """(h، k، r): دائرة داخل النافذة (وتبقى داخلها بنصف القطر widest إن كان أكبر)، وإحداثيا المركز غير صفريين
    ومختلفان بالقيمة المطلقة، فعكس الإشارة وتبديل الإحداثيين يعطيان دوائر متمايزة."""
    r = rng.choice(radii)
    reach = HIGH - max(r, widest)
    while True:
        h, k = nz(rng, -reach, reach), nz(rng, -reach, reach)
        if abs(h) != abs(k):
            return h, k, r


def circle_reading(h: int, k: int, r: int) -> str:
    return f"المركز النقطة المعيّنة {point(h, k)}، ونصف القطر بُعدها عن أي نقطة على الدائرة: $r={r}$."


@variant("2.10", G10, example=2)
def center_and_radius_from_graph(rng: random.Random) -> Problem:
    h, k, r = drawn_circle(rng, READ_RADII)
    graph = circle_plot(h, k, r)
    answer = center_and_radius(h, k, str(r))
    wrong, kinds = tagged_wrongs(
        answer,
        ("sign", center_and_radius(-h, -k, str(r))),
        ("swap", center_and_radius(k, h, str(r))),
        ("square", center_and_radius(h, k, str(r * r))),
        ("formula", center_and_radius(h, k, str(2 * r))),
    )
    return Problem(
        "2.10",
        f"{SHOWN_CIRCLE} حدّد مركزها وطول نصف قطرها.",
        answer,
        wrong,
        (circle_reading(h, k, r), f"إذن {answer}."),
        "K",
        {"type": "g10_graph_circle", "graph": graph, "answer": answer, "text": answer},
        graph=graph,
        wrong_kinds=kinds,
    )


@variant("2.10", G10, example=2)
def circle_equation_from_graph(rng: random.Random) -> Problem:
    h, k, r = drawn_circle(rng, READ_RADII)
    graph = circle_plot(h, k, r)
    answer = circle(h, k, r * r)
    wrong, kinds = tagged_wrongs(
        answer,
        ("sign", circle(-h, -k, r * r)),
        ("swap", circle(k, h, r * r)),
        ("square", circle(h, k, r)),
        ("formula", circle(h, k, 2 * r)),
    )
    what = "معادلتها بالصيغة القياسية"
    return Problem(
        "2.10",
        f"{SHOWN_CIRCLE} اكتب {what}.",
        answer,
        wrong,
        (
            circle_reading(h, k, r),
            f"نعوّض في الصيغة القياسية $(x-h)^2+(y-k)^2=r^2$، إذن معادلة الدائرة {answer}.",
        ),
        "A",
        {"type": "g10_graph_circle_equation", "graph": graph, "answer": answer, "text": answer},
        graph=graph,
        wrong_kinds=kinds,
        mcq_stem=f"{SHOWN_CIRCLE} {choose(what)}",
    )


@variant("2.10", G10, example=2)
def graph_of_circle_equation(rng: random.Random) -> Problem:
    # نصف القطر 2: الدائرة التي نصف قطرها r² (خطأ الطالب) لا تتسع لها النافذة مع r أكبر
    h, k, r = drawn_circle(rng, (2,), widest=4)
    shown = circle(h, k, r * r)
    return graph_choice(
        "2.10",
        f"أي التمثيلات البيانية الآتية يمثّل الدائرة {shown}؟",
        (circle_plot(h, k, r), circle_plot(-h, -k, r), circle_plot(k, h, r), circle_plot(h, k, r * r)),
        {"type": "g10_graph_circle_choice", "equation": shown},
        ("sign", "swap", "square"),
        (f"المركز {point(h, k)}، ونصف القطر $r=\\sqrt{{{r * r}}}={r}$.",),
        "K",
    )


@variant("2.10", G10, example=2)
def draw_circle_from_equation(rng: random.Random) -> Problem:
    h, k, r = drawn_circle(rng, (2, 3, 4, 5))
    ends = ((h - r, k), (h + r, k), (h, k - r), (h, k + r))
    shown = circle(h, k, r * r)
    return drawing(
        "2.10",
        f"مثّل بيانيًا الدائرة {shown}.",
        f"دائرة مركزها {point(h, k)} وطول نصف قطرها ${r}$",
        (
            f"من الصيغة القياسية: المركز {point(h, k)} و$r=\\sqrt{{{r * r}}}={r}$.",
            f"نعيّن المركز، ثم أربع نقاط تبعد عنه ${r}$ أفقيًا ورأسيًا: {'، '.join(point(*p) for p in ends)}.",
            "نرسم دائرة تمر بالنقاط الأربع، فنحصل على التمثيل البياني في الشكل.",
        ),
        {"type": "g10_draw_circle", "equation": shown},
        circle_plot(h, k, r, ends),
    )


# ---- 2.9: مجموعة حل المتباينة التربيعية على خط الأعداد (طرفا الخط كطرفي الشبكة، والجذران صحيحان داخله) ----

ROOT_LIMIT = 5


def number_line(pieces: tuple[tuple[Any, Any, bool, bool], ...] = ()) -> dict[str, Any]:
    """خط الأعداد بقطع مجموعة الحل كما تعيدها inequality_solution؛ بلا قطع خط فارغ."""
    line = NumberLine(LOW, HIGH)
    for piece in pieces:
        line.add_interval(*piece)
    return line.as_dict()


def line_inequality(rng: random.Random) -> tuple[str, int, int, int, str]:
    """(نص المتباينة، المعامل، r₁، r₂، رمزها)."""
    r1, r2 = two_roots(rng, -ROOT_LIMIT, ROOT_LIMIT)
    leading, op = rng.choice([-1, 1]), rng.choice(list(OP_TEX))
    f = sp.expand(leading * (x - r1) * (x - r2))
    return f"${tex(f)}{OP_TEX[op]} 0$", leading, r1, r2, op


def line_steps(r1: int, r2: int, op: str, intervals: str) -> tuple[str, ...]:
    ends = "مفتوحتين لأنهما لا ينتميان" if op in ("<", ">") else "مصمتتين لأنهما ينتميان"
    return (
        f"حلّا المعادلة المرتبطة بالمتباينة: {solutions(r1, r2)}",
        f"نختبر قيمة من كل فترة يحددها الحلّان، فتكون مجموعة الحل {intervals}.",
        f"يُمثَّل الطرفان ${r1}$ و${r2}$ بدائرتين {ends} إلى مجموعة الحل.",
    )


@variant("2.9", G10, example=1)
def inequality_interval_from_number_line(rng: random.Random) -> Problem:
    shown, leading, r1, r2, op = line_inequality(rng)
    inside, strict = solution_flags(leading, op)
    _, answer, pieces = inequality_solution(r1, r2, inside, strict)
    wrong = tuple(inequality_solution(r1, r2, *flags)[1] for flags in other_flags(inside, strict))
    graph = number_line(pieces)
    where = "الجزء المظلَّل يقع بين الطرفين" if inside else "الجزءان المظلَّلان يمتدان من الطرفين بلا حد"
    ends = "الدائرة المفرغة طرف مفتوح" if strict else "الدائرة المصمتة طرف مغلق"
    given = f"يبيّن خط الأعداد في الشكل مجموعة حل المتباينة {shown}."
    what = "مجموعة الحل بترميز الفترات"
    return Problem(
        "2.9",
        f"{given} اكتب {what}.",
        answer,
        wrong,
        (f"{where}، وطرفا التمثيل ${r1}$ و${r2}$.", f"{ends}.", f"إذن مجموعة الحل {answer}."),
        "K",
        {"type": "g10_line_read", "inequality": shown, "graph": graph, "answer": answer},
        graph=graph,
        wrong_kinds=OTHERS_KINDS,
        mcq_stem=f"{given} {choose(what)}",
    )


@variant("2.9", G10, example=3)
def number_line_of_quadratic_inequality(rng: random.Random) -> Problem:
    while True:
        shown, leading, r1, r2, op = line_inequality(rng)
        if r1 + r2:  # جذران متعاكسان: عكس إشارتيهما يعيد الرسم الصحيح نفسه
            break
    inside, strict = solution_flags(leading, op)
    _, intervals, pieces = inequality_solution(r1, r2, inside, strict)
    direction, partial, _ = other_flags(inside, strict)
    graphs = (
        number_line(pieces),
        number_line(inequality_solution(r1, r2, *direction)[2]),
        number_line(inequality_solution(r1, r2, *partial)[2]),
        number_line(inequality_solution(-r2, -r1, inside, strict)[2]),
    )
    return graph_choice(
        "2.9",
        f"أي خطوط الأعداد الآتية يمثّل مجموعة حل المتباينة {shown}؟",
        graphs,
        {"type": "g10_line_choice", "inequality": shown},
        ("direction", "partial", "sign"),
        line_steps(r1, r2, op, intervals),
        "A",
    )


@variant("2.9", G10, example=3)
def draw_solution_on_number_line(rng: random.Random) -> Problem:
    shown, leading, r1, r2, op = line_inequality(rng)
    _, intervals, pieces, _ = solved_inequality(leading, r1, r2, op)
    return drawing(
        "2.9",
        f"مثّل مجموعة حل المتباينة {shown} على خط الأعداد.",
        intervals,
        line_steps(r1, r2, op, intervals),
        {"type": "g10_line_draw", "inequality": shown},
        number_line(pieces),
        blank=number_line(),
    )


# ---- 3.3 إلى 3.5: أشكال معطاة. إحداثيات الرؤوس هي الأطوال نفسها بمقياس واحد، فالشكل بنسبه الحقيقية ----

Coords = dict[str, tuple[float, float]]
CM_NOTE = "الأطوال بالسنتيمتر"
NOT_SIMILAR = "المثلثان غير متشابهين"
FIGURE_FACTORS = (2, 3)  # معاملات لا تصغّر المثلث الأول حتى تضيع تسمياته
GAP_SHARE = 0.45  # الفراغ بين المثلثين المنفصلين نسبةً إلى أكبر أبعادهما
READABLE_TRIES = 200


def no_x[T: Sequence[str]](options: Sequence[T]) -> tuple[T, ...]:
    """مجموعات الأسماء التي لا رأس فيها X: مجهول الرسم x، فلا يجاوره رأس بالحرف نفسه."""
    return tuple(names for names in options if "X" not in "".join(names))


FIGURE_NAMES, FIGURE_LETTER_SETS, FIGURE_RIGHT_NAMES = no_x(NAMES), no_x(LETTER_SETS), no_x(RIGHT_NAMES)


def readable[F: Callable[[random.Random], Problem]](fn: F) -> F:
    """يعيد توليد الصيغة بالمولّد نفسه حتى يُقرأ رسمها: كل نص قرب قطعته أو نقطته في حجمي الرسم."""

    @functools.wraps(fn)
    def drawn(rng: random.Random) -> Problem:
        for _ in range(READABLE_TRIES):
            problem = fn(rng)
            if texts_stay_close(problem.graph["figure"]):
                return problem
        raise RuntimeError(f"{fn.__name__}: لا شكل مقروء بعد {READABLE_TRIES} محاولة")

    return drawn  # type: ignore[return-value]


def turned(rng: random.Random, points: Coords, rotate: bool = True) -> Coords:
    """انعكاس ودوران بالبذرة حول الأصل؛ rotate=False للأشكال ذات الأرض الأفقية."""
    angle = math.radians(rng.randrange(0, 360, 15)) if rotate else 0.0
    flip = rng.choice([1, -1])
    cos, sin = math.cos(angle), math.sin(angle)
    return {n: (cos * flip * px - sin * py, sin * flip * px + cos * py) for n, (px, py) in points.items()}


def beside(first: Coords, second: Coords, grounded: bool = False) -> Coords:
    """يزيح second إلى يمين first: بمحاذاة المنتصفين، أو القاعدتين على أرض واحدة."""
    (ax, ay), (bx, by) = (tuple(zip(*points.values(), strict=True)) for points in (first, second))
    size = max(max(v) - min(v) for v in (ax, ay, bx, by))
    dx = max(ax) - min(bx) + GAP_SHARE * size
    dy = min(ay) - min(by) if grounded else (min(ay) + max(ay) - min(by) - max(by)) / 2
    return {n: (px + dx, py + dy) for n, (px, py) in second.items()}


def shape_of(points: Coords, names: Sequence[str]) -> Triangle:
    return Triangle(*((n, *points[n]) for n in names))


def from_angle(names: Sequence[str], first: float, second: float, degrees: float) -> Coords:
    """رأس الزاوية names[0] عند الأصل، وطولا ضلعيها إلى names[1] وnames[2]."""
    angle = math.radians(degrees)
    return {
        names[0]: (0.0, 0.0),
        names[1]: (float(first), 0.0),
        names[2]: (float(second) * math.cos(angle), float(second) * math.sin(angle)),
    }


def from_sides(names: Sequence[str], sides: Sequence[int]) -> Coords:
    """sides أطوال AB وBC وCA."""
    ab, bc, ca = sides
    cosine = (ab * ab + ca * ca - bc * bc) / (2 * ab * ca)
    return from_angle(names, ab, ca, math.degrees(math.acos(cosine)))


def separate_pair(
    rng: random.Random, first: Coords, second: Coords, rotate: bool = True, grounded: bool = False
) -> tuple[Coords, Coords]:
    """دوران وانعكاس واحد للمثلثين، ثم الثاني إلى جانب الأول."""
    both = turned(rng, first | {f"{n}'": p for n, p in second.items()}, rotate)
    one = {n: both[n] for n in first}
    two = {n: both[f"{n}'"] for n in second}
    return one, beside(one, two, grounded)


def figure_problem(
    lesson: str,
    stem: str,
    answer: str,
    steps: tuple[str, ...],
    level: str,
    check: dict[str, Any],
    graph: dict[str, Any],
) -> Problem:
    """سؤال مقالي برسم معطى."""
    return Problem(
        lesson,
        stem,
        answer,
        (),
        steps,
        level,
        check | {"graph": graph, "answer": answer},
        mcq_ok=False,
        graph=graph,
    )


def figure_choice(
    lesson: str,
    stem: str,
    answer: str,
    wrong: tuple[str, ...],
    kinds: tuple[str, ...],
    steps: tuple[str, ...],
    check: dict[str, Any],
    graph: dict[str, Any],
) -> Problem:
    """سؤال موضوعي برسم معطى."""
    return Problem(
        lesson,
        stem,
        answer,
        wrong,
        steps,
        "K",
        check | {"graph": graph, "answer": answer},
        essay_ok=False,
        graph=graph,
        wrong_kinds=kinds,
    )


def found(value: Any, unit: str = "سم") -> str:
    return f"$x={tex(value)}$ {unit}"


def proportional(first: Sequence[int], second: Sequence[int]) -> bool:
    return len({Fraction(q, p) for p, q in zip(sorted(first), sorted(second), strict=True)}) == 1


def unproportional(rng: random.Random, sides: tuple[int, ...]) -> tuple[int, ...]:
    """يغيّر ضلعًا واحدًا بحيث لا تبقى الأضلاع متناسبة (وتبقى المثلثية صالحة لثلاثة أضلاع)."""
    while True:
        changed = list(sides)
        changed[rng.randrange(len(changed))] += rng.choice([-3, -2, 2, 3])
        valid = len(changed) == 2 or 2 * max(changed) < 0.95 * sum(changed)
        if min(changed) > 0 and valid and not proportional(sides, changed):
            return tuple(changed)


def criterion_figure(
    rng: random.Random, kind: str, names: Sequence[Sequence[str]], data: Sequence[dict]
) -> dict[str, Any]:
    """المثلثان بمعطيات المعيار kind: أقواس الزوايا (AA)، أو أطوال الأضلاع (SSS)، أو ضلعان وقوس (SAS)."""

    def points(side: int) -> Coords:
        given, vertices = data[side], names[side]
        if kind == "AA":
            alpha, beta = given["angles"]
            base = 6.0 * (side + 1)
            other = base * math.sin(math.radians(beta)) / math.sin(math.radians(alpha + beta))
            return from_angle(vertices, base, other, alpha)
        if kind == "SSS":
            return from_sides(vertices, given["sides"])
        return from_angle(vertices, *given["sides"], given["angle"])

    placed_pair = separate_pair(rng, points(0), points(1))
    shapes = []
    for given, placed, (a, b, c) in zip(data, placed_pair, names, strict=True):
        shape = shape_of(placed, (a, b, c))
        if kind == "AA":
            shape.mark_angle(a, 1).mark_angle(b, 2)
        elif kind == "SSS":
            for (start, end), length in zip(((a, b), (b, c), (c, a)), given["sides"], strict=True):
                shape.label_side(start, end, str(length))
        else:
            p, q = given["sides"]
            shape.label_side(a, b, str(p)).label_side(a, c, str(q)).mark_angle(a, 1)
        shapes.append(shape)
    return TriangleFigure.separate(*shapes).as_dict()


@variant("3.3", G10, example=3)
@readable
def similarity_criterion_from_figure(rng: random.Random) -> Problem:
    names = pair_of_triangles(rng, FIGURE_NAMES)
    shown = rng.choice([*CRITERIA, "none"])
    k = rng.choice(FIGURE_FACTORS)
    kind = rng.choice(["SSS", "SAS"]) if shown == "none" else shown
    while True:
        first, second = criterion_data(rng, kind, k)
        # زاوية ثالثة أضيق من 30° تجعل المثلث إبرة لا تتسع لأقواسها
        if kind != "AA" or sum(first["angles"]) <= 150:
            break
    one, two = (triangle("".join(vertices)) for vertices in names)
    if shown == "none":
        second = second | {"sides": unproportional(rng, second["sides"])}
        answer = NOT_SIMILAR
        reason = "نسب الأضلاع المبيّنة (من الأصغر إلى الأكبر) ليست متساوية، فلا يتشابه المثلثان."
    else:
        answer = CRITERIA[kind]
        reason = criterion_reason(kind, first, second, k, names[0][0], names[1][0])
    note = "الأقواس المتماثلة تدل على زوايا متطابقة" if kind == "AA" else CM_NOTE
    return figure_choice(
        "3.3",
        f"يبيّن الشكل المثلثين ${one}$ و${two}$ ({note}). بأي مبرهنة يثبت تشابههما، أم هما غير متشابهين؟",
        answer,
        tuple(text for text in (*CRITERIA.values(), NOT_SIMILAR) if text != answer),
        ("concept", "concept", "concept"),
        ("نقرأ من الرسم العناصر المعلومة في المثلثين (زوايا أم أضلاع).", reason, f"إذن الإجابة: {answer}."),
        {"type": "g10_figure_criterion"},
        criterion_figure(rng, kind, names, (first, second)),
    )


@variant("3.3", G10, example=4)
@readable
def missing_side_from_figure(rng: random.Random) -> Problem:
    first, second = pair_of_triangles(rng, FIGURE_NAMES)
    k, p, q = similar_sides_values(rng, (sp.Rational(3, 2), 2, sp.Rational(5, 2)))
    angle = rng.randrange(50, 111, 5)
    (a1, b1, c1), (a2, b2, c2) = first, second
    # الزاوية المحصورة عند الرأس الأوسط
    one, two = separate_pair(
        rng,
        from_angle((b1, a1, c1), p, q, angle),
        from_angle((b2, a2, c2), float(k * p), float(k * q), angle),
    )
    small = shape_of(one, first).label_side(a1, b1, str(p)).label_side(b1, c1, str(q))
    big = shape_of(two, second).label_side(a2, b2, tex(k * p)).label_side(b2, c2, "x")
    return figure_problem(
        "3.3",
        f"في الشكل $\\triangle {a1}{b1}{c1}\\sim\\triangle {a2}{b2}{c2}$ ({CM_NOTE}). أوجد قيمة $x$.",
        found(k * q),
        (*similar_sides_steps(first, second, k, p, q), f"إذن {found(k * q)}."),
        "K",
        {"type": "g10_figure_similar"},
        TriangleFigure.separate(small, big).as_dict(),
    )


@variant("3.3", G10, example=4)
@readable
def missing_side_in_crossed_triangles(rng: random.Random) -> Problem:
    a, b, c, d, e = rng.choice(FIGURE_LETTER_SETS)
    k, p, q = similar_sides_values(rng, (sp.Rational(3, 2), 2))
    start = from_angle((e, a, b), p, q, rng.randrange(50, 101, 5))
    opposite = {n: (-float(k) * start[m][0], -float(k) * start[m][1]) for n, m in ((c, a), (d, b))}
    placed = turned(rng, start | opposite)
    first = shape_of(placed, (e, a, b)).label_side(e, a, str(p)).label_side(e, b, str(q)).mark_angle(a)
    second = shape_of(placed, (e, c, d)).label_side(e, c, tex(k * p)).label_side(e, d, "x").mark_angle(c)
    return figure_problem(
        "3.3",
        f"في الشكل تتقاطع القطعتان ${a}{c}$ و${b}{d}$ في ${e}$، والزاويتان المعلَّمتان متطابقتان "
        f"({CM_NOTE}). أوجد قيمة $x$.",
        found(k * q),
        (
            f"الزاويتان عند ${e}$ متقابلتان بالرأس، و$\\angle {a}$ تطابق $\\angle {c}$، "
            f"فـ$\\triangle {e}{a}{b}\\sim\\triangle {e}{c}{d}$ بتطابق زاويتين.",
            *similar_sides_steps((a, e, b), (c, e, d), k, p, q),
            f"إذن {found(k * q)}.",
        ),
        "K",
        {"type": "g10_figure_crossed"},
        TriangleFigure.crossed(first, second).as_dict(),
    )


@variant("3.3", G10, example=5)
@readable
def height_from_shadow_figure(rng: random.Random) -> Problem:
    target, its, known, known_its = rng.choice(SHADOW_SCENES)
    h, s, t = shadow_values(rng, 2, 3)
    first, second = pair_of_triangles(rng, FIGURE_NAMES)

    def standing(names: Sequence[str], height: int, shadow: int) -> Coords:
        foot, top, tip = names
        return {foot: (0.0, 0.0), top: (0.0, float(height)), tip: (float(shadow), 0.0)}

    placed_pair = separate_pair(
        rng, standing(first, h, s), standing(second, h * t, s * t), rotate=False, grounded=True
    )
    shapes = []
    for placed, names, height, shadow in zip(
        placed_pair, (first, second), (str(h), "x"), (s, s * t), strict=True
    ):
        foot, top, tip = names
        shape = shape_of(placed, names).mark_right_angle(foot)
        shapes.append(shape.label_side(foot, top, height).label_side(foot, tip, str(shadow)))
    answer = found(h * t, "م")
    return figure_problem(
        "3.3",
        f"يبيّن الشكل، في اللحظة نفسها من النهار، ارتفاع {known} وطول ظلّ{known_its} في المثلث الأصغر، "
        f"وارتفاع {target} وطول ظلّ{its} في المثلث الأكبر (الأطوال بالمتر). أوجد قيمة $x$.",
        answer,
        (*shadow_steps(target, h, s, s * t, h * t, drawn="x"), f"إذن {answer}."),
        "A",
        {"type": "g10_figure_shadow"},
        TriangleFigure.separate(*shapes).as_dict(),
    )


def altitude_triangle(rng: random.Random, names: Sequence[str], ad: float, db: float, cd: float) -> Triangle:
    """مثلث abc قائم في c بعموده cd على الوتر، من جزأي الوتر وطول العمود."""
    a, b, c, d = names
    placed = turned(rng, {a: (-float(ad), 0.0), b: (float(db), 0.0), c: (0.0, float(cd))})
    return shape_of(placed, (a, b, c)).mark_right_angle(c).add_altitude(c, d)


def altitude_stem(names: Sequence[str]) -> str:
    a, b, c, d = names
    return f"في الشكل المثلث ${a}{b}{c}$ قائم الزاوية في ${c}$، و${c}{d}$ عمود على الوتر ${a}{b}$"


@variant("3.4", G10, example=1)
@readable
def similarity_statement_from_figure(rng: random.Random) -> Problem:
    names = rng.choice(FIGURE_RIGHT_NAMES)
    a, b, c, _ = names
    common = rng.choice([a, b])
    # قرب 45° يكاد المثلثان الصغيران يتطابقان فتلتبس العبارة بالنظر
    degrees = rng.choice([*range(28, 41), *range(50, 63)])
    ac, bc = legs_for_angle(degrees, common == a)
    shape = altitude_triangle(rng, names, 10 * ac * ac, 10 * bc * bc, 10 * ac * bc)
    sequence = statement_sequence(names, common)
    return figure_choice(
        "3.4",
        f"{altitude_stem(names)}. أكمل عبارة التشابه بالمثلث الصغير الذي يشترك مع الكبير في الزاوية "
        f"${common}$ وبالترتيب الصحيح للرؤوس: $\\triangle {a}{b}{c}\\sim \\ldots$",
        f"${triangle(''.join(sequence))}$",
        tuple(f"${triangle(''.join(order))}$" for order in wrong_orders(rng, sequence)[:3]),
        ("swap", "swap", "swap"),
        statement_steps(names, common, sequence),
        {"type": "g10_figure_statement", "names": names},
        shape.as_dict(),
    )


@variant("3.4", G10, example=2)
@readable
def leg_from_projection_figure(rng: random.Random) -> Problem:
    values = right_triangle_values(rng.choice(PROJECTION_SHAPES))
    names = rng.choice(FIGURE_RIGHT_NAMES)
    a, b, c, d = names
    which = rng.choice(["AC", "BC"])
    end, near, key = (a, f"{a}{d}", "AD") if which == "AC" else (b, f"{d}{b}", "DB")
    shape = altitude_triangle(rng, names, values["AD"], values["DB"], values["CD"])
    shape.label_side(a, d, str(values["AD"])).label_side(d, b, str(values["DB"])).label_side(end, c, "x")
    answer = found(values[which])
    return figure_problem(
        "3.4",
        f"{altitude_stem(names)} ({CM_NOTE}). أوجد قيمة $x$.",
        answer,
        (
            f"طول الوتر: ${a}{b}={values['AD']}+{values['DB']}={values['AB']}$ سم.",
            *leg_steps(f"{end}{c}", near, f"{a}{b}", values[key], values["AB"], values[which]),
            f"إذن {answer}.",
        ),
        "K",
        {"type": "g10_figure_leg", "names": names},
        shape.as_dict(),
    )


@variant("3.4", G10, example=4)
@readable
def altitude_mean_from_figure(rng: random.Random) -> Problem:
    while True:
        first, second = square_product_parts(rng)
        if max(first, second) <= 4 * min(first, second):  # قدم العمود لا تلتصق بطرف الوتر
            break
    names = rng.choice(FIGURE_RIGHT_NAMES)
    a, b, c, d = names
    height = math.isqrt(first * second)
    shape = altitude_triangle(rng, names, first, second, height)
    shape.label_side(a, d, str(first)).label_side(d, b, str(second)).label_side(c, d, "x")
    return figure_problem(
        "3.4",
        f"{altitude_stem(names)} ({CM_NOTE}). أوجد قيمة $x$.",
        found(height),
        (*altitude_mean_steps(names, first, second, height), f"إذن {found(height)}."),
        "K",
        {"type": "g10_figure_altitude", "names": names},
        shape.as_dict(),
    )


def nested_pair(
    rng: random.Random, letters: Sequence[str], big: Coords, at_d: float, at_e: float
) -> tuple[Triangle, Triangle]:
    """المثلث abc وفيه ade: d على ab وe على ac بنسبتيهما من a."""
    a, b, c, d, e = letters
    placed = turned(rng, big)
    for name, end, share in ((d, b, at_d), (e, c, at_e)):
        placed[name] = tuple(s + (t - s) * share for s, t in zip(placed[a], placed[end], strict=True))
    return shape_of(placed, (a, b, c)), shape_of(placed, (a, d, e))


def parallel_figure(
    rng: random.Random, letters: Sequence[str], parts: dict[str, int], labels: dict[str, str]
) -> dict[str, Any]:
    """DE يوازي BC بأسهم التوازي، وعلى الأجزاء AD وDB وAE وEC تسمياتها."""
    a, b, c, d, e = letters
    side, other = parts["AD"] + parts["DB"], parts["AE"] + parts["EC"]
    corners = from_angle((a, b, c), side, other, rng.randrange(45, 76, 5))
    big, small = nested_pair(rng, letters, corners, parts["AD"] / side, parts["AE"] / other)
    big.mark_parallel(b, c)
    small.mark_parallel(d, e)
    small.label_side(a, d, labels["AD"]).label_side(a, e, labels["AE"])
    figure = TriangleFigure.nested(big, small)
    figure.label_part(d, b, labels["DB"]).label_part(e, c, labels["EC"])
    return figure.as_dict()


def parallel_stem(letters: Sequence[str]) -> str:
    _, b, c, d, e = letters
    return f"في الشكل ${d}{e}\\parallel {b}{c}$ ({CM_NOTE})"


@variant("3.5", G10, example=1)
@readable
def segment_from_parallel_figure(rng: random.Random) -> Problem:
    parts = dict(zip(("AD", "DB", "AE", "EC"), parallel_values(rng), strict=True))
    letters = rng.choice(FIGURE_LETTER_SETS)
    unknown = rng.choice(list(parts))
    labels = {n: "x" if n == unknown else str(v) for n, v in parts.items()}
    return figure_problem(
        "3.5",
        f"{parallel_stem(letters)}. أوجد قيمة $x$.",
        found(parts[unknown]),
        (*parallel_steps(letters, parts, unknown), f"إذن {found(parts[unknown])}."),
        "K",
        {"type": "g10_figure_parallel", "names": letters},
        parallel_figure(rng, letters, parts, labels),
    )


@variant("3.5", G10, example=2)
@readable
def parallel_find_x_from_figure(rng: random.Random) -> Problem:
    letters = rng.choice(FIGURE_LETTER_SETS)
    a, b = letters[0], letters[1]
    x0, m1, m2, n1, n2, db, ec = parallel_algebra_values(rng)
    parts = {"AD": m1 * x0 + n1, "DB": db, "AE": m2 * x0 + n2, "EC": ec}
    labels = {"AD": linear_label(m1, n1), "DB": str(db), "AE": linear_label(m2, n2), "EC": str(ec)}
    whole = parts["AD"] + db
    return figure_problem(
        "3.5",
        f"{parallel_stem(letters)}. أوجد قيمة $x$ ثم طول ${a}{b}$.",
        f"$x={x0}$ و${a}{b}={whole}$ سم",
        parallel_algebra_steps(letters, x0, m1, m2, n1, n2, db, ec),
        "R",
        {"type": "g10_figure_parallel_algebra", "names": letters},
        parallel_figure(rng, letters, parts, labels),
    )


@variant("3.5", G10, example=3)
@readable
def midsegment_from_figure(rng: random.Random) -> Problem:
    letters = rng.choice(FIGURE_LETTER_SETS)
    a, b, c, d, e = letters
    half, know_base = midsegment_values(rng)
    base = 2 * half
    apex = (base * rng.uniform(0.25, 0.75), base * rng.uniform(0.6, 0.85))
    big, small = nested_pair(rng, letters, {a: apex, b: (0.0, 0.0), c: (float(base), 0.0)}, 0.5, 0.5)
    big.label_side(b, c, str(base) if know_base else "x")
    small.label_side(d, e, "x" if know_base else str(half))
    small.mark_congruent(a, d, 1).mark_congruent(a, e, 2)
    figure = TriangleFigure.nested(big, small)
    figure.mark_part_congruent(d, b, 1).mark_part_congruent(e, c, 2)
    value = half if know_base else base
    asked = f"{d}{e}" if know_base else f"{b}{c}"
    return figure_problem(
        "3.5",
        f"في الشكل المثلث ${a}{b}{c}$ والقطعة ${d}{e}$، والشرطات المتماثلة تدل على قطع متطابقة "
        f"({CM_NOTE}). أوجد قيمة $x$.",
        found(value),
        (*midsegment_steps(letters, asked, value), f"إذن {found(value)}."),
        "K",
        {"type": "g10_figure_midsegment", "names": letters},
        figure.as_dict(),
    )


# نقاط القاطع الأول ثم الثاني من الأعلى إلى الأسفل
TRANSVERSAL_NAMES = (("ABC", "DEF"), ("KLM", "PQR"), ("LMN", "STU"))


def transversal_figure(
    rng: random.Random, names: tuple[str, str], parts: dict[str, int], labels: dict[str, str]
) -> dict[str, Any]:
    """AD وDB قطعتا القاطع الأول وAE وEC قطعتا الثاني، وطول القاطع بين المتوازيين الأول والثالث مجموعهما."""
    first, second = parts["AD"] + parts["DB"], parts["AE"] + parts["EC"]
    height = 0.88 * min(first, second)
    sides = rng.choice([(-1, 1), (1, 1), (-1, -1)])
    run_one, run_two = (
        side * math.sqrt(length**2 - height**2) for side, length in zip(sides, (first, second), strict=True)
    )
    offset = max(0.0, run_one - run_two) + 0.6 * height
    flip = rng.choice([1, -1])  # انعكاس أفقي؛ المتوازيات أفقية دائمًا فلا دوران
    lines = [
        ((0.0, height), (flip * run_one, 0.0)),
        ((flip * offset, height), (flip * (offset + run_two), 0.0)),
    ]
    middle = height * parts["DB"] / first
    figure = Transversals((height, middle, 0.0), lines[0], lines[1], names)
    for chars, keys in zip(names, (("AD", "DB"), ("AE", "EC")), strict=True):
        for start, end, key in zip(chars[:2], chars[1:], keys, strict=True):
            figure.label_part(start, end, labels[key])
    return figure.as_dict()


@variant("3.5", G10, example=3)
@readable
def transversals_from_figure(rng: random.Random) -> Problem:
    while True:
        parts = dict(zip(("AD", "DB", "AE", "EC"), transversal_values(rng), strict=True))
        whole = (parts["AD"] + parts["DB"], parts["AE"] + parts["EC"])
        if max(whole) <= 1.6 * min(whole):  # قاطع أطول بكثير يكاد يوازي المتوازيات
            break
    names = rng.choice(TRANSVERSAL_NAMES)
    (a, b, c), (d, e, f) = names
    unknown = rng.choice(list(parts))
    labels = {n: "x" if n == unknown else str(v) for n, v in parts.items()}
    theorem = "المستقيمات المتوازية تقسم القاطعين إلى أجزاء متناسبة"
    written = {"AD": f"{a}{b}", "DB": f"{b}{c}", "AE": f"{d}{e}", "EC": f"{e}{f}"}
    return figure_problem(
        "3.5",
        f"في الشكل ثلاثة مستقيمات متوازية يقطعها قاطعان ({CM_NOTE}). أوجد قيمة $x$.",
        found(parts[unknown]),
        (*proportion_steps(theorem, written, parts, unknown), f"إذن {found(parts[unknown])}."),
        "A",
        {"type": "g10_figure_transversals", "names": names},
        transversal_figure(rng, names, parts, labels),
    )
