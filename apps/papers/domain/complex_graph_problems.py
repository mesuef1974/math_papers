"""صيغ رسم لأمثلة الوحدة 7 من الثاني عشر العلمي، الفصل الثاني، التي تمثيلها المعتمد «بياني» (قرار المالك 2026-12-07).

كل صيغة هنا تعرض المستوى المركب رسمًا معطى باسمي المحورين «حقيقي» و«تخيلي» (قرار المالك 2026-12-08) على شبكة مقياسها
واحد على المحورين: العدد نقطة موسومة إحداثياها صحيحان يُقرآن، والمقياس والمسافة قطعتان، وسعة العدد قوس من المحور الحقيقي
الموجب، ورأس متوازي الأضلاع موسوم، وجذور العدد نقاط على دائرة مركزها الأصل. وما لا تُقرأ إحداثياته صحيحة (جذور العدد
السالب) تُعطى سعته بقوسه ونصف قطر دائرته مقروء. تُسجَّل بعد صيغ النص في `complex_problems.py`، فيبقى بند الصيغة الأولى
لكل مثال (بطاقة الخروج الافتراضية وتصحيح الصفوف القديمة) كما كان، ويأخذ الرسم أولًا ما بعدها.

الحقل `check` يحمل الرسم نفسه (`graph`) ومعه ما يذكره السؤال وحده، فيقرأ الاختبار العدد والقطعة والقوس والدائرة من الرسم
ويحسب منه المطلوب بحساب Python المركّب.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import sympy as sp

from .complex_problems import (
    NEGATIVE_CASES,
    ORDINAL,
    QUADRANTS,
    TRIPLES,
    Made,
    Pairs,
    Z,
    _plain,
    choose_wrongs,
    cis,
    cx,
    make,
    number_text,
    par,
    pick,
    polar,
    polar_number,
    polar_text,
    scalar_text,
    small_z,
    t,
    unit7,
    z,
    zabs,
    zadd,
    zconj,
    zpow,
    zsub,
)
from .generators import Problem, tagged_wrongs
from .graphs import Graph, Window
from .integration_problems import retry

AXES = ("حقيقي", "تخيلي")
ORIGIN = (0.0, 0.0)
DIAGONAL_ANGLES = (45, 135, 225, 315)  # السعات بالدرجات لنقطة $(\pm k, \pm k)$
DIAGONAL_SIGNS = ((1, 1), (-1, 1), (-1, -1), (1, -1))  # إشارتا الجزأين للسعات السابقة بالترتيب
UNITY_ORDERS = (3, 4, 5, 6, 8, 10, 12)
ORDINAL_UNITY = {**ORDINAL, 5: "الخامسة", 10: "العاشرة"}


def extent_for(*numbers: Z) -> int:
    """نصف عرض النافذة المربعة: أكبر قيمة مطلقة للإحداثيات ووحدة هامشًا، وأربع وحدات على الأقل."""
    return max(4, max(int(abs(part)) for number in numbers for part in number) + 1)


def scene(extent: int, draw: Callable[[Graph], None]) -> dict[str, Any] | None:
    """الرسم بنافذة مربعة مقياسها واحد وباسمي المحورين؛ None إن لم يتسع شيء أو لم يجد موضعًا لتسمية (يعيد retry)."""
    graph = Graph(Window(-extent, extent, -extent, extent), label="", axis_names=AXES)
    try:
        draw(graph)
        return graph.as_dict()
    except ValueError:
        return None


def at(number: Z) -> tuple[float, float]:
    return float(number[0]), float(number[1])


def finish(
    lesson: str,
    stem: str,
    made: Made,
    steps: tuple[str, ...],
    level: str,
    drawn: dict[str, Any],
    given: dict[str, Any],
    mcq_stem: str = "",
) -> Problem:
    """مسألة برسم معطى؛ `given` ما يذكره السؤال، والرسم نفسه في `check` ليقرأ الاختبار منه المعطيات."""
    return replace(
        make(lesson, stem, made, steps, level, {**given, "graph": drawn, "stem": stem}, mcq_stem=mcq_stem),
        graph=drawn,
    )


def drawn_check(
    kind: str, value: Any, pairs: Pairs, digits: int | None = None, **given: Any
) -> dict[str, Any]:
    return {
        "type": kind,
        "value": _plain(value),
        "wrongs": [_plain(v) for _, v in pairs],
        "digits": digits,
        **{key: _plain(v) for key, v in given.items()},
    }


def cross(u: Z, v: Z) -> Any:
    return u[0] * v[1] - u[1] * v[0]


# ---------------------------------------------------------------------------------------------------------------
# 7.2 المستوى المركب


@unit7("7.2", example=1)
def complex_point_from_graph(rng: random.Random) -> Problem:
    """العدد من نقطته الموسومة: الجزء الحقيقي إحداثيها الأفقي والتخيلي الرأسي."""

    def build() -> tuple | None:
        u = small_z(rng, -6, 6)
        pairs = (("swap", z(u[1], u[0])), ("sign", zconj(u)), ("direction", z(-u[0], u[1])))
        made = pick(u, pairs, number_text)
        drawn = scene(extent_for(u), lambda g: g.add_dot(*at(u), label="z"))
        return (u, pairs, made, drawn) if made and drawn else None

    u, pairs, made, drawn = retry(build)
    steps = (
        f"إحداثيا النقطة المعلَّمة $({t(u[0])}, {t(u[1])})$: الجزء الحقيقي ${t(u[0])}$ والجزء التخيلي ${t(u[1])}$",
        f"فالعدد $z={cx(u)}$",
    )
    return finish(
        "7.2",
        "يبيّن الشكل النقطة الممثلة للعدد المركب $z$ في المستوى المركب. اكتب $z$ بالصورة القياسية.",
        made,
        steps,
        "K",
        drawn,
        drawn_check("drawn_complex_point", u, pairs),
        mcq_stem="يبيّن الشكل النقطة الممثلة للعدد المركب $z$ في المستوى المركب. ما $z$ بالصورة القياسية؟",
    )


@unit7("7.2", example=1)
def conjugate_graph_choice(rng: random.Random) -> Problem:
    """اختر الرسم الصحيح: نقطة المرافق انعكاس نقطة العدد حول المحور الحقيقي."""

    def build() -> tuple | None:
        u = small_z(rng, -5, 5)
        shown = (
            ("", zconj(u)),
            ("concept", u),
            ("direction", z(-u[0], u[1])),
            ("sign", z(-u[0], -u[1])),
        )
        extent = extent_for(*(point for _, point in shown))
        drawings = tuple(scene(extent, lambda g, p=point: g.add_dot(*at(p), label="A")) for _, point in shown)
        return (u, shown, drawings) if all(drawings) else None

    u, shown, drawings = retry(build)
    wrong, kinds = tagged_wrongs("graph:0", *((kind, f"graph:{i}") for i, (kind, _) in enumerate(shown) if i))
    steps = (
        f"مرافق ${cx(u)}$ هو ${cx(zconj(u))}$، فنقطته $({t(u[0])}, {t(-u[1])})$",
        "هي صورة نقطة العدد بالانعكاس حول المحور الحقيقي (الأفقي)",
    )
    stem = f"أي الأشكال الآتية تمثل فيه النقطة $A$ مرافق العدد ${cx(u)}$؟"
    return Problem(
        "7.2",
        stem,
        "graph:0",
        wrong,
        steps,
        "A",
        {
            **drawn_check("drawn_complex_conjugate_options", zconj(u), shown[1:]),
            "stem": stem,
            "z": _plain(u),
            "options": list(drawings),
        },
        option_graphs=drawings,
        wrong_kinds=kinds,
        essay_ok=False,
    )


@unit7("7.2", example=2)
def modulus_from_graph(rng: random.Random) -> Problem:
    """المقياس طول القطعة من الأصل إلى نقطة العدد الموسومة، من إحداثيها."""

    def build() -> tuple | None:
        if rng.random() < 0.5:
            a, b, _ = rng.choice(TRIPLES[:2])
            if rng.random() < 0.5:
                a, b = b, a
            u = z(rng.choice([1, -1]) * a, rng.choice([1, -1]) * b)
        else:
            u = small_z(rng, -7, 7)
        a, b = u
        if a * a == b * b:
            return None
        value = zabs(u)
        pairs = (
            ("square", a * a + b * b),
            ("formula", abs(a) + abs(b)),
            ("sign", sp.sqrt(abs(a * a - b * b))),
        )
        made = pick(value, pairs, scalar_text)

        def draw(g: Graph) -> None:
            g.add_segment(ORIGIN, at(u))
            g.add_dot(*at(u), label="z")

        drawn = scene(extent_for(u), draw)
        return (u, value, pairs, made, drawn) if made and drawn else None

    u, value, pairs, made, drawn = retry(build)
    a, b = u
    steps = (
        f"إحداثيا النقطة $({t(a)}, {t(b)})$، فالعدد $z={cx(u)}$",
        f"$|z|=\\sqrt{{{par(a)}^2+{par(b)}^2}}=\\sqrt{{{a * a + b * b}}}={t(value)}$",
    )
    return finish(
        "7.2",
        "يبيّن الشكل النقطة الممثلة للعدد المركب $z$ والقطعة من نقطة الأصل إليها. أوجد $|z|$.",
        made,
        steps,
        "K",
        drawn,
        drawn_check("drawn_complex_modulus", value, pairs),
    )


def parallelogram(
    rng: random.Random, difference: bool
) -> tuple[Z, Z, Z, tuple[tuple[str, Z], ...], Made, dict[str, Any]] | None:
    """(الضلعان من الأصل، الرأس المقابل، المشتتات، الخيارات، الرسم) لمتوازي أضلاع غير منحل رأسه مجموع الضلعين."""
    u, v = small_z(rng, -4, 4), small_z(rng, -4, 4)
    if cross(u, v) == 0:
        return None
    first, second = (u, z(-v[0], -v[1])) if difference else (u, v)
    vertex = zadd(first, second)
    if 0 in vertex:
        return None
    if difference:
        pairs = (("concept", zadd(u, v)), ("direction", zsub(v, u)), ("sign", z(-u[0] - v[0], -u[1] - v[1])))
        names = ("z₁", "−z₂", "z₁−z₂")
    else:
        pairs = (
            ("sign", zsub(u, v)),
            ("direction", zsub(v, u)),
            ("concept", (vertex[0] / 2, vertex[1] / 2)),
        )
        names = ("z₁", "z₂", "z₁+z₂")
    made = pick(vertex, pairs, number_text)

    def draw(g: Graph) -> None:
        for point in (first, second):
            g.add_segment(ORIGIN, at(point), arrow=True)
        g.add_segment(at(first), at(vertex), dashed=True)
        g.add_segment(at(second), at(vertex), dashed=True)
        g.add_segment(ORIGIN, at(vertex), arrow=True)
        for name, point in zip(names, (first, second, vertex), strict=True):
            g.add_dot(*at(point), label=name)

    drawn = scene(extent_for(first, second, vertex), draw)
    return (u, v, vertex, pairs, made, drawn) if made and drawn else None


@unit7("7.2", example=4)
def parallelogram_sum_from_graph(rng: random.Random) -> Problem:
    """متوازي أضلاع ضلعاه من الأصل إلى $z_1$ و$z_2$: رأسه المقابل للأصل يمثل $z_1+z_2$ وإحداثياه من الشبكة."""
    u, v, vertex, pairs, made, drawn = retry(lambda: parallelogram(rng, False))
    steps = (
        f"من الرسم $z_1={cx(u)}$ و$z_2={cx(v)}$، والرأس المقابل للأصل يمثل مجموعهما",
        f"${cx(u)}+{cx(v) if v[0] >= 0 else '(' + cx(v) + ')'}={cx(vertex)}$",
    )
    return finish(
        "7.2",
        "يبيّن الشكل متوازي أضلاع ضلعاه من نقطة الأصل إلى النقطتين $z_1$ و$z_2$. أوجد $z_1+z_2$ بالصورة القياسية.",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_complex_parallelogram_sum", vertex, pairs),
    )


@unit7("7.2", example=4)
def parallelogram_difference_from_graph(rng: random.Random) -> Problem:
    """$z_1-z_2=z_1+(-z_2)$: الرأس المقابل للأصل في متوازي أضلاع ضلعاه إلى $z_1$ و$-z_2$."""
    u, v, vertex, pairs, made, drawn = retry(lambda: parallelogram(rng, True))
    steps = (
        f"من الرسم $z_1={cx(u)}$ و$-z_2={cx(z(-v[0], -v[1]))}$",
        f"الرأس المقابل للأصل يمثل $z_1+(-z_2)={cx(vertex)}$",
    )
    return finish(
        "7.2",
        "يبيّن الشكل متوازي أضلاع ضلعاه من نقطة الأصل إلى النقطتين $z_1$ و$-z_2$. أوجد $z_1-z_2$ بالصورة القياسية.",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_complex_parallelogram_difference", vertex, pairs),
    )


@unit7("7.2", example=5)
def distance_from_graph(rng: random.Random) -> Problem:
    """المسافة بين نقطتين موسومتين طول القطعة بينهما، $|z_1-z_2|$."""

    def build() -> tuple | None:
        u = small_z(rng, -6, 6)
        if rng.random() < 0.5:
            a, b, _ = rng.choice(TRIPLES[:2])
            if rng.random() < 0.5:
                a, b = b, a
            gap = z(rng.choice([1, -1]) * a, rng.choice([1, -1]) * b)
        else:
            gap = small_z(rng, -6, 6)
        v = zsub(u, gap)
        if max(abs(v[0]), abs(v[1])) > 7 or gap[0] ** 2 == gap[1] ** 2:
            return None
        value = zabs(gap)
        pairs = (
            ("sign", zabs(zadd(u, v))),
            ("square", gap[0] ** 2 + gap[1] ** 2),
            ("formula", abs(gap[0]) + abs(gap[1])),
        )
        made = pick(value, pairs, scalar_text)

        def draw(g: Graph) -> None:
            g.add_segment(at(u), at(v))
            g.add_dot(*at(u), label="z₁")
            g.add_dot(*at(v), label="z₂")

        drawn = scene(extent_for(u, v), draw)
        return (u, v, gap, value, pairs, made, drawn) if made and drawn else None

    u, v, gap, value, pairs, made, drawn = retry(build)
    steps = (
        f"من الرسم $z_1={cx(u)}$ و$z_2={cx(v)}$، فـ $z_1-z_2={cx(gap)}$",
        f"المسافة $|z_1-z_2|=\\sqrt{{{par(gap[0])}^2+{par(gap[1])}^2}}={t(value)}$",
    )
    return finish(
        "7.2",
        "يبيّن الشكل النقطتين الممثلتين للعددين $z_1$ و$z_2$ والقطعة بينهما. أوجد المسافة بين النقطتين.",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_complex_distance", value, pairs),
    )


# ---------------------------------------------------------------------------------------------------------------
# 7.3 الصورة القطبية للعدد المركب


def angle_arc(g: Graph, point: Z, degrees: int, name: str) -> None:
    """قطعة من الأصل إلى النقطة وقوس سعتها من المحور الحقيقي الموجب."""
    g.add_segment(ORIGIN, at(point))
    g.add_angle(ORIGIN, 0, degrees, name)


def polar_point(rng: random.Random, limit: int) -> tuple[Z, Any, int]:
    """نقطة إحداثياها صحيحان وسعتها زاوية خاصة: $(\\pm k, \\pm k)$ أو على المحور التخيلي أو الحقيقي السالب، مع المقياس
    والسعة بالدرجات (غير صفرية فلا قوس صفري)."""
    k = rng.randint(1, limit)
    if rng.random() < 0.6:
        index = rng.randrange(4)
        s, q = DIAGONAL_SIGNS[index]
        return z(s * k, q * k), k * sp.sqrt(2), DIAGONAL_ANGLES[index]
    point, degrees = rng.choice(((z(0, k), 90), (z(-k, 0), 180), (z(0, -k), 270)))
    return point, sp.Integer(k), degrees


@unit7("7.3", example=1)
def standard_to_polar_from_graph(rng: random.Random) -> Problem:
    """من النقطة وقوس سعتها إلى الصورة القطبية: المقياس من إحداثيي النقطة والسعة من القوس في $[0, 2\\pi)$."""

    def build() -> tuple | None:
        u, r, degrees = polar_point(rng, 6)
        angle = sp.pi * degrees / 180
        value = (r, angle)
        pool = (
            ("sign", (r, 2 * sp.pi - angle)),
            ("square", (r * r, angle)),
            ("swap", (r, (sp.pi / 2 - angle) % (2 * sp.pi))),
            ("concept", (r, (angle + sp.pi) % (2 * sp.pi))),
            ("direction", (r, (sp.pi - angle) % (2 * sp.pi))),
        )
        pairs = choose_wrongs(value, pool, polar_number("rad"))
        if pairs is None:
            return None
        made = pick(value, pairs, polar_text("rad"), polar_number("rad"))

        def draw(g: Graph) -> None:
            angle_arc(g, u, degrees, "θ")
            g.add_dot(*at(u), label="z")

        drawn = scene(extent_for(u), draw)
        return (u, r, angle, value, pairs, made, drawn) if made and drawn else None

    u, r, angle, value, pairs, made, drawn = retry(build)
    steps = (
        f"إحداثيا النقطة $({t(u[0])}, {t(u[1])})$، فـ $r=\\sqrt{{{t(u[0] ** 2)}+{t(u[1] ** 2)}}}={t(r)}$",
        f"القوس يبيّن السعة من المحور الحقيقي الموجب إلى القطعة: $\\theta={t(angle)}$",
        f"$z={cx(u)}={polar(r, angle, 'rad')}$",
    )
    condition = r"0\le\theta<2\pi"
    return finish(
        "7.3",
        f"يبيّن الشكل النقطة الممثلة للعدد $z$ والقوس الذي يبيّن سعتها $\\theta$. اكتب $z$ بالصورة القطبية، حيث ${condition}$.",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_complex_polar", value, pairs, unit="rad"),
        mcq_stem="يبيّن الشكل النقطة الممثلة للعدد $z$ والقوس الذي يبيّن سعتها $\\theta$. "
        f"ما الصورة القطبية للعدد $z$، حيث ${condition}$؟",
    )


@unit7("7.3", example=3)
def polar_product_from_graph(rng: random.Random) -> Problem:
    """ضرب عددين من نقطتيهما وقوسي سعتيهما: يُضرب المقياسان وتُجمع السعتان وتُختزل بطرح دورة كاملة."""

    def build() -> tuple | None:
        k1, k2 = rng.randint(1, 3), rng.randint(1, 3)
        i, j = rng.randrange(4), rng.randrange(4)
        a1, a2 = DIAGONAL_ANGLES[i], DIAGONAL_ANGLES[j]
        if a1 + a2 < 360:
            return None
        u = z(DIAGONAL_SIGNS[i][0] * k1, DIAGONAL_SIGNS[i][1] * k1)
        v = z(DIAGONAL_SIGNS[j][0] * k2, DIAGONAL_SIGNS[j][1] * k2)
        r = k1 * k2 * 2
        total = sp.pi * (a1 + a2 - 360) / 180
        value = (r, total)
        theta1, theta2 = sp.pi * a1 / 180, sp.pi * a2 / 180
        pool = (
            ("formula", (k1 * sp.sqrt(2) + k2 * sp.sqrt(2), total)),
            ("sign", (r, (theta1 - theta2) % (2 * sp.pi))),
            ("concept", (r, (total + sp.pi) % (2 * sp.pi))),
            ("direction", (r, (2 * sp.pi - total) % (2 * sp.pi))),
        )
        pairs = choose_wrongs(value, pool, polar_number("rad"))
        if pairs is None:
            return None
        made = pick(value, pairs, polar_text("rad"), polar_number("rad"))

        def draw(g: Graph) -> None:
            g.add_segment(ORIGIN, at(u))
            g.add_segment(ORIGIN, at(v))
            g.add_angle(ORIGIN, 0, a1, "θ₁")
            g.add_angle(ORIGIN, 0, a2, "θ₂")
            g.add_dot(*at(u), label="z₁")
            g.add_dot(*at(v), label="z₂")

        drawn = scene(extent_for(u, v), draw)
        return (k1, k2, a1, a2, u, v, value, pairs, made, drawn) if made and drawn else None

    k1, k2, a1, a2, u, v, value, pairs, made, drawn = retry(build)
    r1, r2 = k1 * sp.sqrt(2), k2 * sp.sqrt(2)
    theta1, theta2 = sp.pi * a1 / 180, sp.pi * a2 / 180
    steps = (
        f"$z_1={polar(r1, theta1, 'rad')}$ و$z_2={polar(r2, theta2, 'rad')}$",
        f"$z_1z_2={t(value[0])}\\left(\\cos {t(theta1 + theta2)}+i\\,\\sin {t(theta1 + theta2)}\\right)$، "
        f"ونطرح دورة كاملة: ${t(theta1 + theta2)}-2\\pi={t(value[1])}$",
        f"$z_1z_2={polar(*value, 'rad')}$",
    )
    condition = r"0\le\theta<2\pi"
    return finish(
        "7.3",
        "يبيّن الشكل العددين $z_1$ و$z_2$ والقوسين اللذين يبيّنان سعتيهما $\\theta_1$ و$\\theta_2$. "
        f"اكتب $z_1z_2$ بالصورة القطبية، حيث ${condition}$.",
        made,
        steps,
        "R",
        drawn,
        drawn_check("drawn_complex_product", value, pairs, unit="rad"),
        mcq_stem="يبيّن الشكل العددين $z_1$ و$z_2$ والقوسين اللذين يبيّنان سعتيهما $\\theta_1$ و$\\theta_2$. "
        f"ما الصورة القطبية للعدد $z_1z_2$، حيث ${condition}$؟",
    )


# ---------------------------------------------------------------------------------------------------------------
# 7.4 نظرية ديموافر والجذور


@unit7("7.4", example=1)
def de_moivre_power_from_graph(rng: random.Random) -> Problem:
    """قوة عدد من نقطته وقوس سعتها: يُرفع المقياس وتُضرب السعة بالأس ثم الصورة القياسية."""

    def build() -> tuple | None:
        index = rng.randrange(4)
        k, n = rng.randint(1, 3), rng.randint(3, 8)
        u = z(DIAGONAL_SIGNS[index][0] * k, DIAGONAL_SIGNS[index][1] * k)
        degrees, r = DIAGONAL_ANGLES[index], k * sp.sqrt(2)
        if r**n > 5000:
            return None
        value = zpow(u, n)
        pairs = (
            ("partial", cis(r, n * degrees, "deg")),
            ("formula", cis(r**n, degrees, "deg")),
            ("swap", (value[1], value[0])),
        )
        made = pick(value, pairs, number_text)

        def draw(g: Graph) -> None:
            angle_arc(g, u, degrees, f"{degrees}°")
            g.add_dot(*at(u), label="z")

        drawn = scene(extent_for(u), draw)
        return (u, r, degrees, n, value, pairs, made, drawn) if made and drawn else None

    u, r, degrees, n, value, pairs, made, drawn = retry(build)
    steps = (
        f"إحداثيا النقطة $({t(u[0])}, {t(u[1])})$، فـ $r={t(r)}$ وسعتها $\\theta={degrees}^\\circ$ من القوس",
        f"$z^{{{n}}}={t(sp.radsimp(r**n))}\\left(\\cos {n * degrees}^\\circ+i\\,\\sin {n * degrees}^\\circ\\right)$",
        f"$={cx(value)}$",
    )
    return finish(
        "7.4",
        f"يبيّن الشكل النقطة الممثلة للعدد $z$ والقوس الذي يبيّن سعتها. اكتب $z^{{{n}}}$ بالصورة القياسية.",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_complex_power", value, pairs, n=n),
        mcq_stem=f"ما $z^{{{n}}}$ بالصورة القياسية، حيث $z$ العدد الذي تمثله النقطة المبيّنة في الشكل؟",
    )


def roots_circle(g: Graph, radius: int, start_degrees: Any, count: int, label_at: Any = None) -> None:
    """دائرة الجذور مركزها الأصل ونقاطها الـ`count` المتساوية الأبعاد من `start_degrees`؛ والموسومة `w` هي `label_at`."""
    g.add_circle(ORIGIN, radius)
    for k in range(count):
        degrees = start_degrees + sp.Rational(360 * k, count)
        point = cis(radius, degrees, "deg")
        g.add_dot(*at(point), label="w" if degrees == label_at else None)


@unit7("7.4", example=4)
def negative_root_from_circle(rng: random.Random) -> Problem:
    """جذور عدد حقيقي سالب نقاط على دائرة مركزها الأصل ونصف قطرها مقياس الجذر؛ سعة الجذر الموسوم من قوسه لأن
    إحداثياته ليست أعدادًا صحيحة."""

    def build() -> tuple | None:
        n, rho, quarter, target = rng.choice(NEGATIVE_CASES)
        angles = [sp.Rational(180 + 360 * k, n) for k in range(n)]
        other = rng.choice([a for a in angles if a != target])
        value = cis(rho, target, "deg")
        pairs = (
            ("concept", cis(rho, other, "deg")),
            ("partial", cis(rho**n, target, "deg")),
            ("formula", cis(rho, target + sp.Rational(180, n), "deg")),
        )
        made = pick(value, pairs, number_text)

        def draw(g: Graph) -> None:
            g.add_segment(ORIGIN, at(value))
            g.add_angle(ORIGIN, 0, float(target), "θ")
            roots_circle(g, rho, angles[0], n, target)

        drawn = scene(rho + 1, draw)
        return (n, rho, angles, quarter, target, value, pairs, made, drawn) if made and drawn else None

    n, rho, angles, quarter, target, value, pairs, made, drawn = retry(build)
    big = rho**n
    listed = "، ".join(f"{t(a)}^\\circ" for a in angles)
    steps = (
        f"$-{big}={big}\\left(\\cos 180^\\circ+i\\,\\sin 180^\\circ\\right)$ ومقياس كل جذر ${rho}$، وهو نصف قطر الدائرة",
        f"السعات $\\frac{{180^\\circ+360^\\circ k}}{{{n}}}$: ${listed}$، والجذر في الربع {QUADRANTS[quarter]} سعته ${t(target)}^\\circ$",
        f"$w={cx(value)}$",
    )
    shown = (
        f"يبيّن الشكل جذور العدد $-{big}$ من الرتبة {ORDINAL[n]}، والقوس سعة الجذر $w$ في الربع "
        f"{QUADRANTS[quarter]}: $\\theta={t(target)}^\\circ$."
    )
    return finish(
        "7.4",
        f"{shown} اكتب $w$ بالصورة القياسية.",
        made,
        steps,
        "A",
        drawn,
        drawn_check("drawn_complex_negative_root", value, pairs, quadrant=quarter),
        mcq_stem=f"{shown} ما $w$ بالصورة القياسية؟",
    )


@unit7("7.4", example=5)
def unity_roots_graph_choice(rng: random.Random) -> Problem:
    """اختر الرسم الصحيح: جذور الواحد من الرتبة $n$ نقاط متساوية الأبعاد على دائرة الوحدة أولها $1$."""

    def build() -> tuple | None:
        n = rng.choice(UNITY_ORDERS)
        shown = (
            ("", n, 1, 0),  # (النوع، عدد النقاط، نصف قطر الدائرة، سعة أول نقطة)
            ("concept", n, 1, sp.Rational(180, n)),  # جذور $-1$
            ("partial", n - 1, 1, 0),  # عدد نقاط أقل
            ("formula", n, 2, 0),  # مقياس الجذور ليس $1$
        )

        def option(count: int, radius: int, start: Any) -> dict[str, Any] | None:
            return scene(2, lambda g: roots_circle(g, radius, start, count))

        drawings = tuple(option(count, radius, start) for _, count, radius, start in shown)
        return (n, shown, drawings) if all(drawings) else None

    n, shown, drawings = retry(build)
    wrong, kinds = tagged_wrongs(
        "graph:0", *((kind, f"graph:{i}") for i, (kind, *_) in enumerate(shown) if i)
    )
    ordinal = ORDINAL_UNITY[n]
    stem = rng.choice(
        (
            f"أي الأشكال الآتية يبيّن جميع حلول المعادلة $z^{{{n}}}=1$ في المستوى المركب؟",
            f"أي الأشكال الآتية يمثل الجذور من الرتبة {ordinal} للعدد $1$، أي حلول $z^{{{n}}}=1$؟",
            f"النقاط في كل شكل تمثل أعدادًا مركبة. أي الأشكال الآتية يمثل جذور $z^{{{n}}}=1$ كلها؟",
            f"أي الأشكال الآتية تقع فيه جذور $z^{{{n}}}-1=0$ كلها على دائرة الوحدة؟",
        )
    )
    steps = (
        f"جذور $1$ من الرتبة {ordinal} مقياسها $1$ فتقع على دائرة الوحدة، وسعاتها $\\frac{{360^\\circ k}}{{{n}}}$",
        f"عددها ${n}$ ومتساوية الأبعاد أولها $1$ على المحور الحقيقي الموجب",
    )
    return Problem(
        "7.4",
        stem,
        "graph:0",
        wrong,
        steps,
        "K",
        {
            "type": "drawn_complex_unity_options",
            "stem": stem,
            "n": n,
            "options": list(drawings),
            "wrongs": [],
            "digits": None,
        },
        option_graphs=drawings,
        wrong_kinds=kinds,
        essay_ok=False,
    )
