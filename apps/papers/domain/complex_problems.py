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
    if isinstance(a, sp.Add) or isinstance(
        b, sp.Add
    ):  # جزء من حدين يُكتب ملتصقًا بـ i أو بلا تبسيط: يُمنع عند البناء
        raise ValueError(f"جزء من حدين في الصورة القياسية: {u}")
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


def par(value: Any) -> str:
    """العدد السالب بين قوسين بعد عملية: $\\left(-3\\right)^2$."""
    return rf"\left({t(value)}\right)" if sp.sympify(value) < 0 else t(value)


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


def _close(a: Any, b: Any, apart: float = 1e-6) -> bool:
    """قيمتان متقاربتان: أكبر فرق بين جزأيهما أقل من apart (نصف وحدة التقريب للمقرَّب)."""
    gap = complex(sp.N(sp.sympify(a), 30)) - complex(sp.N(sp.sympify(b), 30))
    return max(abs(gap.real), abs(gap.imag)) < apart


def as_complex(value: Any) -> Any:
    """قيمة الجواب عددًا (أو قائمة أعداد للحلول) لمقارنة البدائل بقيمها لا بنصوصها."""
    if isinstance(value, tuple) and value and isinstance(value[0], tuple):
        return [as_complex(v) for v in value]
    if isinstance(value, tuple):
        return value[0] + sp.I * value[1]
    return value


def _differ(a: Any, b: Any, apart: float = 1e-6) -> bool:
    if isinstance(a, list) or isinstance(b, list):
        a, b = (a if isinstance(a, list) else [a]), (b if isinstance(b, list) else [b])
        return len(a) != len(b) or any(not any(_close(p, q, apart) for q in b) for p in a)
    return not _close(a, b, apart)


def pick(
    value: Any,
    pairs: Pairs,
    shown: Callable[[Any], str],
    number: Callable[[Any], Any] = as_complex,
    apart: float = 1e-6,
) -> Made | None:
    """(الجواب، المشتتات، أنواعها) بنص العرض؛ None إن تقاربت قيمتان (بقيمتهما عددًا: الصورة القطبية بمقياسها وسعتها،
    والمقرَّب بمنزلته) أو تساوى نصّان، فيعيد retry البناء."""
    values = [value, *(v for _, v in pairs)]
    if not all(_differ(number(a), number(b), apart) for a, b in combinations(values, 2)):
        return None
    texts = [shown(v) for v in values]
    if len(set(texts)) != len(texts):
        return None
    wrong, kinds = tagged_wrongs(
        texts[0], *[(kind, text) for (kind, _), text in zip(pairs, texts[1:], strict=True)]
    )
    return texts[0], wrong, kinds


def choose_wrongs(
    value: Any, pool: Pairs, number: Callable[[Any], Any] = as_complex, count: int = 3
) -> Pairs | None:
    """أول count مشتتات من pool تختلف قيمها عن الجواب وعن بعضها، فلا يُسقط retry حالةً (ربعًا أو أسًّا أو رتبة)
    يتطابق فيها مشتتّان من قائمة ثابتة؛ None إن لم يكفِ pool."""
    chosen: list[tuple[str, Any]] = []
    seen = [number(value)]
    for kind, candidate in pool:
        found = number(candidate)
        if all(_differ(found, other) for other in seen):
            chosen.append((kind, candidate))
            seen.append(found)
        if len(chosen) == count:
            return tuple(chosen)
    return None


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
        f"${a}x^2+{c}={a}\\left(x^2+{k * k}\\right)={a}\\left(x+{ci(k)}\\right)\\left(x-{ci(k)}\\right)=0$",
        f"فـ $x=-{ci(k)}$ أو $x={ci(k)}$، أي $x=\\pm {ci(k)}$",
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


# ---------------------------------------------------------------------------------------------------------------
# 7.2 المستوى المركب

# أطوال صحيحة لمقياس عدد بجزأين صحيحين ($3^2+4^2=5^2$)
TRIPLES = (
    (3, 4, 5),
    (6, 8, 10),
    (5, 12, 13),
    (8, 15, 17),
    (9, 12, 15),
    (7, 24, 25),
    (12, 16, 20),
    (20, 21, 29),
)


def scalar_text(value: Any) -> str:
    return f"${t(value)}$"


def named(name: str, u: Z) -> str:
    return f"{name}={cx(u)}"


def triple_z(rng: random.Random) -> Z:
    """عدد مقياسه صحيح: جزآه ضلعا قائمة من ثلاثية، بترتيب وإشارتين عشوائيين."""
    a, b, _ = rng.choice(TRIPLES)
    if rng.random() < 0.5:
        a, b = b, a
    return z(rng.choice([1, -1]) * a, rng.choice([1, -1]) * b)


@unit7("7.2", example=1)
def complex_point(rng: random.Random) -> Problem:
    """العدد $a+bi$ تمثله النقطة $(a, b)$: الإحداثي الأفقي جزؤه الحقيقي والرأسي جزؤه التخيلي."""

    def build() -> tuple | None:
        u = small_z(rng, -9, 9)
        value = u
        pairs = (("swap", z(u[1], u[0])), ("sign", zconj(u)), ("direction", z(-u[0], u[1])))
        made = pick(value, pairs, point_text)
        return (u, value, pairs, made) if made else None

    u, value, pairs, made = retry(build)
    steps = (
        f"الجزء الحقيقي ${t(u[0])}$ على المحور الحقيقي (الأفقي)، والجزء التخيلي ${t(u[1])}$ على المحور التخيلي (الرأسي)",
        f"فالنقطة ${point_text(value)[1:-1]}$",
    )
    return make(
        "7.2",
        f"ما النقطة التي تمثل العدد ${cx(u)}$ في المستوى المركب؟",
        made,
        steps,
        "K",
        check("complex", "identity", "point", value, pairs, z=u),
    )


@unit7("7.2", example=1)
def conjugate_point(rng: random.Random) -> Problem:
    """مرافق $a+bi$ هو $a-bi$، فنقطته صورة نقطة العدد بالانعكاس حول المحور الحقيقي."""

    def build() -> tuple | None:
        u = small_z(rng, -9, 9)
        value = zconj(u)
        pairs = (("concept", u), ("direction", z(-u[0], u[1])), ("sign", z(-u[0], -u[1])))
        made = pick(value, pairs, point_text)
        return (u, value, pairs, made) if made else None

    u, value, pairs, made = retry(build)
    steps = (
        f"مرافق ${cx(u)}$ هو ${cx(value)}$",
        f"فنقطته ${point_text(value)[1:-1]}$، صورة النقطة ${point_text(u)[1:-1]}$ بالانعكاس حول المحور الحقيقي",
    )
    return make(
        "7.2",
        f"ما النقطة التي تمثل مرافق العدد ${cx(u)}$ في المستوى المركب؟",
        made,
        steps,
        "A",
        check("complex", "conjugate", "point", value, pairs, z=u),
    )


@unit7("7.2", example=2)
def complex_modulus(rng: random.Random) -> Problem:
    """مقياس العدد: $|a+bi|=\\sqrt{a^2+b^2}$، طول القطعة من نقطة الأصل إلى نقطة العدد."""

    def build() -> tuple | None:
        u = triple_z(rng) if rng.random() < 0.5 else small_z(rng, -9, 9)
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
        return (u, value, pairs, made) if made else None

    u, value, pairs, made = retry(build)
    a, b = u
    steps = (
        f"$|{cx(u)}|=\\sqrt{{{par(a)}^2+{par(b)}^2}}=\\sqrt{{{a * a + b * b}}}$",
        f"$={t(value)}$، وهو طول القطعة من نقطة الأصل إلى النقطة ${point_text(u)[1:-1]}$",
    )
    return make(
        "7.2",
        f"أوجد مقياس العدد ${cx(u)}$.",
        made,
        steps,
        "K",
        check("complex_scalar", "modulus", "scalar", value, pairs, z=u),
    )


@unit7("7.2", example=2)
def modulus_unknown_part(rng: random.Random) -> Problem:
    """جزء مجهول من مقياس معلوم: $a^2+k^2=m^2$ فـ $k=\\pm\\sqrt{m^2-a^2}$، والإشارة من الشرط."""

    def build() -> tuple | None:
        a, k, m = rng.choice(TRIPLES)
        if rng.random() < 0.5:
            a, k = k, a
        a *= rng.choice([1, -1])
        sign = rng.choice([1, -1])
        unknown = rng.choice(["real", "imag"])
        value = sign * k
        pairs = (
            ("sign", -sign * k),
            ("formula", sign * (m - abs(a))),
            ("square", sign * (m * m - a * a)),
        )
        made = pick(value, pairs, scalar_text)
        return (a, m, sign, unknown, value, pairs, made) if made else None

    a, m, sign, unknown, value, pairs, made = retry(build)
    number = f"{t(a)}+ki" if unknown == "imag" else f"k{'+' if a > 0 else '-'}{ci(a)}"
    condition = "k>0" if sign > 0 else "k<0"
    steps = (
        f"$\\sqrt{{k^2+{par(a)}^2}}={m}$، فـ $k^2={m * m}-{a * a}={m * m - a * a}$",
        f"$k=\\pm {abs(value)}$، والشرط ${condition}$ يعطي $k={value}$",
    )
    return make(
        "7.2",
        f"إذا كان $|{number}|={m}$ حيث $k$ عدد حقيقي و${condition}$، فما قيمة $k$؟",
        made,
        steps,
        "R",
        check(
            "complex_scalar",
            "modulus_unknown",
            "scalar",
            value,
            pairs,
            known=a,
            unknown=unknown,
            modulus=m,
            sign=sign,
        ),
    )


@unit7("7.2", example=3)
def product_modulus(rng: random.Random) -> Problem:
    """مقياس حاصل الضرب: $|z_1z_2|=|z_1|\\,|z_2|$، ويساوي مقياس ناتج الضرب نفسه."""

    def build() -> tuple | None:
        u, v = small_z(rng, -6, 6), small_z(rng, -6, 6)
        (a, b), (c, d) = u, v
        value = sp.radsimp(zabs(u) * zabs(v))
        pairs = (
            ("formula", zabs(u) + zabs(v)),
            ("sign", zabs(z(a * c + b * d, a * d + b * c))),
            ("square", (a * a + b * b) * (c * c + d * d)),
        )
        made = pick(value, pairs, scalar_text)
        return (u, v, value, pairs, made) if made else None

    u, v, value, pairs, made = retry(build)
    steps = (
        f"$|z_1|={t(zabs(u))}$ و$|z_2|={t(zabs(v))}$",
        f"$|z_1z_2|=|z_1|\\,|z_2|={t(value)}$، ويساوي مقياس $z_1z_2={cx(zmul(u, v))}$",
    )
    return make(
        "7.2",
        f"إذا كان ${named('z_1', u)}$ و${named('z_2', v)}$، فأوجد $|z_1z_2|$.",
        made,
        steps,
        "A",
        check("complex_scalar", "product_modulus", "scalar", value, pairs, z1=u, z2=v),
    )


@unit7("7.2", example=4)
def parallelogram_sum(rng: random.Random) -> Problem:
    """الجمع بيانيًا: الرأس الرابع لمتوازي الأضلاع على القطعتين من الأصل إلى $z_1$ و$z_2$ يمثل $z_1+z_2$."""

    def build() -> tuple | None:
        u, v = small_z(rng, -7, 7), small_z(rng, -7, 7)
        value = zadd(u, v)
        if 0 in value:
            return None
        pairs = (
            ("sign", zsub(u, v)),
            ("direction", zsub(v, u)),
            ("concept", zmul(z(sp.Rational(1, 2)), value)),
        )
        made = pick(value, pairs, number_text)
        return (u, v, value, pairs, made) if made else None

    u, v, value, pairs, made = retry(build)
    steps = (
        "الرأس الرابع لمتوازي الأضلاع المرسوم على القطعتين من نقطة الأصل يمثل مجموع العددين",
        f"${cx(u)}+{zp(v)}={cx(value)}$، أي النقطة ${point_text(value)[1:-1]}$",
    )
    return make(
        "7.2",
        f"ما العدد الذي يمثله رأس متوازي الأضلاع المقابل للأصل، وضلعاه من الأصل إلى نقطتي ${cx(u)}$ و${cx(v)}$؟",
        made,
        steps,
        "A",
        check("complex", "add", "number", value, pairs, z1=u, z2=v),
    )


@unit7("7.2", example=4)
def parallelogram_difference(rng: random.Random) -> Problem:
    """الطرح بيانيًا: $z_1-z_2=z_1+(-z_2)$، فالرأس الرابع لمتوازي الأضلاع على القطعتين إلى $z_1$ و$-z_2$."""

    def build() -> tuple | None:
        u, v = small_z(rng, -7, 7), small_z(rng, -7, 7)
        value = zsub(u, v)
        if 0 in value:
            return None
        pairs = (("concept", zadd(u, v)), ("direction", zsub(v, u)), ("sign", z(-u[0] - v[0], -u[1] - v[1])))
        made = pick(value, pairs, point_text)
        return (u, v, value, pairs, made) if made else None

    u, v, value, pairs, made = retry(build)
    opposite = z(-v[0], -v[1])
    steps = (
        f"النظير الجمعي للمطروح: $-z_2={cx(opposite)}$",
        f"الرأس الرابع لمتوازي الأضلاع على القطعتين إلى $z_1$ و$-z_2$ يمثل $z_1+(-z_2)={cx(value)}$، "
        f"أي النقطة ${point_text(value)[1:-1]}$",
    )
    return make(
        "7.2",
        f"ما إحداثيا رأس متوازي الأضلاع المقابل للأصل، وضلعاه من الأصل إلى نقطتي $z_1$ و$-z_2$، "
        f"حيث ${named('z_1', u)}$ و${named('z_2', v)}$؟",
        made,
        steps,
        "A",
        check("complex", "sub", "point", value, pairs, z1=u, z2=v),
    )


@unit7("7.2", example=5)
def complex_distance(rng: random.Random) -> Problem:
    """المسافة بين نقطتي عددين مقياس الفرق بينهما: $|z_1-z_2|$."""

    def build() -> tuple | None:
        u = small_z(rng, -7, 7)
        gap = triple_z(rng) if rng.random() < 0.5 else small_z(rng, -6, 6)
        v = zsub(u, gap)
        if max(abs(v[0]), abs(v[1])) > 12 or gap[0] ** 2 == gap[1] ** 2:
            return None
        value = zabs(gap)
        pairs = (
            ("sign", zabs(zadd(u, v))),
            ("square", gap[0] ** 2 + gap[1] ** 2),
            ("formula", abs(gap[0]) + abs(gap[1])),
        )
        made = pick(value, pairs, scalar_text)
        return (u, v, gap, value, pairs, made) if made else None

    u, v, gap, value, pairs, made = retry(build)
    steps = (
        f"$z_1-z_2={cx(u)}-{zp(v)}={cx(gap)}$",
        f"المسافة $|z_1-z_2|=\\sqrt{{{par(gap[0])}^2+{par(gap[1])}^2}}={t(value)}$",
    )
    return make(
        "7.2",
        f"أوجد المسافة بين النقطتين الممثلتين للعددين ${named('z_1', u)}$ و${named('z_2', v)}$ في المستوى المركب.",
        made,
        steps,
        "A",
        check("complex_scalar", "distance", "scalar", value, pairs, z1=u, z2=v),
    )


@unit7("7.2", example=5)
def distance_unknown(rng: random.Random) -> Problem:
    """جزء مجهول من مسافة معلومة: $|z_1-z_2|^2$ مجموع مربعي فرقي الجزأين، والشرط يحدد إشارة الفرق."""

    def build() -> tuple | None:
        dx, dy, m = rng.choice(TRIPLES)
        if rng.random() < 0.5:
            dx, dy = dy, dx
        c, d = rng.randint(-6, 6), rng.randint(-6, 6)
        a = c + rng.choice([1, -1]) * dx
        sign = rng.choice([1, -1])
        if abs(a) > 20:
            return None
        value = d + sign * dy
        pairs = (
            ("sign", d - sign * dy),
            ("formula", d + sign * (m - dx)),
            ("square", d + sign * (m * m - dx * dx)),
        )
        made = pick(value, pairs, scalar_text)
        return (a, c, d, m, sign, value, pairs, made) if made else None

    a, c, d, m, sign, value, pairs, made = retry(build)
    first = f"{t(a)}+ki" if a != 0 else "ki"
    other = z(c, d)
    condition = f"k>{t(d)}" if sign > 0 else f"k<{t(d)}"
    steps = (
        f"$({t(a)}-{par(c)})^2+(k-{par(d)})^2={m}^2$، فـ $(k-{par(d)})^2={m * m}-{(a - c) ** 2}={(m * m) - (a - c) ** 2}$",
        f"$k-{par(d)}=\\pm {abs(value - d)}$، والشرط ${condition}$ يعطي $k={t(value)}$",
    )
    return make(
        "7.2",
        f"المسافة بين النقطتين الممثلتين للعددين ${first}$ و${cx(other)}$ تساوي ${m}$، حيث $k$ عدد حقيقي و${condition}$. "
        "ما قيمة $k$؟",
        made,
        steps,
        "R",
        check(
            "complex_scalar",
            "distance_unknown",
            "scalar",
            value,
            pairs,
            real=a,
            z2=other,
            distance=m,
            sign=sign,
        ),
    )


@unit7("7.2", example=3)
def factor_modulus_from_product(rng: random.Random) -> Problem:
    """مقياس عامل من حاصل الضرب: $|z_1z_2|=|z_1|\\,|z_2|$ فإن $|z_2|=\\frac{|z_1z_2|}{|z_1|}$ دون إيجاد $z_2$ (استدلال؛
    مسجلة بعد صيغ الدرس كلها فلا يتغير ترتيبها ولا بطاقة خروج المثال). صيغة المسار المتقدم في باقة الحصة (قرار المالك
    2026-12-07)."""

    def build() -> tuple | None:
        u, v = small_z(rng, -6, 6), small_z(rng, -6, 6)
        w = zmul(u, v)
        value = sp.radsimp(zabs(w) / zabs(u))
        pairs = (
            ("formula", sp.radsimp(zabs(w) - zabs(u))),
            ("coefficient", zabs(w)),
            ("square", sp.radsimp(value**2)),
        )
        if not all(sp.N(wrong) > 0 for _, wrong in pairs):
            return None
        made = pick(value, pairs, scalar_text)
        return (u, w, value, pairs, made) if made else None

    u, w, value, pairs, made = retry(build)
    steps = (
        f"$|z_1z_2|=|z_1|\\,|z_2|$، و$|z_1|={t(zabs(u))}$ و$|z_1z_2|={t(zabs(w))}$",
        f"$|z_2|=\\frac{{|z_1z_2|}}{{|z_1|}}={t(value)}$",
    )
    return make(
        "7.2",
        f"إذا كان ${named('z_1', u)}$ و$z_1z_2={cx(w)}$، فأوجد $|z_2|$.",
        made,
        steps,
        "R",
        check("complex_scalar", "factor_modulus", "scalar", value, pairs, z1=u, product=w),
    )


# ---------------------------------------------------------------------------------------------------------------
# 7.3 الصورة القطبية للعدد المركب

# زوايا خاصة غير محورية: قيم جيبها وجيب تمامها مضبوطة
SPECIAL_DEGREES = (30, 45, 60, 120, 135, 150, 210, 225, 240, 300, 315, 330)
HUNDREDTH = "مقرّبًا لأقرب جزء من مئة"


def angle_of(angle: Any, unit: str) -> sp.Expr:
    """السعة بالراديان للحساب المضبوط."""
    return sp.pi * sp.sympify(angle) / 180 if unit == "deg" else sp.sympify(angle)


def cis(r: Any, angle: Any, unit: str) -> Z:
    """$r\\left(\\cos\\theta+i\\,\\sin\\theta\\right)$ جزءين مضبوطين."""
    theta = angle_of(angle, unit)
    return (sp.radsimp(sp.sympify(r) * sp.cos(theta)), sp.radsimp(sp.sympify(r) * sp.sin(theta)))


def angle_text(angle: Any, unit: str) -> str:
    """السعة كما تُكتب بعد cos وsin: $150^\\circ$ و$\\frac{5\\pi}{6}$، والسالبة بين قوسين."""
    angle = sp.sympify(angle)
    text = f"{t(angle)}^\\circ" if unit == "deg" else t(angle)
    return rf"\left({text}\right)" if angle < 0 else text


def polar(r: Any, angle: Any, unit: str) -> str:
    """الصورة القطبية: $4\\left(\\cos 150^\\circ+i\\,\\sin 150^\\circ\\right)$، والمقياس واحد لا يُكتب."""
    a = angle_text(angle, unit)
    body = rf"\cos {a}+i\,\sin {a}"
    r = sp.sympify(r)
    return body if r == 1 else rf"{t(r)}\left({body}\right)"


def polar_text(unit: str) -> Callable[[Any], str]:
    return lambda value: f"${polar(value[0], value[1], unit)}$"


def polar_number(unit: str) -> Callable[[Any], Any]:
    """قيمة الصورة القطبية عددًا لمقارنة البدائل: سعتان بينهما دورة عدد واحد."""
    return lambda value: as_complex(cis(value[0], value[1], unit))


def decimal(value: Any, digits: int = 2) -> str:
    """القيمة مقرّبة إلى digits منزلة بلا أصفار زائدة، والصفر بلا إشارة."""
    text = f"{float(sp.N(value, 30)):.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def decimal_number(value: Any) -> str:
    """الصورة القياسية مقرّبة لأقرب جزء من مئة: $-1.29+4.83i$."""
    a, b = decimal(value[0]), decimal(value[1])
    imag = "i" if b.lstrip("-") == "1" else f"{b.lstrip('-')}i"
    if b == "0":
        return f"${a}$"
    if a == "0":
        return f"${'-' if b.startswith('-') else ''}{imag}$"
    return f"${a}{'-' if b.startswith('-') else '+'}{imag}$"


def polar_given(r: Any, angle: Any) -> dict[str, Any]:
    return {"r": r, "angle": angle}


def special_number(rng: random.Random, family: int | None = None) -> tuple[Z, Any, Any]:
    """عدد سعته زاوية خاصة غير محورية بجزأين بسيطين: $k\\pm ki$ (المقياس $k\\sqrt{2}$، العائلة 4) أو $k\\sqrt{3}\\pm ki$
    و$k\\pm k\\sqrt{3}\\,i$ (المقياس $2k$، العائلة 6)، مع سعته بالراديان في $[0, 2\\pi)$. عددان من عائلة واحدة مجموع سعتيهما
    زاوية خاصة، فلا يخرج جزء من حدين في ناتج ضربهما."""
    k = rng.randint(1, 5)
    family = family or rng.choice([4, 6, 6])
    quarter = rng.randint(0, 3)
    if family == 4:
        reference, r = sp.pi / 4, k * sp.sqrt(2)
    else:
        reference, r = rng.choice([sp.pi / 6, sp.pi / 3]), 2 * k
    angle = [reference, sp.pi - reference, sp.pi + reference, 2 * sp.pi - reference][quarter]
    return cis(r, angle, "rad"), r, angle


@unit7("7.3", example=1)
def standard_to_polar(rng: random.Random) -> Problem:
    """من القياسية إلى القطبية: المقياس $\\sqrt{a^2+b^2}$، والزاوية المرجعية من $\\tan^{-1}\\left|\\frac{b}{a}\\right|$ ثم
    الربع بإشارتي الجزأين."""

    def build() -> tuple | None:
        u, r, angle = special_number(rng)
        reference = sp.atan(abs(u[1] / u[0]))
        value = (r, angle)
        pool = (
            ("direction", (r, reference)),
            ("sign", (r, 2 * sp.pi - angle)),
            ("square", (r * r, angle)),
            ("swap", (r, (sp.pi / 2 - angle) % (2 * sp.pi))),
            ("concept", (r, (angle + sp.pi) % (2 * sp.pi))),
        )
        pairs = choose_wrongs(value, pool, polar_number("rad"))
        if pairs is None:
            return None
        made = pick(value, pairs, polar_text("rad"), polar_number("rad"))
        return (u, r, angle, reference, value, pairs, made) if made else None

    u, r, angle, reference, value, pairs, made = retry(build)
    quarter = {True: {True: "الأول", False: "الرابع"}, False: {True: "الثاني", False: "الثالث"}}[u[0] > 0][
        u[1] > 0
    ]
    steps = (
        f"$r=\\sqrt{{{t(u[0] ** 2)}+{t(u[1] ** 2)}}}={t(r)}$",
        f"الزاوية المرجعية ${t(reference)}$، والعدد في الربع {quarter}، فـ $\\theta={t(angle)}$",
        f"${cx(u)}={polar(r, angle, 'rad')}$",
    )
    condition = r"0\le\theta<2\pi"
    return make(
        "7.3",
        f"اكتب العدد ${cx(u)}$ بالصورة القطبية، حيث ${condition}$.",
        made,
        steps,
        "A",
        check("complex", "identity", "polar", value, pairs, z=u, unit="rad", principal=True),
        mcq_stem=f"ما الصورة القطبية للعدد ${cx(u)}$، حيث ${condition}$؟",
    )


@unit7("7.3", example=1)
def polar_to_standard(rng: random.Random) -> Problem:
    """من القطبية إلى القياسية: $a=r\\cos\\theta$ و$b=r\\sin\\theta$ بالقيم المضبوطة للزوايا الخاصة."""

    def build() -> tuple | None:
        r, angle = rng.randint(2, 9), rng.choice(SPECIAL_DEGREES)
        value = cis(r, angle, "deg")
        pool = (
            ("swap", (value[1], value[0])),
            ("sign", zconj(value)),
            ("partial", cis(1, angle, "deg")),
            ("direction", (abs(value[0]), abs(value[1]))),
            ("concept", (-value[0], -value[1])),
        )
        pairs = choose_wrongs(value, pool)
        if pairs is None:
            return None
        made = pick(value, pairs, number_text)
        return (r, angle, value, pairs, made) if made else None

    r, angle, value, pairs, made = retry(build)
    shown = polar(r, angle, "deg")
    steps = (
        f"$a={r}\\cos {angle}^\\circ={t(value[0])}$ و$b={r}\\sin {angle}^\\circ={t(value[1])}$",
        f"فالعدد ${cx(value)}$",
    )
    return make(
        "7.3",
        f"اكتب العدد ${shown}$ بالصورة القياسية.",
        made,
        steps,
        "K",
        check("complex", "identity", "number", value, pairs, z=polar_given(r, angle), unit="deg"),
        mcq_stem=f"ما الصورة القياسية للعدد ${shown}$؟",
    )


def radian_angle(rng: random.Random, low: int = 1, high: int = 11) -> sp.Expr:
    return sp.pi * sp.Rational(rng.randint(low, high), 12)


@unit7("7.3", example=2)
def polar_product_radians(rng: random.Random) -> Problem:
    """الضرب بالصورة القطبية: نضرب المقياسين ونجمع السعتين."""

    def build() -> tuple | None:
        r1, r2 = rng.randint(2, 6), rng.randint(2, 6)
        a1, a2 = radian_angle(rng), radian_angle(rng)
        if a1 + a2 >= 2 * sp.pi or a1 == a2:
            return None
        value = (r1 * r2, a1 + a2)
        pairs = (
            ("formula", (r1 + r2, a1 + a2)),
            ("sign", (r1 * r2, a1 - a2)),
            ("direction", (r1 * r2, a2 - a1)),
        )
        made = pick(value, pairs, polar_text("rad"), polar_number("rad"))
        return (r1, r2, a1, a2, value, pairs, made) if made else None

    r1, r2, a1, a2, value, pairs, made = retry(build)
    z1, z2 = polar(r1, a1, "rad"), polar(r2, a2, "rad")
    steps = (
        f"نضرب المقياسين: ${r1}\\cdot {r2}={r1 * r2}$، ونجمع السعتين: ${t(a1)}+{t(a2)}={t(a1 + a2)}$",
        f"$z_1z_2={polar(*value, 'rad')}$",
    )
    return make(
        "7.3",
        f"إذا كان $z_1={z1}$ و$z_2={z2}$، فأوجد $z_1z_2$ بالصورة القطبية.",
        made,
        steps,
        "A",
        check(
            "complex",
            "mul",
            "polar",
            value,
            pairs,
            z1=polar_given(r1, a1),
            z2=polar_given(r2, a2),
            unit="rad",
        ),
    )


@unit7("7.3", example=2)
def polar_product_to_standard(rng: random.Random) -> Problem:
    """الضرب بالصورة القطبية ثم التحويل إلى القياسية مقرّبًا بالحاسبة."""

    def build() -> tuple | None:
        r1, r2 = rng.randint(2, 5), rng.randint(2, 5)
        a1 = sp.pi * sp.Rational(rng.randint(1, 9), rng.choice([5, 7, 9, 10]))
        a2 = sp.pi * sp.Rational(rng.randint(1, 9), rng.choice([5, 7, 9, 10]))
        if a1 + a2 >= 2 * sp.pi:
            return None
        value = cis(r1 * r2, a1 + a2, "rad")
        pairs = (
            ("formula", cis(r1 + r2, a1 + a2, "rad")),
            ("sign", cis(r1 * r2, a1 - a2, "rad")),
            ("swap", (value[1], value[0])),
        )
        made = pick(value, pairs, decimal_number, apart=0.01)
        return (r1, r2, a1, a2, value, pairs, made) if made else None

    r1, r2, a1, a2, value, pairs, made = retry(build)
    z1, z2 = polar(r1, a1, "rad"), polar(r2, a2, "rad")
    total = a1 + a2
    steps = (
        f"$z_1z_2={polar(r1 * r2, total, 'rad')}$",
        f"$={r1 * r2}\\cos {t(total)}+{r1 * r2}i\\,\\sin {t(total)}\\approx {decimal_number(value)[1:-1]}$",
    )
    return make(
        "7.3",
        f"إذا كان $z_1={z1}$ و$z_2={z2}$، فاكتب $z_1z_2$ بالصورة القياسية {HUNDREDTH}.",
        made,
        steps,
        "R",
        check(
            "complex",
            "mul",
            "number",
            value,
            pairs,
            digits=2,
            z1=polar_given(r1, a1),
            z2=polar_given(r2, a2),
            unit="rad",
        ),
        mcq_stem=f"إذا كان $z_1={z1}$ و$z_2={z2}$، فما $z_1z_2$ بالصورة القياسية {HUNDREDTH}؟",
    )


@unit7("7.3", example=3)
def standard_product_reduced(rng: random.Random) -> Problem:
    """ضرب عددين قياسيين بالصورة القطبية: ضرب المقياسين وجمع السعتين، واختزال السعة بطرح دورة كاملة، ثم القياسية."""

    def build() -> tuple | None:
        family = rng.choice([4, 6])
        (u, r1, a1), (v, r2, a2) = special_number(rng, family), special_number(rng, family)
        total = a1 + a2
        if total < 2 * sp.pi:
            return None
        value = cis(r1 * r2, total - 2 * sp.pi, "rad")
        pairs = (
            ("formula", cis(r1 + r2, total, "rad")),
            ("sign", cis(r1 * r2, a1 - a2, "rad")),
            ("concept", cis(r1 * r2, total - sp.pi, "rad")),
        )
        made = pick(value, pairs, number_text)
        return (u, v, r1, r2, a1, a2, value, pairs, made) if made else None

    u, v, r1, r2, a1, a2, value, pairs, made = retry(build)
    reduced = a1 + a2 - 2 * sp.pi
    steps = (
        f"$z_1={polar(r1, a1, 'rad')}$ و$z_2={polar(r2, a2, 'rad')}$",
        f"$z_1z_2={t(r1 * r2)}\\left(\\cos {t(a1 + a2)}+i\\,\\sin {t(a1 + a2)}\\right)$، ونطرح دورة كاملة: "
        f"${t(a1 + a2)}-2\\pi={t(reduced)}$",
        f"$z_1z_2={polar(r1 * r2, reduced, 'rad')}={cx(value)}$",
    )
    question = f"$z_1z_2$ بالصورة القياسية مستعملًا الصورة القطبية، حيث $z_1={cx(u)}$ و$z_2={cx(v)}$"
    return make(
        "7.3",
        f"اكتب {question}.",
        made,
        steps,
        "R",
        check("complex", "mul", "number", value, pairs, z1=u, z2=v),
        mcq_stem=f"ما $z_1z_2$ بالصورة القياسية، حيث $z_1={cx(u)}$ و$z_2={cx(v)}$؟",
    )


def degree_pair(rng: random.Random) -> tuple[int, int]:
    """سعتان بالدرجات (مضاعفات 5) والثانية أكبر، فسعة القسمة سالبة."""
    a1 = 5 * rng.randint(2, 40)
    a2 = a1 + 5 * rng.randint(2, 20)
    return a1, a2


@unit7("7.3", example=4)
def polar_quotient_degrees(rng: random.Random) -> Problem:
    """القسمة بالصورة القطبية: نقسم المقياسين ونطرح السعتين، فتنتج سعة سالبة حين تكبر سعة المقسوم عليه."""

    def build() -> tuple | None:
        r2 = rng.randint(2, 5)
        r1 = r2 * rng.randint(2, 4) if rng.random() < 0.6 else rng.randint(2, 15)
        a1, a2 = degree_pair(rng)
        if a2 >= 360:
            return None
        ratio = sp.Rational(r1, r2)
        value = (ratio, a1 - a2)
        pairs = (
            ("formula", (r1 * r2, a1 - a2)),
            ("direction", (ratio, a2 - a1)),
            ("sign", (ratio, a1 + a2)),
        )
        made = pick(value, pairs, polar_text("deg"), polar_number("deg"))
        return (r1, r2, a1, a2, value, pairs, made) if made else None

    r1, r2, a1, a2, value, pairs, made = retry(build)
    z1, z2 = polar(r1, a1, "deg"), polar(r2, a2, "deg")
    steps = (
        rf"نقسم المقياسين: $\frac{{{r1}}}{{{r2}}}={t(value[0])}$، ونطرح السعتين: ${a1}^\circ-{a2}^\circ={a1 - a2}^\circ$",
        rf"$\frac{{z_1}}{{z_2}}={polar(*value, 'deg')}$",
    )
    return make(
        "7.3",
        rf"إذا كان $z_1={z1}$ و$z_2={z2}$، فأوجد $\frac{{z_1}}{{z_2}}$ بالصورة القطبية.",
        made,
        steps,
        "A",
        check(
            "complex",
            "div",
            "polar",
            value,
            pairs,
            z1=polar_given(r1, a1),
            z2=polar_given(r2, a2),
            unit="deg",
        ),
    )


@unit7("7.3", example=4)
def polar_quotient_to_standard(rng: random.Random) -> Problem:
    """القسمة بالصورة القطبية بسعة سالبة، ثم الصورة القياسية مقرّبة بالحاسبة."""

    def build() -> tuple | None:
        r2 = rng.randint(2, 5)
        r1 = r2 * rng.randint(2, 4)
        a1, a2 = degree_pair(rng)
        if a2 >= 360:
            return None
        ratio = sp.Rational(r1, r2)
        value = cis(ratio, a1 - a2, "deg")
        pairs = (
            ("formula", cis(r1 * r2, a1 - a2, "deg")),
            ("sign", cis(ratio, a1 + a2, "deg")),
            ("direction", cis(ratio, a2 - a1, "deg")),
        )
        made = pick(value, pairs, decimal_number, apart=0.01)
        return (r1, r2, a1, a2, ratio, value, pairs, made) if made else None

    r1, r2, a1, a2, ratio, value, pairs, made = retry(build)
    z1, z2 = polar(r1, a1, "deg"), polar(r2, a2, "deg")
    steps = (
        rf"$\frac{{z_1}}{{z_2}}={polar(ratio, a1 - a2, 'deg')}$",
        f"$={t(ratio)}\\cos {angle_text(a1 - a2, 'deg')}+{t(ratio)}i\\,\\sin {angle_text(a1 - a2, 'deg')}"
        f"\\approx {decimal_number(value)[1:-1]}$",
    )
    return make(
        "7.3",
        rf"إذا كان $z_1={z1}$ و$z_2={z2}$، فاكتب $\frac{{z_1}}{{z_2}}$ بالصورة القياسية {HUNDREDTH}.",
        made,
        steps,
        "R",
        check(
            "complex",
            "div",
            "number",
            value,
            pairs,
            digits=2,
            z1=polar_given(r1, a1),
            z2=polar_given(r2, a2),
            unit="deg",
        ),
        mcq_stem=rf"إذا كان $z_1={z1}$ و$z_2={z2}$، فما $\frac{{z_1}}{{z_2}}$ بالصورة القياسية {HUNDREDTH}؟",
    )


# ---------------------------------------------------------------------------------------------------------------
# 7.4 نظرية ديموافر والجذور

ORDINAL = {
    2: "الثانية",
    3: "الثالثة",
    4: "الرابعة",
    5: "الخامسة",
    6: "السادسة",
    8: "الثامنة",
    12: "الثانية عشرة",
}
QUADRANTS = {1: "الأول", 2: "الثاني", 3: "الثالث", 4: "الرابع"}


def reduced(angle: Any) -> Any:
    """السعة بالدرجات في الدورة الأولى $[0^\\circ, 360^\\circ)$."""
    return sp.sympify(angle) % 360


def quadrant_of(angle: Any) -> int | None:
    """ربع السعة بالدرجات، أو None على محور."""
    angle = reduced(angle)
    if angle % 90 == 0:
        return None
    return int(angle // 90) + 1


def is_root(w: Z, n: int, base: Z) -> bool:
    return not _differ(as_complex(zpow(w, n)), as_complex(base))


# أعداد في الربع الأول بزاوية خاصة: (الجزآن لمعامل 1، المقياس، السعة بالدرجات)
FIRST_QUADRANT = (((1, 1), sp.sqrt(2), 45), ((sp.sqrt(3), 1), 2, 30), ((1, sp.sqrt(3)), 2, 60))


@unit7("7.4", example=1)
def de_moivre_power(rng: random.Random) -> Problem:
    """قوة عدد في الربع الأول بنظرية ديموافر: المقياس والسعة، ثم رفع المقياس وضرب السعة، ثم الصورة القياسية."""

    def build() -> tuple | None:
        (a, b), r1, angle = rng.choice(FIRST_QUADRANT)
        k, n = rng.randint(1, 2), rng.randint(3, 8)
        u, r = z(k * a, k * b), k * r1
        if sp.sympify(r) ** n > 5000:
            return None
        value = zpow(u, n)
        pairs = (
            ("partial", cis(r, n * angle, "deg")),
            ("formula", cis(sp.sympify(r) ** n, angle, "deg")),
            ("swap", (value[1], value[0])),
        )
        made = pick(value, pairs, number_text)
        return (u, r, angle, n, value, pairs, made) if made else None

    u, r, angle, n, value, pairs, made = retry(build)
    power = sp.radsimp(sp.sympify(r) ** n)
    steps = (
        f"$r={t(r)}$ و$\\theta={angle}^\\circ$ (الربع الأول)",
        f"${zp(u)}^{{{n}}}={t(power)}\\left(\\cos {n * angle}^\\circ+i\\,\\sin {n * angle}^\\circ\\right)$",
        f"$={cx(value)}$",
    )
    stem, mcq = standard_question(f"{zp(u)}^{{{n}}}")
    return make(
        "7.4",
        stem,
        made,
        steps,
        "A",
        check("complex", "power", "number", value, pairs, z=u, n=n),
        mcq_stem=mcq,
    )


@unit7("7.4", example=1)
def polar_power(rng: random.Random) -> Problem:
    """نظرية ديموافر: $\\left[r\\left(\\cos\\theta+i\\,\\sin\\theta\\right)\\right]^n=r^n\\left(\\cos n\\theta+i\\,\\sin n\\theta\\right)$،
    والسعة في الدورة الأولى."""

    def build() -> tuple | None:
        r, n, angle = rng.randint(2, 3), rng.randint(2, 6), 5 * rng.randint(1, 35)
        if r**n > 300:
            return None
        value = (r**n, reduced(n * angle))
        pairs = (
            ("partial", (r, reduced(n * angle))),
            ("formula", (r * n, reduced(n * angle))),
            ("concept", (r**n, angle)),
        )
        made = pick(value, pairs, polar_text("deg"), polar_number("deg"))
        return (r, n, angle, value, pairs, made) if made else None

    r, n, angle, value, pairs, made = retry(build)
    base = rf"\left[{polar(r, angle, 'deg')}\right]^{{{n}}}"
    full = n * angle
    turn = f"، ونطرح دورات كاملة: ${full}^\\circ\\to {value[1]}^\\circ$" if full >= 360 else ""
    steps = (
        f"$r^n={r}^{{{n}}}={r**n}$ و$n\\theta={n}\\cdot {angle}^\\circ={full}^\\circ${turn}",
        f"${base}={polar(*value, 'deg')}$",
    )
    return make(
        "7.4",
        f"أوجد ${base}$ بالصورة القطبية، حيث $0^\\circ\\le\\theta<360^\\circ$.",
        made,
        steps,
        "K",
        check(
            "complex",
            "power",
            "polar",
            value,
            pairs,
            z=polar_given(r, angle),
            n=n,
            unit="deg",
            principal=True,
        ),
    )


# أعداد مقياسها 1 في الربع الثاني: السعة بالدرجات
SECOND_QUADRANT = (120, 135, 150)


@unit7("7.4", example=2)
def unit_circle_high_power(rng: random.Random) -> Problem:
    """قوة عالية لعدد مقياسه 1 في الربع الثاني: السعة من الزاوية المرجعية، ثم ضربها في الأس واختزالها بدورات كاملة."""

    def build() -> tuple | None:
        angle, n = rng.choice(SECOND_QUADRANT), rng.randint(10, 40)
        u = cis(1, angle, "deg")
        final = reduced(n * angle)
        value = cis(1, final, "deg")
        pool = (
            ("direction", cis(1, n * (180 - angle), "deg")),
            ("sign", zconj(value)),
            ("concept", cis(1, final + 180, "deg")),
            ("partial", u),
            ("swap", (value[1], value[0])),
        )
        pairs = choose_wrongs(value, pool)
        if pairs is None:
            return None
        made = pick(value, pairs, number_text)
        return (u, angle, n, final, value, pairs, made) if made else None

    u, angle, n, final, value, pairs, made = retry(build)
    steps = (
        f"$|z|=1$، والزاوية المرجعية ${180 - angle}^\\circ$ في الربع الثاني، فـ $\\theta={angle}^\\circ$",
        f"$z^{{{n}}}=\\cos {n * angle}^\\circ+i\\,\\sin {n * angle}^\\circ$، ونطرح دورات كاملة: "
        f"${n * angle}^\\circ-{n * angle - final}^\\circ={final}^\\circ$",
        f"$z^{{{n}}}={cx(value)}$",
    )
    stem, mcq = standard_question(f"{zp(u)}^{{{n}}}")
    return make(
        "7.4",
        stem,
        made,
        steps,
        "R",
        check("complex", "power", "number", value, pairs, z=u, n=n),
        mcq_stem=mcq,
    )


@unit7("7.4", example=3)
def polar_root_between(rng: random.Random) -> Problem:
    """جذور عدد قطبي: المقياس $\\sqrt[n]{r}$ والسعات $\\frac{\\theta+360^\\circ k}{n}$، ثم الجذر الذي تقع سعته بين زاويتين."""

    def build() -> tuple | None:
        n = rng.randint(3, 6)
        rho = rng.randint(1, 3 if n <= 4 else 2)
        alpha = 5 * rng.randint(1, 72 // n - 1)
        angles = [alpha + sp.Rational(360 * k, n) for k in range(n)]
        if any(a % 90 == 0 for a in angles):
            return None
        quarter = rng.randint(1, 4)
        inside = [a for a in angles if quadrant_of(a) == quarter]
        outside = [a for a in angles if quadrant_of(a) != quarter]
        if len(inside) != 1 or not outside:
            return None
        target, other = inside[0], rng.choice(outside)
        value = (rho, target)
        pairs = (
            ("concept", (rho, other)),
            ("partial", (rho**n, target)),
            ("formula", (rho, reduced(n * alpha + target - alpha))),
        )
        made = pick(value, pairs, polar_text("deg"), polar_number("deg"))
        return (n, rho, alpha, angles, quarter, value, pairs, made) if made else None

    n, rho, alpha, angles, quarter, value, pairs, made = retry(build)
    big, phi = rho**n, n * alpha
    low, high = 90 * (quarter - 1), 90 * quarter
    shown = polar(big, phi, "deg")
    listed = "، ".join(f"{t(a)}^\\circ" for a in angles)
    steps = (
        f"مقياس كل جذر $\\sqrt[{n}]{{{big}}}={rho}$، والسعات $\\frac{{{phi}^\\circ+360^\\circ k}}{{{n}}}$: ${listed}$",
        f"السعة الواقعة بين ${low}^\\circ$ و${high}^\\circ$ هي ${t(value[1])}^\\circ$، فالجذر ${polar(*value, 'deg')}$",
    )
    return make(
        "7.4",
        f"أوجد الجذر من الرتبة {ORDINAL[n]} للعدد ${shown}$ الذي سعته بين ${low}^\\circ$ و${high}^\\circ$.",
        made,
        steps,
        "A",
        check(
            "complex",
            "root",
            "polar",
            value,
            pairs,
            z=polar_given(big, phi),
            n=n,
            unit="deg",
            between=[low, high],
        ),
    )


# مقياس الجذر لكل رتبة (من 2: المقياس 1 يجعل مشتتّ «قوة المقياس» هو الجواب نفسه)
NEGATIVE_ROOTS = {3: (2, 3, 4, 5, 6, 7), 4: (2, 3, 4), 6: (2, 3)}


def single_root_quadrants(angles: list[Any]) -> list[tuple[int, Any]]:
    """(الربع، السعة) لكل ربع فيه سعة واحدة من angles، فيكون الجذر المطلوب فيه واحدًا."""
    found = [(q, [a for a in angles if quadrant_of(a) == q]) for q in QUADRANTS]
    return [(q, inside[0]) for q, inside in found if len(inside) == 1]


# (الرتبة، المقياس، الربع، السعة) لكل سؤال ممكن، يُختار منها بالتساوي فتتوزع البذور على الأسئلة كلها
NEGATIVE_CASES = tuple(
    (n, rho, q, a)
    for n, moduli in NEGATIVE_ROOTS.items()
    for rho in moduli
    for q, a in single_root_quadrants([sp.Rational(180 + 360 * k, n) for k in range(n)])
)


@unit7("7.4", example=4)
def negative_real_root(rng: random.Random) -> Problem:
    """جذور عدد حقيقي سالب: الصورة القطبية $r\\left(\\cos 180^\\circ+i\\,\\sin 180^\\circ\\right)$ وقاعدة الجذور، ثم الجذر
    الواقع في ربع معلوم بالصورة القياسية."""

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
        return (n, rho, angles, quarter, value, pairs, made) if made else None

    n, rho, angles, quarter, value, pairs, made = retry(build)
    big = rho**n
    listed = "، ".join(f"{t(a)}^\\circ" for a in angles)
    steps = (
        f"$-{big}={big}\\left(\\cos 180^\\circ+i\\,\\sin 180^\\circ\\right)$",
        f"مقياس كل جذر $\\sqrt[{n}]{{{big}}}={rho}$، والسعات $\\frac{{180^\\circ+360^\\circ k}}{{{n}}}$: ${listed}$",
        f"الجذر الواقع في الربع {QUADRANTS[quarter]}: ${cx(value)}$",
    )
    return make(
        "7.4",
        f"أوجد الجذر من الرتبة {ORDINAL[n]} للعدد $-{big}$ الواقع في الربع {QUADRANTS[quarter]}، بالصورة القياسية.",
        made,
        steps,
        "A",
        check("complex", "root", "number", value, pairs, z=z(-big), n=n, quadrant=quarter),
    )


def unity_angles(n: int) -> list[Any]:
    """سعات الجذور من الرتبة n للعدد 1 بالدرجات: $\\frac{360^\\circ k}{n}$."""
    return [sp.Rational(360 * k, n) for k in range(n)]


# أسئلة جذور الواحد الممكنة بصيغها الثلاث: أي جذر (any)، والجذر الوحيد في ربع (quadrant)، ومرافق جذر معطى ليس على
# محور (conjugate)؛ لكل رتبة وموضع نص مختلف. تُختار الصيغة بالتساوي ثم حالتها، فلا تطغى المرافقة (أكثر الحالات عددًا)
# على إيجاد الجذر نفسه
UNITY_CASES = {
    "any": tuple((n, None) for n in (3, 4, 6, 8, 12)),
    "quadrant": tuple((n, case) for n in (3, 4, 6, 8, 12) for case in single_root_quadrants(unity_angles(n))),
    "conjugate": tuple((n, a) for n in (3, 4, 6, 8, 12) for a in unity_angles(n) if a % 90 != 0),
}


def number_quadrant(w: Z) -> int | None:
    """ربع العدد من إشارتي جزأيه، أو None على محور."""
    signs = (sp.sign(w[0]), sp.sign(w[1]))
    return {(1, 1): 1, (-1, 1): 2, (-1, -1): 3, (1, -1): 4}.get(signs)


@unit7("7.4", example=5)
def root_of_unity_choice(rng: random.Random) -> Problem:
    """جذور الواحد: $\\cos\\frac{360^\\circ k}{n}+i\\,\\sin\\frac{360^\\circ k}{n}$ على دائرة الوحدة، وكل جذر يقابله
    مرافقه. يُسأل عن أي جذر، أو الجذر الواقع في ربع معلوم، أو الجذر المرافق لجذر معطى؛ والبديل الذي يحقق السؤال يُرفض."""

    def build() -> tuple | None:
        mode = rng.choice(list(UNITY_CASES))
        n, case = rng.choice(UNITY_CASES[mode])
        given, quarter = None, None
        if mode == "any":
            angle = rng.choice(unity_angles(n)[1:])
        elif mode == "quadrant":
            quarter, angle = case
        else:
            given = cis(1, case, "deg")
            angle = reduced(-case)
        value = cis(1, angle, "deg")
        # نقاط أخرى على دائرة الوحدة بزوايا خاصة ليست جذورًا، أقربها إلى الجواب أولًا
        near = sorted(
            (b for b in (*SPECIAL_DEGREES, 90, 180, 270) if not is_root(cis(1, b, "deg"), n, z(1))),
            key=lambda b: min(abs(b - angle), 360 - abs(b - angle)),
        )
        if mode == "conjugate":
            pool = (
                ("concept", given),
                ("sign", (-given[0], given[1])),
                ("direction", (-given[0], -given[1])),
                ("swap", (given[1], given[0])),
            )
        else:
            others = [
                cis(1, b, "deg") for b in unity_angles(n) if number_quadrant(cis(1, b, "deg")) != quarter
            ]
            pool = (
                *((("concept", rng.choice(others)),) if mode == "quadrant" else ()),
                ("partial", cis(2, angle, "deg")),
                ("swap", (value[1], value[0])),
                *(("nearby", cis(1, b, "deg")) for b in near),
            )

        def satisfies(w: Z) -> bool:
            if not is_root(w, n, z(1)):
                return False
            if mode == "quadrant":
                return number_quadrant(w) == quarter
            if mode == "conjugate":
                return not _differ(as_complex(w), as_complex(zconj(given)))
            return True

        pairs = choose_wrongs(value, tuple((kind, w) for kind, w in pool if not satisfies(w)))
        if pairs is None:
            return None
        made = pick(value, pairs, number_text)
        return (mode, n, given, quarter, angle, value, pairs, made) if made else None

    mode, n, given, quarter, angle, value, pairs, made = retry(build)
    found = f"$\\cos {t(angle)}^\\circ+i\\,\\sin {t(angle)}^\\circ={cx(value)}$"
    root = f"من الرتبة {ORDINAL[n]} للعدد $1$"
    position: dict[str, Any] = {}
    if mode == "quadrant":
        stem = f"أي مما يأتي جذر {root} يقع في الربع {QUADRANTS[quarter]}؟"
        last = f"السعة الواقعة في الربع {QUADRANTS[quarter]} هي ${t(angle)}^\\circ$، فالجذر {found}"
        position = {"quadrant": quarter}
    elif mode == "conjugate":
        stem = f"أي مما يأتي الجذر {root} المرافق للجذر ${cx(given)}$؟"
        last = f"مرافق الجذر الذي سعته ${t(reduced(-angle))}^\\circ$ جذر سعته ${t(angle)}^\\circ$: {found}"
        position = {"conjugate_of": given}
    else:
        stem = f"أي مما يأتي أحد الجذور {root}؟"
        last = f"منها {found}، وكل جذر يقابله مرافقه"
    steps = (
        f"$1=\\cos 0^\\circ+i\\,\\sin 0^\\circ$، فجذوره من الرتبة {ORDINAL[n]} سعاتها "
        f"$\\frac{{360^\\circ k}}{{{n}}}$ ومقياسها $1$",
        last,
    )
    return make(
        "7.4",
        stem,
        made,
        steps,
        "K",
        check("complex", "root", "number", value, pairs, z=z(1), n=n, **position),
        essay_ok=False,
    )


@unit7("7.4", example=5)
def unity_root_standard_form(rng: random.Random) -> Problem:
    """جذر من جذور الواحد بالصورة القياسية مقاليًا: الجذر الوحيد في ربع معلوم (K)، أو المرافق لجذر معطى (A)؛
    وللأولى بدائل جذور الربع الآخر وللثانية بدائل مرافقة خاطئة، ومنها ما يحقق السؤال يُرفض."""

    def build() -> tuple | None:
        mode = rng.choice(["quadrant", "conjugate"])
        n, case = rng.choice(UNITY_CASES[mode])
        given, quarter = None, None
        if mode == "quadrant":
            quarter, angle = case
        else:
            given = cis(1, case, "deg")
            angle = reduced(-case)
        value = cis(1, angle, "deg")
        if mode == "conjugate":
            pool = (
                ("concept", given),
                ("sign", (-given[0], given[1])),
                ("direction", (-given[0], -given[1])),
                ("swap", (given[1], given[0])),
            )
        else:
            others = [
                cis(1, b, "deg") for b in unity_angles(n) if number_quadrant(cis(1, b, "deg")) != quarter
            ]
            pool = (
                ("concept", rng.choice(others)),
                ("partial", cis(2, angle, "deg")),
                ("swap", (value[1], value[0])),
            )

        def satisfies(w: Z) -> bool:
            if not is_root(w, n, z(1)):
                return False
            if mode == "quadrant":
                return number_quadrant(w) == quarter
            return not _differ(as_complex(w), as_complex(zconj(given)))

        pairs = choose_wrongs(value, tuple((kind, w) for kind, w in pool if not satisfies(w)))
        if pairs is None:
            return None
        made = pick(value, pairs, number_text)
        return (mode, n, given, quarter, angle, value, pairs, made) if made else None

    mode, n, given, quarter, angle, value, pairs, made = retry(build)
    found = f"$\\cos {t(angle)}^\\circ+i\\,\\sin {t(angle)}^\\circ={cx(value)}$"
    root = f"من الرتبة {ORDINAL[n]} للعدد $1$"
    if mode == "quadrant":
        stem = f"أوجد الجذر {root} الواقع في الربع {QUADRANTS[quarter]}، بالصورة القياسية."
        last = f"السعة الواقعة في الربع {QUADRANTS[quarter]} هي ${t(angle)}^\\circ$، فالجذر {found}"
        position, level = {"quadrant": quarter}, "K"
    else:
        stem = f"أوجد الجذر {root} المرافق للجذر ${cx(given)}$، بالصورة القياسية."
        last = f"مرافق الجذر الذي سعته ${t(reduced(-angle))}^\\circ$ جذر سعته ${t(angle)}^\\circ$: {found}"
        position, level = {"conjugate_of": given}, "A"
    steps = (
        f"$1=\\cos 0^\\circ+i\\,\\sin 0^\\circ$، فجذوره من الرتبة {ORDINAL[n]} سعاتها "
        f"$\\frac{{360^\\circ k}}{{{n}}}$ ومقياسها $1$",
        last,
    )
    return make(
        "7.4",
        stem,
        made,
        steps,
        level,
        check("complex", "root", "number", value, pairs, z=z(1), n=n, **position),
    )
