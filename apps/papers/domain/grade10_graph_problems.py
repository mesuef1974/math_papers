"""صيغ العاشر ذات الرسم: قراءة القطع المكافئ (ومعه المستقيم) والدائرة من تمثيلها البياني، واختيار الرسم الصحيح،
و«مثّل بيانيًا» (السؤال بشبكة إحداثية فارغة يرسم عليها الطالب، ورسم الإجابة answer_graph في مفتاح الحل وحده).
ومعها خط الأعداد لمجموعات حل المتباينات التربيعية (2.9) بالأنماط الثلاثة نفسها.

الأعداد تُختار بحيث تقع النقاط المقروءة (الرأس، المقطعان، نقاط التقاطع) على خطوط الشبكة. الحقل check يحمل
الرسم نفسه، فالاختبار يقرأ الجواب من النقاط المرسومة لا من معادلة البناء. الخيار الأول من option_graphs هو الصحيح.
"""

from __future__ import annotations

import random
from typing import Any

import sympy as sp

from .generators import Problem, m, nz, tagged_wrongs, tex, variant, x
from .grade10_problems import (
    G10,
    HALF,
    OP_NAMES,
    OP_TEX,
    OTHERS_KINDS,
    center_and_radius,
    circle,
    inequality_solution,
    lead,
    opening,
    other_flags,
    product,
    solution_flags,
    solution_wrongs,
    solutions,
    solved_inequality,
    two_roots,
    vertex_form,
)
from .graphs import Graph, NumberLine, Window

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
    return Problem(
        "1.2",
        f"{GIVEN} اكتب قاعدة الدالة $f$ بصيغة الرأس.",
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
    return Problem(
        lesson,
        stem,
        "graph:0",
        OPTIONS,
        steps,
        level,
        check | {"options": graphs},
        option_graphs=graphs,
        wrong_kinds=kinds,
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
    return Problem(
        "2.2",
        f"{GIVEN} اكتب قاعدة الدالة $f$ بالصيغة التحليلية.",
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
    return Problem(
        "2.10",
        f"{SHOWN_CIRCLE} اكتب معادلتها بالصيغة القياسية.",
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
    return Problem(
        "2.9",
        f"يبيّن خط الأعداد في الشكل مجموعة حل المتباينة {shown}. اكتب مجموعة الحل بترميز الفترات.",
        answer,
        wrong,
        (f"{where}، وطرفا التمثيل ${r1}$ و${r2}$.", f"{ends}.", f"إذن مجموعة الحل {answer}."),
        "K",
        {"type": "g10_line_read", "inequality": shown, "graph": graph, "answer": answer},
        graph=graph,
        wrong_kinds=OTHERS_KINDS,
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
