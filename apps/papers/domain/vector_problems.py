"""صيغ الوحدة 6 من الثاني عشر العلمي، الفصل الثاني: المتجهات في المستوى وفي الفضاء.

البناء كما في الوحدتين 4 و5: المعاملات أعداد صحيحة تُختار أولًا ثم يُبنى منها السؤال. الحقل check يحمل معطيات السؤال كما
كُتبت (النقاط والمتجهات والمقادير، والزوايا بالدرجات، والاتجاه الجغرافي بمحوريه)، فيحسب اختبار مستقل الجواب منها بطريق غير
طريق المولّد: الزاوية من atan2 لا من معكوس جيب التمام، ومتجه الوحدة بخاصيتيه (مقداره والضرب القياسي في الأصل)، والاتجاه
الجغرافي يحوّله الاختبار بنفسه. القيمة المقرَّبة يذكر السؤال منزلتها، ويُفحص الجواب بنصف وحدة منها.

الترميز: الصورة التركيبية $\\langle a, b\\rangle$، والمتجه المسمى بخط عريض $\\mathbf{v}$ ومقداره $|\\mathbf{v}|$، ومتجهات
الوحدة الأساسية $\\mathbf{i}$ و$\\mathbf{j}$ و$\\mathbf{k}$، والقطعة المتجهة بكلماتها («من $A$ إلى $B$») بلا سهم.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from functools import partial
from itertools import combinations, permutations
from math import gcd
from typing import Any

import sympy as sp

from apps.curriculum.courses import GRADE12_S2_SLUG

from .definite_integral_problems import tv
from .generators import Problem, nz, tagged_wrongs, variant
from .integration_problems import retry, tx

unit6 = partial(variant, course=GRADE12_S2_SLUG)
Vector = tuple[Any, ...]
Pairs = tuple[tuple[str, Any], ...]
Made = tuple[str, tuple[str, ...], tuple[str, ...]]
UNITS = (r"\mathbf{i}", r"\mathbf{j}", r"\mathbf{k}")
DEGREE = sp.pi / 180
TENTH = "(قرّب لأقرب عُشر درجة)"
HUNDREDTH = "(قرّب لأقرب جزء من مئة)"
# الاتجاه الجغرافي «$40^\circ$ شرق الشمال»: الزاوية من المحور الأول (الشمال) نحو الثاني (الشرق)
SIDES = {"north": "الشمال", "east": "الشرق", "south": "الجنوب", "west": "الغرب"}
TOWARD = {"north": "شمال", "east": "شرق", "south": "جنوب", "west": "غرب"}


# ---------------------------------------------------------------------------------------------------------------
# حساب المتجهات (بأعداد مضبوطة)


def add(*vectors: Vector) -> Vector:
    return tuple(sum(parts) for parts in zip(*vectors, strict=True))


def scale(k: Any, v: Vector) -> Vector:
    return tuple(k * c for c in v)


def sub(u: Vector, v: Vector) -> Vector:
    return add(u, scale(-1, v))


def dot(u: Vector, v: Vector) -> Any:
    return sum(a * b for a, b in zip(u, v, strict=True))


def norm(v: Vector) -> sp.Expr:
    return sp.sqrt(sum(sp.Integer(c) ** 2 if isinstance(c, int) else c**2 for c in v))


def cross(u: Vector, v: Vector) -> Vector:
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def combine(terms: tuple[tuple[int, Vector], ...]) -> Vector:
    return add(*(scale(k, v) for k, v in terms))


def acos_deg(ratio: Any) -> sp.Expr:
    return sp.acos(ratio) / DEGREE


def atan_deg(ratio: Any) -> sp.Expr:
    return sp.atan(ratio) / DEGREE


def direction_angle(v: Vector) -> sp.Expr:
    """زاوية الاتجاه في المستوى بطريقة الدرس: $\\cos^{-1}$ نسبة المركبة الأفقية إلى المقدار تعطي زاوية في الربعين الأول
    والثاني، وللمركبة الرأسية السالبة يُطرح الناتج من $360^\\circ$."""
    angle = acos_deg(sp.Integer(v[0]) / norm(v))
    return 360 - angle if v[1] < 0 else angle


def cos_deg(angle: float) -> float:
    return math.cos(math.radians(angle))


def sin_deg(angle: float) -> float:
    return math.sin(math.radians(angle))


STANDARD = {"east": 0, "north": 90, "west": 180, "south": 270}


def standard_angle(start: str, toward: str, angle: int) -> int:
    """زاوية الاتجاه مع الشرق (محور $x$ الموجب) للاتجاه الجغرافي «angle من start نحو toward»."""
    base, side = STANDARD[start], STANDARD[toward]
    return base + (1 if (side - base) % 360 == 90 else -1) * angle


def heading_vector(speed: int, start: str, toward: str, angle: int) -> tuple[float, float]:
    """متجه الاتجاه الجغرافي بطريقة الدرس: زاوية الاتجاه مع الشرق ثم المركبتان (عشريًا: الجواب مقرَّب)."""
    theta = math.radians(standard_angle(start, toward, angle))
    return (speed * math.cos(theta), speed * math.sin(theta))


def ivec(rng: random.Random, dim: int, low: int, high: int, nonzero: bool = False) -> Vector:
    return tuple(nz(rng, low, high) if nonzero else rng.randint(low, high) for _ in range(dim))


def parallel(u: Vector, v: Vector) -> bool:
    if len(u) == 2:
        return u[0] * v[1] - u[1] * v[0] == 0
    return all(c == 0 for c in cross(u, v))


def _quadruples(limit: int = 17) -> tuple[tuple[int, int, int, int], ...]:
    """متجهات بمركبات موجبة ومقدار صحيح ($1^2+2^2+2^2=3^2$)؛ تُبدَّل مركباتها وإشاراتها في المولّد."""
    found = []
    for a in range(1, limit):
        for b in range(a, limit):
            for c in range(b, limit):
                n = sp.sqrt(a * a + b * b + c * c)
                if n.is_Integer and n <= limit:
                    found.append((a, b, c, int(n)))
    return tuple(found)


QUADRUPLES = _quadruples()


def integer_length_vector(rng: random.Random) -> tuple[Vector, int]:
    a, b, c, n = rng.choice(QUADRUPLES)
    order = rng.choice(list(permutations((a, b, c))))
    return tuple(rng.choice([1, -1]) * p for p in order), n


# ---------------------------------------------------------------------------------------------------------------
# العرض


def par(value: Any) -> str:
    """قيمة بعد إشارة طرح أو ضرب: السالبة بين قوسين."""
    return rf"\left({tx(value)}\right)" if sp.sympify(value) < 0 else tx(value)


def fixed(value: Any, digits: int) -> str:
    """القيمة مقرّبة إلى digits منزلة بلا أصفار زائدة ($8.1$ لا $8.10$)، والصفر بلا إشارة."""
    text = f"{float(sp.N(value, 30)):.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def rounded(value: Any, digits: int) -> sp.Rational:
    return sp.Rational(fixed(value, digits))


def vec(v: Vector, shown: Callable[[Any], str] = tx) -> str:
    return rf"\langle {', '.join(shown(c) for c in v)}\rangle"


def coords(v: Vector) -> str:
    return f"({', '.join(tx(c) for c in v)})"


def pt(name: str, v: Vector) -> str:
    return f"{name}{coords(v)}"


def bold(name: str) -> str:
    return rf"\mathbf{{{name}}}"


def mag(name: str) -> str:
    return rf"|{bold(name)}|"


def basis(v: Vector) -> str:
    """$3\\mathbf{i}-\\mathbf{j}+\\frac{2}{3}\\mathbf{k}$: المعامل واحد لا يُكتب، والصفري يسقط."""
    text = ""
    for c, unit in zip(v, UNITS, strict=False):
        c = sp.sympify(c)
        if c == 0:
            continue
        term = {1: unit, -1: f"-{unit}"}.get(c, f"{tx(c)}{unit}") if c.is_Integer else f"{tx(c)}{unit}"
        text += term if not text or term.startswith("-") else f"+{term}"
    return text or "0"


def combo(terms: tuple[tuple[int, str], ...]) -> str:
    """$2\\mathbf{u}-3\\mathbf{v}$ من معاملات وأسماء."""
    text = ""
    for k, name in terms:
        term = {1: bold(name), -1: f"-{bold(name)}"}.get(k, f"{k}{bold(name)}")
        text += term if not text or term.startswith("-") else f"+{term}"
    return text


def degrees(value: int) -> str:
    return f"{value}^\\circ"


def angle_text(value: Any) -> str:
    return f"${fixed(value, 1)}^\\circ$"


def root(n: int) -> str:
    """$\\sqrt{74}$، و$\\sqrt{72}=6\\sqrt{2}$ حين يتبسط الجذر، و$\\sqrt{25}=5$."""
    simple = tx(sp.sqrt(n))
    return simple if simple == f"\\sqrt{{{n}}}" else f"\\sqrt{{{n}}}={simple}"


def dec_par(value: Any, digits: int = 2) -> str:
    text = fixed(value, digits)
    return rf"\left({text}\right)" if text.startswith("-") else text


def value_text(value: Any) -> str:
    return f"${vec(value)}$" if isinstance(value, tuple) else f"${tv(value)}$"


def basis_text(value: Any) -> str:
    return f"${basis(value)}$" if isinstance(value, tuple) else f"${tx(value)}$"


def point_text(value: Vector) -> str:
    return f"${coords(value)}$"


def decimal_vector(digits: int) -> Callable[[Vector], str]:
    return lambda v: f"${vec(v, lambda c: fixed(c, digits))}$"


def decimal_text(digits: int) -> Callable[[Any], str]:
    return lambda value: f"${fixed(value, digits)}$"


def heading_text(start: str, toward: str, angle: int) -> str:
    return f"${degrees(angle)}$ {TOWARD[toward]} {SIDES[start]}"


def hours_text(t: int) -> str:
    return {1: "ساعة", 2: "ساعتين"}.get(t, f"${t}$ ساعات")


# ---------------------------------------------------------------------------------------------------------------
# البدائل والمسألة


def _gap(a: Any, b: Any) -> bool:
    a, b = (a if isinstance(a, tuple) else (a,)), (b if isinstance(b, tuple) else (b,))
    if len(a) != len(b):  # متجه مقابل عدد: يختلفان بنوعهما
        return True
    return max(abs(float(sp.N(sp.sympify(p) - sp.sympify(q), 30))) for p, q in zip(a, b, strict=True)) > 1e-6


def pick(value: Any, pairs: Pairs, shown: Callable[[Any], str]) -> Made | None:
    """(الجواب، المشتتات، أنواعها) بنص العرض؛ None إن تقاربت قيمتان أو تساوى نصّان، فيعيد retry البناء."""
    values = [value, *(v for _, v in pairs)]
    if not all(_gap(a, b) for a, b in combinations(values, 2)):
        return None
    texts = [shown(v) for v in values]
    if len(set(texts)) != len(texts):
        return None
    wrong, kinds = tagged_wrongs(
        texts[0], *[(kind, text) for (kind, _), text in zip(pairs, texts[1:], strict=True)]
    )
    return texts[0], wrong, kinds


def _plain(value: Any) -> Any:
    return list(value) if isinstance(value, tuple) else value


def check(
    kind: str, op: str, value: Any, pairs: Pairs, digits: int | None = None, **given: Any
) -> dict[str, Any]:
    """معطيات الفحص المستقل: نوعه (vector أو vector_scalar) والعملية والجواب ومشتتاته، والمنزلة للقيمة المقرَّبة."""
    return {
        "type": kind,
        "op": op,
        "value": _plain(value),
        "wrongs": [_plain(v) for _, v in pairs],
        "digits": digits,
        **given,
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


def given(name: str, v: Vector) -> str:
    return f"{bold(name)}={vec(v)}"


def given_basis(name: str, v: Vector) -> str:
    return f"{bold(name)}={basis(v)}"


def magnitude_steps(v: Vector, label: str = r"|\mathbf{v}|") -> str:
    squares = "+".join(f"{par(c)}^2" for c in v)
    return f"${label}=\\sqrt{{{squares}}}={tx(norm(v))}$"


# ---------------------------------------------------------------------------------------------------------------
# 6.1 المتجهات في المستوى الإحداثي


@unit6("6.1", example=1)
def segment_component_form(rng: random.Random) -> Problem:
    """الصورة التركيبية لقطعة متجهة: إحداثيا النهاية ناقص إحداثيي البداية."""

    def build() -> tuple | None:
        a, d = ivec(rng, 2, -6, 6), ivec(rng, 2, -7, 7, nonzero=True)
        b = add(a, d)
        if max(map(abs, b)) > 9:
            return None
        pairs = (("direction", scale(-1, d)), ("swap", d[::-1]), ("formula", add(a, b)))
        made = pick(d, pairs, value_text)
        return (a, b, d, pairs, made) if made else None

    a, b, d, pairs, made = retry(build)
    segment = f"بالقطعة المستقيمة المتجهة من ${pt('A', a)}$ إلى ${pt('B', b)}$"
    steps = (
        "نطرح إحداثيي البداية من إحداثيي النهاية بالترتيب",
        f"$\\langle {b[0]}-{par(a[0])}, {b[1]}-{par(a[1])}\\rangle={vec(d)}$",
    )
    return make(
        "6.1",
        f"اكتب الصورة التركيبية للمتجه الممثَّل {segment}.",
        made,
        steps,
        "K",
        check("vector", "segment", d, pairs, start=a, end=b),
        mcq_stem=f"ما الصورة التركيبية للمتجه الممثَّل {segment}؟",
    )


@unit6("6.1", example=1)
def equivalent_segment_endpoint(rng: random.Random) -> Problem:
    """قطعتان متجهتان متكافئتان لهما الصورة التركيبية نفسها، فنهاية الثانية بدايتها مضافًا إليها المركبات."""

    def build() -> tuple | None:
        a, c, d = ivec(rng, 2, -5, 5), ivec(rng, 2, -5, 5), ivec(rng, 2, -6, 6, nonzero=True)
        b, e = add(a, d), add(c, d)
        if a == c or max(map(abs, (*b, *e))) > 9:
            return None
        pairs = (("direction", sub(c, d)), ("swap", add(c, d[::-1])), ("concept", d))
        made = pick(e, pairs, point_text)
        return (a, b, c, d, e, pairs, made) if made else None

    a, b, c, d, e, pairs, made = retry(build)
    stem = (
        f"القطعة المستقيمة المتجهة من ${pt('C', c)}$ إلى $D$ تكافئ القطعة من ${pt('A', a)}$ إلى ${pt('B', b)}$. "
        "ما إحداثيا النقطة $D$؟"
    )
    steps = (
        f"القطعتان متكافئتان، فلهما الصورة التركيبية نفسها: $\\langle {b[0]}-{par(a[0])}, {b[1]}-{par(a[1])}\\rangle"
        f"={vec(d)}$",
        f"$D=({c[0]}+{par(d[0])}, {c[1]}+{par(d[1])})={coords(e)}$",
    )
    return make("6.1", stem, made, steps, "A", check("vector", "endpoint", e, pairs, A=a, B=b, C=c))


@unit6("6.1", example=2)
def magnitude_between_points(rng: random.Random) -> Problem:
    """مقدار المتجه بقانون المسافة بين طرفي القطعة، ويطابقه الجذر التربيعي لمجموع مربعي المركبتين."""

    def build() -> tuple | None:
        a, d = ivec(rng, 2, -6, 6), ivec(rng, 2, -8, 8, nonzero=True)
        b = add(a, d)
        if max(map(abs, b)) > 9 or d[0] ** 2 == d[1] ** 2:
            return None
        n = d[0] ** 2 + d[1] ** 2
        value = sp.sqrt(n)
        pairs = (
            ("square", sp.Integer(n)),
            ("formula", sp.Integer(abs(d[0]) + abs(d[1]))),
            ("sign", sp.sqrt(abs(d[0] ** 2 - d[1] ** 2))),
        )
        made = pick(value, pairs, value_text)
        return (a, b, d, value, pairs, made) if made else None

    a, b, d, value, pairs, made = retry(build)
    steps = (
        f"قانون المسافة: $\\sqrt{{\\left({b[0]}-{par(a[0])}\\right)^2+\\left({b[1]}-{par(a[1])}\\right)^2}}"
        f"={root(d[0] ** 2 + d[1] ** 2)}$",
        f"وبالصورة التركيبية ${vec(d)}$: $\\sqrt{{{par(d[0])}^2+{par(d[1])}^2}}={tx(value)}$",
    )
    return make(
        "6.1",
        f"ما مقدار المتجه الممثَّل بالقطعة المستقيمة المتجهة من ${pt('A', a)}$ إلى ${pt('B', b)}$؟",
        made,
        steps,
        "K",
        check("vector_scalar", "distance", value, pairs, start=a, end=b),
    )


@unit6("6.1", example=3)
def unit_vector_in_direction(rng: random.Random) -> Problem:
    """متجه الوحدة: المتجه مضروبًا في مقلوب مقداره، فمقداره واحد واتجاهه اتجاه المتجه."""

    def build() -> tuple | None:
        v = ivec(rng, 2, -6, 6, nonzero=True)
        length = norm(v)
        value = tuple(sp.radsimp(c / length) for c in v)
        pairs = (
            ("formula", tuple(sp.Rational(c, length**2) for c in v)),
            ("direction", scale(-1, value)),
            ("swap", value[::-1]),
        )
        made = pick(value, pairs, value_text)
        return (v, length, value, pairs, made) if made else None

    v, length, value, pairs, made = retry(build)
    steps = (
        magnitude_steps(v),
        f"$\\mathbf{{u}}=\\dfrac{{1}}{{{tx(length)}}}{vec(v)}={vec(value)}$",
        "ونتحقق: مقدار الناتج $1$، ومركبتاه بإشارتي مركبتي $\\mathbf{v}$ فله اتجاهه",
    )
    return make(
        "6.1",
        f"ما متجه الوحدة في اتجاه ${given('v', v)}$؟",
        made,
        steps,
        "A",
        check("vector", "unit", value, pairs, vector=v),
    )


OBTUSE = tuple(a for a in range(95, 176) if a not in (120, 135, 150))


@unit6("6.1", example=4)
def components_from_magnitude_and_angle(rng: random.Random) -> Problem:
    """المركبتان من المقدار وزاوية الاتجاه المنفرجة: $|\\mathbf{v}|\\cos\\theta$ و$|\\mathbf{v}|\\sin\\theta$."""

    def build() -> tuple | None:
        r, theta = rng.randint(3, 20), rng.choice(OBTUSE)
        x_, y_ = r * sp.cos(theta * DEGREE), r * sp.sin(theta * DEGREE)
        value = (rounded(x_, 2), rounded(y_, 2))
        pairs = (
            ("swap", (rounded(y_, 2), rounded(x_, 2))),
            ("sign", (rounded(-x_, 2), rounded(y_, 2))),
            ("concept", (rounded(r * sp.cos(theta), 2), rounded(r * sp.sin(theta), 2))),
        )
        made = pick(value, pairs, decimal_vector(2))
        return (r, theta, value, pairs, made) if made else None

    r, theta, value, pairs, made = retry(build)
    steps = (
        f"$x={r}\\cos {degrees(theta)}\\approx {fixed(value[0], 2)}$، وهي سالبة لأن الزاوية منفرجة",
        f"$y={r}\\sin {degrees(theta)}\\approx {fixed(value[1], 2)}$",
        f"الصورة التركيبية ${vec(value, lambda c: fixed(c, 2))}$",
    )
    return make(
        "6.1",
        f"متجه مقداره ${r}$ وزاوية اتجاهه ${degrees(theta)}$. ما صورته التركيبية؟ {HUNDREDTH}",
        made,
        steps,
        "A",
        check("vector", "polar", value, pairs, digits=2, r=r, angle=theta),
    )


NOT_SPECIAL = tuple(a for a in range(10, 81) if a not in (30, 45, 60))


@unit6("6.1", example=5)
def velocity_from_heading(rng: random.Random) -> Problem:
    """متجه سرعة طائرة: زاوية المسار مع الشمال تتحول إلى زاوية اتجاه مع المحور السيني ثم تُحلَّل السرعة."""

    def build() -> tuple | None:
        speed, angle, toward = (
            rng.randrange(150, 801, 10),
            rng.choice(NOT_SPECIAL),
            rng.choice(["east", "west"]),
        )
        side = 1 if toward == "east" else -1
        vx, vy = heading_vector(speed, "north", toward, angle)
        value = (rounded(vx, 2), rounded(vy, 2))
        pairs = (
            ("concept", (side * rounded(speed * cos_deg(angle), 2), rounded(speed * sin_deg(angle), 2))),
            ("direction", (-value[0], value[1])),
            ("sign", (value[0], -value[1])),
        )
        made = pick(value, pairs, decimal_vector(2))
        return (speed, angle, toward, side, value, pairs, made) if made else None

    speed, angle, toward, side, value, pairs, made = retry(build)
    theta = 90 - side * angle
    steps = (
        "نجعل الشرق اتجاه $x$ الموجب والشمال اتجاه $y$ الموجب",
        f"زاوية الاتجاه مع محور $x$ الموجب: ${degrees(90)}{'-' if side == 1 else '+'}{degrees(angle)}={degrees(theta)}$",
        f"$\\langle {speed}\\cos {degrees(theta)}, {speed}\\sin {degrees(theta)}\\rangle\\approx "
        f"{vec(value, lambda c: fixed(c, 2))}$",
        f"المركبة الأولى سرعة الطائرة نحو {'الشرق' if side == 1 else 'الغرب (لأنها سالبة)'}، والثانية سرعتها نحو الشمال",
    )
    return make(
        "6.1",
        f"تطير طائرة بسرعة ${speed}$ كم/س باتجاه {heading_text('north', toward, angle)}. ما متجه سرعتها بالصورة "
        f"التركيبية؟ {HUNDREDTH}",
        made,
        steps,
        "A",
        check("vector", "heading", value, pairs, digits=2, legs=[(speed, "north", toward, angle)]),
    )


@unit6("6.1", example=5)
def distance_along_a_direction(rng: random.Random) -> Problem:
    """تفسير المركبتين: المسافة شمالًا أو شرقًا (غربًا) في زمن معلوم مركبةُ السرعة مضروبة في الزمن."""

    def build() -> tuple | None:
        speed, angle, toward = (
            rng.randrange(150, 801, 10),
            rng.choice(NOT_SPECIAL),
            rng.choice(["east", "west"]),
        )
        hours, axis = rng.randint(2, 5), rng.choice(["north", "side"])
        along, other = speed * sp.cos(angle * DEGREE), speed * sp.sin(angle * DEGREE)
        if axis == "side":
            along, other = other, along
        value = rounded(hours * along, 0)
        pairs = (
            ("swap", rounded(hours * other, 0)),
            ("partial", rounded(along, 0)),
            ("concept", sp.Integer(hours * speed)),
        )
        made = pick(value, pairs, decimal_text(0))
        return (speed, angle, toward, hours, axis, along, value, pairs, made) if made else None

    speed, angle, toward, hours, axis, along, value, pairs, made = retry(build)
    target = "north" if axis == "north" else toward
    word = {"north": "شمالًا", "east": "شرقًا", "west": "غربًا"}[target]
    trig = "\\cos" if axis == "north" else "\\sin"
    steps = (
        f"مركبة السرعة {word}: ${speed}{trig} {degrees(angle)}\\approx {fixed(along, 2)}$ كم/س",
        f"المسافة في {hours_text(hours)}: ${hours}\\times {fixed(along, 2)}\\approx {fixed(value, 0)}$ كم",
    )
    return make(
        "6.1",
        f"طائرة سرعتها ${speed}$ كم/س باتجاه {heading_text('north', toward, angle)}. كم كيلومترًا تقطع {word} في "
        f"{hours_text(hours)}؟ (قرّب لأقرب كيلومتر)",
        made,
        steps,
        "R",
        check(
            "vector_scalar",
            "heading_component",
            value,
            pairs,
            digits=0,
            legs=[(speed, "north", toward, angle)],
            axis=target,
            hours=hours,
        ),
    )


@unit6("6.1", example=6)
def direction_angle_below_axis(rng: random.Random) -> Problem:
    """زاوية الاتجاه بـ$\\cos^{-1}$ نسبة المركبة الأفقية إلى المقدار، ثم الربع من إشارتي المركبتين: المركبة الرأسية
    السالبة (الربعان الثالث والرابع) تجعل الزاوية $360^\\circ$ ناقص ما تعطيه الحاسبة."""

    def build() -> tuple | None:
        v = (nz(rng, -9, 9), -rng.randint(1, 9))
        if abs(v[0]) == abs(v[1]):
            return None
        calculator = acos_deg(sp.Integer(v[0]) / norm(v))
        value = rounded(360 - calculator, 1)
        reference = atan_deg(sp.Rational(abs(v[1]), abs(v[0])))
        mirror = 360 - reference if v[0] < 0 else 180 + reference
        pairs = (
            ("direction", rounded(calculator, 1)),
            ("concept", rounded(reference, 1)),
            ("sign", rounded(mirror, 1)),
        )
        made = pick(value, pairs, lambda a: angle_text(a))
        return (v, calculator, value, pairs, made) if made else None

    v, calculator, value, pairs, made = retry(build)
    quadrant = "الثالث" if v[0] < 0 else "الرابع"
    steps = (
        magnitude_steps(v),
        f"$\\cos^{{-1}}\\dfrac{{{v[0]}}}{{{tx(norm(v))}}}\\approx {fixed(calculator, 1)}^\\circ$",
        f"{'المركبتان سالبتان' if v[0] < 0 else 'المركبة الأفقية موجبة والرأسية سالبة'}، فالمتجه في الربع {quadrant}: "
        f"$360^\\circ-{fixed(calculator, 1)}^\\circ\\approx {fixed(value, 1)}^\\circ$",
    )
    return make(
        "6.1",
        f"ما زاوية اتجاه ${given('v', v)}$؟ {TENTH}",
        made,
        steps,
        "R",
        check("vector_scalar", "direction", value, pairs, digits=1, vector=v),
    )


# ---------------------------------------------------------------------------------------------------------------
# 6.2 العمليات على المتجهات


NEGATIVE_SCALARS = (-2, -3, -4, -5)


@unit6("6.2", example=1)
def scalar_multiple_magnitude(rng: random.Random) -> Problem:
    """مقدار $k\\mathbf{v}$ هو $|k|\\,|\\mathbf{v}|$: الكمية القياسية السالبة تعكس الاتجاه ولا تجعل المقدار سالبًا."""

    def build() -> tuple | None:
        v, k = ivec(rng, 2, -6, 6, nonzero=True), rng.choice(NEGATIVE_SCALARS)
        length = norm(v)
        value = abs(k) * length
        pairs = (("sign", k * length), ("concept", length), ("square", k**2 * length))
        made = pick(value, pairs, value_text)
        return (v, k, length, value, pairs, made) if made else None

    v, k, length, value, pairs, made = retry(build)
    w = scale(k, v)
    steps = (
        f"${k}{bold('v')}={vec(w)}$",
        f"$|{k}{bold('v')}|=\\sqrt{{{par(w[0])}^2+{par(w[1])}^2}}={tx(value)}$",
        f"ويساوي $|{k}|\\,{mag('v')}={abs(k)}\\cdot {tx(length)}$، والاتجاه معاكس لاتجاه ${bold('v')}$",
    )
    return make(
        "6.2",
        f"إذا كان ${given('v', v)}$، فما $|{k}{bold('v')}|$؟",
        made,
        steps,
        "K",
        check("vector_scalar", "magnitude", value, pairs, terms=[(k, v)]),
    )


@unit6("6.2", example=1)
def scalar_multiple_direction(rng: random.Random) -> Problem:
    """زاوية اتجاه $k\\mathbf{v}$ للكمية السالبة: $\\tan^{-1}$ نسبة المركبتين ثم الربع، فتزيد $180^\\circ$ على زاوية
    $\\mathbf{v}$."""

    def build() -> tuple | None:
        v, k = ivec(rng, 2, -6, 6, nonzero=True), rng.choice(NEGATIVE_SCALARS)
        if abs(v[0]) == abs(v[1]):
            return None
        w = scale(k, v)
        value = rounded(direction_angle(w), 1)
        raw = atan_deg(sp.Rational(w[1], w[0]))
        pairs = (
            ("concept", rounded(direction_angle(v), 1)),
            ("formula", rounded(raw, 1)),
            ("sign", rounded(360 - direction_angle(w), 1)),
        )
        made = pick(value, pairs, angle_text)
        return (v, k, w, raw, value, pairs, made) if made else None

    v, k, w, raw, value, pairs, made = retry(build)
    quadrant = {
        (True, True): "الأول",
        (False, True): "الثاني",
        (False, False): "الثالث",
        (True, False): "الرابع",
    }[(w[0] > 0, w[1] > 0)]
    steps = (
        f"${k}{bold('v')}={vec(w)}$",
        f"$\\tan^{{-1}}\\dfrac{{{w[1]}}}{{{w[0]}}}\\approx {fixed(raw, 1)}^\\circ$",
        f"المتجه في الربع {quadrant}، فزاوية اتجاهه $\\approx {fixed(value, 1)}^\\circ$، وتزيد $180^\\circ$ "
        f"على زاوية ${bold('v')}$ لأن $k<0$",
    )
    return make(
        "6.2",
        f"إذا كان ${given('v', v)}$، فما زاوية اتجاه ${k}{bold('v')}$؟ {TENTH}",
        made,
        steps,
        "A",
        check("vector_scalar", "direction", value, pairs, digits=1, terms=[(k, v)]),
    )


@unit6("6.2", example=2)
def linear_combination_plane(rng: random.Random) -> Problem:
    """تركيب خطي بالصورة التركيبية: كل مركبة تُضرب في الكمية القياسية ثم تُجمع المركبات المتناظرة."""

    def build() -> tuple | None:
        u, v = ivec(rng, 2, -6, 6), ivec(rng, 2, -6, 6)
        p, q = rng.choice([2, 3, 4, -2, -3]), rng.choice([1, 2, 3, -1, -2, -3])
        if not any(u) or not any(v) or abs(p) == abs(q):
            return None
        value = combine(((p, u), (q, v)))
        pairs = (
            ("sign", combine(((p, u), (-q, v)))),
            ("partial", combine(((1, u), (q, v)))),
            ("swap", combine(((q, u), (p, v)))),
        )
        made = pick(value, pairs, value_text)
        return (u, v, p, q, value, pairs, made) if made else None

    u, v, p, q, value, pairs, made = retry(build)
    pu, qv = scale(p, u), scale(q, v)
    steps = (
        f"${p}{bold('u')}={vec(pu)}$، و${combo(((q, 'v'),))}={vec(qv)}$",
        f"نجمع المركبات المتناظرة: ${vec(value)}$",
    )
    return make(
        "6.2",
        f"إذا كان ${given('u', u)}$ و${given('v', v)}$، فما ${combo(((p, 'u'), (q, 'v')))}$؟",
        made,
        steps,
        "K",
        check("vector", "combination", value, pairs, terms=[(p, u), (q, v)]),
    )


@unit6("6.2", example=3)
def parallelogram_fourth_vertex(rng: random.Random) -> Problem:
    """طريقة متوازي الأضلاع: ضلعاه المتجهان من نقطة واحدة، والرأس المقابل لها طرف المجموع."""

    def build() -> tuple | None:
        start, u, v = ivec(rng, 2, -4, 4), ivec(rng, 2, -5, 5), ivec(rng, 2, -5, 5)
        if not any(u) or not any(v) or parallel(u, v):
            return None
        value = add(start, u, v)
        if max(map(abs, value)) > 9:
            return None
        pairs = (
            ("sign", add(start, sub(u, v))),
            ("partial", add(u, v)),
            ("direction", sub(start, add(u, v))),
        )
        made = pick(value, pairs, point_text)
        return (start, u, v, value, pairs, made) if made else None

    start, u, v, value, pairs, made = retry(build)
    steps = (
        f"الرأس المقابل للنقطة $P$ طرف المجموع ${bold('u')}+{bold('v')}={vec(add(u, v))}$ مرسومًا من $P$",
        f"$({start[0]}+{par(u[0] + v[0])}, {start[1]}+{par(u[1] + v[1])})={coords(value)}$",
        "ونتحقق: الانتقال من طرف $\\mathbf{u}$ إلى الرأس هو $\\mathbf{v}$ نفسه",
    )
    return make(
        "6.2",
        f"يُرسم ${given('u', u)}$ و${given('v', v)}$ من النقطة ${pt('P', start)}$ ويُكمَل بهما متوازي أضلاع. "
        "ما إحداثيا الرأس المقابل للنقطة $P$؟",
        made,
        steps,
        "A",
        check("vector", "parallelogram", value, pairs, P=start, u=u, v=v),
    )


Leg = tuple[int, str, str, int]  # (السرعة، المحور الذي تُقاس منه الزاوية، المحور الذي تتجه نحوه، الزاوية)


def _boat(
    rng: random.Random, cardinal_current: bool
) -> tuple[list[Leg], tuple[float, ...], tuple[float, ...]]:
    """قارب باتجاه يصنع زاوية مع الشمال، وتيار باتجاه يصنع زاوية مع الشرق أو الغرب أو باتجاه أحدهما تمامًا."""
    boat = (rng.randint(8, 20), "north", rng.choice(["east", "west"]), rng.choice(NOT_SPECIAL))
    start = rng.choice(["east", "west"])
    current = (
        rng.randint(2, 6),
        start,
        rng.choice(["north", "south"]),
        0 if cardinal_current else rng.choice(NOT_SPECIAL),
    )
    return [boat, current], heading_vector(*boat), heading_vector(*current)


def leg_text(leg: Leg) -> str:
    speed, start, toward, angle = leg
    where = f"نحو {SIDES[start]}" if angle == 0 else f"باتجاه {heading_text(start, toward, angle)}"
    return f"${speed}$ كم/س {where}"


def boat_stem(legs: list[Leg], asked: str) -> str:
    return f"قارب: {leg_text(legs[0])}، والتيار: {leg_text(legs[1])}. {asked}"


def boat_steps(legs: list, b: Vector, c: Vector, total: Vector) -> tuple[str, ...]:
    def show(v: Vector) -> str:
        return vec(v, lambda c: fixed(c, 2))

    return (
        "نجعل الشرق اتجاه $x$ الموجب والشمال اتجاه $y$ الموجب، ونحلل كل سرعة بزاوية اتجاهها مع محور $x$",
        f"القارب $\\approx {show(b)}$، والتيار $\\approx {show(c)}$",
        f"المحصلة: المجموع $\\approx {show(total)}$",
    )


@unit6("6.2", example=4)
def boat_resultant_speed(rng: random.Random) -> Problem:
    """سرعة قارب يحرفه تيار: يُحلَّل المتجهان من اتجاهيهما الجغرافيين ويُجمعان، ومقدار المحصلة بنظرية فيثاغورس."""

    def build() -> tuple | None:
        legs, b, c = _boat(rng, cardinal_current=False)
        total = add(b, c)
        value = rounded(math.hypot(*total), 1)
        (s1, *_), (s2, *_) = legs
        pairs = (
            ("concept", sp.Integer(s1 + s2)),
            ("formula", rounded(math.hypot(s1, s2), 1)),
            ("sign", rounded(math.hypot(*sub(b, c)), 1)),
        )
        made = pick(value, pairs, decimal_text(1))
        return (legs, b, c, total, value, pairs, made) if made else None

    legs, b, c, total, value, pairs, made = retry(build)
    steps = (
        *boat_steps(legs, b, c, total),
        f"مقدارها $\\approx\\sqrt{{{dec_par(total[0])}^2+{dec_par(total[1])}^2}}\\approx {fixed(value, 1)}$ كم/س",
    )
    return make(
        "6.2",
        boat_stem(legs, "ما مقدار السرعة المحصلة لأقرب عُشر؟"),
        made,
        steps,
        "R",
        check("vector_scalar", "magnitude", value, pairs, digits=1, legs=legs),
    )


@unit6("6.2", example=4)
def boat_resultant_direction(rng: random.Random) -> Problem:
    """زاوية اتجاه السرعة المحصلة مع الشرق (محور $x$ الموجب) من مركبتي مجموع المتجهين."""

    def build() -> tuple | None:
        legs, b, c = _boat(rng, cardinal_current=True)
        total = add(b, c)
        theta = direction_angle_float(total)
        value = rounded(theta, 1)
        pairs = (
            ("concept", rounded((90 - theta) % 360, 1)),
            ("direction", rounded((theta + 180) % 360, 1)),
            ("formula", rounded(math.degrees(math.atan(total[1] / total[0])), 1)),
        )
        made = pick(value, pairs, angle_text)
        return (legs, b, c, total, value, pairs, made) if made else None

    legs, b, c, total, value, pairs, made = retry(build)
    steps = (
        *boat_steps(legs, b, c, total),
        f"زاوية الاتجاه من $\\tan^{{-1}}$ نسبة المركبتين وربع المحصلة: $\\approx {fixed(value, 1)}^\\circ$ مع الشرق",
    )
    return make(
        "6.2",
        boat_stem(legs, "ما زاوية اتجاه المحصلة لأقرب عُشر درجة؟"),
        made,
        steps,
        "R",
        check("vector_scalar", "direction", value, pairs, digits=1, legs=legs),
    )


def direction_angle_float(v: tuple[float, ...]) -> float:
    """زاوية الاتجاه لمركبتين عشريتين بطريقة الدرس: $\\tan^{-1}$ نسبتهما (الزاوية المرجعية) ثم الربع."""
    x_, y_ = v
    reference = math.degrees(math.atan(abs(y_ / x_)))
    if x_ >= 0:
        return reference if y_ >= 0 else 360 - reference
    return 180 - reference if y_ >= 0 else 180 + reference


@unit6("6.2", example=5)
def difference_magnitude(rng: random.Random) -> Problem:
    """الطرح جمع المعاكس: $\\mathbf{u}-\\mathbf{v}=\\mathbf{u}+(-\\mathbf{v})$ بطرح المركبات، ثم مقدار الفرق."""

    def build() -> tuple | None:
        u, v = ivec(rng, 2, -6, 6), ivec(rng, 2, -6, 6)
        if not any(u) or not any(v) or parallel(u, v):
            return None
        diff = sub(u, v)
        value = norm(diff)
        pairs = (
            ("sign", norm(add(u, v))),
            ("concept", sp.Abs(norm(u) - norm(v))),
            ("square", sp.Integer(dot(diff, diff))),
        )
        made = pick(value, pairs, value_text)
        return (u, v, diff, value, pairs, made) if made else None

    u, v, diff, value, pairs, made = retry(build)
    steps = (
        f"${bold('u')}-{bold('v')}={bold('u')}+(-{bold('v')})={vec(diff)}$",
        f"$|{bold('u')}-{bold('v')}|=\\sqrt{{{par(diff[0])}^2+{par(diff[1])}^2}}={tx(value)}$",
    )
    return make(
        "6.2",
        f"إذا كان ${given('u', u)}$ و${given('v', v)}$، فما $|{bold('u')}-{bold('v')}|$؟",
        made,
        steps,
        "A",
        check("vector_scalar", "magnitude", value, pairs, terms=[(1, u), (-1, v)]),
    )


@unit6("6.2", example=5)
def difference_direction(rng: random.Random) -> Problem:
    """زاوية اتجاه الفرق $\\mathbf{u}-\\mathbf{v}$ بطريقة الدرس، والمعاكس $\\mathbf{v}-\\mathbf{u}$ يزيدها $180^\\circ$."""

    def build() -> tuple | None:
        u, v = ivec(rng, 2, -6, 6), ivec(rng, 2, -6, 6)
        if not any(u) or not any(v) or parallel(u, v):
            return None
        diff, total = sub(u, v), add(u, v)
        if 0 in diff or 0 in total:
            return None
        value = rounded(direction_angle(diff), 1)
        pairs = (
            ("direction", rounded(direction_angle(scale(-1, diff)), 1)),
            ("sign", rounded(direction_angle(total), 1)),
            ("formula", rounded(atan_deg(sp.Rational(diff[1], diff[0])), 1)),
        )
        made = pick(value, pairs, angle_text)
        return (u, v, diff, value, pairs, made) if made else None

    u, v, diff, value, pairs, made = retry(build)
    steps = (
        f"${bold('u')}-{bold('v')}={vec(diff)}$",
        magnitude_steps(diff, f"|{bold('u')}-{bold('v')}|"),
        f"$\\cos\\theta=\\dfrac{{{diff[0]}}}{{{tx(norm(diff))}}}$ مع إشارة المركبة الرأسية: "
        f"$\\theta\\approx {fixed(value, 1)}^\\circ$",
    )
    return make(
        "6.2",
        f"إذا كان ${given('u', u)}$ و${given('v', v)}$، فما زاوية اتجاه ${bold('u')}-{bold('v')}$؟ {TENTH}",
        made,
        steps,
        "R",
        check("vector_scalar", "direction", value, pairs, digits=1, terms=[(1, u), (-1, v)]),
    )


# ---------------------------------------------------------------------------------------------------------------
# 6.3 الضرب القياسي


def _dot_pairs(u: Vector, v: Vector) -> Pairs:
    return (
        ("sign", sp.Integer(u[0] * v[0] - u[1] * v[1])),
        ("swap", sp.Integer(u[0] * v[1] + u[1] * v[0])),
        ("concept", (u[0] * v[0], u[1] * v[1])),
    )


def _dot_operands(rng: random.Random) -> tuple[Vector, Vector] | None:
    u, v = ivec(rng, 2, -7, 7, nonzero=True), ivec(rng, 2, -7, 7, nonzero=True)
    return None if parallel(u, v) else (u, v)


@unit6("6.3", example=1)
def dot_product_components(rng: random.Random) -> Problem:
    """الضرب القياسي مجموع حاصلي ضرب المركبات المتناظرة، وناتجه عدد لا متجه."""

    def build() -> tuple | None:
        if (operands := _dot_operands(rng)) is None:
            return None
        u, v = operands
        value, pairs = sp.Integer(dot(u, v)), _dot_pairs(u, v)
        made = pick(value, pairs, value_text)
        return (u, v, value, pairs, made) if made else None

    u, v, value, pairs, made = retry(build)
    steps = (
        f"${bold('u')}\\cdot {bold('v')}={u[0]}\\cdot {par(v[0])}+{par(u[1])}\\cdot {par(v[1])}={tx(value)}$",
    )
    return make(
        "6.3",
        f"إذا كان ${given('u', u)}$ و${given('v', v)}$، فما ${bold('u')}\\cdot {bold('v')}$؟",
        made,
        steps,
        "K",
        check("vector_scalar", "dot", value, pairs, u=u, v=v),
    )


@unit6("6.3", example=1)
def dot_product_basis_form(rng: random.Random) -> Problem:
    """الضرب القياسي لمتجهين بدلالة $\\mathbf{i}$ و$\\mathbf{j}$: معاملا $\\mathbf{i}$ ثم معاملا $\\mathbf{j}$."""

    def build() -> tuple | None:
        if (operands := _dot_operands(rng)) is None:
            return None
        u, v = operands
        value, pairs = sp.Integer(dot(u, v)), _dot_pairs(u, v)
        made = pick(value, pairs, basis_text)
        return (u, v, value, pairs, made) if made else None

    u, v, value, pairs, made = retry(build)
    steps = (
        f"${bold('u')}={vec(u)}$ و${bold('v')}={vec(v)}$",
        f"${bold('u')}\\cdot {bold('v')}={u[0]}\\cdot {par(v[0])}+{par(u[1])}\\cdot {par(v[1])}={tx(value)}$",
    )
    return make(
        "6.3",
        f"إذا كان ${given_basis('u', u)}$ و${given_basis('v', v)}$، فما ${bold('u')}\\cdot {bold('v')}$؟",
        made,
        steps,
        "K",
        check("vector_scalar", "dot", value, pairs, u=u, v=v),
    )


@unit6("6.3", example=2)
def magnitude_from_self_dot(rng: random.Random) -> Problem:
    """$\\mathbf{u}\\cdot\\mathbf{u}=|\\mathbf{u}|^2$، فالمقدار الجذر التربيعي للضرب القياسي للمتجه في نفسه."""

    def build() -> tuple | None:
        u = ivec(rng, 2, -9, 9, nonzero=True)
        if u[0] ** 2 == u[1] ** 2:
            return None
        square = dot(u, u)
        value = sp.sqrt(square)
        pairs = (
            ("square", sp.Integer(square)),
            ("formula", sp.Integer(abs(u[0]) + abs(u[1]))),
            ("sign", sp.sqrt(abs(u[0] ** 2 - u[1] ** 2))),
        )
        made = pick(value, pairs, value_text)
        return (u, square, value, pairs, made) if made else None

    u, square, value, pairs, made = retry(build)
    steps = (
        f"${bold('u')}\\cdot {bold('u')}={par(u[0])}^2+{par(u[1])}^2={square}$",
        f"${mag('u')}^2={square}$، فـ ${mag('u')}={root(square)}$",
    )
    return make(
        "6.3",
        f"ما مقدار ${given('u', u)}$ من الضرب القياسي ${bold('u')}\\cdot {bold('u')}$؟",
        made,
        steps,
        "K",
        check("vector_scalar", "magnitude", value, pairs, vector=u),
    )


def angle_pairs(product: int, lengths: sp.Expr, theta: sp.Expr) -> Pairs:
    return (
        ("sign", rounded(180 - theta, 1)),
        ("formula", rounded(acos_deg(product / lengths**2), 1)),
        ("concept", rounded(theta * DEGREE, 1)),
    )


def angle_steps(u: Vector, v: Vector, product: int, theta: sp.Expr) -> tuple[str, ...]:
    return (
        f"${bold('u')}\\cdot {bold('v')}={product}$، و${mag('u')}={tx(norm(u))}$، و${mag('v')}={tx(norm(v))}$",
        f"$\\cos\\theta=\\dfrac{{{product}}}{{{tx(norm(u))}\\cdot {tx(norm(v))}}}$",
        f"$\\theta=\\cos^{{-1}}\\left(\\dfrac{{{product}}}{{{tx(norm(u) * norm(v))}}}\\right)\\approx "
        f"{fixed(theta, 1)}^\\circ$",
    )


@unit6("6.3", example=3)
def angle_between_plane_vectors(rng: random.Random) -> Problem:
    """$\\cos\\theta=\\dfrac{\\mathbf{u}\\cdot\\mathbf{v}}{|\\mathbf{u}||\\mathbf{v}|}$ ثم معكوس جيب التمام."""

    def build() -> tuple | None:
        u, v = ivec(rng, 2, -6, 6), ivec(rng, 2, -6, 6)
        if not any(u) or not any(v) or parallel(u, v) or dot(u, v) == 0:
            return None
        product, lengths = dot(u, v), norm(u) * norm(v)
        theta = acos_deg(product / lengths)
        value = rounded(theta, 1)
        pairs = angle_pairs(product, lengths, theta)
        made = pick(value, pairs, angle_text)
        return (u, v, product, theta, value, pairs, made) if made else None

    u, v, product, theta, value, pairs, made = retry(build)
    return make(
        "6.3",
        f"ما قياس الزاوية بين ${given('u', u)}$ و${given('v', v)}$؟ {TENTH}",
        made,
        angle_steps(u, v, product, theta),
        "A",
        check("vector_scalar", "angle", value, pairs, digits=1, u=u, v=v),
    )


@unit6("6.3", example=4)
def perpendicular_parameter(rng: random.Random) -> Problem:
    """المتجهان متعامدان إذا كان ضربهما القياسي صفرًا: معادلة خطية في المجهول."""

    def build() -> tuple | None:
        a, c, d = nz(rng, -6, 6), nz(rng, -6, 6), nz(rng, -6, 6)
        if abs(c) == abs(d):
            return None
        value = sp.Rational(-a * c, d)
        pairs = (
            ("sign", -value),
            ("concept", sp.Rational(a * d, c)),
            ("swap", sp.Rational(-a * d, c)),
        )
        made = pick(value, pairs, value_text)
        return (a, c, d, value, pairs, made) if made else None

    a, c, d, value, pairs, made = retry(build)
    k = sp.Symbol("k")
    u = (a, k)
    steps = (
        f"التعامد يعني أن الضرب القياسي صفر: ${a}\\cdot {par(c)}+k\\cdot {par(d)}=0$",
        f"${tx(a * c)}{'+' if d > 0 else '-'}{abs(d) if abs(d) != 1 else ''}k=0$، فـ $k={tx(value)}$",
    )
    return make(
        "6.3",
        f"ما قيمة $k$ التي تجعل ${bold('u')}=\\langle {a}, k\\rangle$ عموديًا على ${given('v', (c, d))}$؟",
        made,
        steps,
        "R",
        check("vector_scalar", "perpendicular_k", value, pairs, u=u, v=(c, d)),
    )


@unit6("6.3", example=4)
def orthogonal_vector_choice(rng: random.Random) -> Problem:
    """اختبار التعامد بانعدام الضرب القياسي: المتجه العمودي على $\\langle a, b\\rangle$ مضاعف $\\langle -b, a\\rangle$."""

    def build() -> tuple | None:
        u, m = ivec(rng, 2, -6, 6, nonzero=True), rng.choice([1, 2, -1, -2, 3])
        if abs(u[0]) == abs(u[1]) or gcd(*u) != 1:
            return None
        value = scale(m, (-u[1], u[0]))
        pairs = (
            ("swap", scale(m, (u[1], u[0]))),
            ("concept", scale(m, u)),
            ("sign", scale(m, (-u[1], -u[0]))),
        )
        if any(dot(w, u) == 0 for _, w in pairs):
            return None
        made = pick(value, pairs, value_text)
        return (u, value, pairs, made) if made else None

    u, value, pairs, made = retry(build)
    steps = (
        f"نحسب ضرب ${bold('u')}$ القياسي في كل خيار؛ العمودي ضربه صفر",
        f"${vec(u)}\\cdot {vec(value)}={u[0]}\\cdot {par(value[0])}+{par(u[1])}\\cdot {par(value[1])}=0$",
    )
    return make(
        "6.3",
        f"أيّ المتجهات الآتية عمودي على ${given('u', u)}$؟",
        made,
        steps,
        "A",
        check("vector", "perpendicular", value, pairs, vector=u),
        essay_ok=False,
    )


# ---------------------------------------------------------------------------------------------------------------
# 6.4 المتجهات في الفضاء


@unit6("6.4", example=1)
def space_segment_vector(rng: random.Random) -> Problem:
    """متجه بين نقطتين في الفضاء: إحداثيات النهاية ناقص إحداثيات البداية."""

    def build() -> tuple | None:
        a, d = ivec(rng, 3, -5, 5), ivec(rng, 3, -6, 6, nonzero=True)
        b = add(a, d)
        if max(map(abs, b)) > 9:
            return None
        pairs = (("direction", scale(-1, d)), ("formula", add(a, b)), ("swap", (d[1], d[0], d[2])))
        made = pick(d, pairs, value_text)
        return (a, b, d, pairs, made) if made else None

    a, b, d, pairs, made = retry(build)
    steps = (
        f"$\\langle {b[0]}-{par(a[0])}, {b[1]}-{par(a[1])}, {b[2]}-{par(a[2])}\\rangle={vec(d)}$",
        f"والمتجه المعاكس من $B$ إلى $A$ هو ${vec(scale(-1, d))}$",
    )
    return make(
        "6.4",
        f"ما الصورة التركيبية للمتجه من ${pt('A', a)}$ إلى ${pt('B', b)}$؟",
        made,
        steps,
        "K",
        check("vector", "segment", d, pairs, start=a, end=b),
    )


@unit6("6.4", example=1)
def space_sum_magnitude(rng: random.Random) -> Problem:
    """مقدار مجموع متجهين لا يساوي مجموع مقداريهما: نجمع المركبات أولًا ثم نجد المقدار."""

    def build() -> tuple | None:
        a, b = ivec(rng, 3, -5, 5), ivec(rng, 3, -5, 5)
        if not any(a) or not any(b) or parallel(a, b):
            return None
        total = add(a, b)
        value = norm(total)
        pairs = (
            ("concept", norm(a) + norm(b)),
            ("sign", norm(sub(a, b))),
            ("square", sp.Integer(dot(total, total))),
        )
        made = pick(value, pairs, value_text)
        return (a, b, total, value, pairs, made) if made else None

    a, b, total, value, pairs, made = retry(build)
    steps = (
        f"${bold('a')}+{bold('b')}={vec(total)}$",
        f"$|{bold('a')}+{bold('b')}|=\\sqrt{{{'+'.join(f'{par(c)}^2' for c in total)}}}={tx(value)}$",
        f"ولا يساوي ${mag('a')}+{mag('b')}={tx(norm(a) + norm(b))}$",
    )
    return make(
        "6.4",
        f"إذا كان ${given('a', a)}$ و${given('b', b)}$، فما $|{bold('a')}+{bold('b')}|$؟",
        made,
        steps,
        "A",
        check("vector_scalar", "magnitude", value, pairs, terms=[(1, a), (1, b)]),
    )


@unit6("6.4", example=2)
def space_linear_combination(rng: random.Random) -> Problem:
    """العمليات على متجهات الفضاء بالمركبات المتناظرة كما في المستوى."""

    def build() -> tuple | None:
        u, v = ivec(rng, 3, -5, 5), ivec(rng, 3, -5, 5)
        p, q = rng.choice([2, 3, -2, -3]), rng.choice([1, 2, -1, -2, 3])
        if not any(u) or not any(v) or abs(p) == abs(q):
            return None
        value = combine(((p, u), (q, v)))
        pairs = (
            ("sign", combine(((p, u), (-q, v)))),
            ("partial", combine(((1, u), (q, v)))),
            ("swap", combine(((q, u), (p, v)))),
        )
        made = pick(value, pairs, basis_text)
        return (u, v, p, q, value, pairs, made) if made else None

    u, v, p, q, value, pairs, made = retry(build)
    steps = (
        f"${p}{bold('u')}={basis(scale(p, u))}$، و${combo(((q, 'v'),))}={basis(scale(q, v))}$",
        f"نجمع معاملات $\\mathbf{{i}}$ و$\\mathbf{{j}}$ و$\\mathbf{{k}}$: ${basis(value)}$",
    )
    return make(
        "6.4",
        f"إذا كان ${given_basis('u', u)}$ و${given_basis('v', v)}$، فما ${combo(((p, 'u'), (q, 'v')))}$؟",
        made,
        steps,
        "K",
        check("vector", "combination", value, pairs, terms=[(p, u), (q, v)]),
    )


@unit6("6.4", example=2)
def space_magnitude(rng: random.Random) -> Problem:
    """مقدار متجه في الفضاء: الجذر التربيعي لمجموع مربعات مركباته الثلاث."""

    def build() -> tuple | None:
        v = ivec(rng, 3, -7, 7, nonzero=True)
        square = dot(v, v)
        value = sp.sqrt(square)
        pairs = (
            ("square", sp.Integer(square)),
            ("formula", sp.Integer(sum(map(abs, v)))),
            ("partial", norm(v[:2])),
        )
        made = pick(value, pairs, value_text)
        return (v, value, pairs, made) if made else None

    v, value, pairs, made = retry(build)
    return make(
        "6.4",
        f"ما مقدار ${given('v', v)}$؟",
        made,
        (magnitude_steps(v),),
        "K",
        check("vector_scalar", "magnitude", value, pairs, vector=v),
    )


@unit6("6.4", example=3)
def space_unit_vector(rng: random.Random) -> Problem:
    """متجه الوحدة في الفضاء بدلالة $\\mathbf{i}$ و$\\mathbf{j}$ و$\\mathbf{k}$: المتجه مقسومًا على مقداره."""

    def build() -> tuple | None:
        v, n = integer_length_vector(rng)
        value = tuple(sp.Rational(c, n) for c in v)
        pairs = (
            ("formula", tuple(sp.Rational(c, n * n) for c in v)),
            ("direction", scale(-1, value)),
            ("concept", tuple(sp.Rational(c, sum(map(abs, v))) for c in v)),
        )
        made = pick(value, pairs, basis_text)
        return (v, n, value, pairs, made) if made else None

    v, n, value, pairs, made = retry(build)
    steps = (
        magnitude_steps(v),
        f"$\\mathbf{{u}}=\\dfrac{{1}}{{{n}}}\\left({basis(v)}\\right)={basis(value)}$",
    )
    return make(
        "6.4",
        f"ما متجه الوحدة في اتجاه ${given_basis('v', v)}$؟",
        made,
        steps,
        "A",
        check("vector", "unit", value, pairs, vector=v),
    )


@unit6("6.4", example=3)
def space_vector_with_magnitude(rng: random.Random) -> Problem:
    """متجه بمقدار معلوم في اتجاه متجه أو عكسه: متجه الوحدة مضروبًا في المقدار بإشارة موجبة أو سالبة."""

    def build() -> tuple | None:
        v, n = integer_length_vector(rng)
        size, sense = rng.randint(2, 12), rng.choice([1, -1])
        if size == n:
            return None
        value = tuple(sp.Rational(sense * size * c, n) for c in v)
        pairs = (
            ("direction", scale(-1, value)),
            ("formula", scale(sense * size, v)),
            ("partial", tuple(sp.Rational(sense * c, n) for c in v)),
        )
        made = pick(value, pairs, basis_text)
        return (v, n, size, sense, value, pairs, made) if made else None

    v, n, size, sense, value, pairs, made = retry(build)
    unit = tuple(sp.Rational(c, n) for c in v)
    steps = (
        magnitude_steps(v),
        f"متجه الوحدة في اتجاه ${bold('v')}$: ${basis(unit)}$",
        f"نضربه في ${sense * size}${' (السالب يعكس الاتجاه)' if sense < 0 else ''}: ${basis(value)}$",
    )
    where = "في اتجاه" if sense > 0 else "في عكس اتجاه"
    return make(
        "6.4",
        f"ما المتجه الذي مقداره ${size}$ {where} ${given_basis('v', v)}$؟",
        made,
        steps,
        "R",
        check("vector", "with_magnitude", value, pairs, vector=v, size=sense * size),
    )


@unit6("6.4", example=4)
def space_angle_between(rng: random.Random) -> Problem:
    """الزاوية بين متجهين في الفضاء بالقانون نفسه في المستوى."""

    def build() -> tuple | None:
        u, v = ivec(rng, 3, -5, 5), ivec(rng, 3, -5, 5)
        if not any(u) or not any(v) or parallel(u, v) or dot(u, v) == 0:
            return None
        product, lengths = dot(u, v), norm(u) * norm(v)
        theta = acos_deg(product / lengths)
        value = rounded(theta, 1)
        pairs = angle_pairs(product, lengths, theta)
        made = pick(value, pairs, angle_text)
        return (u, v, product, theta, value, pairs, made) if made else None

    u, v, product, theta, value, pairs, made = retry(build)
    return make(
        "6.4",
        f"ما قياس الزاوية بين ${given('u', u)}$ و${given('v', v)}$؟ {TENTH}",
        made,
        angle_steps(u, v, product, theta),
        "A",
        check("vector_scalar", "angle", value, pairs, digits=1, u=u, v=v),
    )


def _primitive(v: Vector) -> Vector:
    g = gcd(*v)
    return tuple(c // g for c in v) if g else v


@unit6("6.4", example=4)
def space_orthogonal_choice(rng: random.Random) -> Problem:
    """تعامد متجهين في الفضاء بانعدام ضربهما القياسي: يُفحص كل خيار."""

    def build() -> tuple | None:
        u, r = ivec(rng, 3, -4, 4, nonzero=True), ivec(rng, 3, -3, 3)
        value = _primitive(cross(u, r))
        if not any(value) or max(map(abs, value)) > 9 or 0 in value:
            return None
        flipped = rng.randrange(3)
        sign_wrong = tuple(-c if i == flipped else c for i, c in enumerate(value))
        pairs = (("sign", sign_wrong), ("swap", (value[1], value[0], value[2])), ("concept", u))
        if any(dot(w, u) == 0 for _, w in pairs):
            return None
        made = pick(value, pairs, value_text)
        return (u, value, pairs, made) if made else None

    u, value, pairs, made = retry(build)
    products = "+".join(f"{par(a)}\\cdot {par(b)}" for a, b in zip(u, value, strict=True))
    steps = (
        f"نحسب ضرب ${bold('u')}$ القياسي في كل خيار؛ العمودي ضربه صفر",
        f"${products}=0$",
    )
    return make(
        "6.4",
        f"أيّ المتجهات الآتية عمودي على ${given('u', u)}$؟",
        made,
        steps,
        "A",
        check("vector", "perpendicular", value, pairs, vector=u),
        essay_ok=False,
    )


AXES = ("x", "y", "z")


@unit6("6.4", example=5)
def direction_angle_with_axis(rng: random.Random) -> Problem:
    """زاوية الاتجاه مع محور: $\\cos^{-1}$ المركبة على المحور مقسومة على المقدار."""

    def build() -> tuple | None:
        v, axis = ivec(rng, 3, -6, 6, nonzero=True), rng.randrange(3)
        other = (axis + rng.choice([1, 2])) % 3
        if abs(v[other]) == abs(v[axis]):
            return None
        length = norm(v)
        value = rounded(acos_deg(v[axis] / length), 1)
        pairs = (
            ("swap", rounded(acos_deg(v[other] / length), 1)),
            ("sign", rounded(180 - acos_deg(v[axis] / length), 1)),
            ("formula", rounded(acos_deg(sp.Rational(v[axis], sum(map(abs, v)))), 1)),
        )
        made = pick(value, pairs, angle_text)
        return (v, axis, length, value, pairs, made) if made else None

    v, axis, length, value, pairs, made = retry(build)
    steps = (
        magnitude_steps(v),
        f"$\\cos\\theta_{AXES[axis]}=\\dfrac{{{v[axis]}}}{{{tx(length)}}}$، فـ "
        f"$\\theta_{AXES[axis]}\\approx {fixed(value, 1)}^\\circ$",
    )
    return make(
        "6.4",
        f"ما قياس زاوية اتجاه ${given('v', v)}$ مع محور ${AXES[axis]}$؟ {TENTH}",
        made,
        steps,
        "A",
        check("vector_scalar", "axis_angle", value, pairs, digits=1, vector=v, axis=axis),
    )


@unit6("6.4", example=5)
def third_direction_angle(rng: random.Random) -> Problem:
    """$\\cos^2\\alpha+\\cos^2\\beta+\\cos^2\\gamma=1$: الزاوية الثالثة من الاثنتين وإشارة المركبة على محور $z$."""

    def build() -> tuple | None:
        alpha, beta = rng.randint(20, 160), rng.randint(20, 160)
        if 90 in (alpha, beta) or alpha + beta == 180:
            return None
        rest = 1 - cos_deg(alpha) ** 2 - cos_deg(beta) ** 2
        if rest < 0.05:
            return None
        sense = rng.choice([1, -1])
        gamma = math.degrees(math.acos(sense * math.sqrt(rest)))
        value = rounded(gamma, 1)
        pairs = (
            ("sign", rounded(180 - gamma, 1)),
            ("square", rounded(math.degrees(math.acos(sense * rest)), 1)),
            ("concept", sp.Integer(abs(180 - alpha - beta))),
        )
        made = pick(value, pairs, angle_text)
        return (alpha, beta, sense, rest, value, pairs, made) if made else None

    alpha, beta, sense, rest, value, pairs, made = retry(build)
    steps = (
        f"$\\cos^2\\gamma=1-\\cos^2 {degrees(alpha)}-\\cos^2 {degrees(beta)}\\approx {fixed(rest, 4)}$",
        f"المركبة على محور $z$ {'موجبة' if sense > 0 else 'سالبة'}، فـ "
        f"$\\cos\\gamma={'' if sense > 0 else '-'}\\sqrt{{{fixed(rest, 4)}}}$",
        f"$\\gamma\\approx {fixed(value, 1)}^\\circ$",
    )
    return make(
        "6.4",
        f"زاويتا اتجاه متجه مع محوري $x$ و$y$ هما ${degrees(alpha)}$ و${degrees(beta)}$، ومركبته $z$ "
        f"{'موجبة' if sense > 0 else 'سالبة'}. ما زاوية اتجاهه مع محور $z$ لأقرب عُشر درجة؟",
        made,
        steps,
        "R",
        check("vector_scalar", "third_angle", value, pairs, digits=1, alpha=alpha, beta=beta, sense=sense),
    )
