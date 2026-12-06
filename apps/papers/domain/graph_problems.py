"""أسئلة تُقرأ من تمثيل بياني، على أنماط الكتاب والاختبارات: عدم الاتصال، وميل المماس، وقراءة f′.

كل رسم يُبنى من دالة معاملاتها صحيحة أو أنصاف، فتقع النقاط المهمة على خطوط الشبكة ويمكن قراءتها.
الحقل check يحمل الرسم نفسه، فالاختبار يقرأ الجواب من النقاط المرسومة لا من معادلة البناء.
"""

from __future__ import annotations

import random

import sympy as sp

from .generators import Problem, interval_union, m, tagged_wrongs, variant, x
from .graphs import Graph, Window

WINDOW = Window(-5, 5, -5, 5)
DERIV = "f′"
NONE_FOUND = "لا توجد"
TYPES = {"removable": "قابل للإزالة", "jump": "قفزي", "infinite": "لانهائي"}
CONTINUOUS = "الدالة متصلة عندها"


def interval_text(low: int | None, high: int | None) -> str:
    left = r"-\infty" if low is None else str(low)
    right = r"\infty" if high is None else str(high)
    return f"$({left},{right})$"


def union_outside(p: int, q: int) -> str:
    return interval_union([rf"(-\infty,{p})", rf"({q},\infty)"])


@variant("1.4", example=1)
def discontinuity_type_from_graph(rng: random.Random) -> Problem:
    c = rng.randint(-2, 2)
    kind = rng.choice(list(TYPES))
    graph = Graph(WINDOW)
    if kind == "infinite":
        k = rng.choice([-2, -1, 1, 2])
        base = rng.randint(-1, 1)
        graph.add_curve(k / (x - c) + base, -5, c - 0.02).add_curve(
            k / (x - c) + base, c + 0.02, 5
        ).add_asymptote(c)
        reason = f"المنحنى يتجه إلى $\\pm\\infty$ قرب $x={c}$ ويوجد خط تقارب رأسي."
        check = {"left": None, "right": None}
    elif kind == "jump":
        low = rng.randint(-3, 2)
        high = low + rng.randint(1, 3)
        left_value, right_value = (low, high) if rng.random() < 0.5 else (high, low)
        graph.add_curve(left_value + rng.choice([-1, 1]) * sp.Rational(1, 2) * (x - c), -5, c)
        graph.add_curve(right_value + rng.choice([-1, 1]) * sp.Rational(1, 2) * (x - c), c, 5)
        graph.add_dot(c, left_value, closed=rng.random() < 0.5).add_dot(c, right_value, closed=False)
        reason = f"النهاية من اليسار ${left_value}$ ومن اليمين ${right_value}$، وهما مختلفتان."
        check = {"left": left_value, "right": right_value}
    else:
        value = rng.randint(-3, 3)
        curve = (
            value
            + rng.choice([-1, 1]) * sp.Rational(rng.choice([1, 2]), 4) * (x - c) ** 2
            + rng.choice([-1, 0, 1]) * (x - c)
        )
        graph.add_curve(curve, -5, 5).add_dot(c, value, closed=False)
        if rng.random() < 0.6:
            graph.add_dot(
                c, rng.choice([v for v in range(-4, 5) if v != value and (c, v) != (0, 0)]), closed=True
            )
        reason = f"النهاية موجودة وتساوي ${value}$، لكن قيمة الدالة عند ${c}$ لا تساويها أو غير معرفة."
        check = {"left": value, "right": value}
    answer = TYPES[kind]
    wrong, kinds = tagged_wrongs(
        answer,
        *(("concept", t) for t in TYPES.values() if t != answer),
        ("concept", CONTINUOUS),
    )
    return Problem(
        "1.4",
        f"يبيّن الشكل التمثيل البياني للدالة $f$. ما نوع عدم الاتصال عند $x={c}$؟",
        answer,
        wrong,
        (reason, f"إذن عدم الاتصال {answer}."),
        "A",
        {"type": "graph_discontinuity", "graph": graph.as_dict(), "at": c, "kind": kind, **check},
        graph=graph.as_dict(),
        wrong_kinds=kinds,
    )


@variant("2.1", example=5)
def tangent_slope_from_graph(rng: random.Random) -> Problem:
    a, b = rng.randint(-2, 2), rng.randint(-2, 2)
    slope = rng.choice([-3, -2, -1, 1, 2, 3])
    bend = rng.choice([-1, 1]) * sp.Rational(rng.choice([1, 2]), 2)
    f = bend * (x - a) ** 2 + slope * (x - a) + b
    graph = Graph(WINDOW).add_curve(f, -5, 5).add_line(slope, (a, b)).add_dot(a, b, closed=True)
    pool = [
        ("concept", m(b)),
        ("sign", m(-slope)),
        ("nearby", m(slope + 1)),
        ("nearby", m(slope - 1)),
        ("concept", m(a)),
    ]
    if abs(slope) > 1:
        pool.insert(0, ("swap", m(sp.Rational(1, slope))))
    wrong, kinds = tagged_wrongs(m(slope), *pool)
    return Problem(
        "2.1",
        f"يبيّن الشكل منحنى الدالة $f$ والمماس المتقطع له عند النقطة $({a},{b})$. أوجد $f'({a})$.",
        m(slope),
        wrong,
        (
            f"المماس يمر بالنقطتين $({a},{b})$ و$({a + 1},{b + slope})$.",
            f"ميله $\\dfrac{{{b + slope}-({b})}}{{{a + 1}-({a})}}={slope}$، وميل المماس هو $f'({a})$.",
        ),
        "A",
        {"type": "graph_tangent", "graph": graph.as_dict(), "at": a, "y": b, "value": slope},
        graph=graph.as_dict(),
        wrong_kinds=kinds,
    )


def derivative_graph(rng: random.Random, double_root: bool = False) -> tuple[Graph, sp.Expr, int, int, int]:
    """تمثيل f′ له جذران صحيحان p<q (أو جذر مضاعف عند p). الإشارة s تحدد الاتجاه."""
    p = rng.randint(-3, 1)
    q = p + rng.choice([2, 3])
    s = rng.choice([-1, 1])
    if double_root:
        fprime = s * sp.Rational(1, 4) * (x - p) ** 2 * (x - q)
    else:
        fprime = s * sp.Rational(rng.choice([1, 2]), 2) * (x - p) * (x - q)
    return Graph(WINDOW, label=DERIV).add_curve(fprime, -5, 5), fprime, p, q, s


@variant("3.1", example=2)
def monotonic_from_derivative_graph(rng: random.Random) -> Problem:
    graph, _, p, q, s = derivative_graph(rng)
    ask_increasing = rng.choice([True, False])
    inner_positive = s < 0
    middle, outer = interval_text(p, q), union_outside(p, q)
    answer = middle if ask_increasing == inner_positive else outer
    word = "تزايد" if ask_increasing else "تناقص"
    sign_word = "موجبة (فوق المحور x)" if ask_increasing else "سالبة (تحت المحور x)"
    wrong, kinds = tagged_wrongs(
        answer,
        ("direction", middle),
        ("direction", outer),
        ("partial", interval_text(None, q)),
        ("partial", interval_text(p, None)),
        ("partial", interval_text(None, p)),
    )
    return Problem(
        "3.1",
        f"يبيّن الشكل التمثيل البياني للمشتقة $f'$. حدد فترات {word} الدالة $f$.",
        answer,
        wrong,
        (
            f"$f'$ تقطع المحور x عند $x={p}$ و$x={q}$.",
            f"$f$ {'متزايدة' if ask_increasing else 'متناقصة'} حيث تكون $f'$ {sign_word}: {answer}",
        ),
        "A",
        {
            "type": "graph_sign",
            "graph": graph.as_dict(),
            "p": p,
            "q": q,
            "positive": ask_increasing,
            "answer_inner": answer == middle,
        },
        graph=graph.as_dict(),
        wrong_kinds=kinds,
    )


@variant("3.2", example=2)
def extremum_from_derivative_graph(rng: random.Random) -> Problem:
    double = rng.random() < 0.35
    graph, _, p, q, s = derivative_graph(rng, double_root=double)
    want_max = rng.choice([True, False])
    if double:
        # جذر مضاعف عند p: لا تغيّر إشارة هناك، والتغيّر عند q فقط.
        changes = {q: "min" if s > 0 else "max"}
    else:
        changes = {p: "max", q: "min"} if s > 0 else {p: "min", q: "max"}
    found = [r for r, kind in changes.items() if kind == ("max" if want_max else "min")]
    answer = f"$x={found[0]}$" if found else NONE_FOUND
    word = "عظمى" if want_max else "صغرى"
    pool = [
        ("direction", f"$x={p}$"),
        ("direction", f"$x={q}$"),
        ("concept", NONE_FOUND),
        ("nearby", f"$x={p - 1}$"),
        ("nearby", f"$x={q + 1}$"),
    ]
    wrong, kinds = tagged_wrongs(answer, *pool)
    steps = [f"$f'$ تساوي صفرًا عند $x={p}$ و$x={q}$."]
    if double:
        steps.append(f"عند $x={p}$ تمس $f'$ المحور دون أن تغيّر إشارتها، فلا قيمة قصوى هناك.")
    steps.append(
        f"القيمة العظمى المحلية حيث تتغير $f'$ من موجبة إلى سالبة، والصغرى حيث تتغير من سالبة إلى موجبة: {answer}"
    )
    return Problem(
        "3.2",
        f"يبيّن الشكل التمثيل البياني للمشتقة $f'$. عند أي قيمة لـ $x$ يكون للدالة $f$ قيمة {word} محلية؟",
        answer,
        wrong,
        tuple(steps),
        "R",
        {"type": "graph_extremum", "graph": graph.as_dict(), "max": want_max, "answer": answer},
        graph=graph.as_dict(),
        wrong_kinds=kinds,
    )


@variant("3.3", example=3)
def concavity_from_derivative_graph(rng: random.Random) -> Problem:
    h = rng.randint(-2, 2)
    r = rng.choice([1, 2])
    s = rng.choice([-1, 1])
    a = sp.Rational(1, 2) if r == 2 else 1
    fprime = s * a * ((x - h) ** 2 - r**2)
    graph = Graph(WINDOW, label=DERIV).add_curve(fprime, -5, 5)
    ask = rng.choice(["up", "down", "inflection"])
    increasing_right = s > 0
    if ask == "inflection":
        answer = f"$x={h}$"
        question = "ما الإحداثي x لنقطة انعطاف منحنى الدالة $f$؟"
        pool = [
            ("concept", f"$x={h - r}$"),
            ("concept", f"$x={h + r}$"),
            ("nearby", f"$x={h + 1}$"),
            ("concept", NONE_FOUND),
        ]
    else:
        up = ask == "up"
        answer = interval_text(h, None) if up == increasing_right else interval_text(None, h)
        question = f"حدد الفترة التي يكون فيها منحنى الدالة $f$ مقعرًا إلى {'أعلى' if up else 'أسفل'}."
        pool = [
            ("direction", interval_text(h, None)),
            ("direction", interval_text(None, h)),
            ("concept", interval_text(h - r, h + r)),
            ("concept", union_outside(h - r, h + r)),
        ]
    wrong, kinds = tagged_wrongs(answer, *pool)
    return Problem(
        "3.3",
        f"يبيّن الشكل التمثيل البياني للمشتقة $f'$. {question}",
        answer,
        wrong,
        (
            "منحنى $f$ مقعر إلى أعلى حيث $f'$ متزايدة، وإلى أسفل حيث $f'$ متناقصة.",
            f"$f'$ تغيّر اتجاهها عند رأسها $x={h}$، فهناك نقطة الانعطاف.",
            f"الجواب: {answer}",
        ),
        "R",
        {"type": "graph_concavity", "graph": graph.as_dict(), "h": h, "ask": ask, "answer": answer},
        graph=graph.as_dict(),
        wrong_kinds=kinds,
    )


@variant("3.1", example=2)
def function_from_derivative_graph(rng: random.Random) -> Problem:
    """خيار من أربعة رسوم للدالة f: الصحيح، ومعكوسه، ومزاح أفقيًا، ورسم f′ نفسه."""
    graph, fprime, p, q, _ = derivative_graph(rng)
    antiderivative = sp.integrate(fprime, x)
    center = (antiderivative.subs(x, p) + antiderivative.subs(x, q)) / 2
    f = antiderivative - center
    shift = rng.choice([-1, 1])
    options = [
        Graph(WINDOW).add_curve(f, -5, 5),
        Graph(WINDOW).add_curve(-f, -5, 5),
        Graph(WINDOW).add_curve(f.subs(x, x - shift), -5, 5),
        Graph(WINDOW).add_curve(fprime, -5, 5),
    ]
    wrong, kinds = tagged_wrongs(
        "graph:0", ("sign", "graph:1"), ("direction", "graph:2"), ("concept", "graph:3")
    )
    return Problem(
        "3.1",
        "يبيّن الشكل التمثيل البياني للمشتقة $f'$. أي التمثيلات البيانية الآتية يمكن أن يكون للدالة $f$؟",
        "graph:0",
        wrong,
        (
            "$f'>0$ حيث المنحنى فوق المحور x، فتكون $f$ متزايدة هناك، و$f'<0$ حيث تحته فتكون متناقصة.",
            f"إذن لـ $f$ قيمتان قصويان عند $x={p}$ و$x={q}$ بالترتيب الذي تحدده إشارة $f'$.",
        ),
        "R",
        {
            "type": "graph_options",
            "graph": graph.as_dict(),
            "options": [g.as_dict() for g in options],
            "p": p,
            "q": q,
        },
        graph=graph.as_dict(),
        option_graphs=tuple(g.as_dict() for g in options),
        wrong_kinds=kinds,
        essay_ok=False,
    )


SLOPE_KINDS = {"up": "تزايد", "down": "تناقص", "flat": "ثبات"}


def zigzag(rng: random.Random, allow_flat: bool) -> tuple[list[int], list[sp.Rational], int]:
    """دالة متعددة الأجزاء خطية على [−5, 5]: رؤوسها عند أعداد صحيحة، وكل جزء يخالف اتجاه ما قبله."""
    kinds = list(SLOPE_KINDS) if allow_flat else ["up", "down"]
    while True:
        xs = [-5, *sorted(rng.sample(range(-3, 4), rng.choice([2, 3]))), 5]
        slopes: list[sp.Rational] = []
        for _ in range(len(xs) - 1):
            kind = rng.choice([k for k in kinds if not slopes or k != kind_of(slopes[-1])])
            size = rng.choice([sp.Rational(1, 2), sp.Integer(1)])
            slopes.append({"up": size, "down": -size, "flat": sp.Integer(0)}[kind])
        start = rng.randint(-3, 3)
        ys = [sp.Integer(start)]
        for (a, b), slope in zip(zip(xs, xs[1:], strict=False), slopes, strict=True):
            ys.append(ys[-1] + slope * (b - a))
        if all(abs(v) <= 4 for v in ys):
            return xs, slopes, start


def kind_of(slope: sp.Expr) -> str:
    return "up" if slope > 0 else ("down" if slope < 0 else "flat")


def zigzag_graph(xs: list[int], slopes: list[sp.Rational], start: int) -> Graph:
    graph, height = Graph(WINDOW), sp.Integer(start)
    for (a, b), slope in zip(zip(xs, xs[1:], strict=False), slopes, strict=True):
        graph.add_curve(height + slope * (x - a), a, b)
        height += slope * (b - a)
    return graph


def intervals_text(intervals: list[tuple[int, int]]) -> str:
    if not intervals:
        return NONE_FOUND
    return interval_union([f"({a},{b})" for a, b in intervals])


def runs(xs: list[int], slopes: list[sp.Rational], kind: str) -> list[tuple[int, int]]:
    return [
        (a, b) for (a, b), s in zip(zip(xs, xs[1:], strict=False), slopes, strict=True) if kind_of(s) == kind
    ]


@variant("3.1", example=1)
def monotonic_from_piecewise_graph(rng: random.Random) -> Problem:
    """فترات التزايد أو التناقص أو الثبات من رسم دالة متعددة الأجزاء، بفترات مفتوحة."""
    xs, slopes, start = zigzag(rng, allow_flat=True)
    graph = zigzag_graph(xs, slopes, start)
    present = sorted({kind_of(s) for s in slopes})
    ask = rng.choice(present)
    answer = intervals_text(runs(xs, slopes, ask))
    pool = [("concept", intervals_text(runs(xs, slopes, k))) for k in SLOPE_KINDS if k != ask]
    word = SLOPE_KINDS[ask]
    # لا الفترات نفسها مغلقة مموّهًا: الدالة متصلة فهي صحيحة أيضًا (قرار المالك 2026-12-05)
    wrong, kinds = tagged_wrongs(answer, *pool, ("concept", "$(-5,5)$"), ("concept", NONE_FOUND))
    return Problem(
        "3.1",
        f"يبيّن الشكل التمثيل البياني للدالة $f$ على الفترة $[-5,5]$. حدد فترات {word} الدالة.",
        answer,
        wrong,
        (
            "نقرأ الرسم من اليسار إلى اليمين: يصعد المنحنى في فترات التزايد، ويهبط في فترات التناقص، ويكون أفقيًا في فترات الثبات.",
            f"رؤوس الأجزاء عند $x={'،'.join(str(v) for v in xs[1:-1])}$، والفترات مفتوحة.",
            f"فترات ال{word}: {answer}",
        ),
        "K",
        {"type": "graph_runs", "graph": graph.as_dict(), "kind": ask, "answer": answer},
        graph=graph.as_dict(),
        wrong_kinds=kinds,
    )


def positions_text(points: list[int]) -> str:
    return " و".join(f"$x={p}$" for p in points) if points else NONE_FOUND


@variant("3.2", example=1)
def extrema_from_corner_graph(rng: random.Random) -> Problem:
    """مواقع القيم القصوى المحلية من رسم فيه رؤوس حادة (غير قابلة للاشتقاق) وتصنيفها.

    طرفا الفترة [−5, 5] قيمتان قصويان محليتان بتعريف الكتاب (ص 154، قرار المالك 2026-12-05): المنحنى الذي يبدأ
    صاعدًا من −5 قيمته عنده صغرى، والذي يصل صاعدًا إلى 5 قيمته عنده عظمى. والرؤوس وحدها بلا الطرفين مموّه."""
    xs, slopes, start = zigzag(rng, allow_flat=False)
    graph = zigzag_graph(xs, slopes, start)
    corners = list(zip(xs[1:-1], slopes, slopes[1:], strict=False))
    inner_max = [c for c, left, right in corners if left > 0 > right]
    inner_min = [c for c, left, right in corners if left < 0 < right]
    first_max, last_max = bool(slopes[0] < 0), bool(slopes[-1] > 0)
    maxima = ([xs[0]] if first_max else []) + inner_max + ([xs[-1]] if last_max else [])
    minima = ([] if first_max else [xs[0]]) + inner_min + ([] if last_max else [xs[-1]])
    want_max = rng.choice([True, False])
    found, other = (maxima, minima) if want_max else (minima, maxima)
    answer = positions_text(found)
    word = "عظمى" if want_max else "صغرى"
    rise = {True: "هابطًا", False: "صاعدًا"}
    ends = (
        f"وعند الطرف نقارن بالقيم المجاورة داخل الفترة: يبدأ المنحنى من $x={xs[0]}$ {rise[first_max]} فقيمته عنده "
        f"{'عظمى' if first_max else 'صغرى'} محلية، ويصل إلى $x={xs[-1]}$ {rise[not last_max]} فقيمته عنده "
        f"{'عظمى' if last_max else 'صغرى'} محلية."
    )
    wrong, kinds = tagged_wrongs(
        answer,
        ("partial", positions_text(inner_max if want_max else inner_min)),
        ("direction", positions_text(other)),
        ("partial", positions_text(xs[1:-1])),
        ("partial", positions_text(found[:1])),
        ("concept", positions_text([-5, 5])),
        ("concept", NONE_FOUND),
    )
    return Problem(
        "3.2",
        f"يبيّن الشكل التمثيل البياني للدالة $f$ على الفترة $[-5,5]$. عند أي قيم لـ $x$ يكون للدالة قيمة {word} محلية؟",
        answer,
        wrong,
        (
            "نقارن قيمة الدالة عند كل رأس بالقيم المجاورة له من الجهتين.",
            "القيمة العظمى المحلية عند رأس يصعد قبله المنحنى ويهبط بعده، والصغرى عكسها، ولو لم تكن الدالة قابلة للاشتقاق عنده.",
            ends,
            f"القيم ال{word} المحلية عند: {answer}",
        ),
        "K",
        {"type": "graph_corners", "graph": graph.as_dict(), "max": want_max, "answer": answer},
        graph=graph.as_dict(),
        wrong_kinds=kinds,
    )
