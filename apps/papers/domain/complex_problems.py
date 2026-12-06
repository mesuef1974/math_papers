"""صيغ الوحدة 7 من الثاني عشر العلمي، الفصل الثاني: الأعداد المركبة.

البناء كما في الوحدات 4 إلى 6: المعاملات أعداد صحيحة أو زوايا خاصة تُختار أولًا ثم يُبنى منها السؤال، والحساب مضبوط (sympy).
الحقل check يحمل معطيات السؤال كما كُتبت (الأعداد جزءين [حقيقي، تخيلي]، والصورة القطبية مقياسًا وسعة ووحدتها)، فيحسب
اختبار مستقل الجواب منها بطريق غير طريق المولّد: بحساب Python المركّب و`cmath` لا بالتوزيع وإبدال $i^2$، والحلول والمجاهيل
بالتعويض، والجذور بأن قوتها تعطي العدد. القيمة المقرَّبة يذكر السؤال منزلتها، ويُفحص الجواب بنصف وحدة منها.

الترميز: الصورة القياسية $a+bi$ (المعامل غير الصحيح قبل $i$ بمسافة رقيقة: $\\sqrt{3}\\,i$ و$\\frac{4}{5}\\,i$)، والمقياس
$|z|$، والمرافق بكلمته لا بخط فوق العدد (الخط يسقط في نص الشرائح)، والصورة القطبية $r\\left(\\cos\\theta+i\\,\\sin\\theta\\right)$
بالسعة بالدرجات أو بالراديان كما يذكر السؤال، والنقطة الممثلة للعدد $(a, b)$.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from functools import partial
from itertools import combinations
from typing import Any

import sympy as sp

from apps.curriculum.courses import GRADE12_S2_SLUG

from .generators import Problem, nz, tagged_wrongs, variant
from .integration_problems import retry, tx

unit7 = partial(variant, course=GRADE12_S2_SLUG)
Z = tuple[Any, Any]  # عدد مركب جزءين مضبوطين (حقيقي، تخيلي)
Pairs = tuple[tuple[str, Any], ...]
Made = tuple[str, tuple[str, ...], tuple[str, ...]]
X, Y = sp.symbols("x y")


# ---------------------------------------------------------------------------------------------------------------
# حساب الأعداد المركبة (بأعداد مضبوطة)


def z(a: Any, b: Any = 0) -> Z:
    return (sp.nsimplify(a), sp.nsimplify(b))


def zadd(u: Z, v: Z) -> Z:
    return (u[0] + v[0], u[1] + v[1])


def zsub(u: Z, v: Z) -> Z:
    return (u[0] - v[0], u[1] - v[1])


def zmul(u: Z, v: Z) -> Z:
    return (sp.expand(u[0] * v[0] - u[1] * v[1]), sp.expand(u[0] * v[1] + u[1] * v[0]))


def zconj(u: Z) -> Z:
    return (u[0], -u[1])


def zpow(u: Z, n: int) -> Z:
    out = z(1)
    for _ in range(n):
        out = zmul(out, u)
    return (sp.radsimp(out[0]), sp.radsimp(out[1]))


def zdiv(u: Z, v: Z) -> Z:
    top = zmul(u, zconj(v))
    size = v[0] ** 2 + v[1] ** 2
    return (sp.radsimp(top[0] / size), sp.radsimp(top[1] / size))


def zabs(u: Z) -> sp.Expr:
    return sp.sqrt(u[0] ** 2 + u[1] ** 2)


# ---------------------------------------------------------------------------------------------------------------
# العرض


def t(value: Any) -> str:
    """نص LaTeX لعدد أو تعبير بلا مسافات sympy ($4\\sqrt{3}$ لا $4 \\sqrt{3}$)."""
    return tx(sp.sympify(value)).replace(" ", "")


def ci(b: Any) -> str:
    """الحد التخيلي بلا إشارته: $i$ و$5i$ و$\\sqrt{3}\\,i$ و$\\frac{4}{5}\\,i$."""
    b = abs(sp.sympify(b))
    if b == 1:
        return "i"
    return f"{t(b)}i" if b.is_Integer else rf"{t(b)}\,i"


def cx(u: Z) -> str:
    """الصورة القياسية $a+bi$: الجزء الصفري يسقط، والعدد الصفري $0$."""
    a, b = sp.sympify(u[0]), sp.sympify(u[1])
    if b == 0:
        return t(a)
    imag = ci(b)
    if a == 0:
        return f"-{imag}" if b < 0 else imag
    return f"{t(a)}{'-' if b < 0 else '+'}{imag}"


def zp(u: Z) -> str:
    """العدد بين قوسين حين يُضرب أو يُطرح أو يُرفع لقوة: $\\left(3-2i\\right)$، والحقيقي الموجب بلا قوسين."""
    a, b = sp.sympify(u[0]), sp.sympify(u[1])
    if b == 0 and a >= 0:
        return t(a)
    return rf"\left({cx(u)}\right)"


def join_terms(*terms: tuple[Any, str]) -> str:
    """حدود بمعاملاتها في خطوات الحل ($6+4i-15i-10i^2$): الصفري يسقط، والمعامل واحد لا يُكتب قبل $i$."""
    text = ""
    for k, unit in terms:
        k = sp.sympify(k)
        if k == 0:
            continue
        body = t(abs(k)) if unit == "" or abs(k) != 1 else ""
        sign = "-" if k < 0 else ("+" if text else "")
        text += f"{sign}{body}{unit}"
    return text or "0"


def imag_times(k: int) -> str:
    """معامل تخيلي بحت قبل قوس: $3i$ و$-i$."""
    return cx((0, k))


def number_text(value: Any) -> str:
    return f"${cx(value)}$"


def point_text(value: Any) -> str:
    return f"$({t(value[0])}, {t(value[1])})$"


def unknowns_text(value: Any) -> str:
    return f"$x={t(value[0])},\\ y={t(value[1])}$"


def pm_root(p: Any, q: Any) -> str:
    """حلّا المعادلة $p\\pm qi$ (الجزء الحقيقي الصفري يسقط)."""
    imag = ci(q)
    return rf"\pm {imag}" if sp.sympify(p) == 0 else rf"{t(p)}\pm {imag}"


def roots_text(value: Any) -> str:
    """حلان مترافقان أو متعاكسان ($x=2\\pm 3i$، $x=\\pm 5$) من زوجهما."""
    (a, b), (c, d) = value
    if sp.sympify(b) == 0 and sp.sympify(d) == 0:  # حلان حقيقيان متعاكسان
        mid, half = (a + c) / 2, abs(a - c) / 2
        return f"$x={t(mid)}\\pm {t(half)}$" if mid != 0 else f"$x=\\pm {t(half)}$"
    return f"$x={pm_root(a, abs(b))}$"


# ---------------------------------------------------------------------------------------------------------------
# البدائل والمسألة


def _close(a: Any, b: Any) -> bool:
    return abs(complex(sp.N(sp.sympify(a), 30)) - complex(sp.N(sp.sympify(b), 30))) < 1e-6


def as_complex(value: Any) -> Any:
    """قيمة الجواب عددًا (أو قائمة أعداد للحلول) لمقارنة البدائل بقيمها لا بنصوصها."""
    if isinstance(value, tuple) and value and isinstance(value[0], tuple):
        return [as_complex(v) for v in value]
    if isinstance(value, tuple):
        return value[0] + sp.I * value[1]
    return value


def _differ(a: Any, b: Any) -> bool:
    a, b = as_complex(a), as_complex(b)
    if isinstance(a, list) or isinstance(b, list):
        a, b = (a if isinstance(a, list) else [a]), (b if isinstance(b, list) else [b])
        return len(a) != len(b) or any(not any(_close(p, q) for q in b) for p in a)
    return not _close(a, b)


def pick(value: Any, pairs: Pairs, shown: Callable[[Any], str]) -> Made | None:
    """(الجواب، المشتتات، أنواعها) بنص العرض؛ None إن تساوت قيمتان أو نصّان، فيعيد retry البناء."""
    values = [value, *(v for _, v in pairs)]
    if not all(_differ(a, b) for a, b in combinations(values, 2)):
        return None
    texts = [shown(v) for v in values]
    if len(set(texts)) != len(texts):
        return None
    wrong, kinds = tagged_wrongs(
        texts[0], *[(kind, text) for (kind, _), text in zip(pairs, texts[1:], strict=True)]
    )
    return texts[0], wrong, kinds


def _plain(value: Any) -> Any:
    if isinstance(value, tuple):
        return [_plain(v) for v in value]
    return value


def check(
    kind: str, op: str, form: str, value: Any, pairs: Pairs, digits: int | None = None, **given: Any
) -> dict[str, Any]:
    """معطيات الفحص المستقل: نوعه (complex أو complex_scalar) والعملية وصورة الجواب (number أو point أو polar أو
    roots أو unknowns أو scalar) والجواب ومشتتاته، والمنزلة للقيمة المقرَّبة، والأعداد المعطاة جزءين."""
    return {
        "type": kind,
        "op": op,
        "form": form,
        "value": _plain(value),
        "wrongs": [_plain(v) for _, v in pairs],
        "digits": digits,
        **{key: _plain(v) for key, v in given.items()},
    }


def make(
    lesson: str,
    stem: str,
    made: Made,
    steps: tuple[str, ...],
    level: str,
    facts: dict[str, Any],
    mcq_stem: str = "",
    essay_ok: bool = True,
) -> Problem:
    answer, wrong, kinds = made
    return Problem(
        lesson,
        stem,
        answer,
        wrong,
        steps,
        level,
        facts,
        wrong_kinds=kinds,
        mcq_stem=mcq_stem,
        essay_ok=essay_ok,
    )


def standard_question(expr: str) -> tuple[str, str]:
    """(نص مقالي، نص ببدائل) لسؤال «اكتب ناتج ... بالصورة القياسية»."""
    return (
        f"اكتب ناتج ${expr}$ بالصورة القياسية.",
        f"ما ناتج ${expr}$ بالصورة القياسية؟",
    )


def small_z(rng: random.Random, low: int = -6, high: int = 6) -> Z:
    return z(nz(rng, low, high), nz(rng, low, high))


# ---------------------------------------------------------------------------------------------------------------
# 7.1 العمليات على الأعداد المركبة

SQUAREFREE = (1, 2, 3, 5, 6, 7, 10)


@unit7("7.1", example=1)
def imaginary_root(rng: random.Random) -> Problem:
    """الجذر التربيعي لعدد سالب: $\\sqrt{-n}=i\\sqrt{n}$ ثم تبسيط الجذر."""

    def build() -> tuple | None:
        k, m = rng.randint(1, 9), rng.choice(SQUAREFREE)
        n = k * k * m
        if n < 4:
            return None
        root = k * sp.sqrt(m)
        value = z(0, root)
        pairs = (("concept", z(root)), ("sign", z(0, -root)), ("square", z(0, k * k * sp.sqrt(m))))
        made = pick(value, pairs, number_text)
        return (n, value, pairs, made) if made else None

    n, value, pairs, made = retry(build)
    steps = (
        f"$\\sqrt{{-{n}}}=\\sqrt{{-1}}\\cdot\\sqrt{{{n}}}=i\\sqrt{{{n}}}$",
        f"$\\sqrt{{{n}}}={t(sp.sqrt(n))}$، فالناتج ${cx(value)}$",
    )
    return make(
        "7.1",
        f"اكتب $\\sqrt{{-{n}}}$ بدلالة الوحدة التخيلية $i$ في أبسط صورة.",
        made,
        steps,
        "K",
        check("complex", "sqrt", "number", value, pairs, n=n),
        mcq_stem=f"ما $\\sqrt{{-{n}}}$ بدلالة الوحدة التخيلية $i$ في أبسط صورة؟",
    )


@unit7("7.1", example=1)
def equal_complex_unknowns(rng: random.Random) -> Problem:
    """تساوي عددين مركبين: الجزء الحقيقي يساوي الحقيقي والتخيلي يساوي التخيلي، فمعادلتان خطيتان."""

    def build() -> tuple | None:
        p, q = nz(rng, -4, 4), nz(rng, -4, 4)
        xv, yv = rng.randint(-6, 6), rng.randint(-6, 6)
        c1, c2 = nz(rng, -9, 9), nz(rng, -9, 9)
        u, v = p * xv + c1, q * yv + c2
        if u == 0 or v == 0 or xv == yv:
            return None
        value = z(xv, yv)
        pairs = (
            ("swap", z(yv, xv)),
            ("sign", z(sp.Rational(u + c1, p), sp.Rational(v + c2, q))),
            ("concept", z(sp.Rational(v - c1, p), sp.Rational(u - c2, q))),
        )
        made = pick(value, pairs, unknowns_text)
        return (p, q, c1, c2, u, v, value, pairs, made) if made else None

    p, q, c1, c2, u, v, value, pairs, made = retry(build)
    left = rf"\left({t(p * X + c1)}\right)+\left({t(q * Y + c2)}\right)i"
    steps = (
        "نساوي الجزأين الحقيقيين ونساوي الجزأين التخيليين",
        f"${t(p * X + c1)}={u}$ ومنها $x={t(value[0])}$",
        f"${t(q * Y + c2)}={v}$ ومنها $y={t(value[1])}$",
    )
    return make(
        "7.1",
        f"أوجد قيمتي العددين الحقيقيين $x$ و$y$ اللذين يحققان ${left}={cx(z(u, v))}$.",
        made,
        steps,
        "A",
        check(
            "complex",
            "equal",
            "unknowns",
            value,
            pairs,
            real=[p, 0, c1],
            imag=[0, q, c2],
            right=z(u, v),
        ),
    )


@unit7("7.1", example=1)
def imaginary_root_product(rng: random.Random) -> Problem:
    """$\\sqrt{-a}\\cdot\\sqrt{-b}$: يُفصل $\\sqrt{-1}$ من كلٍّ قبل الضرب فيظهر $i^2=-1$، لا $\\sqrt{ab}$."""

    def build() -> tuple | None:
        m = rng.choice(SQUAREFREE)
        k1, k2 = rng.randint(1, 5), rng.randint(1, 5)
        a, b = m * k1 * k1, m * k2 * k2
        if a == b or min(a, b) < 2:
            return None
        root = m * k1 * k2
        value = z(-root)
        pairs = (("sign", z(root)), ("concept", z(0, root)), ("formula", z(0, -root)))
        made = pick(value, pairs, number_text)
        return (a, b, root, value, pairs, made) if made else None

    a, b, root, value, pairs, made = retry(build)
    steps = (
        f"$\\sqrt{{-{a}}}=i\\sqrt{{{a}}}$ و$\\sqrt{{-{b}}}=i\\sqrt{{{b}}}$",
        f"$i\\sqrt{{{a}}}\\cdot i\\sqrt{{{b}}}=i^2\\sqrt{{{a * b}}}=-{root}$",
    )
    return make(
        "7.1",
        f"أوجد ناتج $\\sqrt{{-{a}}}\\cdot\\sqrt{{-{b}}}$ في أبسط صورة.",
        made,
        steps,
        "R",
        check("complex", "root_product", "number", value, pairs, a=a, b=b),
    )


@unit7("7.1", example=2)
def add_subtract_complex(rng: random.Random) -> Problem:
    """الجمع بضم الحقيقيين والتخيليين، والطرح بتوزيع إشارة السالب على المطروح ثم الجمع."""

    def build() -> tuple | None:
        u, v = small_z(rng, -9, 9), small_z(rng, -9, 9)
        minus = rng.random() < 0.6
        if minus:
            value = zsub(u, v)
            pairs = (
                ("sign", z(u[0] - v[0], u[1] + v[1])),
                ("formula", zadd(u, v)),
                ("direction", zsub(v, u)),
            )
        else:
            value = zadd(u, v)
            pairs = (
                ("sign", z(u[0] + v[0], u[1] - v[1])),
                ("formula", zsub(u, v)),
                ("partial", z(u[0] + v[0], u[1])),
            )
        made = pick(value, pairs, number_text)
        return (u, v, minus, value, pairs, made) if made else None

    u, v, minus, value, pairs, made = retry(build)
    expr = f"{zp(u)}{'-' if minus else '+'}{zp(v)}"
    stem, mcq = standard_question(expr)
    if minus:
        first = f"نوزّع إشارة السالب على المطروح: ${zp(u)}+{zp((-v[0], -v[1]))}$"
    else:
        first = "نجمع الجزأين الحقيقيين معًا والجزأين التخيليين معًا"
    sign = -1 if minus else 1
    steps = (
        first,
        f"${join_terms((u[0], ''), (sign * v[0], ''), (u[1], 'i'), (sign * v[1], 'i'))}={cx(value)}$",
    )
    return make(
        "7.1",
        stem,
        made,
        steps,
        "K",
        check("complex", "sub" if minus else "add", "number", value, pairs, z1=u, z2=v),
        mcq_stem=mcq,
    )


@unit7("7.1", example=3)
def imaginary_times_complex(rng: random.Random) -> Problem:
    """ضرب عدد تخيلي في عدد مركب بالتوزيع، ثم إبدال $i^2$ بـ $-1$."""

    def build() -> tuple | None:
        k = nz(rng, -6, 6)
        w = small_z(rng, -8, 8)
        value = zmul(z(0, k), w)
        pairs = (
            ("sign", z(k * w[1], k * w[0])),
            ("partial", z(0, k * w[0])),
            ("swap", z(k * w[0], -k * w[1])),
        )
        made = pick(value, pairs, number_text)
        return (k, w, value, pairs, made) if made else None

    k, w, value, pairs, made = retry(build)
    stem, mcq = standard_question(f"{imag_times(k)}{zp(w)}")
    steps = (
        f"نوزّع: ${join_terms((k * w[0], 'i'), (k * w[1], 'i^2'))}$",
        f"$i^2=-1$، فالناتج ${cx(value)}$",
    )
    return make(
        "7.1",
        stem,
        made,
        steps,
        "K",
        check("complex", "mul", "number", value, pairs, z1=z(0, k), z2=w),
        mcq_stem=mcq,
    )


@unit7("7.1", example=3)
def multiply_complex(rng: random.Random) -> Problem:
    """ضرب عددين مركبين بخاصية التوزيع، و$i^2=-1$، ثم جمع الحدود المتشابهة."""

    def build() -> tuple | None:
        u, v = small_z(rng), small_z(rng)
        (a, b), (c, d) = u, v
        value = zmul(u, v)
        pairs = (
            ("sign", z(a * c + b * d, a * d + b * c)),
            ("partial", z(a * c, b * d)),
            ("formula", z(a * c - b * d, a * d - b * c)),
        )
        made = pick(value, pairs, number_text)
        return (u, v, value, pairs, made) if made else None

    u, v, value, pairs, made = retry(build)
    (a, b), (c, d) = u, v
    stem, mcq = standard_question(f"{zp(u)}{zp(v)}")
    steps = (
        f"نوزّع: ${join_terms((a * c, ''), (a * d, 'i'), (b * c, 'i'), (b * d, 'i^2'))}$",
        f"$i^2=-1$: ${join_terms((a * c, ''), (-b * d, ''), (a * d + b * c, 'i'))}={cx(value)}$",
    )
    return make(
        "7.1",
        stem,
        made,
        steps,
        "A",
        check("complex", "mul", "number", value, pairs, z1=u, z2=v),
        mcq_stem=mcq,
    )


@unit7("7.1", example=4)
def square_complex(rng: random.Random) -> Problem:
    """مربع عدد مركب بضربه في نفسه: $a^2+2abi+b^2i^2$."""

    def build() -> tuple | None:
        u = small_z(rng, -7, 7)
        a, b = u
        value = zpow(u, 2)
        pairs = (
            ("partial", z(a * a - b * b)),
            ("sign", z(a * a + b * b, 2 * a * b)),
            ("formula", z(a * a, b * b)),
        )
        made = pick(value, pairs, number_text)
        return (u, value, pairs, made) if made else None

    u, value, pairs, made = retry(build)
    a, b = u
    stem, mcq = standard_question(f"{zp(u)}^2")
    steps = (
        f"${zp(u)}^2={zp(u)}{zp(u)}={join_terms((a * a, ''), (2 * a * b, 'i'), (b * b, 'i^2'))}$",
        f"$i^2=-1$: ${join_terms((a * a, ''), (-b * b, ''), (2 * a * b, 'i'))}={cx(value)}$",
    )
    return make(
        "7.1",
        stem,
        made,
        steps,
        "A",
        check("complex", "power", "number", value, pairs, z=u, n=2),
        mcq_stem=mcq,
    )


@unit7("7.1", example=4)
def cube_complex(rng: random.Random) -> Problem:
    """مكعب عدد مركب: المربع أولًا ثم ضربه في العدد، بإبدال $i^2$ وجمع الحدود المتشابهة."""

    def build() -> tuple | None:
        u = small_z(rng, -3, 3)
        a, b = u
        square = zpow(u, 2)
        value = zpow(u, 3)
        pairs = (
            ("formula", z(a**3, -(b**3))),
            ("sign", z(a**3 - 3 * a * b * b, 3 * a * a * b + b**3)),
            ("partial", square),
        )
        made = pick(value, pairs, number_text)
        return (u, square, value, pairs, made) if made else None

    u, square, value, pairs, made = retry(build)
    stem, mcq = standard_question(f"{zp(u)}^3")
    steps = (
        f"${zp(u)}^2={cx(square)}$",
        f"${zp(u)}^3={zp(square)}{zp(u)}={cx(value)}$ (بالتوزيع و$i^2=-1$)",
    )
    return make(
        "7.1",
        stem,
        made,
        steps,
        "R",
        check("complex", "power", "number", value, pairs, z=u, n=3),
        mcq_stem=mcq,
    )


@unit7("7.1", example=5)
def real_over_complex(rng: random.Random) -> Problem:
    """قسمة عدد حقيقي على عدد مركب: ضرب البسط والمقام في مرافق المقام فيصير المقام $a^2+b^2$."""

    def build() -> tuple | None:
        d = small_z(rng, -5, 5)
        a, b = d
        size = a * a + b * b
        k = rng.choice([size, 2 * size, rng.randint(1, 20)])
        if a * a == b * b:
            return None
        value = zdiv(z(k), d)
        pairs = (
            ("sign", z(sp.Rational(k * a, size), sp.Rational(k * b, size))),
            ("square", z(sp.Rational(k * a, a * a - b * b), sp.Rational(-k * b, a * a - b * b))),
            ("formula", z(sp.Rational(k, a), sp.Rational(-k, b))),
        )
        made = pick(value, pairs, number_text)
        return (k, d, size, value, pairs, made) if made else None

    k, d, size, value, pairs, made = retry(build)
    expr = rf"\frac{{{k}}}{{{cx(d)}}}"
    conj = cx(zconj(d))
    steps = (
        f"نضرب البسط والمقام في مرافق المقام ${conj}$",
        rf"$\frac{{{k}\left({conj}\right)}}{{{t(d[0] ** 2)}+{t(d[1] ** 2)}}}"
        rf"=\frac{{{cx(z(k * d[0], -k * d[1]))}}}{{{size}}}={cx(value)}$",
    )
    return make(
        "7.1",
        f"اكتب ${expr}$ بالصورة القياسية.",
        made,
        steps,
        "A",
        check("complex", "div", "number", value, pairs, z1=z(k), z2=d),
        mcq_stem=f"ما ${expr}$ بالصورة القياسية؟",
    )


@unit7("7.1", example=5)
def complex_quotient(rng: random.Random) -> Problem:
    """قسمة عدد مركب على عدد مركب: ضرب البسط والمقام في مرافق المقام، ثم فصل الجزأين."""

    def build() -> tuple | None:
        w, d = small_z(rng, -5, 5), small_z(rng, -4, 4)
        top = zmul(w, d)
        if 0 in top or d[0] ** 2 == d[1] ** 2:
            return None
        size = d[0] ** 2 + d[1] ** 2
        value = w
        conj_top = zmul(top, zconj(d))
        pairs = (
            ("concept", zdiv(zmul(top, d), z(size))),
            ("square", zdiv(conj_top, z(d[0] ** 2 - d[1] ** 2))),
            ("formula", z(sp.Rational(top[0], d[0]), sp.Rational(top[1], d[1]))),
        )
        made = pick(value, pairs, number_text)
        return (top, d, size, conj_top, value, pairs, made) if made else None

    top, d, size, conj_top, value, pairs, made = retry(build)
    expr = rf"\frac{{{cx(top)}}}{{{cx(d)}}}"
    conj = cx(zconj(d))
    steps = (
        f"نضرب البسط والمقام في مرافق المقام ${conj}$",
        rf"$\frac{{{zp(top)}{zp(zconj(d))}}}{{{t(d[0] ** 2)}+{t(d[1] ** 2)}}}=\frac{{{cx(conj_top)}}}{{{size}}}"
        rf"={cx(value)}$",
    )
    return make(
        "7.1",
        f"اكتب ${expr}$ بالصورة القياسية.",
        made,
        steps,
        "R",
        check("complex", "div", "number", value, pairs, z1=top, z2=d),
        mcq_stem=f"ما ${expr}$ بالصورة القياسية؟",
    )


@unit7("7.1", example=6)
def pure_imaginary_roots(rng: random.Random) -> Problem:
    """$ax^2+c=0$ بلا جذور حقيقية: $x^2=-\\frac{c}{a}$ فالحلان $\\pm ki$ (تحليل الفرق بين مربعين بالوحدة التخيلية)."""

    def build() -> tuple | None:
        a, k = rng.randint(2, 5), rng.randint(1, 9)
        c = a * k * k
        value = (z(0, k), z(0, -k))
        pairs = (
            ("concept", (z(k), z(-k))),
            ("square", (z(0, k * k), z(0, -k * k))),
            ("formula", (z(0, sp.sqrt(c)), z(0, -sp.sqrt(c)))),
        )
        made = pick(value, pairs, roots_text)
        return (a, k, c, value, pairs, made) if made else None

    a, k, c, value, pairs, made = retry(build)
    steps = (
        f"${a}x^2=-{c}$ ومنها $x^2=-{k * k}$",
        f"$x=\\pm\\sqrt{{-{k * k}}}=\\pm {ci(k)}$",
    )
    return make(
        "7.1",
        f"حل المعادلة ${a}x^2+{c}=0$.",
        made,
        steps,
        "K",
        check("complex", "quadratic", "roots", value, pairs, coefficients=[a, 0, c]),
    )


@unit7("7.1", example=6)
def quadratic_complex_roots(rng: random.Random) -> Problem:
    """معادلة تربيعية مميزها سالب: القانون العام يعطي حلين مترافقين $p\\pm qi$."""

    def build() -> tuple | None:
        p, q = nz(rng, -5, 5), rng.randint(1, 6)
        b, c = -2 * p, p * p + q * q
        value = (z(p, q), z(p, -q))
        pairs = (
            ("sign", (z(-p, q), z(-p, -q))),
            ("concept", (z(p + q), z(p - q))),
            ("formula", (z(p, 2 * q), z(p, -2 * q))),
        )
        made = pick(value, pairs, roots_text)
        return (p, q, b, c, value, pairs, made) if made else None

    p, q, b, c, value, pairs, made = retry(build)
    disc = b * b - 4 * c
    equation = f"x^2{'+' if b > 0 else '-'}{abs(b) if abs(b) != 1 else ''}x+{c}=0"
    steps = (
        f"المميز $b^2-4ac={b * b}-{4 * c}={disc}$ سالب، فلا جذور حقيقية",
        rf"$x=\frac{{{-b}\pm\sqrt{{{disc}}}}}{{2}}=\frac{{{-b}\pm {ci(2 * q)}}}{{2}}={pm_root(p, q)}$",
    )
    return make(
        "7.1",
        f"حل المعادلة ${equation}$ بالقانون العام.",
        made,
        steps,
        "R",
        check("complex", "quadratic", "roots", value, pairs, coefficients=[1, b, c]),
    )
