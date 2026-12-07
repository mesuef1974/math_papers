"""صيغ الوحدة 5 من الثاني عشر العلمي، الفصل الثاني: التكامل المحدد وتطبيقاته (المساحة والحجم والتراكم والمعادلات
التفاضلية).

البناء كما في integration_problems.py: المعاملات تُختار أولًا بأعداد نظيفة ثم يُبنى منها السؤال. الحقل check يحمل معطيات
السؤال تعابير وأعدادًا (الدالة والحدّين والجواب وقيم المشتتات)، فيحسب اختبار مستقل الجواب من المعطيات نفسها: التكامل
بالتربيع العددي مقسَّمًا عند أصفار يجدها بنفسه، والحل بتعويضه في المعادلة التفاضلية؛ وكل مشتتّ يخالف ما حسبه.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from itertools import combinations, pairwise
from typing import Any

import sympy as sp

from apps.curriculum.courses import GRADE12_S2_SLUG

from .generators import Problem, nz, tagged_wrongs, variant, x, y
from .integration_problems import coef, differ, ln_abs, named, retry, t, tx

unit5 = partial(variant, course=GRADE12_S2_SLUG)
Pairs = tuple[tuple[str, Any], ...]
Made = tuple[str, tuple[str, ...], tuple[str, ...]]
GRAVITY = sp.Rational(49, 5)  # تسارع الجاذبية 9.8 م/ث²


# ---------------------------------------------------------------------------------------------------------------
# العرض


def tv(value: Any) -> str:
    """قيمة عددية بحدّها غير النسبي أولًا ($6e^{2}+10$ لا $10+6e^{2}$)، إلا أن يكون سالبًا والثابت موجبًا
    ($80-\\ln 3$ لا $-\\ln 3+80$)."""
    value = sp.sympify(value)
    if isinstance(value, sp.Add) and value.is_number:
        const = sum((term for term in value.args if term.is_Rational), sp.Integer(0))
        rest = value - const
        if const != 0 and rest != 0:
            text = tx(rest)
            if const > 0 and text.startswith("-"):
                return f"{tx(const)}{text}"
            return f"{text}{'+' if const > 0 else '-'}{tx(abs(const))}"
    return tx(value)


def num(value: Any) -> str:
    return f"${tv(value)}$"


def approx(value: Any) -> str:
    """قيمة دقيقة وتقريبها لمنزلتين: $2\\ln 3+\\frac{38}{3}\\approx 14.86$؛ والعدد النسبي بلا تقريب."""
    value = sp.sympify(value)
    return num(value) if value.is_Rational else rf"${tv(value)}\approx {float(value):.2f}$"


def dec(value: Any) -> str:
    """عدد نسبي منتهي الكسر العشري بصورته العشرية: $14.7$ لا $\\frac{147}{10}$."""
    text = f"{float(sp.Rational(value)):.6f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def paren(value: Any) -> str:
    """قيمة تُعوَّض بعد إشارة: السالبة والمجموع بين قوسين."""
    value = sp.sympify(value)
    return rf"\left({tv(value)}\right)" if isinstance(value, sp.Add) or value < 0 else tv(value)


def signed(k: int) -> str:
    """معامل حدٍّ لاحق: «+»، «-»، «+3»، «-2» (الواحد لا يُكتب)."""
    return {1: "+", -1: "-"}.get(k, f"{k:+d}")


def plus(value: Any) -> str:
    """قيمة تُجمع بعد أخرى: «+5» أو «-\\frac{2}{3}»، والمجموع الموجب الذي يبدأ بسالب بين قوسين."""
    value = sp.sympify(value)
    if value < 0:
        return f"-{paren(-value) if isinstance(value, sp.Add) else tv(-value)}"
    text = tv(value)
    return f"+{paren(value) if text.startswith('-') else text}"


def definite(integrand: Any, a: Any, b: Any, var: str = "x") -> str:
    body = tx(integrand)
    if isinstance(integrand, sp.Add):
        body = rf"\left({body}\right)"
    return rf"\int_{{{tx(a)}}}^{{{tx(b)}}} {body}\,d{var}"


def bracket(prim: Any, a: Any, b: Any) -> str:
    return rf"\left[{tx(prim)}\right]_{{{tx(a)}}}^{{{tx(b)}}}"


def trig(name: str, k: int, m: int, var: str = "x") -> str:
    """$3\\cos 2x$ لا $3\\cos{\\left(2x\\right)}$."""
    return rf"{coef(k)}\{name} {'' if m == 1 else m}{var}"


def power(name: str, n: int) -> str:
    """$u^{2}$، والأس واحد لا يُكتب."""
    return name if n == 1 else f"{name}^{{{n}}}"


def years(n: int) -> str:
    return {1: "سنة", 2: "سنتين"}.get(n, f"${n}$ {'سنوات' if n <= 10 else 'سنة'}")


# ---------------------------------------------------------------------------------------------------------------
# البدائل والمسألة


def apart(values: list[Any]) -> bool:
    """قيم عددية متباعدة مثنى مثنى، فلا يقع مشتتّ على الجواب بصورة أخرى للعدد نفسه."""
    numbers = [complex(sp.N(v, 30)) for v in values]
    return all(abs(a - b) > 1e-6 for a, b in combinations(numbers, 2))


def choices(value: Any, pairs: Pairs, shown: Callable[[Any], str] = num) -> Made | None:
    """(الجواب، المشتتات، أنواعها) بنص العرض؛ None إن تساوت قيمتان أو نصّان، فيعيد retry البناء."""
    values = [value, *(v for _, v in pairs)]
    exprs = [sp.sympify(v) for v in values]
    if all(e.is_number for e in exprs):
        if not apart(exprs):
            return None
    elif not differ(*exprs):
        return None
    texts = [shown(v) for v in values]
    if len(set(texts)) != len(texts):
        return None
    wrong, kinds = tagged_wrongs(
        texts[0], *[(kind, text) for (kind, _), text in zip(pairs, texts[1:], strict=True)]
    )
    return texts[0], wrong, kinds


def wrong_values(pairs: Pairs) -> list[Any]:
    return [v for _, v in pairs]


def make(
    lesson: str, stem: str, made: Made, steps: tuple[str, ...], level: str, check: dict[str, Any]
) -> Problem:
    answer, wrong, kinds = made
    return Problem(lesson, stem, answer, wrong, steps, level, check, wrong_kinds=kinds)


def definite_check(
    f: sp.Expr | None, a: Any, b: Any, value: Any, pairs: Pairs, **extra: Any
) -> dict[str, Any]:
    return {
        "type": "definite",
        "f": f,
        "a": a,
        "b": b,
        "value": value,
        "wrongs": wrong_values(pairs),
        **extra,
    }


# ---------------------------------------------------------------------------------------------------------------
# 5.1 التكامل المحدد


@unit5("5.1", example=1)
def definite_power(rng: random.Random) -> Problem:
    """النظرية الأساسية: الدالة الأصلية عند الحد الأعلى ناقص قيمتها عند الأدنى، بلا ثابت تكامل."""

    def build() -> tuple | None:
        n, q, c = rng.choice([1, 2, 3]), nz(rng, -3, 3), rng.randint(-5, 5)
        a = rng.randint(-2, 1)
        b = rng.randint(a + 1, 3)
        f = (n + 1) * q * x**n + c
        prim = q * x ** (n + 1) + c * x
        at_a, at_b = prim.subs(x, a), prim.subs(x, b)
        value = at_b - at_a
        pairs = (("sign", -value), ("concept", f.subs(x, b) - f.subs(x, a)), ("partial", at_b))
        made = choices(value, pairs)
        return (f, prim, a, b, at_a, at_b, value, pairs, made) if made else None

    f, prim, a, b, at_a, at_b, value, pairs, made = retry(build)
    steps = (
        f"دالة أصلية: $F(x)={tx(prim)}$، ولا حاجة إلى ثابت التكامل",
        f"${definite(f, a, b)}=F({b})-F({a})={tx(at_b)}-{paren(at_a)}={tx(value)}$",
    )
    return make(
        "5.1", f"أوجد ${definite(f, a, b)}$.", made, steps, "K", definite_check(f, a, b, value, pairs)
    )


ANGLES = (0, sp.pi / 6, sp.pi / 4, sp.pi / 3, sp.pi / 2, 2 * sp.pi / 3, 3 * sp.pi / 4, 5 * sp.pi / 6, sp.pi)


@unit5("5.1", example=1)
def definite_sine(rng: random.Random) -> Problem:
    """تكامل الجيب على فترة من زوايا معروفة: $\\int_a^b \\sin x\\,dx=\\cos a-\\cos b$."""

    def build() -> tuple | None:
        low, high = sorted(rng.sample(range(len(ANGLES)), 2))
        a, b, k = ANGLES[low], ANGLES[high], nz(rng, -4, 4)
        value = k * (sp.cos(a) - sp.cos(b))
        pairs = (("sign", -value), ("formula", k * (sp.sin(b) - sp.sin(a))), ("partial", -k * sp.cos(b)))
        made = choices(value, pairs)
        return (a, b, k, value, pairs, made) if made else None

    a, b, k, value, pairs, made = retry(build)
    asked = definite(trig("sin", k, 1), a, b)
    steps = (
        r"$\int \sin x\,dx=-\cos x+C$",
        rf"${asked}=\left[{trig('cos', -k, 1)}\right]_{{{tx(a)}}}^{{{tx(b)}}}={tv(value)}$",
    )
    check = definite_check(k * sp.sin(x), a, b, value, pairs)
    return make("5.1", f"أوجد ${asked}$.", made, steps, "K", check)


UNKNOWN = "لا يمكن تحديده من المعطيات"


@unit5("5.1", example=2)
def definite_integral_properties(rng: random.Random) -> Problem:
    """خصائص التكامل المحدد من قيم معلومة: عكس الحدين، وجمع فترتين متجاورتين، والخطية؛ وما لا تحدده المعطيات."""

    def build() -> tuple | None:
        a, b, c = sorted(rng.sample(range(-3, 9), 3))
        p, q, r = nz(rng, -9, 9), nz(rng, -9, 9), nz(rng, -9, 9)
        asked = rng.choice(["reverse", "linear", "unknown"])
        if asked == "reverse":
            target, value = ((1, "f", c, a),), -(p + q)
            shown = rf"\int_{{{c}}}^{{{a}}} f(x)\,dx"
            pairs: Pairs = (("sign", p + q), ("formula", q - p), ("partial", -q))
        elif asked == "linear":
            al, be = nz(rng, -3, 3), nz(rng, -3, 3)
            target, value = ((al, "f", a, b), (be, "g", a, b)), al * p + be * r
            shown = rf"\int_{{{a}}}^{{{b}}} \left({coef(al)}f(x){signed(be)}g(x)\right)\,dx"
            pairs = (("sign", al * p - be * r), ("coefficient", p + r), ("partial", al * p))
        else:
            target, value = ((1, "g", a, c),), None
            shown = rf"\int_{{{a}}}^{{{c}}} g(x)\,dx"
            pairs = (("partial", r), ("swap", r + q), ("concept", p + q))
        if value is None:
            texts = [num(v) for _, v in pairs]
            if len(set(texts)) < 3:
                return None
            made = (UNKNOWN, *tagged_wrongs(UNKNOWN, *[(kind, num(v)) for kind, v in pairs]))
        else:
            made = choices(value, pairs)
        return (a, b, c, p, q, r, asked, target, value, shown, pairs, made) if made else None

    a, b, c, p, q, r, asked, target, value, shown, pairs, made = retry(build)
    facts = (("f", a, b, p), ("f", b, c, q), ("g", a, b, r))
    given = " و".join(rf"$\int_{{{lo}}}^{{{hi}}} {name}(x)\,dx={v}$" for name, lo, hi, v in facts)
    if asked == "reverse":
        steps = (
            rf"$\int_{{{a}}}^{{{c}}} f(x)\,dx=\int_{{{a}}}^{{{b}}} f(x)\,dx+\int_{{{b}}}^{{{c}}} f(x)\,dx={p}{q:+d}={p + q}$",
            f"عكس الحدين يغيّر الإشارة: ${shown}={value}$",
        )
    elif asked == "linear":
        (al, *_), (be, *_) = target
        steps = (
            rf"بالخطية: ${shown}={coef(al)}\int_{{{a}}}^{{{b}}} f(x)\,dx{signed(be)}\int_{{{a}}}^{{{b}}} g(x)\,dx$",
            rf"$={al}\cdot{paren(p)}{'+' if be > 0 else '-'}{abs(be)}\cdot{paren(r)}={value}$",
        )
    else:
        steps = (
            rf"المعطى عن $g$ تكاملها على $[{a},{b}]$ وحدها، ولا شيء عنها على $[{b},{c}]$",
            f"فقيمة ${shown}$ لا تحددها المعطيات",
        )
    check = {"type": "integral_properties", "facts": facts, "target": target, "value": value}
    return make(
        "5.1", f"إذا كان {given} فأوجد ${shown}$.", made, steps, "A", {**check, "wrongs": wrong_values(pairs)}
    )


@unit5("5.1", example=3)
def piecewise_definite(rng: random.Random) -> Problem:
    """دالة بقاعدتين على فترة تحوي نقطة تغيّر القاعدة: يُجزّأ التكامل عندها بخاصية الإضافة."""

    def build() -> tuple | None:
        c = rng.randint(-1, 2)
        a, b = rng.randint(c - 3, c - 1), rng.randint(c + 1, c + 3)
        f1 = nz(rng, -2, 3) * x**2 + rng.randint(-4, 4)
        f2 = nz(rng, -4, 4) * x + rng.randint(-5, 5)
        left, right = sp.integrate(f1, (x, a, c)), sp.integrate(f2, (x, c, b))
        value = left + right
        pairs = (
            ("partial", sp.integrate(f1, (x, a, b))),
            ("partial", sp.integrate(f2, (x, a, b))),
            ("swap", sp.integrate(f2, (x, a, c)) + sp.integrate(f1, (x, c, b))),
        )
        made = choices(value, pairs)
        return (c, a, b, f1, f2, left, right, value, pairs, made) if made else None

    c, a, b, f1, f2, left, right, value, pairs, made = retry(build)
    asked = definite("f(x)", a, b)
    steps = (
        f"نجزّئ عند $x={c}$: ${asked}={definite(f1, a, c)}+{definite(f2, c, b)}$",
        f"$={tv(left)}{plus(right)}={tv(value)}$",
    )
    stem = f"إذا كانت $f(x)={tx(f1)}$ عندما $x<{c}$، و$f(x)={tx(f2)}$ عندما $x\\ge {c}$ فأوجد ${asked}$."
    check = definite_check(None, a, b, value, pairs, rules=((f1, None, c), (f2, c, None)))
    return make("5.1", stem, made, steps, "A", check)


@unit5("5.1", example=4)
def polynomial_and_reciprocal(rng: random.Random) -> Problem:
    """كثيرة حدود ومقلوب: التكامل يتوزع على الحدود، والمقلوب لوغاريتم طبيعي، ثم يُقرَّب الناتج."""

    def build() -> tuple | None:
        b = rng.choice([2, 3, 4, 5])
        prim_poly = nz(rng, -3, 3) * x**3 + rng.randint(-4, 4) * x**2 + rng.randint(-3, 3) * x
        k = nz(rng, -6, 6)
        f = sp.diff(prim_poly, x) + k / x
        base = prim_poly.subs(x, b) - prim_poly.subs(x, 1)
        value = base + k * sp.log(b)
        pairs = (
            ("partial", base),
            ("sign", base - k * sp.log(b)),
            ("partial", prim_poly.subs(x, b) + k * sp.log(b)),
        )
        made = choices(value, pairs, approx)
        return (b, prim_poly, k, f, value, pairs, made) if made else None

    b, prim_poly, k, f, value, pairs, made = retry(build)
    steps = (
        f"دالة أصلية: $F(x)={tx(prim_poly + k * ln_abs(x))}$",
        rf"${definite(f, 1, b)}=F({b})-F(1)={tv(value)}\approx {float(value):.2f}$",
    )
    return make(
        "5.1", f"أوجد ${definite(f, 1, b)}$.", made, steps, "A", definite_check(f, 1, b, value, pairs)
    )


@unit5("5.1", example=5)
def definite_by_substitution(rng: random.Random) -> Problem:
    """التعويض في التكامل المحدد: الحدّان يتغيران إلى قيم المتغير الجديد، أو يُعاد إلى المتغير الأصلي."""

    def build() -> tuple | None:
        n, c, q = rng.choice([1, 2]), rng.randint(1, 4), nz(rng, -3, 3)
        a, b = rng.choice([(0, 1), (0, 2), (1, 2), (-1, 2), (-2, 1)])
        lo, hi = a**2 + c, b**2 + c
        value = q * (sp.Integer(hi) ** (n + 1) - lo ** (n + 1))
        pairs = (
            ("partial", q * (sp.Integer(b) ** (n + 1) - a ** (n + 1))),
            ("coefficient", 2 * value),
            ("sign", -value),
        )
        made = choices(value, pairs)
        return (n, c, q, a, b, lo, hi, value, pairs, made) if made else None

    n, c, q, a, b, lo, hi, value, pairs, made = retry(build)
    integrand = 2 * (n + 1) * q * x * (x**2 + c) ** n
    steps = (
        rf"$u=x^{{2}}+{c}$ و$du=2x\,dx$، وحدّا $u$: ${lo}$ و${hi}$",
        rf"${definite(integrand, a, b)}=\int_{{{lo}}}^{{{hi}}} {coef((n + 1) * q)}{power('u', n)}\,du"
        rf"=\left[{coef(q)}u^{{{n + 1}}}\right]_{{{lo}}}^{{{hi}}}={tv(value)}$",
    )
    check = definite_check(integrand, a, b, value, pairs)
    return make("5.1", f"أوجد ${definite(integrand, a, b)}$.", made, steps, "A", check)


@dataclass(frozen=True)
class Parts:
    """حاصل ضرب يُكامل بالأجزاء على $[a,b]$: $u$ و$v$ تعبيران، ونصوص السؤال والخطوات (المعامل داخلها)."""

    a: Any
    b: Any
    f: sp.Expr
    u: sp.Expr
    v: sp.Expr
    shown: str  # الدالة المكاملة
    uv: str
    vdu: str
    choice: str  # اختيار $u$ و$dv$


def _parts_family(rng: random.Random, k: int) -> Parts:
    family = rng.choice(["exp", "cos", "sin", "log"])
    if family == "exp":
        a, b = rng.choice([(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (-1, 1)])
        shown = f"{coef(k)}xe^{{x}}"
        choice = r"$u=x$ و$dv=e^{x}\,dx$، فإن $du=dx$ و$v=e^{x}$"
        return Parts(a, b, k * x * sp.exp(x), x, sp.exp(x), shown, shown, f"{coef(k)}e^{{x}}", choice)
    if family == "log":
        choice = r"$u=\ln x$ و$dv=dx$، فإن $du=\dfrac{1}{x}\,dx$ و$v=x$"
        b = rng.choice([sp.E, sp.E**2])
        return Parts(
            1, b, k * sp.log(x), sp.log(x), x, rf"{coef(k)}\ln x", rf"{coef(k)}x\ln x", str(k), choice
        )
    b = rng.choice([sp.pi / 2, sp.pi])
    if family == "cos":
        choice = r"$u=x$ و$dv=\cos x\,dx$، فإن $du=dx$ و$v=\sin x$"
        shown, uv = rf"{coef(k)}x\cos x", rf"{coef(k)}x\sin x"
        return Parts(0, b, k * x * sp.cos(x), x, sp.sin(x), shown, uv, trig("sin", k, 1), choice)
    choice = r"$u=x$ و$dv=\sin x\,dx$، فإن $du=dx$ و$v=-\cos x$"
    shown, uv = rf"{coef(k)}x\sin x", rf"{coef(-k)}x\cos x"
    return Parts(0, b, k * x * sp.sin(x), x, -sp.cos(x), shown, uv, trig("cos", -k, 1), choice)


@unit5("5.1", example=5)
def definite_by_parts(rng: random.Random) -> Problem:
    """التكامل بالأجزاء على فترة: $\\int_a^b u\\,dv=[uv]_a^b-\\int_a^b v\\,du$."""

    def build() -> tuple | None:
        k = nz(rng, -4, 4)
        fam = _parts_family(rng, k)
        a, b, u, v = fam.a, fam.b, fam.u, fam.v
        uv = sp.expand(k * ((u * v).subs(x, b) - (u * v).subs(x, a)))
        rest = sp.integrate(k * v * sp.diff(u, x), (x, a, b))
        value = sp.expand(uv - rest)
        if u == x:  # تكامل حاصل الضرب حاصل ضرب التكاملين
            shape = ("formula", sp.expand(k * ((x**2 / 2 * v).subs(x, b) - (x**2 / 2 * v).subs(x, a))))
        else:  # اشتقاق اللوغاريتم بدل تكامله
            shape = ("concept", sp.expand(k * (1 / b - sp.Integer(1) / a)))
        pairs = (("sign", sp.expand(uv + rest)), ("partial", uv), shape)
        made = choices(value, pairs)
        return (fam, uv, rest, value, pairs, made) if made else None

    fam, uv, rest, value, pairs, made = retry(build)
    a, b = fam.a, fam.b
    steps = (
        fam.choice,
        rf"${definite(fam.shown, a, b)}=\left[{fam.uv}\right]_{{{tx(a)}}}^{{{tx(b)}}}-{definite(fam.vdu, a, b)}$",
        f"$={tv(uv)}-{paren(rest)}={tv(value)}$",
    )
    return make(
        "5.1",
        f"أوجد ${definite(fam.shown, a, b)}$.",
        made,
        steps,
        "R",
        definite_check(fam.f, a, b, value, pairs),
    )


def _accumulated(rng: random.Random) -> tuple[sp.Expr, int]:
    """دالة في $t$ تُكامل من عدد إلى $x$، وحدّها الثابت."""
    c, k = rng.randint(1, 9), rng.choice([1, 2, 3, -1, -2])
    body = rng.choice(
        [
            sp.sqrt(t**2 + c),
            t / (t**2 + c),
            (t**2 + c) ** 3,
            sp.exp(-c * t**2),
            t**2 * sp.exp(c * t),
        ]
    )
    return k * body, rng.randint(0, 5)


def _integral_function_problem(rng: random.Random, upper: bool) -> Problem:
    def build() -> tuple | None:
        ft, a = _accumulated(rng)
        f = ft.subs(t, x)
        at_a = ft.subs(t, a)
        # مشتتّ «f(x)-f(a)» بقيمة صغيرة جدًا ($2e^{-150}$) يكاد يكون الجواب نفسه، وبكبيرة جدًا ($75e^{40}$) لا يُقرأ
        if not 0.05 <= abs(float(at_a)) <= 500:
            return None
        if upper:
            value = f
            pairs = (("partial", f - at_a), ("concept", sp.diff(f, x)), ("sign", -f))
        else:
            value = -f
            pairs = (("sign", f), ("partial", at_a - f), ("concept", -sp.diff(f, x)))
        made = choices(value, pairs, named("F'(x)"))
        return (ft, f, a, value, pairs, made) if made else None

    ft, f, a, value, pairs, made = retry(build)
    low, high = (a, "x") if upper else ("x", a)
    asked = definite(ft, low, high, "t")
    if upper:
        steps = (
            r"النظرية الأساسية: $\dfrac{d}{dx}\int_{a}^{x} f(t)\,dt=f(x)$ دون حساب التكامل",
            f"$F'(x)={tx(f)}$",
        )
    else:
        steps = (
            f"نعكس الحدين: $F(x)=-{definite(ft, a, 'x', 't')}$",
            f"$F'(x)={tx(value)}$",
        )
    check = {
        "type": "integral_function",
        "f": f,
        "lower": sp.sympify(a) if upper else x,
        "upper": x if upper else sp.sympify(a),
        "answer": value,
        "wrongs": wrong_values(pairs),
    }
    return make("5.1", f"إذا كانت $F(x)={asked}$ فأوجد $F'(x)$.", made, steps, "K" if upper else "A", check)


@unit5("5.1", example=6)
def derivative_of_integral_upper(rng: random.Random) -> Problem:
    """مشتقة تكامل حده الأعلى $x$: الدالة المكاملة نفسها عند $x$."""
    return _integral_function_problem(rng, upper=True)


@unit5("5.1", example=6)
def derivative_of_integral_lower(rng: random.Random) -> Problem:
    """المتغير في الحد الأدنى: يُعكس الحدّان بإشارة سالبة ثم تُطبَّق النظرية الأساسية."""
    return _integral_function_problem(rng, upper=False)


# ---------------------------------------------------------------------------------------------------------------
# 5.2 المساحة تحت منحنى


def area_stem(curve: str, p: Any, q: Any) -> str:
    return f"أوجد مساحة المنطقة المحصورة بين منحنى $y={curve}$ والمحور السيني من $x={tx(p)}$ إلى $x={tx(q)}$."


def area_check(f: sp.Expr, a: Any, b: Any, value: Any, pairs: Pairs, g: Any = 0) -> dict[str, Any]:
    return {
        "type": "area",
        "f": f,
        "g": sp.sympify(g),
        "a": a,
        "b": b,
        "value": value,
        "wrongs": wrong_values(pairs),
    }


@unit5("5.2", example=1)
def semicircle_integral(rng: random.Random) -> Problem:
    """$\\sqrt{r^2-(x-c)^2}$ منحناها نصف دائرة: التكامل مساحة نصفها أو ربعها، دون دالة أصلية."""

    def build() -> tuple | None:
        r, c = rng.randint(1, 6), rng.randint(-3, 3)
        part = rng.choice(["half", "right", "left"])
        lo, hi = {"half": (c - r, c + r), "right": (c, c + r), "left": (c - r, c)}[part]
        half, quarter = sp.Rational(1, 2), sp.Rational(1, 4)
        share, other = (half, quarter) if part == "half" else (quarter, half)
        value = share * sp.pi * r**2
        pairs = (("concept", sp.pi * r**2), ("partial", other * sp.pi * r**2), ("square", share * sp.pi * r))
        made = choices(value, pairs)
        return (r, c, part, lo, hi, value, pairs, made) if made else None

    r, c, part, lo, hi, value, pairs, made = retry(build)
    inner = tx((x - c) ** 2)
    body = rf"\sqrt{{{r * r}-{inner}}}"
    steps = (
        rf"$y={body}$ يعني ${inner}+y^{{2}}={r * r}$ و$y\ge 0$: نصف دائرة مركزها $({c},0)$ ونصف قطرها ${r}$",
        f"التكامل مساحة {'نصف' if part == 'half' else 'ربع'} الدائرة: ${tv(value)}$",
    )
    check = definite_check(sp.sqrt(r**2 - (x - c) ** 2), lo, hi, value, pairs)
    return make("5.2", f"أوجد ${definite(body, lo, hi)}$ باستعمال مساحة الدائرة.", made, steps, "K", check)


@unit5("5.2", example=2)
def area_under_parabola(rng: random.Random) -> Problem:
    """منطقة فوق المحور السيني تحت قوة تربيعية: المساحة تكامل محدد مباشر، وتماثلها حين تكون الفترة متماثلة."""

    def build() -> tuple | None:
        a, c = rng.randint(1, 3), rng.randint(0, 6)
        if rng.random() < 0.4:
            q = rng.randint(1, 3)
            p = -q
        else:
            p = rng.randint(-2, 1)
            q = rng.randint(p + 1, 3)
        f = a * x**2 + c
        prim = sp.integrate(f, x)
        value = prim.subs(x, q) - prim.subs(x, p)
        pairs = (
            ("coefficient", a * (q**3 - p**3) + c * (q - p)),
            ("concept", f.subs(x, q) - f.subs(x, p)),
            ("partial", prim.subs(x, q)),
        )
        made = choices(value, pairs)
        return (f, prim, p, q, value, pairs, made) if made else None

    f, prim, p, q, value, pairs, made = retry(build)
    if p == -q:
        first = rf"المنحنى متماثل حول المحور الصادي: $A=2{definite(f, 0, q)}$"
        second = f"$=2{bracket(prim, 0, q)}={tv(value)}$"
    else:
        first = f"المنحنى فوق المحور السيني على الفترة: $A={definite(f, p, q)}$"
        second = f"$={bracket(prim, p, q)}={tv(value)}$"
    return make("5.2", area_stem(tx(f), p, q), made, (first, second), "K", area_check(f, p, q, value, pairs))


@unit5("5.2", example=2)
def area_under_cosine_arch(rng: random.Random) -> Problem:
    """قوس جيب التمام فوق المحور السيني بين صفريه، أو نصفه من الصفر: $\\int \\cos mx\\,dx=\\frac{1}{m}\\sin mx$."""

    def build() -> tuple | None:
        k, m, whole = rng.randint(1, 8), rng.choice([2, 3, 4, 6]), rng.random() < 0.7
        lo, hi = (-sp.pi / (2 * m) if whole else 0), sp.pi / (2 * m)
        value = sp.Rational(2 * k if whole else k, m)
        pairs = (
            ("partial", value / 2 if whole else 2 * value),
            ("coefficient", value * m**2),
            ("sign", -value),
        )
        made = choices(value, pairs)
        return (k, m, whole, lo, hi, value, pairs, made) if made else None

    k, m, whole, lo, hi, value, pairs, made = retry(build)
    curve = trig("cos", k, m)
    where = f"بين صفريه $x={tx(lo)}$ و$x={tx(hi)}$" if whole else f"من $x=0$ إلى $x={tx(hi)}$"
    stem = f"أوجد مساحة المنطقة المحصورة بين منحنى $y={curve}$ والمحور السيني {where}."
    steps = (
        rf"$\int {curve}\,dx={coef(sp.Rational(k, m))}\sin {m}x+C$",
        rf"$A=\left[{coef(sp.Rational(k, m))}\sin {m}x\right]_{{{tx(lo)}}}^{{{tx(hi)}}}={tv(value)}$",
    )
    return make("5.2", stem, made, steps, "A", area_check(k * sp.cos(m * x), lo, hi, value, pairs))


@unit5("5.2", example=3)
def area_below_axis(rng: random.Random) -> Problem:
    """منطقة كلها تحت المحور السيني: التكامل سالب، والمساحة قيمته المطلقة."""

    def build() -> tuple | None:
        a, r = rng.randint(1, 3), rng.randint(-3, 3)
        s = r + rng.randint(2, 5)
        p = rng.randint(r, s - 1)
        q = rng.randint(p + 1, s)
        f = sp.expand(a * (x - r) * (x - s))
        prim = sp.integrate(f, x)
        signed_value = prim.subs(x, q) - prim.subs(x, p)
        careless = a * x**3 - a * (r + s) * x**2 / 2 + a * r * s * x  # لم يُقسم على 3
        pairs = (
            ("sign", signed_value),
            ("partial", -prim.subs(x, q)),
            ("coefficient", -(careless.subs(x, q) - careless.subs(x, p))),
        )
        made = choices(-signed_value, pairs)
        return (f, p, q, signed_value, pairs, made) if made else None

    f, p, q, signed_value, pairs, made = retry(build)
    steps = (
        f"${tx(f)}\\le 0$ على الفترة، فالتكامل سالب: ${definite(f, p, q)}={tv(signed_value)}$",
        f"المساحة القيمة المطلقة للتكامل: $A={tv(-signed_value)}$",
    )
    return make("5.2", area_stem(tx(f), p, q), made, steps, "A", area_check(f, p, q, -signed_value, pairs))


def crossing_quadratic(rng: random.Random) -> tuple[int, int, int, sp.Expr]:
    """(p، z، q، الفرق): مقدار تربيعي صفره z داخل [p، q] وصفره الآخر خارجها، فتتغير إشارته مرة واحدة في الفترة."""
    k, z = nz(rng, -2, 2), rng.randint(-2, 3)
    p, q = z - rng.randint(1, 3), z + rng.randint(1, 3)
    w = rng.choice([p - rng.randint(0, 2), q + rng.randint(0, 2)])
    return p, z, q, sp.expand(k * (x - z) * (x - w))


def split_area_pairs(diff: sp.Expr, p: int, z: int, q: int) -> tuple[sp.Expr, sp.Expr, sp.Expr, Pairs]:
    first, second = sp.integrate(diff, (x, p, z)), sp.integrate(diff, (x, z, q))
    value = abs(first) + abs(second)
    pairs = (
        ("concept", abs(first + second)),
        ("partial", abs(first)),
        ("sign", abs(first) - abs(second)),
    )
    return first, second, value, pairs


@unit5("5.2", example=4)
def area_crossing_axis(rng: random.Random) -> Problem:
    """منحنى يقطع المحور السيني داخل الفترة: تُجزّأ عند الصفر وتُجمع القيمتان المطلقتان."""

    def build() -> tuple | None:
        p, z, q, f = crossing_quadratic(rng)
        first, second, value, pairs = split_area_pairs(f, p, z, q)
        made = choices(value, pairs)
        return (p, z, q, f, first, second, value, pairs, made) if made else None

    p, z, q, f, first, second, value, pairs, made = retry(build)
    steps = (
        f"صفر الدالة داخل الفترة: $x={z}$، فنجزّئ عنده",
        f"${definite(f, p, z)}={tv(first)}$ و${definite(f, z, q)}={tv(second)}$",
        rf"$A=\left|{tv(first)}\right|+\left|{tv(second)}\right|={tv(value)}$",
    )
    return make("5.2", area_stem(tx(f), p, q), made, steps, "R", area_check(f, p, q, value, pairs))


def _meeting_regions() -> tuple[tuple[str, int, int, int], ...]:
    """(الشكل، المعامل، فاصلة الالتقاء أو جذرها، المسافة إلى صفر المستقيم) بميل صحيح للمستقيم."""
    rows = []
    for a in (1, 2, 3):
        for s in (1, 2):
            rows += [("power", a, s, d) for d in range(1, 7) if a * s * s % d == 0]
    for c in (1, 2, 3, 4):
        for u in (1, 2, 3):
            rows += [("root", c, u, d) for d in range(1, 7) if c * u % d == 0]
    return tuple(rows)


MEETING_REGIONS = _meeting_regions()


@unit5("5.2", example=5)
def area_under_two_functions(rng: random.Random) -> Problem:
    """منطقة في الربع الأول يحدها من أعلى منحنى ثم مستقيم: تُجزّأ عند نقطة التقائهما."""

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
        return (f1, curve, f2, s, z, under_curve, under_line, value, pairs, made) if made else None

    f1, curve, f2, s, z, under_curve, under_line, value, pairs, made = retry(build)
    stem = f"أوجد مساحة المنطقة في الربع الأول المحصورة بين منحنى $y={curve}$ والمستقيم $y={tx(f2)}$ والمحور السيني."
    steps = (
        f"يلتقي المنحنى والمستقيم عند $x={s}$، والمستقيم يقطع المحور السيني عند $x={z}$",
        f"$A={definite(f1, 0, s)}+{definite(f2, s, z)}={tv(under_curve)}+{tv(under_line)}={tv(value)}$",
    )
    check = {"type": "region", "top": [f1, f2], "bottom": [sp.Integer(0)], "a": 0, "b": z, "value": value}
    return make("5.2", stem, made, steps, "R", {**check, "wrongs": wrong_values(pairs)})


# ---------------------------------------------------------------------------------------------------------------
# 5.3 المساحة بين منحنيين


def shape_name(expr: sp.Expr) -> str:
    return "المستقيم" if sp.degree(expr, x) <= 1 else "منحنى"


def between_stem(upper: sp.Expr, lower: sp.Expr, p: Any = None, q: Any = None) -> str:
    where = "" if p is None else f" من $x={p}$ إلى $x={q}$"
    first, second = shape_name(upper), shape_name(lower)
    return f"أوجد مساحة المنطقة المحصورة بين {first} $y={tx(upper)}$ و{second} $y={tx(lower)}${where}."


@unit5("5.3", example=1)
def area_between_separate_curves(rng: random.Random) -> Problem:
    """منحنيان لا يتقاطعان على الفترة: الفرق مميزه سالب، فالأعلى أعلى في كل الفترة، والمساحة تكامل الفرق."""

    def build() -> tuple | None:
        beta = rng.randint(-3, 3)
        gamma = rng.randint(beta * beta // 4 + 1, beta * beta // 4 + 5)
        g = nz(rng, -3, 3) * x + rng.randint(-5, 5)
        f = sp.expand(g + x**2 + beta * x + gamma)
        p = rng.randint(-2, 1)
        q = rng.randint(p + 1, 3)
        value = sp.integrate(f - g, (x, p, q))
        pairs = (
            ("sign", -value),
            ("partial", sp.integrate(f, (x, p, q))),
            ("formula", sp.integrate(f + g, (x, p, q))),
        )
        made = choices(value, pairs)
        return (f, g, p, q, value, pairs, made) if made else None

    f, g, p, q, value, pairs, made = retry(build)
    gap = sp.expand(f - g)
    steps = (
        f"$f(x)-g(x)={tx(gap)}$ مميزه سالب فلا يتقاطعان، و$f({p})>g({p})$ فالمنحنى هو الأعلى",
        f"$A={definite(gap, p, q)}={tv(value)}$",
    )
    return make("5.3", between_stem(f, g, p, q), made, steps, "K", area_check(f, p, q, value, pairs, g))


@unit5("5.3", example=2)
def area_enclosed_by_two_curves(rng: random.Random) -> Problem:
    """منطقة يحصرها منحنيان متقاطعان: الحدّان فاصلتا نقطتي الالتقاء، والأعلى بقيمة اختبار بينهما."""

    def build() -> tuple | None:
        a, k = rng.randint(1, 2), rng.randint(1, 3)
        r = rng.randint(-3, 2)
        s = r + rng.randint(1, 4)
        lower = a * x**2 + rng.randint(-3, 3) * x + rng.randint(-4, 4)
        upper = sp.expand(lower - k * (x - r) * (x - s))
        value = sp.Rational(k * (s - r) ** 3, 6)
        pairs = (
            ("sign", -value),
            ("partial", sp.integrate(upper, (x, r, s))),
            ("coefficient", 2 * value),
        )
        made = choices(value, pairs)
        return (upper, lower, r, s, value, pairs, made) if made else None

    upper, lower, r, s, value, pairs, made = retry(build)
    steps = (
        f"نقطتا الالتقاء: ${tx(upper)}={tx(lower)}$ عند $x={r}$ و$x={s}$",
        f"قيمة اختبار بينهما تبيّن أن ${tx(upper)}$ هو الأعلى",
        f"$A={definite(sp.expand(upper - lower), r, s)}={tv(value)}$",
    )
    check = {"type": "enclosed", "f": upper, "g": lower, "value": value, "wrongs": wrong_values(pairs)}
    return make("5.3", between_stem(upper, lower), made, steps, "A", check)


@unit5("5.3", example=3)
def area_between_switching_curves(rng: random.Random) -> Problem:
    """منحنيان يتبادلان موقعيهما داخل الفترة: تُجزّأ عند نقطة التقاطع، والأعلى ناقص الأدنى في كل جزء."""

    def build() -> tuple | None:
        p, z, q, gap = crossing_quadratic(rng)
        g = nz(rng, -3, 3) * x + rng.randint(-4, 4)
        f = sp.expand(g + gap)
        first, second, value, pairs = split_area_pairs(gap, p, z, q)
        made = choices(value, pairs)
        return (f, g, gap, p, z, q, first, second, value, pairs, made) if made else None

    f, g, gap, p, z, q, first, second, value, pairs, made = retry(build)
    steps = (
        f"يتقاطعان داخل الفترة عند $x={z}$، فيتبادلان موقعيهما",
        f"${definite(gap, p, z)}={tv(first)}$ و${definite(gap, z, q)}={tv(second)}$",
        rf"$A=\left|{tv(first)}\right|+\left|{tv(second)}\right|={tv(value)}$",
    )
    return make("5.3", between_stem(f, g, p, q), made, steps, "R", area_check(f, p, q, value, pairs, g))


def _root_and_line() -> tuple[tuple[int, int, int], ...]:
    """(u، a، m): منحنى $a\\sqrt{x}$ ومستقيم ميله m يلتقيان عند $x=u^2$، وصفر المستقيم صحيح موجب."""
    return tuple(
        (u, a, m)
        for u in (2, 3, 4, 5, 6)
        for m in (1, 2, 3)
        for a in range(1, 9)
        if a * u % m == 0 and a * u // m < u * u
    )


ROOT_AND_LINE = _root_and_line()


def composite_region_stem(curve: str, line: sp.Expr) -> str:
    return f"أوجد مساحة المنطقة المحصورة بين منحنى $y={curve}$ والمستقيم $y={tx(line)}$ والمحور السيني."


@unit5("5.3", example=4)
def composite_area_curve_line_axis(rng: random.Random) -> Problem:
    """منطقة يحدها منحنى جذري ومستقيم والمحور السيني: تُقسم رأسيًا عند صفر المستقيم إلى تكاملين."""

    def build() -> tuple | None:
        u, a, m = rng.choice(ROOT_AND_LINE)
        s, c = u * u, u * u - a * u // m
        curve, line = a * sp.sqrt(x), m * (x - c)
        left = sp.integrate(curve, (x, 0, c))
        right = sp.integrate(curve - line, (x, c, s))
        value = left + right
        pairs = (
            ("partial", sp.integrate(curve, (x, 0, s))),
            ("concept", sp.integrate(curve - line, (x, 0, s))),
            ("partial", right),
        )
        made = choices(value, pairs)
        return (a, s, c, curve, line, left, right, value, pairs, made) if made else None

    a, s, c, curve, line, left, right, value, pairs, made = retry(build)
    line = sp.expand(line)
    steps = (
        f"المستقيم يقطع المحور السيني عند $x={c}$، ويلتقي بالمنحنى عند $x={s}$",
        f"$A={definite(curve, 0, c)}+{definite(sp.expand(curve - line), c, s)}$",
        f"$={tv(left)}+{tv(right)}={tv(value)}$",
    )
    check = {
        "type": "region",
        "top": [curve],
        "bottom": [sp.Integer(0), line],
        "a": 0,
        "b": s,
        "value": value,
    }
    stem = composite_region_stem(rf"{coef(a)}\sqrt{{x}}", line)
    return make("5.3", stem, made, steps, "R", {**check, "wrongs": wrong_values(pairs)})


def _parabola_and_chord() -> tuple[tuple[int, int, int], ...]:
    """(a، s، c): المستقيم من $(c,0)$ إلى $(s,as^2)$ بميل صحيح، و$c\\ge s/2$ فيبقى تحت المنحنى على $[c,s]$."""
    return tuple(
        (a, s, c)
        for a in (1, 2, 3, 4, 5)
        for s in range(2, 8)
        for c in range((s + 1) // 2, s)
        if a * s * s % (s - c) == 0
    )


PARABOLA_AND_CHORD = _parabola_and_chord()


@unit5("5.3", example=5)
def area_by_subtracting_triangle(rng: random.Random) -> Problem:
    """المساحة تحت المنحنى ناقص مثلث قائم يقطعه المستقيم: التكامل وقاعدة مساحة المثلث معًا."""

    def build() -> tuple | None:
        a, s, c = rng.choice(PARABOLA_AND_CHORD)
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
        return (a, s, c, curve, line, under, triangle, value, pairs, made) if made else None

    a, s, c, curve, line, under, triangle, value, pairs, made = retry(build)
    steps = (
        f"المستقيم يقطع المحور السيني عند $x={c}$ ويلتقي بالمنحنى عند $({s},{a * s * s})$",
        f"المساحة تحت المنحنى: ${definite(curve, 0, s)}={tv(under)}$",
        rf"نطرح المثلث القائم: $\dfrac{{1}}{{2}}\cdot{s - c}\cdot{a * s * s}={tv(triangle)}$، فإن $A={tv(value)}$",
    )
    check = {
        "type": "region",
        "top": [curve],
        "bottom": [sp.Integer(0), line],
        "a": 0,
        "b": s,
        "value": value,
    }
    stem = composite_region_stem(tx(curve), line)
    return make("5.3", stem, made, steps, "A", {**check, "wrongs": wrong_values(pairs)})


# ---------------------------------------------------------------------------------------------------------------
# 5.4 الحجوم الدورانية


def volume_stem(region: str) -> str:
    return f"أوجد حجم المجسم الناتج من دوران المنطقة {region} حول المحور السيني."


def volume_check(f: sp.Expr, value: Any, pairs: Pairs, a: Any = None, b: Any = None) -> dict[str, Any]:
    return {"type": "volume", "f": f, "a": a, "b": b, "value": value, "wrongs": wrong_values(pairs)}


@unit5("5.4", example=1)
def volume_under_root(rng: random.Random) -> Problem:
    """دوران المنطقة تحت منحنى جذري: المقطع دائرة نصف قطرها $y$، فالحجم $\\pi\\int y^2\\,dx$."""

    def build() -> tuple | None:
        k, p = rng.randint(2, 6), rng.randint(0, 2)
        q = p + rng.randint(1, 4)
        value = sp.pi * sp.Rational(k * (q * q - p * p), 2)
        pairs = (
            ("partial", value / sp.pi),
            ("formula", 2 * value),
            ("coefficient", k * value),
        )
        made = choices(value, pairs)
        return (k, p, q, value, pairs, made) if made else None

    k, p, q, value, pairs, made = retry(build)
    curve = rf"\sqrt{{{k}x}}"
    steps = (
        rf"$V=\pi\int_{{{p}}}^{{{q}}} \left({curve}\right)^{{2}}\,dx=\pi\int_{{{p}}}^{{{q}}} {k}x\,dx$",
        rf"$=\pi\left[{tx(sp.Rational(k, 2) * x**2)}\right]_{{{p}}}^{{{q}}}={tv(value)}$",
    )
    stem = volume_stem(f"تحت منحنى $y={curve}$ من $x={p}$ إلى $x={q}$")
    return make("5.4", stem, made, steps, "K", volume_check(sp.sqrt(k * x), value, pairs, p, q))


@unit5("5.4", example=2)
def volume_under_line(rng: random.Random) -> Problem:
    """دوران المنطقة تحت مستقيم بين قيمتين: مخروط ناقص، والحجم تكامل مربع الدالة الخطية."""

    def build() -> tuple | None:
        m, p = nz(rng, -3, 3), rng.randint(0, 2)
        q = p + rng.randint(1, 3)
        low = max(1, 1 - m * p, 1 - m * q)  # المستقيم موجب على الفترة كلها
        line = m * x + rng.randint(low, low + 5)
        value = sp.pi * sp.integrate(line**2, (x, p, q))
        pairs = (
            ("square", sp.pi * sp.integrate(line, (x, p, q))),
            ("partial", value / sp.pi),
            ("formula", sp.pi * sp.integrate(line, (x, p, q)) ** 2),
        )
        made = choices(value, pairs)
        return (line, p, q, value, pairs, made) if made else None

    line, p, q, value, pairs, made = retry(build)
    steps = (
        rf"$V=\pi\int_{{{p}}}^{{{q}}} \left({tx(line)}\right)^{{2}}\,dx=\pi{definite(sp.expand(line**2), p, q)}$",
        f"$={tv(value)}$",
    )
    stem = volume_stem(f"تحت المستقيم $y={tx(line)}$ من $x={p}$ إلى $x={q}$")
    return make("5.4", stem, made, steps, "A", volume_check(line, value, pairs, p, q))


@unit5("5.4", example=3)
def volume_parabola_between_roots(rng: random.Random) -> Problem:
    """منطقة بين قطع مكافئ والمحور السيني: الحدّان مقطعاه السينيان، ثم يُفك المربع ويُكامل."""

    def build() -> tuple | None:
        k, r = rng.choice([1, -1, 2, -2]), rng.randint(-3, 2)
        s = r + rng.randint(2, 4)
        f = sp.expand(k * (x - r) * (x - s))
        value = sp.pi * sp.Rational(k * k * (s - r) ** 5, 30)
        pairs = (
            ("square", sp.pi * abs(sp.integrate(f, (x, r, s)))),
            ("partial", value / sp.pi),
            ("coefficient", 2 * value),
        )
        made = choices(value, pairs)
        return (f, r, s, value, pairs, made) if made else None

    f, r, s, value, pairs, made = retry(build)
    steps = (
        f"المقطعان السينيان: ${tx(f)}=0$ عند $x={r}$ و$x={s}$",
        rf"$V=\pi{definite(sp.expand(f**2), r, s)}={tv(value)}$",
    )
    stem = volume_stem(f"المحصورة بين منحنى $y={tx(f)}$ والمحور السيني")
    return make("5.4", stem, made, steps, "R", volume_check(f, value, pairs))


@unit5("5.4", example=4)
def cone_volume_by_rotation(rng: random.Random) -> Problem:
    """مثلث قائم يدور حول المحور السيني: وتره على مستقيم يمر بنقطة الأصل $y=\\frac{r}{h}x$، فالحجم $\\frac{1}{3}\\pi r^2h$."""

    def build() -> tuple | None:
        h, r = rng.randint(2, 9), rng.randint(1, 6)
        value = sp.pi * sp.Rational(r * r * h, 3)
        pairs = (
            ("formula", 3 * value),
            ("swap", sp.pi * sp.Rational(r * h * h, 3)),
            ("coefficient", sp.pi * sp.Rational(r * r * h, 2)),
        )
        made = choices(value, pairs)
        return (h, r, value, pairs, made) if made else None

    h, r, value, pairs, made = retry(build)
    line = sp.Rational(r, h) * x
    steps = (
        f"الوتر على المستقيم المار بنقطة الأصل و$({h},{r})$: $y={tx(line)}$",
        rf"$V=\pi\int_{{0}}^{{{h}}} \left({tx(line)}\right)^{{2}}\,dx={tv(value)}$، وهي $\dfrac{{1}}{{3}}\pi r^{{2}}h$",
    )
    stem = (
        f"يدور المثلث الذي رؤوسه $(0,0)$ و$({h},0)$ و$({h},{r})$ حول المحور السيني. أوجد حجم المجسم الناتج."
    )
    return make("5.4", stem, made, steps, "A", volume_check(line, value, pairs, 0, h))


# ---------------------------------------------------------------------------------------------------------------
# 5.5 التكامل والتغير الكلي


GROWTH_CONTEXTS = (
    ("يزداد عدد سكان مدينة", "ألف نسمة"),
    ("يزداد إنتاج مصنع", "ألف قطعة"),
    ("يزداد عدد زوار معرض", "ألف زائر"),
)


@unit5("5.5", example=1)
def total_change_with_exponential(rng: random.Random) -> Problem:
    """التغير الكلي في كمية تكامل محدد لمعدل تغيرها، وفي المعدل حد أسي."""

    def build() -> tuple | None:
        d, j = rng.choice([2, 4, 5, 10]), rng.randint(1, 3)
        c, b, span = rng.randint(1, 9), rng.randint(0, 9), d * j
        rate = c * sp.exp(t / d) + b
        value = c * d * (sp.exp(j) - 1) + b * span
        pairs = (
            ("partial", c * d * sp.exp(j) + b * span),
            ("coefficient", sp.Rational(c, d) * (sp.exp(j) - 1) + b * span),
            ("concept", c * sp.exp(j) + b),
        )
        made = choices(value, pairs, approx)
        return (d, c, b, span, rate, value, pairs, made) if made else None

    d, c, b, span, rate, value, pairs, made = retry(build)
    noun, unit = rng.choice(GROWTH_CONTEXTS)
    shown = f"{coef(c)}e^{{{dec(sp.Rational(1, d))}t}}" + (f"+{b}" if b else "")
    stem = f"{noun} بمعدل $R(t)={shown}$ {unit} سنويًا. ما الزيادة خلال أول {years(span)}؟"
    steps = (
        rf"$\int_{{0}}^{{{span}}} \left({shown}\right)\,dt=\left[{c * d}e^{{{dec(sp.Rational(1, d))}t}}"
        + (f"+{coef(b)}t" if b else "")
        + rf"\right]_{{0}}^{{{span}}}$",
        rf"$={tv(value)}\approx {float(value):.2f}$ {unit}، وهي الزيادة خلال المدة",
    )
    return make("5.5", stem, made, steps, "A", definite_check(rate.subs(t, x), 0, span, value, pairs))


@unit5("5.5", example=2)
def net_gain_until_rates_meet(rng: random.Random) -> Problem:
    """معدل متناقص ومعدل متزايد: الجدوى حتى يلتقيا، والحصيلة الصافية تكامل الفرق بينهما حتى الالتقاء."""

    def build() -> tuple | None:
        q, s, r, end = rng.randint(1, 4), rng.randint(1, 3), rng.randint(2, 9), rng.randint(2, 6)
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
        return (income, cost, end, value, pairs, made) if made else None

    income, cost, end, value, pairs, made = retry(build)
    stem = (
        f"معدل إيراد مشروع $I(t)={tx(income)}$ ومعدل كلفته $C(t)={tx(cost)}$ ألف ريال سنويًا. "
        "ما صافي الربح حتى يتساوى المعدلان؟"
    )
    steps = (
        f"يتساوى المعدلان حين ${tx(income)}={tx(cost)}$، أي عند $t={end}$",
        f"صافي الربح ${definite(sp.expand(income - cost), 0, end, 't')}={tv(value)}$ ألف ريال",
    )
    check = {
        "type": "net_change",
        "more": income.subs(t, x),
        "less": cost.subs(t, x),
        "value": value,
        "wrongs": wrong_values(pairs),
    }
    return make("5.5", stem, made, steps, "R", check)


@unit5("5.5", example=3)
def impact_velocity(rng: random.Random) -> Problem:
    """جسم يتحرك رأسيًا بتسارع الجاذبية: السرعة والارتفاع بتكاملين وشرطين ابتدائيين، ثم زمن الارتطام وسرعته."""

    def build() -> tuple | None:
        k, upward = rng.randint(1, 6), rng.random() < 0.5
        end = rng.randint(k + 1, k + 4) if upward else rng.randint(1, 4)
        v0 = sp.Rational(49 * k, 10) * (1 if upward else -1)
        h0 = GRAVITY / 2 * end * end - v0 * end
        value = v0 - GRAVITY * end
        pairs = (("sign", -value), ("partial", -GRAVITY * end), ("formula", v0 - GRAVITY / 2 * end))
        made = choices(value, pairs, lambda v: f"${dec(v)}$")
        return (upward, end, v0, h0, value, pairs, made) if made and h0 > 0 else None

    upward, end, v0, h0, value, pairs, made = retry(build)
    stem = (
        f"قذف جسم رأسيًا إلى {'أعلى' if upward else 'أسفل'} بسرعة ${dec(abs(v0))}$ م/ث من ارتفاع ${dec(h0)}$ م "
        "بتسارع $-9.8$ م/ث². ما سرعته المتجهة لحظة ارتطامه بالأرض؟"
    )
    v0_term = f"{'+' if v0 > 0 else '-'}{dec(abs(v0))}"
    steps = (
        rf"$v(t)=\int -9.8\,dt=-9.8t+C_1$، و$v(0)={dec(v0)}$ فإن $v(t)=-9.8t{v0_term}$",
        f"$h(t)=-4.9t^{{2}}{v0_term}t+{dec(h0)}$، و$h(t)=0$ عند $t={end}$",
        f"$v({end})={dec(value)}$ م/ث، والإشارة السالبة تعني أنه يتحرك إلى أسفل",
    )
    check = {
        "type": "free_fall",
        "acc": -GRAVITY,
        "v0": v0,
        "h0": h0,
        "T": end,
        "value": value,
        "wrongs": wrong_values(pairs),
    }
    return make("5.5", stem, made, steps, "A", check)


def velocity_polynomial(rng: random.Random) -> sp.Expr:
    """سرعة تربيعية تنعدم عند عددين صحيحين موجبين، فيتغير اتجاه الحركة."""
    r = rng.randint(1, 3)
    return sp.expand(nz(rng, -2, 2) * (t - r) * (t - r - rng.randint(1, 4)))


@unit5("5.5", example=4)
def displacement_on_interval(rng: random.Random) -> Problem:
    """الإزاحة تكامل محدد للسرعة، وإشارتها اتجاه الحركة الصافية (لا المسافة الكلية)."""

    def build() -> tuple | None:
        v = velocity_polynomial(rng)
        start = rng.randint(0, 1)
        end = start + rng.randint(2, 5)
        value = sp.integrate(v, (t, start, end))
        cuts = [start, *sorted(r for r in sp.roots(v, t) if start < r < end), end]
        distance = sum(abs(sp.integrate(v, (t, lo, hi))) for lo, hi in pairwise(cuts))
        pairs = (("concept", distance), ("sign", -value), ("formula", v.subs(t, end) - v.subs(t, start)))
        made = choices(value, pairs)
        return (v, start, end, value, pairs, made) if made and value != 0 else None

    v, start, end, value, pairs, made = retry(build)
    direction = "الموجب" if value > 0 else "السالب"
    stem = f"يتحرك جسيم على خط مستقيم بسرعة $v(t)={tx(v)}$ م/ث. أوجد إزاحته من $t={start}$ إلى $t={end}$."
    steps = (
        f"الإزاحة ${definite(v, start, end, 't')}={bracket(sp.integrate(v, t), start, end)}={tv(value)}$ م",
        f"الإشارة تعني أن الجسيم انتقل صافيًا في الاتجاه {direction}",
    )
    return make("5.5", stem, made, steps, "K", definite_check(v.subs(t, x), start, end, value, pairs))


@unit5("5.5", example=4)
def position_after_interval(rng: random.Random) -> Problem:
    """الموقع في نهاية فترة: الموقع في بدايتها مضافًا إليه الإزاحة عليها."""

    def build() -> tuple | None:
        v = velocity_polynomial(rng)
        start, s1 = rng.randint(1, 2), rng.randint(-6, 6)
        end = start + rng.randint(2, 4)
        shift = sp.integrate(v, (t, start, end))
        value = s1 + shift
        pairs = (
            ("partial", shift),
            ("concept", s1 + v.subs(t, end)),
            ("formula", s1 + sp.integrate(v, (t, 0, end))),
        )
        made = choices(value, pairs)
        return (v, start, s1, end, shift, value, pairs, made) if made else None

    v, start, s1, end, shift, value, pairs, made = retry(build)
    stem = f"يتحرك جسيم على خط مستقيم بسرعة $v(t)={tx(v)}$ م/ث، وموقعه $s({start})={s1}$ م. أوجد موقعه عند $t={end}$."
    steps = (
        f"الإزاحة ${definite(v, start, end, 't')}={tv(shift)}$ م",
        f"$s({end})=s({start})+{paren(shift)}={s1}{plus(shift)}={tv(value)}$ م",
    )
    check = definite_check(v.subs(t, x), start, end, value, pairs, plus=s1)
    return make("5.5", stem, made, steps, "A", check)


def acceleration(rng: random.Random) -> tuple[sp.Expr, int, int]:
    p, q = nz(rng, -3, 4), rng.randint(-4, 4)
    acc = p * t**2 + q if rng.random() < 0.4 else 2 * p * t + q
    return acc, rng.randint(-5, 8), rng.randint(2, 5)


def acceleration_stem(acc: sp.Expr, v0: int, asked: str) -> str:
    return f"تسارع جسيم $a(t)={tx(acc)}$ م/ث² وسرعته الابتدائية ${v0}$ م/ث. أوجد {asked}."


@unit5("5.5", example=5)
def velocity_from_acceleration(rng: random.Random) -> Problem:
    """السرعة من تسارع متغير: السرعة الابتدائية مضافًا إليها تكامل التسارع."""

    def build() -> tuple | None:
        acc, v0, end = acceleration(rng)
        gained = sp.integrate(acc, (t, 0, end))
        value = v0 + gained
        pairs = (("partial", gained), ("concept", acc.subs(t, end)), ("formula", v0 + acc.subs(t, end) * end))
        made = choices(value, pairs)
        return (acc, v0, end, gained, value, pairs, made) if made else None

    acc, v0, end, gained, value, pairs, made = retry(build)
    steps = (
        f"$v({end})=v(0)+{definite(acc, 0, end, 't')}$",
        f"$={v0}{plus(gained)}={tv(value)}$ م/ث",
    )
    check = definite_check(acc.subs(t, x), 0, end, value, pairs, plus=v0)
    return make("5.5", acceleration_stem(acc, v0, f"سرعته عند $t={end}$"), made, steps, "A", check)


@unit5("5.5", example=5)
def displacement_from_acceleration(rng: random.Random) -> Problem:
    """دالة السرعة بحد أعلى متغير من التسارع، ثم الإزاحة بتكاملها."""

    def build() -> tuple | None:
        acc, v0, end = acceleration(rng)
        v = v0 + sp.integrate(acc.subs(t, x), (x, 0, t))
        value = sp.integrate(v, (t, 0, end))
        pairs = (
            ("partial", value - v0 * end),
            ("formula", v.subs(t, end) * end),
            ("concept", v.subs(t, end)),
        )
        made = choices(value, pairs)
        return (acc, v0, end, v, value, pairs, made) if made else None

    acc, v0, end, v, value, pairs, made = retry(build)
    steps = (
        f"$v(t)={v0}+{definite(acc.subs(t, x), 0, 't')}={tx(v)}$",
        f"الإزاحة ${definite(v, 0, end, 't')}={tv(value)}$ م",
    )
    check = {
        "type": "displacement_from_acceleration",
        "acc": acc.subs(t, x),
        "v0": v0,
        "T": end,
        "value": value,
    }
    stem = acceleration_stem(acc, v0, f"إزاحته من $t=0$ إلى $t={end}$")
    return make("5.5", stem, made, steps, "R", {**check, "wrongs": wrong_values(pairs)})


# ---------------------------------------------------------------------------------------------------------------
# 5.6 المعادلات التفاضلية


def ode_check(rhs: sp.Expr, solution: sp.Expr, y0: Any, wrongs: list[Any], **extra: Any) -> dict[str, Any]:
    """المعادلة والحل والشرط $y(0)=y_0$ بالمتغير $x$ (السياق يكتبها بـ $t$). wrongs حلول خاطئة، أو قيم خاطئة مع at."""
    return {
        "type": "ode",
        "rhs": rhs.subs(t, x),
        "y": solution.subs(t, x),
        "x0": 0,
        "y0": y0,
        "wrongs": [sp.sympify(w).subs(t, x) for w in wrongs],
        **extra,
    }


def by_text(texts: dict[sp.Expr, str]) -> Callable[[Any], str]:
    """عرض بنص مكتوب لكل تعبير، حيث ترتيب sympy لا يطابق المكتوب ($y=\\dfrac{3}{3-4x^{3}}$)."""
    return lambda expr: texts[expr]


@unit5("5.6", example=1)
def ode_exponential_rate(rng: random.Random) -> Problem:
    """معدل تغير دالة أسية في الزمن: الحل دالة أصلية، والثابت من القيمة الابتدائية، والتحقق بالاشتقاق."""

    def build() -> tuple | None:
        k, q, y0 = rng.choice([2, 3, -1, -2, sp.Rational(1, 2)]), nz(rng, -5, 5), rng.randint(-9, 9)
        c = sp.Integer(q) * k
        if not c.is_integer:
            return None
        solution = q * sp.exp(k * t) + y0 - q
        pairs = (
            ("partial", q * sp.exp(k * t) + y0),
            ("coefficient", c * sp.exp(k * t) + y0 - c),
            ("sign", q * sp.exp(k * t) + q - y0),
        )
        made = choices(solution, pairs, named("y"))
        return (k, q, c, y0, solution, pairs, made) if made else None

    k, q, c, y0, solution, pairs, made = retry(build)
    rate = c * sp.exp(k * t)
    stem = f"أوجد حل المعادلة التفاضلية $\\dfrac{{dy}}{{dt}}={tx(rate)}$ الذي يحقق $y(0)={y0}$."
    steps = (
        f"$y=\\int {tx(rate)}\\,dt={tx(q * sp.exp(k * t))}+C$",
        f"$y(0)={q}+C={y0}$ فإن $C={y0 - q}$، و$y={tx(solution)}$",
        f"التحقق: $\\dfrac{{dy}}{{dt}}={tx(sp.diff(solution, t))}$ و$y(0)={y0}$",
    )
    return make("5.6", stem, made, steps, "A", ode_check(rate, solution, y0, wrong_values(pairs)))


@unit5("5.6", example=2)
def separable_general_solution(rng: random.Random) -> Problem:
    """فصل المتغيرين وتكامل الطرفين بثابت واحد، ثم يُدمج مضاعف الثابت في ثابت جديد: حل عام ضمني."""

    def build() -> tuple | None:
        n, a = rng.choice([1, 2]), rng.randint(1, 6)
        left = tx(y ** (n + 1))
        if rng.random() < 0.75:
            m = rng.choice([1, 2, 3])
            top = a * x**m
            right = sp.Rational((n + 1) * a, m + 1) * x ** (m + 1)
            pairs: Pairs = (
                ("coefficient", sp.Rational(a, m + 1) * x ** (m + 1)),
                ("formula", (n + 1) * a * x**m),
                ("sign", -right),
            )
            texts = {side: f"${left}={tx(side)}+C$" for side in (right, *wrong_values(pairs))}
            top_text, half_text = tx(top), tx(right / (n + 1))
        else:
            top = a * sp.cos(x)
            right = (n + 1) * a * sp.sin(x)
            pairs = (("sign", -right), ("coefficient", a * sp.sin(x)), ("concept", (n + 1) * a * sp.cos(x)))
            texts = {
                right: f"${left}={trig('sin', (n + 1) * a, 1)}+C$",
                pairs[0][1]: f"${left}={trig('sin', -(n + 1) * a, 1)}+C$",
                pairs[1][1]: f"${left}={trig('sin', a, 1)}+C$",
                pairs[2][1]: f"${left}={trig('cos', (n + 1) * a, 1)}+C$",
            }
            top_text, half_text = trig("cos", a, 1), trig("sin", a, 1)
        made = choices(right, pairs, by_text(texts))
        return (n, top, top_text, half_text, right, pairs, made) if made else None

    n, top, top_text, half_text, right, pairs, made = retry(build)
    rhs = top / y**n
    steps = (
        rf"نفصل المتغيرين: ${tx(y**n)}\,dy={top_text}\,dx$",
        rf"نكامل الطرفين: $\dfrac{{{tx(y ** (n + 1))}}}{{{n + 1}}}={half_text}+C_1$",
        f"نضرب في ${n + 1}$ ونسمّي ${n + 1}C_1$ ثابتًا جديدًا $C$: {made[0]}",
    )
    check = {
        "type": "implicit_ode",
        "rhs": rhs,
        "G": y ** (n + 1) - right,
        "wrongs": [y ** (n + 1) - side for side in wrong_values(pairs)],
    }
    stem = rf"أوجد الحل العام للمعادلة التفاضلية $\dfrac{{dy}}{{dx}}=\dfrac{{{top_text}}}{{{tx(y**n)}}}$."
    return make("5.6", stem, made, steps, "A", check)


def reciprocal_solution(numerator: int, const: int, k: int, power: int) -> str:
    """$y=\\dfrac{N}{c+kx^{p}}$ بالترتيب المكتوب لا بترتيب sympy."""
    term = f"{'+' if k > 0 else '-'}{'' if abs(k) == 1 else abs(k)}x^{{{power}}}"
    return rf"$y=\dfrac{{{numerator}}}{{{const}{term}}}$"


@unit5("5.6", example=3)
def separable_particular_from_square(rng: random.Random) -> Problem:
    """$\\frac{dy}{dx}=(ax^py)^2$: يُفك المربع $a^2x^{2p}y^2$ ويُفصل المتغيران، والثابت من الشرط، ثم الدالة صراحة."""

    def build() -> tuple | None:
        a, p, y0 = rng.choice([1, 2, 3]), rng.choice([1, 2]), nz(rng, -5, 5)
        n = 2 * p + 1
        solution = sp.Integer(n * y0) / (n - a * a * y0 * x**n)
        sign = sp.Integer(n * y0) / (n + a * a * y0 * x**n)  # نسي إشارة $-\frac{1}{y}$
        formula = sp.Integer(y0) / (1 - a * a * y0 * x**n)  # لم يقسم على أس $x$ الجديد
        partial_ = -sp.Integer(n) / (a * a * x**n + n * y0)  # جعل الثابت $y_0$ نفسه
        pairs = (("sign", sign), ("formula", formula), ("partial", partial_))
        texts = {
            solution: reciprocal_solution(n * y0, n, -a * a * y0, n),
            sign: reciprocal_solution(n * y0, n, a * a * y0, n),
            formula: reciprocal_solution(y0, 1, -a * a * y0, n),
            partial_: reciprocal_solution(-n, n * y0, a * a, n),
        }
        made = choices(solution, pairs, by_text(texts))
        return (a, p, y0, n, solution, pairs, made) if made else None

    a, p, y0, n, solution, pairs, made = retry(build)
    rhs = (a * x**p * y) ** 2
    inner = f"{coef(a)}x{'' if p == 1 else f'^{{{p}}}'}y"
    steps = (
        rf"نفك المربع: $\dfrac{{dy}}{{dx}}={tx(rhs)}$، ونفصل: $y^{{-2}}\,dy={tx(a * a * x ** (2 * p))}\,dx$",
        rf"$-\dfrac{{1}}{{y}}={tx(sp.Rational(a * a, n) * x**n)}+C$، و$y(0)={y0}$ فإن $C={tx(sp.Rational(-1, y0))}$",
        f"{made[0]}، ونتحقق باشتقاقها وتعويضها في المعادلة",
    )
    stem = (
        rf"أوجد حل المعادلة التفاضلية $\dfrac{{dy}}{{dx}}=\left({inner}\right)^{{2}}$ الذي يحقق $y(0)={y0}$."
    )
    return make("5.6", stem, made, steps, "R", ode_check(rhs, solution, y0, wrong_values(pairs)))


@unit5("5.6", example=4)
def exponential_growth_solution(rng: random.Random) -> Problem:
    """المعدل يتناسب مع الكمية: $\\frac{dy}{dt}=ky$ وحلها $y=y_0e^{kt}$ بفصل المتغيرين."""

    def build() -> tuple | None:
        k = sp.Rational(rng.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 15, 20]), 10) * rng.choice([1, -1])
        y0 = rng.choice([5, *range(10, 210, 10)])
        solution = y0 * sp.exp(k * t)
        additive, flipped, swapped = sp.exp(k * t) + y0 - 1, y0 * sp.exp(-k * t), k * sp.exp(y0 * t)
        pairs = (("partial", additive), ("sign", flipped), ("swap", swapped))
        texts = {
            solution: f"$y={y0}e^{{{dec(k)}t}}$",
            additive: f"$y=e^{{{dec(k)}t}}+{y0 - 1}$",
            flipped: f"$y={y0}e^{{{dec(-k)}t}}$",
            swapped: f"$y={dec(k)}e^{{{y0}t}}$",
        }
        made = choices(solution, pairs, by_text(texts))
        return (k, y0, solution, pairs, made) if made else None

    k, y0, solution, pairs, made = retry(build)
    stem = f"أوجد حل المعادلة التفاضلية $\\dfrac{{dy}}{{dt}}={dec(k)}y$ الذي يحقق $y(0)={y0}$."
    steps = (
        rf"نفصل المتغيرين: $\dfrac{{dy}}{{y}}={dec(k)}\,dt$، فإن $\ln\left|y\right|={dec(k)}t+C$",
        rf"$\left|y\right|=e^{{C}}e^{{{dec(k)}t}}$، أي $y=Ae^{{{dec(k)}t}}$ و$A=y(0)={y0}$",
        made[0],
    )
    return make("5.6", stem, made, steps, "K", ode_check(k * y, solution, y0, wrong_values(pairs)))


def limited_growth(rng: random.Random) -> tuple[sp.Rational, int, int]:
    """(k، الحد الأقصى M، القيمة الابتدائية دونه)."""
    k = sp.Rational(rng.randint(1, 5), 10)
    top = rng.choice([50, 100, 200, 500])
    return k, top, rng.choice(range(10, top, 10 if top <= 100 else 20))


def limited_rhs(k: sp.Rational, top: int) -> str:
    return rf"\dfrac{{dy}}{{dt}}={dec(k)}\left({top}-y\right)"


@unit5("5.6", example=5)
def limited_growth_solution(rng: random.Random) -> Problem:
    """نمو محدود: المعدل يتناسب مع الفرق عن حد أقصى $M$، فالحل $y=M-(M-y_0)e^{-kt}$."""

    def build() -> tuple | None:
        k, top, y0 = limited_growth(rng)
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
            unlimited: f"$y={y0}e^{{{dec(k)}t}}$",
        }
        made = choices(solution, pairs, by_text(texts))
        return (k, top, y0, solution, pairs, made) if made else None

    k, top, y0, solution, pairs, made = retry(build)
    stem = f"أوجد حل المعادلة ${limited_rhs(k, top)}$ الذي يحقق $y(0)={y0}$."
    steps = (
        rf"نفصل: $\dfrac{{dy}}{{{top}-y}}={dec(k)}\,dt$، فإن $-\ln\left|{top}-y\right|={dec(k)}t+C$",
        f"${top}-y=Ae^{{{dec(-k)}t}}$، و$y(0)={y0}$ فإن $A={top - y0}$",
        made[0],
    )
    return make("5.6", stem, made, steps, "A", ode_check(k * (top - y), solution, y0, wrong_values(pairs)))


@unit5("5.6", example=5)
def limited_growth_estimate(rng: random.Random) -> Problem:
    """تقدير الكمية بعد مدة من حل النمو المحدود، مقرَّبًا لمنزلتين."""

    def build() -> tuple | None:
        k, top, y0 = limited_growth(rng)
        end = rng.randint(2, 10)
        value = top - (top - y0) * sp.exp(-k * end)
        flipped, ignored = top - (top - y0) * sp.exp(k * end), top - top * sp.exp(-k * end)
        unlimited = y0 * sp.exp(k * end)
        pairs = (("sign", flipped), ("partial", ignored), ("concept", unlimited))
        power = dec(k * end)
        texts = {  # الصورة المكتوبة $100-40e^{-1.8}$ لا ترتيب sympy
            value: rf"${top}-{top - y0}e^{{-{power}}}\approx {float(value):.2f}$",
            flipped: rf"${top}-{top - y0}e^{{{power}}}\approx {float(flipped):.2f}$",
            ignored: rf"${top}-{top}e^{{-{power}}}\approx {float(ignored):.2f}$",
            unlimited: rf"${y0}e^{{{power}}}\approx {float(unlimited):.2f}$",
        }
        made = choices(value, pairs, by_text(texts))
        return (k, top, y0, end, value, pairs, made) if made else None

    k, top, y0, end, value, pairs, made = retry(build)
    solution = top - (top - y0) * sp.exp(-k * t)
    stem = f"تتغير كمية وفق ${limited_rhs(k, top)}$ و$y(0)={y0}$. أوجد $y({end})$ مقرَّبًا لمنزلتين."
    steps = (
        f"الحل: $y={top}-{top - y0}e^{{{dec(-k)}t}}$",
        f"$y({end})={made[0][1:]}",
    )
    check = ode_check(k * (top - y), solution, y0, wrong_values(pairs), at=end, value=value)
    return make("5.6", stem, made, steps, "R", check)
