"""صيغ الوحدة 4 من الثاني عشر العلمي، الفصل الثاني: التكامل غير المحدود وقواعده وطرائقه.

البناء عكسي كما في generators.py: الدالة الأصلية تُختار أولًا بأعداد نظيفة ثم تُشتق منها الدالة المكاملة. الحقل check
يحمل الدالة المكاملة والجواب ومشتتاته تعابير، ليتحقق اختبار مستقل عدديًا أن مشتقة الجواب تساوي الدالة المكاملة وأن مشتقة
كل مشتتّ لا تساويها (دالتان أصليتان تختلفان بثابت كلتاهما صحيحة، فلا تصلح إحداهما مشتتًا للأخرى).
"""

from __future__ import annotations

import random
from collections.abc import Callable
from functools import partial
from itertools import combinations
from typing import Any

import sympy as sp
from sympy.printing.latex import LatexPrinter

from apps.curriculum.courses import GRADE12_S2_SLUG

from .generators import MAX_ATTEMPTS, Problem, m, nz, raised, signed_coefficient, tagged_wrongs, variant, x

t = sp.Symbol("t", real=True)
unit4 = partial(variant, course=GRADE12_S2_SLUG)
Pairs = tuple[tuple[str, sp.Expr], ...]


class _Printer(LatexPrinter):
    """كطابعة sympy، والقيمة المطلقة داخل اللوغاريتم بخطَّين: $\\ln|x-2|$ لا $\\ln(|x-2|)$، ولوغاريتم العدد بلا قوسين:
    $\\ln 3$ لا $\\ln(3)$ (قيم التكاملات المحددة في الوحدة 5)."""

    def _print_log(self, expr: sp.Expr, exp: str | None = None) -> str:
        (arg,) = expr.args
        if isinstance(arg, sp.Abs):
            text = rf"\ln\left|{self._print(arg.args[0])}\right|"
        elif arg.is_Rational and arg.is_positive:
            text = rf"\ln {self._print(arg)}"
        else:
            return super()._print_log(expr, exp)
        return text if exp is None else rf"\left({text}\right)^{{{exp}}}"


# الحدود بقوى تنازلية كما في الكتاب: $-3x^2+4$ لا $4-3x^2$
_PRINTER = _Printer({"ln_notation": True, "order": "lex"})


def tx(value: Any) -> str:
    return value if isinstance(value, str) else _PRINTER.doprint(value)


def integral(integrand: Any, var: str = "x") -> str:
    body = tx(integrand)
    if isinstance(integrand, sp.Add):
        body = rf"\left({body}\right)"
    return rf"\int {body}\,d{var}"


def plus_c(prim: Any) -> str:
    return f"${tx(prim)}+C$"


def named(name: str) -> Callable[[Any], str]:
    """عرض الجواب دالةً مسماة بلا ثابت: «$F(x)=...$» حين يحدد شرطٌ الثابت."""
    return lambda expr: f"${name}={tx(expr)}$"


def differ(*exprs: sp.Expr) -> bool:
    """التعابير مختلفة مثنى مثنى بعد الفك، فلا يقع مشتتّ على الجواب ولا على مشتتّ آخر."""
    return all(sp.expand(a - b) != 0 for a, b in combinations(exprs, 2))


def retry[T](build: Callable[[], T | None]) -> T:
    """يعيد البناء بالمولّد العشوائي نفسه حتى تخرج معاملات تصلح، فالناتج حتمي بالبذرة."""
    for _ in range(MAX_ATTEMPTS):
        if (made := build()) is not None:
            return made
    raise RuntimeError("تعذر بناء معاملات صالحة")


def options(
    prim: sp.Expr, pairs: Pairs, shown: Callable[[Any], str] = plus_c
) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    """(الجواب، المشتتات، أنواعها) بنص العرض نفسه. الأزواج تعابير يحملها check للفحص المستقل."""
    wrong, kinds = tagged_wrongs(shown(prim), *[(kind, shown(expr)) for kind, expr in pairs])
    return shown(prim), wrong, kinds


def antiderivative_check(integrand: sp.Expr, prim: sp.Expr, pairs: Pairs) -> dict[str, Any]:
    return {"type": "antiderivative", "f": integrand, "F": prim, "wrongs": [expr for _, expr in pairs]}


def integral_problem(
    lesson: str,
    integrand: sp.Expr,
    prim: sp.Expr,
    pairs: Pairs,
    steps: tuple[str, ...],
    level: str,
    shown_as=None,
) -> Problem:
    """«أوجد ∫...» وجوابه الدالة الأصلية مع الثابت. shown_as صورة الدالة المكاملة في السؤال إن خالفت المبسطة."""
    answer, wrong, kinds = options(prim, pairs)
    return Problem(
        lesson,
        f"أوجد ${integral(integrand if shown_as is None else shown_as)}$.",
        answer,
        wrong,
        steps,
        level,
        antiderivative_check(integrand, prim, pairs),
        wrong_kinds=kinds,
    )


# ---------------------------------------------------------------------------------------------------------------
# 4.1 التكامل غير المحدود


@unit4("4.1", example=1)
def which_is_antiderivative(rng: random.Random) -> Problem:
    """الدالة الأصلية بتعريفها: مشتقتها الدالة المعطاة، وأي ثابت يُضاف إليها يبقيها أصلية."""
    a, b, k = nz(rng, -4, 5), nz(rng, -6, 6), nz(rng, -9, 9)
    prim = a * x**3 + b * x + k
    integrand = sp.diff(prim, x)
    pairs = (
        ("concept", sp.diff(integrand, x)),
        ("formula", 3 * a * x**3 + b * x),
        ("partial", a * x**3 + b),
    )
    answer, wrong, kinds = options(prim, pairs, shown=lambda expr: f"${tx(expr)}$")
    return Problem(
        "4.1",
        f"أيّ الدوال الآتية دالة أصلية للدالة $f(x)={tx(integrand)}$؟",
        answer,
        wrong,
        (
            "نشتق كل بديل ونقارن المشتقة بالدالة المعطاة",
            rf"$\dfrac{{d}}{{dx}}\left({tx(prim)}\right)={tx(integrand)}$",
            "والثابت المضاف لا يغيّر المشتقة",
        ),
        "K",
        antiderivative_check(integrand, prim, pairs),
        essay_ok=False,
        wrong_kinds=kinds,
    )


@unit4("4.1", example=3)
def power_rule_polynomial(rng: random.Random) -> Problem:
    n = rng.choice([2, 3, 4, 5])
    a, b, c = nz(rng, -6, 6) * (n + 1), nz(rng, -5, 5) * 2, nz(rng, -7, 7)
    integrand = a * x**n + b * x + c
    prim = sp.integrate(integrand, x)
    pairs = (
        ("concept", sp.diff(integrand, x)),
        ("formula", a * x ** (n + 1) + b * x**2 + c * x),
        ("partial", prim - c * x + c),
    )
    steps = (
        r"نكامل كل حد بقاعدة القوة: $\int x^n\,dx=\dfrac{x^{n+1}}{n+1}+C$",
        f"${integral(integrand)}={tx(prim)}+C$",
    )
    return integral_problem("4.1", integrand, prim, pairs, steps, "K")


@unit4("4.1", example=2)
def power_rule_roots_and_reciprocals(rng: random.Random) -> Problem:
    """قاعدة القوة بأسس كسرية وسالبة: الجذر والمقلوب يُكتبان قوى أولًا."""
    root = rng.choice([2, 3])
    power = sp.Rational(1, root) + 1
    a, b = nz(rng, -3, 3) * (root + 1), nz(rng, -6, 6)
    integrand = a * x ** sp.Rational(1, root) + b / x**2
    prim = sp.integrate(integrand, x)
    pairs = (
        ("coefficient", a * power * x**power - b / x),
        ("sign", prim + 2 * b / x),
        ("concept", sp.diff(integrand, x)),
    )
    steps = (
        f"نكتب الدالة قوى: ${a}x^{{{tx(sp.Rational(1, root))}}}{signed_coefficient(b)}x^{{-2}}$",
        f"${integral(integrand)}={tx(prim)}+C$",
    )
    return integral_problem("4.1", integrand, prim, pairs, steps, "A")


@unit4("4.1", example=4)
def expand_then_integrate(rng: random.Random) -> Problem:
    """حاصل ضرب يُفك قبل التكامل: تكامل حاصل الضرب ليس حاصل ضرب التكاملين."""
    a, b, c, d = nz(rng, -3, 4), nz(rng, -5, 5), nz(rng, -3, 3), nz(rng, -5, 5)
    u, v = a * x + b, c * x + d
    integrand = sp.expand(u * v)
    prim = sp.integrate(integrand, x)
    pairs = (
        ("formula", sp.integrate(u, x) * sp.integrate(v, x)),
        ("concept", sp.diff(integrand, x)),
        ("partial", prim - b * d * x + b * d),
    )
    steps = (f"نفك الضرب: ${tx(integrand)}$", f"${integral(integrand)}={tx(prim)}+C$")
    return integral_problem("4.1", integrand, prim, pairs, steps, "A", sp.Mul(u, v, evaluate=False))


@unit4("4.1", example=4)
def divide_then_integrate(rng: random.Random) -> Problem:
    """قسمة على $x^2$ تُوزَّع على الحدود قبل التكامل."""
    a, b, c = nz(rng, -4, 4) * 2, nz(rng, -6, 6), nz(rng, -6, 6)
    top = a * x**3 + b * x**2 + c
    integrand = a * x + b + c / x**2
    prim = sp.integrate(integrand, x)
    pairs = (
        ("sign", prim + 2 * c / x),
        ("formula", a * x**2 / 2 + b * x - c / (3 * x**3)),
        ("concept", sp.diff(integrand, x)),
    )
    steps = (f"نقسم كل حد على $x^2$: ${tx(integrand)}$", f"${integral(integrand)}={tx(prim)}+C$")
    shown = sp.Mul(top, sp.Pow(x**2, -1, evaluate=False), evaluate=False)
    return integral_problem("4.1", integrand, prim, pairs, steps, "A", shown)


@unit4("4.1", example=5)
def antiderivative_through_point(rng: random.Random) -> Problem:
    """الدالة الأصلية التي يحقق منحناها شرطًا معطى: الشرط يحدد الثابت."""

    def build() -> tuple | None:
        a, b, c = nz(rng, -3, 3), rng.randint(-4, 4), nz(rng, -6, 6)
        x0, k = rng.choice([-2, -1, 1, 2]), nz(rng, -9, 9)
        bare = a * x**3 + b * x**2 + c * x
        y0 = bare.subs(x, x0) + k
        pairs = (("coefficient", bare + y0), ("sign", bare - k), ("partial", bare))
        return (bare, x0, y0, k, pairs) if differ(bare + k, *(e for _, e in pairs)) else None

    bare, x0, y0, k, pairs = retry(build)
    prim, integrand = bare + k, sp.diff(bare, x)
    answer, wrong, kinds = options(prim, pairs, shown=named("F(x)"))
    return Problem(
        "4.1",
        f"إذا كانت $F'(x)={tx(integrand)}$ وكان $F({x0})={tx(y0)}$ فأوجد $F(x)$.",
        answer,
        wrong,
        (
            f"$F(x)={tx(bare)}+C$",
            f"$F({x0})={tx(bare.subs(x, x0))}+C={tx(y0)}$ فإن $C={tx(k)}$",
            f"$F(x)={tx(prim)}$",
        ),
        "A",
        {
            "type": "initial_value",
            "f": integrand,
            "F": prim,
            "conditions": [(0, x0, y0)],
            "wrongs": [expr for _, expr in pairs],
        },
        wrong_kinds=kinds,
    )


@unit4("4.1", example=5)
def position_from_velocity(rng: random.Random) -> Problem:
    """الموقع من السرعة: الموقع دالة أصلية للسرعة، والموقع الابتدائي يحدد الثابت."""
    a, b, c = rng.randint(1, 3), rng.randint(-4, 4), rng.randint(0, 6)
    s0, end = rng.randint(1, 10), rng.randint(2, 4)
    v = 3 * a * t**2 + 2 * b * t + c
    s = a * t**3 + b * t**2 + c * t + s0
    value = s.subs(t, end)
    wrong, kinds = tagged_wrongs(
        value,
        ("concept", v.subs(t, end)),
        ("partial", value - s0),
        ("formula", sp.diff(v, t).subs(t, end)),
    )
    return Problem(
        "4.1",
        f"يتحرك جسيم على خط مستقيم بسرعة $v(t)={tx(v)}$ متر لكل ثانية، وموقعه الابتدائي $s(0)={s0}$ متر. "
        f"أوجد موقعه عند $t={end}$.",
        m(value),
        wrong,
        (
            f"$s(t)={integral(v, 't')}={tx(s - s0)}+C$",
            f"$s(0)={s0}$ فإن $C={s0}$",
            f"$s({end})={tx(value)}$ متر",
        ),
        "A",
        {"type": "motion", "v": v, "s0": s0, "T": end, "value": value},
        wrong_kinds=kinds,
    )


@unit4("4.1", example=5)
def function_from_second_derivative(rng: random.Random) -> Problem:
    """تكاملان متتاليان وشرطان: كل تكامل يضيف ثابتًا يحدده شرط."""

    def build() -> tuple | None:
        a, b = nz(rng, -2, 2), rng.randint(-3, 3)
        c1, c0 = nz(rng, -5, 5), nz(rng, -6, 6)
        x1 = rng.choice([-1, 1, 2])
        prim = a * x**3 + b * x**2 + c1 * x + c0
        slope, height = sp.diff(prim, x).subs(x, x1), prim.subs(x, x1)
        pairs = (
            ("partial", prim - c0),
            ("coefficient", a * x**3 + b * x**2 + slope * x + height),
            ("sign", prim - 2 * c0),
        )
        ok = differ(prim, *(e for _, e in pairs))
        return (prim, c1, c0, x1, slope, height, pairs) if ok else None

    prim, c1, c0, x1, slope, height, pairs = retry(build)
    second = sp.expand(sp.diff(prim, x, 2))
    answer, wrong, kinds = options(prim, pairs, shown=named("f(x)"))
    return Problem(
        "4.1",
        f"إذا كانت $f''(x)={tx(second)}$ وكان $f'({x1})={tx(slope)}$ و$f({x1})={tx(height)}$ فأوجد $f(x)$.",
        answer,
        wrong,
        (
            f"$f'(x)={tx(sp.integrate(second, x))}+C_1$، ومن $f'({x1})={tx(slope)}$ نجد $C_1={tx(c1)}$",
            f"$f(x)={tx(prim - c0)}+C_2$، ومن $f({x1})={tx(height)}$ نجد $C_2={tx(c0)}$",
            f"$f(x)={tx(prim)}$",
        ),
        "R",
        {
            "type": "initial_value",
            "f": second,
            "order": 2,
            "F": prim,
            "conditions": [(1, x1, slope), (0, x1, height)],
            "wrongs": [expr for _, expr in pairs],
        },
        wrong_kinds=kinds,
    )


@unit4("4.1", example=1)
def find_an_antiderivative(rng: random.Random) -> Problem:
    """مهارة المثال 1 مقالية: استنتاج دالة أصلية لدالة قوة (حد واحد) أو $a\\,e^{x}$ بعكس الاشتقاق، بلا رمز التكامل
    (رمزه وقاعدة القوة للمثال 2). الجواب دالة مسماة بلا ثابت، وأي ثابت يُضاف إليها يبقيها أصلية."""

    def build() -> tuple | None:
        if rng.random() < 0.5:
            n = rng.choice([2, 3, 4, 5])
            a = nz(rng, -5, 5) * (n + 1)
            integrand, prim = a * x**n, sp.Rational(a, n + 1) * x ** (n + 1)
            pairs = (
                ("concept", sp.diff(integrand, x)),
                ("formula", a * x ** (n + 1)),
                ("coefficient", sp.Rational(a, n) * x ** (n + 1)),
            )
            steps = (
                rf"نبحث عن دالة مشتقتها $f(x)={tx(integrand)}$: نرفع الأس بواحد فيصير ${n + 1}$ ونقسم المعامل عليه",
                rf"$\dfrac{{d}}{{dx}}\left({tx(prim)}\right)={tx(integrand)}$",
            )
        else:
            a = nz(rng, -6, 6)
            integrand, prim = a * sp.exp(x), a * sp.exp(x)
            pairs = (
                ("sign", -a * sp.exp(x)),
                ("formula", a * sp.exp(x + 1) / (x + 1)),
                ("coefficient", a * x * sp.exp(x)),
            )
            steps = (
                r"مشتقة $e^{x}$ هي $e^{x}$ نفسها، فالدالة الأصلية لـ $a\,e^{x}$ هي $a\,e^{x}$",
                rf"$\dfrac{{d}}{{dx}}\left({tx(prim)}\right)={tx(integrand)}$",
            )
        return (integrand, prim, pairs, steps) if differ(prim, *(e for _, e in pairs)) else None

    integrand, prim, pairs, steps = retry(build)
    answer, wrong, kinds = options(prim, pairs, shown=named("F(x)"))
    return Problem(
        "4.1",
        f"أوجد دالة أصلية للدالة $f(x)={tx(integrand)}$.",
        answer,
        wrong,
        (*steps, "وأي ثابت يُضاف إلى $F(x)$ تبقى مشتقتها $f(x)$، فهي دالة أصلية أيضًا"),
        "K",
        antiderivative_check(integrand, prim, pairs),
        mcq_stem=f"أيّ مما يأتي دالة أصلية للدالة $f(x)={tx(integrand)}$؟",
        wrong_kinds=kinds,
    )


@unit4("4.1", example=1)
def antiderivative_coefficient(rng: random.Random) -> Problem:
    """معامل يجعل $kx^{n+1}$ دالة أصلية لدالة قوة معطاة: المشتقة تُساوى بالدالة."""

    def build() -> tuple | None:
        n = rng.choice([2, 3, 4, 5])
        k = nz(rng, -5, 5)
        c = k * (n + 1)
        values = (k, -k, c, sp.Rational(c, n), c * n)
        if len(set(values)) != len(values):
            return None
        pairs = (
            ("formula", c * x ** (n + 1)),
            ("coefficient", sp.Rational(c, n) * x ** (n + 1)),
            ("concept", c * n * x ** (n + 1)),
        )
        return n, k, c, pairs

    n, k, c, pairs = retry(build)
    integrand, prim = c * x**n, k * x ** (n + 1)
    answer, wrong, kinds = options(prim, pairs, shown=lambda expr: f"$k={tx(expr.coeff(x, n + 1))}$")
    return Problem(
        "4.1",
        f"أوجد قيمة $k$ التي تجعل $F(x)=k{raised('x', n + 1)}$ دالة أصلية للدالة $f(x)={tx(integrand)}$.",
        answer,
        wrong,
        (
            f"$F'(x)={n + 1}k{raised('x', n)}$ ونساويها بـ $f(x)={tx(integrand)}$",
            f"${n + 1}k={c}$",
            f"$k={k}$",
        ),
        "A",
        antiderivative_check(integrand, prim, pairs),
        wrong_kinds=kinds,
    )


# ---------------------------------------------------------------------------------------------------------------
# 4.2 قواعد تكامل الدوال


def ln_abs(inner: sp.Expr) -> sp.Expr:
    return sp.log(sp.Abs(inner))


def coef(k: Any) -> str:
    """معامل يسبق رمزًا («$3\\int$»): الواحد لا يُكتب، وسالب الواحد إشارته وحدها."""
    return {1: "", -1: "-"}.get(int(k), tx(k)) if sp.Integer(k) == k else tx(k)


@unit4("4.2", example=1)
def exponential_linear_exponent(rng: random.Random) -> Problem:
    """أس خطي: يُقسم على معامل المتغير في الأس، والمعامل الثابت يبقى خارج التكامل."""
    a, b, k = rng.choice([2, 3, 4, -2, -3]), rng.randint(-5, 5), nz(rng, -6, 6)
    inner = a * x + b
    integrand = k * sp.exp(inner)
    prim = sp.Rational(k, a) * sp.exp(inner)
    pairs = (
        ("coefficient", k * sp.exp(inner)),
        ("formula", k * a * sp.exp(inner)),
        ("sign", -prim),
    )
    steps = (
        rf"$\int e^{{{tx(inner)}}}\,dx=\dfrac{{1}}{{{a}}}e^{{{tx(inner)}}}+C$",
        f"${integral(integrand)}={tx(prim)}+C$",
    )
    return integral_problem("4.2", integrand, prim, pairs, steps, "K")


@unit4("4.2", example=2)
def revenue_from_marginal(rng: random.Random) -> Problem:
    """الإيراد من الإيراد الحدي: تكامل دالة أسية، والثابت من انعدام الإيراد قبل البيع $R(0)=0$."""
    c, d = rng.choice(range(10, 100, 10)), rng.choice([2, 4, 5, 10])
    rate = c * sp.exp(-x / d)
    bare = -c * d * sp.exp(-x / d)
    prim = bare + c * d
    pairs = (
        ("partial", bare),
        ("coefficient", sp.Rational(c, d) * (1 - sp.exp(-x / d))),
        ("sign", c * d * (1 + sp.exp(-x / d))),
    )
    answer, wrong, kinds = options(prim, pairs, shown=named("R(x)"))
    return Problem(
        "4.2",
        f"الإيراد الحدي لشركة $R'(x)={tx(rate)}$ ريالًا، والإيراد منعدم قبل البيع $R(0)=0$. أوجد دالة الإيراد $R(x)$.",
        answer,
        wrong,
        (
            f"$R(x)={integral(rate)}={tx(bare)}+C$",
            f"$R(0)={tx(bare.subs(x, 0))}+C=0$ فإن $C={c * d}$",
            f"$R(x)={tx(prim)}$",
        ),
        "A",
        {
            "type": "initial_value",
            "f": rate,
            "F": prim,
            "conditions": [(0, 0, 0)],
            "wrongs": [e for _, e in pairs],
        },
        wrong_kinds=kinds,
    )


@unit4("4.2", example=3)
def exponential_and_reciprocal(rng: random.Random) -> Problem:
    a, b = nz(rng, -6, 6), nz(rng, -6, 6)
    integrand = a * sp.exp(x) + b / x
    prim = a * sp.exp(x) + b * ln_abs(x)
    pairs = (
        ("sign", a * sp.exp(x) - b * ln_abs(x)),
        ("concept", a * sp.exp(x) - b / x**2),
        ("formula", a * sp.exp(x) + b * x),
    )
    steps = (
        r"$\int e^x\,dx=e^x+C$ و$\int \dfrac{1}{x}\,dx=\ln|x|+C$",
        f"${integral(integrand)}={tx(prim)}+C$",
    )
    return integral_problem("4.2", integrand, prim, pairs, steps, "K")


@unit4("4.2", example=4)
def sine_and_cosine(rng: random.Random) -> Problem:
    """الزاوية مضاعف ثابت للمتغير: يُقسم على معاملها."""
    a, b = nz(rng, -6, 6), nz(rng, -6, 6)
    m, n = rng.choice([2, 3, 4]), rng.choice([2, 3, 4])
    integrand = a * sp.sin(m * x) + b * sp.cos(n * x)
    prim = -sp.Rational(a, m) * sp.cos(m * x) + sp.Rational(b, n) * sp.sin(n * x)
    pairs = (
        ("coefficient", -a * sp.cos(m * x) + b * sp.sin(n * x)),
        ("formula", -a * m * sp.cos(m * x) + b * n * sp.sin(n * x)),
        ("sign", sp.Rational(a, m) * sp.cos(m * x) + sp.Rational(b, n) * sp.sin(n * x)),
    )
    steps = (
        rf"$\int \sin {m}x\,dx=-\dfrac{{1}}{{{m}}}\cos {m}x+C$ و$\int \cos {n}x\,dx=\dfrac{{1}}{{{n}}}\sin {n}x+C$",
        f"${integral(integrand)}={tx(prim)}+C$",
    )
    return integral_problem("4.2", integrand, prim, pairs, steps, "K")


@unit4("4.2", example=4)
def trig_derivative_rules(rng: random.Random) -> Problem:
    """مربع القاطع بزاوية مضاعفة مع جيب: كل حد يُقسم على معامل زاويته."""
    a, b = nz(rng, -6, 6), nz(rng, -6, 6)
    m, n = rng.choice([2, 3]), rng.choice([1, 2, 3])
    integrand = a * sp.sec(m * x) ** 2 + b * sp.sin(n * x)
    first, second = sp.Rational(a, m) * sp.tan(m * x), -sp.Rational(b, n) * sp.cos(n * x)
    prim = first + second
    pairs = (
        ("coefficient", a * sp.tan(m * x) - b * sp.cos(n * x)),
        ("formula", a * m * sp.tan(m * x) - b * n * sp.cos(n * x)),
        ("sign", first - second),
    )
    steps = (
        rf"$\int \sec^2 {m}x\,dx=\dfrac{{1}}{{{m}}}\tan {m}x+C$",
        f"${integral(integrand)}={tx(prim)}+C$",
    )
    return integral_problem("4.2", integrand, prim, pairs, steps, "A")


@unit4("4.2", example=5)
def identity_before_integrating(rng: random.Random) -> Problem:
    """حد قوة وحاصل ضرب مثلثي يصير بمتطابقة ضعف الزاوية فرقًا: $(\\cos x-\\sin x)(\\cos x+\\sin x)=\\cos 2x$."""
    r, p, n = nz(rng, -3, 3), nz(rng, -4, 4), rng.randint(1, 3)
    power = r * (n + 1) * x**n
    shown = rf"\left({tx(power)}{2 * p:+d}(\cos x-\sin x)(\cos x+\sin x)\right)"
    integrand = power + 2 * p * sp.cos(2 * x)
    prim = r * x ** (n + 1) + p * sp.sin(2 * x)
    pairs = (
        ("coefficient", r * x ** (n + 1) + 2 * p * sp.sin(2 * x)),
        ("sign", r * x ** (n + 1) - p * sp.sin(2 * x)),
        ("concept", r * x ** (n + 1) - p * sp.cos(2 * x)),
    )
    steps = (
        r"$(\cos x-\sin x)(\cos x+\sin x)=\cos^2 x-\sin^2 x=\cos 2x$",
        f"${integral(shown)}={tx(prim)}+C$",
    )
    return integral_problem("4.2", integrand, prim, pairs, steps, "R", shown)


# ---------------------------------------------------------------------------------------------------------------
# 4.3 التكامل بالتعويض


@unit4("4.3", example=1)
def substitution_polynomial_chain(rng: random.Random) -> Problem:
    """$x$ مضروبًا في قوة أو جذر لمقدار تربيعي: مشتقة المقدار الداخلي في المكامل إلا ثابتًا يُعدَّل."""
    a, b, n = rng.choice([1, 2, 3]), nz(rng, -6, 6), rng.choice([2, 3, 4, sp.Rational(1, 2)])
    q = nz(rng, -3, 3)
    inner = a * x**2 + b
    k = q * 2 * a * (n + 1)
    integrand = k * x * inner**n
    prim = q * inner ** (n + 1)
    pairs = (
        ("coefficient", q * 2 * a * inner ** (n + 1)),
        ("partial", k * x * inner ** (n + 1) / (n + 1)),
        ("sign", -prim),
    )
    steps = (
        f"$u={tx(inner)}$ و$du={2 * a}x\\,dx$",
        f"${integral(integrand)}={coef(sp.Rational(k, 2 * a))}\\int u^{{{n}}}\\,du={tx(prim)}+C$",
    )
    return integral_problem("4.3", integrand, prim, pairs, steps, "A")


@unit4("4.3", example=1)
def substitution_linear_inside(rng: random.Random) -> Problem:
    """دالة معروفة لمقدار خطي: $u=bx+c$ ثم القسمة على $b$."""
    b, c = rng.choice([2, 3, 4]), nz(rng, -5, 5)
    q = nz(rng, -4, 4)
    inner = b * x + c
    outer, prim_outer = rng.choice([(sp.cos, sp.sin), (sp.exp, sp.exp), (sp.sin, lambda u: -sp.cos(u))])
    integrand = q * b * outer(inner)
    prim = q * prim_outer(inner)
    pairs = (
        ("coefficient", q * b * prim_outer(inner)),
        ("formula", q * b**2 * prim_outer(inner)),
        ("sign", -prim),
    )
    steps = (
        f"$u={tx(inner)}$ و$du={b}\\,dx$",
        f"${integral(integrand)}={tx(prim)}+C$",
    )
    return integral_problem("4.3", integrand, prim, pairs, steps, "K")


@unit4("4.3", example=1)
def substitution_power_of_linear(rng: random.Random) -> Problem:
    n, b, c = rng.randint(3, 5), rng.choice([2, 3, -2]), nz(rng, -5, 5)
    q = nz(rng, -3, 3)
    inner = b * x + c
    k = q * b * (n + 1)
    integrand = k * inner**n
    prim = q * inner ** (n + 1)
    pairs = (
        ("coefficient", q * b * inner ** (n + 1)),
        ("formula", q * b**2 * inner ** (n + 1)),
        ("concept", k * n * b * inner ** (n - 1)),
    )
    steps = (
        f"$u={tx(inner)}$ و$du={b}\\,dx$",
        f"${integral(integrand)}=\\dfrac{{{k}}}{{{b}}}\\cdot\\dfrac{{u^{{{n + 1}}}}}{{{n + 1}}}+C={tx(prim)}+C$",
    )
    return integral_problem("4.3", integrand, prim, pairs, steps, "K")


@unit4("4.3", example=2)
def substitution_logarithm(rng: random.Random) -> Problem:
    """البسط مضاعف لمشتقة المقام: التكامل لوغاريتم المقام."""
    a, b, c, k = rng.choice([1, 2, 3]), nz(rng, -5, 5), nz(rng, -6, 6), nz(rng, -4, 4)
    q = a * x**2 + b * x + c
    top = sp.expand(k * sp.diff(q, x))
    integrand = top / q
    prim = k * ln_abs(q)
    pairs = (
        ("formula", k * ln_abs(sp.diff(q, x))),
        ("sign", -prim),
        ("coefficient", top * ln_abs(q)),
    )
    steps = (
        f"$u={tx(q)}$ و$du=({tx(sp.diff(q, x))})\\,dx$",
        f"${integral(integrand)}={coef(k)}\\int \\dfrac{{du}}{{u}}={tx(prim)}+C$",
    )
    return integral_problem("4.3", integrand, prim, pairs, steps, "A")


@unit4("4.3", example=3)
def substitution_exponential(rng: random.Random) -> Problem:
    a, q = rng.choice([1, 2, 3, -1]), nz(rng, -4, 4)
    inner = a * x**2
    k = 2 * a * q
    integrand = k * x * sp.exp(inner)
    prim = q * sp.exp(inner)
    pairs = (
        ("coefficient", k * sp.exp(inner)),
        ("formula", k * x**2 * sp.exp(inner) / 2),
        ("sign", -prim),
    )
    steps = (
        f"$u={tx(inner)}$ و$du={2 * a}x\\,dx$",
        f"${integral(integrand)}={coef(q)}\\int e^u\\,du={tx(prim)}+C$",
    )
    return integral_problem("4.3", integrand, prim, pairs, steps, "A")


@unit4("4.3", example=4)
def substitution_trig_power(rng: random.Random) -> Problem:
    n, q = rng.randint(2, 5), nz(rng, -3, 3)
    k = q * (n + 1)
    if rng.random() < 0.5:
        integrand, prim, u, du = (
            k * sp.sin(x) ** n * sp.cos(x),
            q * sp.sin(x) ** (n + 1),
            r"\sin x",
            r"\cos x",
        )
    else:
        integrand, prim, u, du = (
            k * sp.cos(x) ** n * sp.sin(x),
            -q * sp.cos(x) ** (n + 1),
            r"\cos x",
            r"-\sin x",
        )
    pairs = (
        ("sign", -prim),
        ("coefficient", (n + 1) * prim),
        ("concept", sp.diff(integrand, x)),
    )
    steps = (f"$u={u}$ و$du={du}\\,dx$", f"${integral(integrand)}={tx(prim)}+C$")
    return integral_problem("4.3", integrand, prim, pairs, steps, "A")


@unit4("4.3", example=5)
def substitution_with_back_substitution(rng: random.Random) -> Problem:
    """$x\\sqrt{x+a}$: بعد التعويض تُكتب $x$ بدلالة $u$ أيضًا."""
    a, k = nz(rng, -3, 4), nz(rng, -3, 3)
    u = x + a
    integrand = k * x * sp.sqrt(u)
    prim = k * (sp.Rational(2, 5) * u ** sp.Rational(5, 2) - sp.Rational(2 * a, 3) * u ** sp.Rational(3, 2))
    pairs = (
        ("partial", k * sp.Rational(2, 5) * u ** sp.Rational(5, 2)),
        (
            "sign",
            k * (sp.Rational(2, 5) * u ** sp.Rational(5, 2) + sp.Rational(2 * a, 3) * u ** sp.Rational(3, 2)),
        ),
        ("formula", k * x**2 / 2 * sp.Rational(2, 3) * u ** sp.Rational(3, 2)),
    )
    steps = (
        f"$u={tx(u)}$ فإن $x=u{-a:+d}$ و$du=dx$",
        f"${integral(integrand)}={coef(k)}\\int (u{-a:+d})u^{{1/2}}\\,du={coef(k)}\\int (u^{{3/2}}{signed_coefficient(-a)}u^{{1/2}})\\,du$",
        f"$={tx(prim)}+C$",
    )
    return integral_problem("4.3", sp.expand(integrand), prim, pairs, steps, "R", integrand)


@unit4("4.3", example=5)
def back_substitution_given_u(rng: random.Random) -> Problem:
    """$x\\sqrt{x+a}$ أو $\\frac{x}{\\sqrt{x+a}}$ والتعويض $u=x+a$ معطى في السؤال: تبقى كتابة $x=u-a$ والتوزيع وتكامل
    القوى الكسرية (تطبيق؛ اختيار التعويض نفسه في `substitution_with_back_substitution`). صيغة المسار الأساسي وواجب المثال
    في باقة الحصة (قرار المالك 2026-12-07)."""
    a, k = nz(rng, -3, 5), rng.choice([1, 2, 3])  # a≥-3: مجال $x>-a$ فيه ثلاث نقاط فحص عددي على الأقل
    p = rng.choice([sp.Rational(1, 2), sp.Rational(-1, 2)])
    u = x + a
    integrand = k * x * u**p
    prim = k * (u ** (p + 2) / (p + 2) - a * u ** (p + 1) / (p + 1))
    pairs = (
        ("partial", k * u ** (p + 2) / (p + 2)),
        ("sign", k * (u ** (p + 2) / (p + 2) + a * u ** (p + 1) / (p + 1))),
        ("formula", k * x**2 / 2 * u ** (p + 1) / (p + 1)),
    )
    answer, wrong, kinds = options(prim, pairs)
    steps = (
        f"$u={tx(u)}$ فإن $x=u{-a:+d}$ و$du=dx$",
        f"${integral(integrand)}={coef(k)}\\int (u{-a:+d})u^{{{p}}}\\,du"
        f"={coef(k)}\\int (u^{{{p + 1}}}{signed_coefficient(-a)}u^{{{p}}})\\,du$",
        f"$={tx(prim)}+C$",
    )
    return Problem(
        "4.3",
        f"باستعمال التعويض $u={tx(u)}$، أوجد ${integral(integrand)}$.",
        answer,
        wrong,
        steps,
        "A",
        antiderivative_check(integrand, prim, pairs),
        wrong_kinds=kinds,
    )


# ---------------------------------------------------------------------------------------------------------------
# 4.4 التكامل بالأجزاء


@unit4("4.4", example=2)
def parts_x_exponential(rng: random.Random) -> Problem:
    a, q = rng.choice([1, 2, 3, -1, -2]), nz(rng, -3, 3)
    k = q * a**2
    integrand = k * x * sp.exp(a * x)
    prim = q * a * x * sp.exp(a * x) - q * sp.exp(a * x)
    pairs = (
        ("sign", q * a * x * sp.exp(a * x) + q * sp.exp(a * x)),
        ("partial", q * a * x * sp.exp(a * x)),
        ("formula", k * x**2 * sp.exp(a * x) / (2 * a)),
    )
    steps = (
        f"نُخرج الثابت ${k}$، ثم $u=x$ و$dv=e^{{{tx(a * x)}}}\\,dx$، فإن $du=dx$ و$v={tx(sp.exp(a * x) / a)}$",
        r"$\int u\,dv=uv-\int v\,du$",
        f"${integral(integrand)}={tx(prim)}+C$",
    )
    return integral_problem("4.4", integrand, prim, pairs, steps, "K")


@unit4("4.4", example=1)
def parts_x_trig(rng: random.Random) -> Problem:
    a, q = rng.choice([1, 2, 3]), nz(rng, -3, 3)
    k = q * a**2
    if rng.random() < 0.5:
        integrand = k * x * sp.cos(a * x)
        first, second = q * a * x * sp.sin(a * x), q * sp.cos(a * x)
        wrong_formula = k * x**2 * sp.sin(a * x) / (2 * a)
    else:
        integrand = k * x * sp.sin(a * x)
        first, second = -q * a * x * sp.cos(a * x), q * sp.sin(a * x)
        wrong_formula = -k * x**2 * sp.cos(a * x) / (2 * a)
    prim = first + second
    pairs = (("sign", first - second), ("partial", first), ("formula", wrong_formula))
    steps = (
        f"نُخرج الثابت ${k}$، ثم $u=x$ و$dv$ الدالة المثلثية، فإن $du=dx$",
        r"$\int u\,dv=uv-\int v\,du$",
        f"${integral(integrand)}={tx(prim)}+C$",
    )
    return integral_problem("4.4", integrand, prim, pairs, steps, "A")


@unit4("4.4", example=3)
def parts_logarithm_alone(rng: random.Random) -> Problem:
    """لوغاريتم وحده: $dv=dx$، والمقدار داخله $bx$ يختصر في $du$."""
    k, b = nz(rng, -6, 6), rng.choice([1, 2, 3, 5])
    log = sp.log(b * x)
    integrand = k * log
    prim = k * x * log - k * x
    pairs = (("concept", k / x), ("partial", k * x * log), ("sign", k * x * log + k * x))
    steps = (
        rf"$u={tx(log)}$ و$dv=dx$، فإن $du=\dfrac{{1}}{{x}}\,dx$ و$v=x$",
        rf"${integral(integrand)}={coef(k)}\left(x{tx(log)}-\int dx\right)={tx(prim)}+C$",
    )
    return integral_problem("4.4", integrand, prim, pairs, steps, "A")


@unit4("4.4", example=4)
def parts_twice(rng: random.Random) -> Problem:
    """التكامل بالأجزاء مرتين: $x^2$ مع دالة أسية، ومعامل الأس يدخل كل حد."""
    q, a = nz(rng, -4, 4), rng.choice([1, -1, 2, -2])
    other = sp.exp(a * x)
    integrand = q * a**3 * x**2 * other
    prim = sp.expand(q * other * (a**2 * x**2 - 2 * a * x + 2))
    pairs = (
        ("partial", sp.expand(q * other * (a**2 * x**2 - 2 * a * x))),
        ("sign", sp.expand(q * other * (a**2 * x**2 + 2 * a * x + 2))),
        ("formula", q * a**3 * x**3 * other / 3),
    )
    steps = (
        f"$u={tx(q * a**3 * x**2)}$ و$dv={tx(other)}\\,dx$ ثم بالأجزاء مرة ثانية للتكامل الباقي",
        f"${integral(integrand)}={tx(prim)}+C$",
    )
    return integral_problem("4.4", integrand, prim, pairs, steps, "R")


@unit4("4.4", example=5)
def parts_tabular(rng: random.Random) -> Problem:
    """بالجدول: تُشتق القوة التكعيبية حتى الصفر وتُكامل الدالة المثلثية أربع مرات، والإشارات تتناوب."""
    q, a, trig = nz(rng, -4, 4), rng.choice([1, 2]), rng.choice([sp.sin, sp.cos])
    u, dv = q * a**4 * x**3, trig(a * x)
    antiderivatives, v = [], dv
    for _ in range(4):
        v = sp.integrate(v, x)
        antiderivatives.append(v)
    terms = [sp.diff(u, x, i) * v for i, v in enumerate(antiderivatives)]
    prim = sp.expand(sum((-1) ** i * term for i, term in enumerate(terms)))
    pairs = (
        ("sign", sp.expand(sum(terms))),
        ("partial", sp.expand(sum((-1) ** i * term for i, term in enumerate(terms[:3])))),
        ("formula", u * x * dv / 4),
    )
    steps = (
        f"بالجدول: نشتق ${tx(u)}$ حتى الصفر، ونكامل ${tx(dv)}$ أربع مرات",
        "نضرب قطريًا والإشارات تتناوب $+,-,+,-$",
        f"${integral(u * dv)}={tx(prim)}+C$",
    )
    return integral_problem("4.4", u * dv, prim, pairs, steps, "R")


# ---------------------------------------------------------------------------------------------------------------
# 4.5 التكامل بالكسور الجزئية


def two_roots(rng: random.Random) -> tuple[int, int]:
    r = rng.randint(-5, 5)
    return r, rng.choice([s for s in range(-5, 6) if s != r])


def over(top: sp.Expr, bottom: sp.Expr) -> sp.Expr:
    """كسر يُعرض كما بُني: البسط مفكوكًا والمقام كما هو، بلا تبسيط ولا اختصار."""
    return sp.Mul(top, sp.Pow(bottom, -1, evaluate=False), evaluate=False)


@unit4("4.5", example=1)
def decompose_two_linear(rng: random.Random) -> Problem:
    def build() -> tuple | None:
        (r, s), a, b = two_roots(rng), nz(rng, -6, 6), nz(rng, -6, 6)
        wrongs = (("swap", (b, a)), ("sign", (-a, -b)), ("coefficient", (a * (r - s), b * (s - r))))
        found = {(a, b), *(pair for _, pair in wrongs)}
        return (r, s, a, b, wrongs) if len(found) == 4 else None

    r, s, a, b, wrongs = retry(build)
    top = sp.expand(a * (x - s) + b * (x - r))
    den = sp.Mul(x - r, x - s, evaluate=False)

    def shown(pair: tuple[int, int]) -> str:
        return f"$A={pair[0]}$، $B={pair[1]}$"

    wrong, kinds = tagged_wrongs(shown((a, b)), *[(kind, shown(pair)) for kind, pair in wrongs])
    return Problem(
        "4.5",
        f"إذا كان ${tx(over(top, den))}=\\dfrac{{A}}{{{tx(x - r)}}}+\\dfrac{{B}}{{{tx(x - s)}}}$ فأوجد قيمتي $A$ و$B$.",
        shown((a, b)),
        wrong,
        (
            f"${tx(top)}=A({tx(x - s)})+B({tx(x - r)})$",
            f"نعوّض $x={r}$: ${tx(top.subs(x, r))}=A({r - s})$ فإن $A={a}$",
            f"نعوّض $x={s}$: ${tx(top.subs(x, s))}=B({s - r})$ فإن $B={b}$",
        ),
        "K",
        {
            "type": "partial_fraction",
            "top": top,
            "roots": (r, s),
            "A": a,
            "B": b,
            "wrongs": [p for _, p in wrongs],
        },
        wrong_kinds=kinds,
    )


@unit4("4.5", example=2)
def partial_fractions_two_linear(rng: random.Random) -> Problem:
    """أحد العاملين معامل متغيره ليس واحدًا: يُقسم لوغاريتم كسره على ذلك المعامل."""

    def build() -> tuple | None:
        p, m, s = rng.choice([2, 3]), nz(rng, -5, 5), rng.randint(-4, 4)
        a, b = nz(rng, -4, 4), nz(rng, -5, 5)
        return (p, m, s, a, b) if m % p != 0 else None  # عامل لا يُختزل، فجذره كسر لا يساوي s

    p, m, s, a, b = retry(build)
    first, second = p * x + m, x - s
    top = sp.expand(p * a * second + b * first)
    den = sp.expand(first * second)
    integrand = p * a / first + b / second
    prim = a * ln_abs(first) + b * ln_abs(second)
    pairs = (
        ("coefficient", p * a * ln_abs(first) + b * ln_abs(second)),
        ("sign", a * ln_abs(first) - b * ln_abs(second)),
        ("partial", a * ln_abs(first)),
    )
    steps = (
        f"${tx(den)}=({tx(first)})({tx(second)})$",
        f"${tx(over(top, den))}={tx(integrand)}$",
        rf"معامل $x$ في ${tx(first)}$ هو ${p}$: $\int \dfrac{{{p * a}}}{{{tx(first)}}}\,dx={tx(a * ln_abs(first))}+C$",
        f"${integral(over(top, den))}={tx(prim)}+C$",
    )
    return integral_problem("4.5", integrand, prim, pairs, steps, "A", over(top, den))


@unit4("4.5", example=3)
def partial_fractions_repeated_factor(rng: random.Random) -> Problem:
    """عامل مكرر: كسر لكل قوة منه، والكسر ذو المربع تكامله قوة لا لوغاريتم."""

    def build() -> tuple | None:
        (r, s), a, b, c = two_roots(rng), rng.randint(-4, 4), nz(rng, -4, 4), nz(rng, -4, 4)
        prim = a * ln_abs(x - r) - b / (x - r) + c * ln_abs(x - s)
        pairs = (
            ("formula", (a + b) * ln_abs(x - r) + c * ln_abs(x - s)),
            ("sign", a * ln_abs(x - r) + b / (x - r) + c * ln_abs(x - s)),
            ("partial", a * ln_abs(x - r) + c * ln_abs(x - s)),
        )
        texts = {tx(prim), *(tx(e) for _, e in pairs)}
        return (r, s, a, b, c, prim, pairs) if len(texts) == 4 else None

    r, s, a, b, c, prim, pairs = retry(build)
    top = sp.expand(a * (x - r) * (x - s) + b * (x - s) + c * (x - r) ** 2)
    den = sp.Mul((x - r) ** 2, x - s, evaluate=False)
    integrand = a / (x - r) + b / (x - r) ** 2 + c / (x - s)
    steps = (
        f"${tx(over(top, den))}=\\dfrac{{A}}{{{tx(x - r)}}}+\\dfrac{{B}}{{{tx((x - r) ** 2)}}}+\\dfrac{{C}}{{{tx(x - s)}}}$",
        f"$A={a}$، $B={b}$، $C={c}$",
        f"${integral(over(top, den))}={tx(prim)}+C$",
    )
    return integral_problem("4.5", integrand, prim, pairs, steps, "R", over(top, den))


@unit4("4.5", example=4)
def divide_before_partial_fractions(rng: random.Random) -> Problem:
    """درجة البسط لا تقل عن درجة المقام: القسمة أولًا ثم الكسر الباقي."""

    def build() -> tuple | None:
        a, b, c, r = rng.choice([1, 2]), rng.randint(-5, 5), rng.randint(-6, 6), nz(rng, -4, 4)
        rest = a * r**2 + b * r + c
        quotient = a * x + (b + a * r)
        bare = sp.integrate(quotient, x)
        prim = bare + rest * ln_abs(x - r)
        pairs = (
            ("partial", bare),
            ("sign", bare - rest * ln_abs(x - r)),
            ("coefficient", bare + ln_abs(x - r)),
        )
        ok = rest not in (0, 1) and len({tx(prim), *(tx(e) for _, e in pairs)}) == 4
        return (a, b, c, r, rest, quotient, prim, pairs) if ok else None

    a, b, c, r, rest, quotient, prim, pairs = retry(build)
    top = a * x**2 + b * x + c
    integrand = quotient + rest / (x - r)
    steps = (
        f"بالقسمة: ${tx(over(top, x - r))}={tx(quotient)}+\\dfrac{{{rest}}}{{{tx(x - r)}}}$",
        f"${integral(over(top, x - r))}={tx(prim)}+C$",
    )
    return integral_problem("4.5", integrand, prim, pairs, steps, "R", over(top, x - r))


@unit4("4.5", example=5)
def partial_fractions_three_factors(rng: random.Random) -> Problem:
    """مقام تكعيبي يُحلَّل بفرق مربعين إلى ثلاثة عوامل خطية، وثوابته الثلاثة بتعويض أصفاره."""

    def build() -> tuple | None:
        c, a, b, d = rng.choice([1, 2, 3]), nz(rng, -4, 4), nz(rng, -4, 4), nz(rng, -4, 4)
        prim = a * ln_abs(x) + b * ln_abs(x - c) + d * ln_abs(x + c)
        pairs = (
            ("swap", a * ln_abs(x) + d * ln_abs(x - c) + b * ln_abs(x + c)),
            ("sign", a * ln_abs(x) + b * ln_abs(x - c) - d * ln_abs(x + c)),
            ("partial", b * ln_abs(x - c) + d * ln_abs(x + c)),
        )
        return (c, a, b, d, prim, pairs) if differ(prim, *(e for _, e in pairs)) else None

    c, a, b, d, prim, pairs = retry(build)
    top = sp.expand(a * (x - c) * (x + c) + b * x * (x + c) + d * x * (x - c))
    den = x**3 - c**2 * x
    integrand = a / x + b / (x - c) + d / (x + c)
    steps = (
        f"${tx(den)}=x({tx(x**2 - c**2)})=x({tx(x - c)})({tx(x + c)})$",
        f"${tx(over(top, den))}=\\dfrac{{A}}{{x}}+\\dfrac{{B}}{{{tx(x - c)}}}+\\dfrac{{C}}{{{tx(x + c)}}}$",
        f"نعوّض $x=0$ و$x={c}$ و$x={-c}$: $A={a}$، $B={b}$، $C={d}$",
        f"${integral(over(top, den))}={tx(prim)}+C$",
    )
    return integral_problem("4.5", integrand, prim, pairs, steps, "R", over(top, den))
