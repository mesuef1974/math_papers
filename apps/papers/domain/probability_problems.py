"""صيغ الوحدة 8 من الثاني عشر العلمي، الفصل الثاني: المتغيرات العشوائية والتوزيعات الاحتمالية.

البناء كما في الوحدات 4 إلى 7: المعطيات تُختار أولًا (أعداد كرات واحتمالات بمنزلة عشرية واحدة أو اثنتين، وحالات معدودة
يُختار منها بالتساوي) ثم يُبنى منها السؤال، والحساب مضبوط بالكسور (`fractions.Fraction`). الحقل check يحمل معطيات
السؤال كما كُتبت (فضاء التجربة: الكرات والسحب والإرجاع، أو الاحتمالات المستقلة، أو جدول التوزيع)، فيحسب اختبار مستقل
الجواب منها بطريق غير طريق المولّد: بعدّ كل نواتج التجربة لا بقاعدة الضرب، والتوقع والتباين بصيغة أخرى. القيمة
المقرَّبة يذكر السؤال منزلتها، ويُفحص الجواب بنصف وحدة منها.

الترميز: الاحتمال $P(X=x)$ و$P(X\\ge c)$، والتوزيع في سطر واحد بدل الجدول (الجدول لا يُعرض في نص الشرائح)،
والتوافيق ${}_{n}C_{r}$، والكسور لاحتمالات العدّ والكسور العشرية للاحتمالات المعطاة عشريًا. والتوزيع الطبيعي
$X\\sim N(\\mu, \\sigma^{2})$ (الثاني التباين)، واحتمالاته من جدول المساحات $P(Z<z)$ بأربع منازل لدرجة بمنزلتين كما
يقرؤه الطالب، فيُفحص بتسامح يغطي تقريب مدخلاته، والنسبة المئوية نصًّا بلا صيغة (`\\%` لا يُحوَّل في الشرائح).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from functools import partial
from itertools import combinations
from statistics import NormalDist
from typing import Any

from apps.curriculum.courses import GRADE12_S2_SLUG

from .generators import Problem, tagged_wrongs, variant
from .integration_problems import retry

unit8 = partial(variant, course=GRADE12_S2_SLUG)
F = Fraction  # الأعداد كلها كسور مضبوطة
Pairs = tuple[tuple[str, Any], ...]
Made = tuple[str, tuple[str, ...], tuple[str, ...]]
FOUR = "مقرّبًا لأربع منازل عشرية"


# ---------------------------------------------------------------------------------------------------------------
# الأعداد وعرضها


def dec(value: Any) -> str:
    """عدد منتهٍ عشريًا كما يُكتب: 0.3 و0.42 و1.5 و-2."""
    value = F(value)
    text = format((Decimal(value.numerator) / Decimal(value.denominator)).normalize(), "f")
    return "0" if text == "-0" else text


def places(value: Any) -> int | None:
    """منازل العدد العشري المنتهي، أو None لغير المنتهي (مقامه فيه عامل غير 2 و5)."""
    den, twos, fives = F(value).denominator, 0, 0
    while den % 2 == 0:
        den, twos = den // 2, twos + 1
    while den % 5 == 0:
        den, fives = den // 5, fives + 1
    return max(twos, fives) if den == 1 else None


def half_up(value: Any, digits: int) -> F:
    """التقريب المعتاد (النصف إلى الأعلى بالقيمة المطلقة) لـ digits منزلة."""
    value, scale = F(value), 10**digits
    sign = -1 if value < 0 else 1
    return sign * F(math.floor(abs(value) * scale + F(1, 2)), scale)


def frac(value: Any) -> str:
    """كسر مختزل بـ \\frac، والصحيح كما هو."""
    value = F(value)
    if value.denominator == 1:
        return str(value.numerator)
    sign = "-" if value < 0 else ""
    return rf"{sign}\frac{{{abs(value.numerator)}}}{{{value.denominator}}}"


def mathed(text: str) -> str:
    return f"${text}$"


def prob(value: Any) -> str:
    """احتمال بالصورة التي يعطيها حسابه: عشري منتهٍ بأربع منازل على الأكثر، وإلا كسر."""
    digits = places(value)
    return dec(value) if digits is not None and digits <= 4 else frac(value)


def listing(entries: list[tuple[Any, str]]) -> str:
    """التوزيع في سطر: $P(X=0)=0.1,\\ P(X=1)=0.3$."""
    return r",\ ".join(f"P(X={x})={p}" for x, p in entries)


# ---------------------------------------------------------------------------------------------------------------
# البدائل والفحص


def _number(value: Any) -> Any:
    if isinstance(value, (tuple, list)):
        return tuple(_number(v) for v in value)
    if isinstance(value, str):
        return value
    return float(value)


def _differ(a: Any, b: Any, apart: float) -> bool:
    a, b = _number(a), _number(b)
    if isinstance(a, tuple) or isinstance(b, tuple):
        if not (isinstance(a, tuple) and isinstance(b, tuple)) or len(a) != len(b):
            return True
        return any(_differ(p, q, apart) for p, q in zip(a, b, strict=True))
    if isinstance(a, str) or isinstance(b, str):
        return a != b
    return abs(a - b) >= apart


def pick(value: Any, pairs: Pairs, shown: Callable[[Any], str], apart: float = 1e-9) -> Made | None:
    """(الجواب، المشتتات، أنواعها) بنص العرض؛ None إن تقاربت قيمتان أو تساوى نصّان، فيعيد retry البناء."""
    values = [value, *(v for _, v in pairs)]
    if not all(_differ(a, b, apart) for a, b in combinations(values, 2)):
        return None
    texts = [shown(v) for v in values]
    if len(set(texts)) != len(texts):
        return None
    wrong, kinds = tagged_wrongs(
        texts[0], *[(kind, text) for (kind, _), text in zip(pairs, texts[1:], strict=True)]
    )
    return texts[0], wrong, kinds


def choose_wrongs(
    value: Any, pool: Pairs, apart: float = 1e-9, count: int = 3, valid: Any = None
) -> Pairs | None:
    """أول count مشتتات من pool تختلف قيمها عن الجواب وعن بعضها (ويقبلها valid إن أُعطي)، فلا يُسقط retry حالةً
    يتطابق فيها مشتتّان من قائمة ثابتة؛ None إن لم يكفِ pool."""
    chosen: list[tuple[str, Any]] = []
    seen = [value]
    for kind, candidate in pool:
        if valid is not None and not valid(candidate):
            continue
        if all(_differ(candidate, other, apart) for other in seen):
            chosen.append((kind, candidate))
            seen.append(candidate)
        if len(chosen) == count:
            return tuple(chosen)
    return None


def is_probability(value: Any) -> bool:
    return 0 <= F(value) <= 1


def check(
    kind: str, space: dict[str, Any], ask: list[Any], value: Any, pairs: Pairs, digits: int | None = None
) -> dict[str, Any]:
    """معطيات الفحص المستقل: نوعه (random_variable أو discrete أو binomial أو normal)، وفضاء التجربة كما كُتب في
    السؤال، والمطلوب (`["eq", 2]` و`["ge", 1]` و`["dist", [0, 1, 2]]` و`["k"]` و`["E"]` ...)، والجواب ومشتتاته
    بقيمها، والمنزلة للقيمة المقرَّبة."""
    return {
        "type": kind,
        "space": space,
        "ask": ask,
        "value": value,
        "wrongs": [v for _, v in pairs],
        "digits": digits,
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


def tenths_split(rng: random.Random, parts: int, total: int = 10) -> list[F]:
    """parts احتمالًا موجبًا بمنزلة عشرية واحدة مجموعها total/10 (تقسيم عشوائي منتظم)."""
    cuts = sorted(rng.sample(range(1, total), parts - 1))
    sizes = [b - a for a, b in zip([0, *cuts], [*cuts, total], strict=True)]
    return [F(s, 10) for s in sizes]


# ---------------------------------------------------------------------------------------------------------------
# الدرس 8.1: المتغير العشوائي المنفصل

# متغيرات تُعدّ قيمها (من 0 إلى n) ومتغيرات قياس تملأ فترة؛ كل حالة (السياق ومعطاه) نص مختلف، يُختار منها بالتساوي
COUNT_CONTEXTS = (
    ("عدد مرات ظهور الصورة عند رمي قطعة نقود {n} مرات", range(3, 11)),
    ("عدد مرات ظهور العدد 6 عند رمي حجر نرد {n} مرات", range(3, 11)),
    ("عدد الإجابات الصحيحة لطالب يخمّن إجابات {n} أسئلة", range(4, 11)),
    ("عدد البذور التي تنبت من {n} بذور مزروعة", range(3, 11)),
)
MEASURE_CONTEXTS = (
    ("زمن انتظار حافلة تصل كل {b} دقيقة، بالدقائق", ((0, 12), (0, 15), (0, 20), (0, 25), (0, 30))),
    ("كتلة بطيخة بالكيلوجرام من بطيخ كتله بين {a} و{b} كيلوجرامات", ((2, 6), (3, 8), (4, 9), (2, 7))),
    ("طول ورقة شجر بالسنتيمتر من أوراق أطوالها بين {a} و{b} سنتيمترًا", ((4, 11), (5, 12), (6, 15))),
    ("بُعد نقطة عشوائية على قطعة مستقيمة طولها {b} سنتيمترات عن أحد طرفيها", ((0, 5), (0, 8), (0, 10))),
)
VARIABLE_CASES = (
    *(("count", text, (0, n)) for text, ns in COUNT_CONTEXTS for n in ns),
    *(("measure", text, bounds) for text, all_bounds in MEASURE_CONTEXTS for bounds in all_bounds),
)
VERDICT = {"discrete": "منفصل", "continuous": "متصل"}


def value_set(shape: str, low: int, high: int) -> str:
    """القيم الممكنة: مجموعة تُعدّ $\\{0, 1, 2, 3\\}$ (وبنقاط حين تطول)، أو فترة $[0, 15]$."""
    if shape == "interval":
        return f"[{low}, {high}]"
    if high - low <= 4:
        return r"\{" + ", ".join(str(v) for v in range(low, high + 1)) + r"\}"
    return rf"\{{{low}, {low + 1}, {low + 2}, \ldots, {high}\}}"


def variable_text(option: tuple[str, int, int, str]) -> str:
    shape, low, high, verdict = option
    return f"${value_set(shape, low, high)}$، {VERDICT[verdict]}"


@unit8("8.1", example=1)
def random_variable_kind(rng: random.Random) -> Problem:
    """تصنيف المتغير العشوائي: منفصل إن أمكن عدّ قيمه، ومتصل إن ملأت فترة من الأعداد الحقيقية."""

    def build() -> tuple | None:
        kind, text, (low, high) = rng.choice(VARIABLE_CASES)
        context = text.format(n=high, a=low, b=high)
        if kind == "count":
            value = ("list", low, high, "discrete")
            pool = (
                ("concept", ("list", low, high, "continuous")),
                ("concept", ("interval", low, high, "continuous")),
                ("partial", ("list", low + 1, high, "discrete")),
            )
        else:
            value = ("interval", low, high, "continuous")
            pool = (
                ("concept", ("interval", low, high, "discrete")),
                ("concept", ("list", low, high, "discrete")),
                ("concept", ("list", low, high, "continuous")),
            )
        made = pick(value, pool, variable_text)
        return (kind, context, low, high, value, pool, made) if made else None

    kind, context, low, high, value, pool, made = retry(build)
    shown = value_set(value[0], low, high)
    if kind == "count":
        steps = (
            f"قيم $X$ الممكنة أعداد صحيحة من ${low}$ إلى ${high}$ يمكن عدّها: ${shown}$",
            "فـ $X$ متغير عشوائي منفصل",
        )
        space = {"kind": "count", "n": high}
    else:
        steps = (
            f"$X$ قياس يأخذ أي عدد حقيقي في الفترة ${shown}$، فلا يمكن عدّ قيمه",
            "فـ $X$ متغير عشوائي متصل",
        )
        space = {"kind": "measure", "low": low, "high": high}
    return make(
        "8.1",
        f"إذا كان $X$ {context}، فاكتب قيم $X$ الممكنة، وحدد هل هو منفصل أم متصل.",
        made,
        steps,
        "K",
        check("random_variable", space, ["kind"], value, pool),
        mcq_stem=f"إذا كان $X$ {context}، فأي مما يأتي قيم $X$ الممكنة ونوعه؟",
    )


COLORS = ("زرقاء", "خضراء", "صفراء", "بيضاء", "سوداء")


def balls(red: int, other: int) -> list[str]:
    return ["r"] * red + ["o"] * other


@unit8("8.1", example=2)
def two_draws_with_replacement(rng: random.Random) -> Problem:
    """سحبتان مع الإرجاع: احتمال الحمراء ثابت في كل سحبة، واحتمال القيمة مجموع مسارات المخطط الشجري التي تعطيها."""

    def build() -> tuple | None:
        total = rng.randint(5, 10)
        red = rng.randint(2, total - 2)
        other, k = total - red, rng.randint(0, 2)
        p, q = F(red, total), F(other, total)
        value = {0: q * q, 1: 2 * p * q, 2: p * p}[k]
        without = F({0: other * (other - 1), 1: 2 * red * other, 2: red * (red - 1)}[k], total * (total - 1))
        pool = (
            ("formula", without),
            ("partial", p * q if k == 1 else (p if k == 2 else q)),
            ("swap", {0: p * p, 1: p * p + q * q, 2: q * q}[k]),
            ("concept", F(1, 3)),
        )
        pairs = choose_wrongs(value, pool)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(frac(v)))
        return (total, red, other, k, p, q, value, pairs, made) if made else None

    total, red, other, k, p, q, value, pairs, made = retry(build)
    color = rng.choice(COLORS)
    path = {
        0: f"مسار واحد: غير حمراء مرتين، $P(X=0)={frac(q)}\\cdot{frac(q)}={frac(value)}$",
        1: f"مساران: حمراء ثم غيرها وغيرها ثم حمراء، $P(X=1)=2\\cdot{frac(p)}\\cdot{frac(q)}={frac(value)}$",
        2: f"مسار واحد: حمراء مرتين، $P(X=2)={frac(p)}\\cdot{frac(p)}={frac(value)}$",
    }[k]
    steps = (
        f"احتمال الحمراء في كل سحبة ${frac(p)}$ وغيرها ${frac(q)}$، ولا يتغيران لأن السحب مع الإرجاع",
        path,
    )
    return make(
        "8.1",
        f"كيس فيه {total} كرات: {red} حمراء و{other} {color}، سُحبت منه كرتان مع الإرجاع. "
        f"إذا كان $X$ عدد الحمراء، فأوجد $P(X={k})$.",
        made,
        steps,
        "A",
        check(
            "discrete",
            {
                "kind": "draws",
                "items": balls(red, other),
                "draws": 2,
                "replace": True,
                "statistic": ["count", "r"],
            },
            ["eq", k],
            value,
            pairs,
        ),
    )


@unit8("8.1", example=2)
def one_draw_card(rng: random.Random) -> Problem:
    """سحب بطاقة واحدة: احتمال القيمة عدد بطاقاتها على عدد البطاقات كلها."""

    def build() -> tuple | None:
        labels = sorted(rng.sample(range(1, 10), 3))
        counts = [rng.randint(2, 4) for _ in labels]
        total = sum(counts)
        index = rng.randrange(3)
        x, count = labels[index], counts[index]
        value = F(count, total)
        others = [F(c, total) for i, c in enumerate(counts) if i != index]
        pool = (
            ("concept", F(1, 3)),
            ("formula", F(count, total - count)),
            *(("nearby", o) for o in others),
            ("partial", F(1, total)),
        )
        pairs = choose_wrongs(value, pool, valid=is_probability)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(frac(v)))
        return (labels, counts, total, x, count, value, pairs, made) if made else None

    labels, counts, total, x, count, value, pairs, made = retry(build)
    (a, b, c), (u, v, w) = counts, labels
    steps = (
        f"عدد البطاقات ${total}$، منها ${count}$ تحمل العدد ${x}$",
        f"$P(X={x})=\\frac{{{count}}}{{{total}}}"
        + ("" if value.denominator == total else f"={frac(value)}")
        + "$",
    )
    return make(
        "8.1",
        f"صندوق فيه {total} بطاقات: {a} تحمل العدد {u} و{b} تحمل {v} و{c} تحمل {w}، سُحبت منه بطاقة عشوائيًا. "
        f"إذا كان $X$ العدد عليها، فأوجد $P(X={x})$.",
        made,
        steps,
        "K",
        check(
            "discrete",
            {
                "kind": "draws",
                "items": [lab for lab, n in zip(labels, counts, strict=True) for _ in range(n)],
                "draws": 1,
                "replace": True,
                "statistic": ["value"],
            },
            ["eq", x],
            value,
            pairs,
        ),
    )


# حدثان مستقلان باحتمالين: السياق ووصف X ونص الاحتمالين (لاحتمالين مختلفين أو لاحتمال واحد يتكرر)
PAIR_CONTEXTS = (
    ("يرمي لاعبان الكرة نحو السلة باستقلال، واحتمالا تسجيلهما ${p1}$ و${p2}$.", "عدد مرات التسجيل"),
    ("يعمل جهازا إنذار باستقلال، واحتمالا عمل كل منهما ${p1}$ و${p2}$.", "عدد الجهازين العاملين"),
    ("يجيب طالبان عن سؤال باستقلال، واحتمالا إجابتهما الصحيحة ${p1}$ و${p2}$.", "عدد الإجابات الصحيحة"),
)
REPEAT_CONTEXTS = (
    ("يرمي لاعب الكرة نحو السلة مرتين باستقلال، واحتمال التسجيل في كل رمية ${p}$.", "عدد مرات التسجيل"),
    ("تُزرع بذرتان باستقلال، واحتمال أن تنبت كل منهما ${p}$.", "عدد البذور النابتة"),
)


def two_events(rng: random.Random) -> tuple[str, str, F, F]:
    """(نص السياق، وصف X، p1، p2) لحدثين مستقلين باحتمالين بمنزلة عشرية واحدة."""
    if rng.random() < 0.6:
        text, what = rng.choice(PAIR_CONTEXTS)
        p1, p2 = (F(v, 10) for v in rng.sample(range(2, 10), 2))
        return text.replace("{p1}", dec(p1)).replace("{p2}", dec(p2)), what, p1, p2
    text, what = rng.choice(REPEAT_CONTEXTS)
    p = F(rng.randint(2, 9), 10)
    return text.replace("{p}", dec(p)), what, p, p


def two_event_space(p1: F, p2: F) -> dict[str, Any]:
    return {"kind": "independent", "probs": [p1, p2]}


@unit8("8.1", example=3)
def two_independent_events(rng: random.Random) -> Problem:
    """عدد مرات وقوع حدث في محاولتين مستقلتين: ضرب احتمالي كل حالة (والمتممة للإخفاق) وجمع الحالات المتنافية."""

    def build() -> tuple | None:
        context, what, p1, p2 = two_events(rng)
        q1, q2 = 1 - p1, 1 - p2
        k = rng.randint(0, 2)
        value = {0: q1 * q2, 1: p1 * q2 + q1 * p2, 2: p1 * p2}[k]
        pool = {
            0: (
                ("formula", 1 - p1 * p2),
                ("partial", q1),
                ("swap", p1 * p2),
                ("sign", q1 + q2),
                ("concept", 1 - p1 - p2),
            ),
            1: (
                ("partial", p1 * q2),
                ("concept", p1 * p2),
                ("swap", q1 * q2),
                ("direction", 1 - p1 * p2),
                ("formula", p1 + p2),
            ),
            2: (
                ("formula", p1 + p2),
                ("partial", p1),
                ("swap", q1 * q2),
                ("direction", 1 - q1 * q2),
                ("concept", (p1 + p2) / 2),
            ),
        }[k]
        pairs = choose_wrongs(value, pool, valid=is_probability)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(dec(v)))
        return (context, what, p1, p2, k, value, pairs, made) if made else None

    context, what, p1, p2, k, value, pairs, made = retry(build)
    q1, q2 = 1 - p1, 1 - p2
    way = {
        0: f"$X=0$ إخفاقان: $P(X=0)={dec(q1)}\\times{dec(q2)}={dec(value)}$",
        1: f"$X=1$ نجاح الأول وحده أو الثاني وحده (حالتان متنافيتان): "
        f"$P(X=1)={dec(p1)}\\times{dec(q2)}+{dec(q1)}\\times{dec(p2)}={dec(value)}$",
        2: f"$X=2$ نجاحان: $P(X=2)={dec(p1)}\\times{dec(p2)}={dec(value)}$",
    }[k]
    steps = (f"احتمالا الإخفاق بالمتممة: ${dec(q1)}$ و${dec(q2)}$", way)
    return make(
        "8.1",
        f"{context} إذا كان $X$ {what}، فأوجد $P(X={k})$.",
        made,
        steps,
        "A",
        check("discrete", two_event_space(p1, p2), ["eq", k], value, pairs),
    )


@unit8("8.1", example=3)
def two_events_distribution(rng: random.Random) -> Problem:
    """التوزيع الاحتمالي كاملًا لعدد مرات وقوع حدث في محاولتين مستقلتين، ومجموع احتمالاته 1."""

    def build() -> tuple | None:
        context, what, p1, p2 = two_events(rng)
        q1, q2 = 1 - p1, 1 - p2
        value = (q1 * q2, p1 * q2 + q1 * p2, p1 * p2)
        pool = (
            ("swap", value[::-1]),
            ("partial", (q1 * q2, p1 * q2, p1 * p2)),
            ("swap", (value[0], value[2], value[1])),
            ("swap", (value[1], value[0], value[2])),
        )
        pairs = choose_wrongs(value, pool)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(listing([(x, dec(p)) for x, p in enumerate(v)])))
        return (context, what, p1, p2, value, pairs, made) if made else None

    context, what, p1, p2, value, pairs, made = retry(build)
    q1, q2 = 1 - p1, 1 - p2
    steps = (
        f"$P(X=0)={dec(q1)}\\times{dec(q2)}={dec(value[0])}$، و$P(X=2)={dec(p1)}\\times{dec(p2)}={dec(value[2])}$",
        f"$P(X=1)={dec(p1)}\\times{dec(q2)}+{dec(q1)}\\times{dec(p2)}={dec(value[1])}$",
        f"المجموع ${dec(value[0])}+{dec(value[1])}+{dec(value[2])}=1$",
    )
    return make(
        "8.1",
        f"{context} أوجد التوزيع الاحتمالي لـ $X$ {what}.",
        made,
        steps,
        "R",
        check("discrete", two_event_space(p1, p2), ["dist", [0, 1, 2]], value, pairs),
    )


def table_text(values: list[int], probs: list[str]) -> str:
    return listing(list(zip(values, probs, strict=True)))


def table_ask(rng: random.Random) -> tuple[list[int], int]:
    """قيم X أربع متتالية من 0 أو 1، وحد «أو أكثر» من قيمها الوسطى."""
    start = rng.randint(0, 1)
    values = list(range(start, start + 4))
    return values, rng.choice(values[1:3])


def at_least_pool(values: list[int], probs: list[F], c: int) -> Pairs:
    def total(test: Callable[[int], bool]) -> F:
        return sum((p for x, p in zip(values, probs, strict=True) if test(x)), F(0))

    return (
        ("direction", total(lambda x: x > c)),
        ("swap", total(lambda x: x <= c)),
        ("partial", total(lambda x: x == c)),
        ("nearby", total(lambda x: x < c)),
    )


@unit8("8.1", example=4)
def table_at_least(rng: random.Random) -> Problem:
    """جدول توزيع احتمالي: كل احتمال بين 0 و1 ومجموعها 1، واحتمال «قيمة أو أكثر» مجموع احتمالات قيمها."""

    def build() -> tuple | None:
        values, c = table_ask(rng)
        probs = tenths_split(rng, 4)
        value = sum((p for x, p in zip(values, probs, strict=True) if x >= c), F(0))
        pairs = choose_wrongs(value, at_least_pool(values, probs, c))
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(dec(v)))
        return (values, c, probs, value, pairs, made) if made else None

    values, c, probs, value, pairs, made = retry(build)
    kept = [p for x, p in zip(values, probs, strict=True) if x >= c]
    steps = (
        "كل احتمال بين $0$ و$1$، ومجموعها $" + "+".join(dec(p) for p in probs) + "=1$، فالجدول توزيع احتمالي",
        f"$P(X\\ge {c})=" + "+".join(dec(p) for p in kept) + f"={dec(value)}$",
    )
    return make(
        "8.1",
        f"التوزيع الاحتمالي للمتغير $X$: ${table_text(values, [dec(p) for p in probs])}$. أوجد $P(X\\ge {c})$.",
        made,
        steps,
        "A",
        check("discrete", {"kind": "table", "values": values, "probs": probs}, ["ge", c], value, pairs),
    )


@unit8("8.1", example=4)
def table_missing_value(rng: random.Random) -> Problem:
    """الاحتمال الناقص في جدول توزيع: مجموع الاحتمالات 1."""

    def build() -> tuple | None:
        values, _ = table_ask(rng)
        probs = tenths_split(rng, 4)
        index = rng.randrange(4)
        value = probs[index]
        rest = 1 - value
        pool = (
            ("concept", rest),
            ("nearby", value + F(1, 10)),
            ("nearby", value - F(1, 10)),
            ("coefficient", F(1, 4)),
        )
        pairs = choose_wrongs(value, pool, valid=lambda v: 0 < v < 1)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(dec(v)))
        return (values, probs, index, value, pairs, made) if made else None

    values, probs, index, value, pairs, made = retry(build)
    shown = [("k" if i == index else dec(p)) for i, p in enumerate(probs)]
    known = [dec(p) for i, p in enumerate(probs) if i != index]
    steps = (
        "مجموع الاحتمالات في التوزيع الاحتمالي $1$: $" + "+".join(shown) + "=1$",
        f"$k=1-({'+'.join(known)})={dec(value)}$، وهي بين $0$ و$1$",
    )
    linear = [["k", 1, 0] if i == index else p for i, p in enumerate(probs)]
    return make(
        "8.1",
        f"إذا كان ${table_text(values, shown)}$ توزيعًا احتماليًا للمتغير $X$، فأوجد $k$.",
        made,
        steps,
        "K",
        check("discrete", {"kind": "table", "values": values, "probs": linear}, ["k"], value, pairs),
    )


@unit8("8.1", example=4)
def table_unknown_at_least(rng: random.Random) -> Problem:
    """جدول احتمالاته بدلالة k: مجموعها 1 يعطي k، ثم احتمال «قيمة أو أكثر» بالجمع."""

    def build() -> tuple | None:
        values, c = table_ask(rng)
        k = F(rng.choice([1, 2, 3]), 20)
        slots = rng.sample(range(4), 2)
        coefs = [0, 0, 0, 0]
        coefs[slots[0]], coefs[slots[1]] = 1, rng.randint(2, 3)
        rest = 1 - k * sum(coefs)
        fixed = [i for i in range(4) if coefs[i] == 0]
        units = int(rest * 20)  # الباقي بأجزاء من عشرين، لكل احتمال ثابت جزء على الأقل
        if units < len(fixed):
            return None
        cut = rng.randint(1, units - 1)
        consts = [F(cut, 20), F(units - cut, 20)]
        probs = [k * coefs[i] if coefs[i] else consts[fixed.index(i)] for i in range(4)]
        value = sum((p for x, p in zip(values, probs, strict=True) if x >= c), F(0))
        careless = 1 - sum(consts)  # k دون القسمة على مجموع المعاملات
        wrong_probs = [careless * coefs[i] if coefs[i] else probs[i] for i in range(4)]
        pool = (
            ("partial", k),
            *at_least_pool(values, probs, c)[:2],
            ("formula", sum((p for x, p in zip(values, wrong_probs, strict=True) if x >= c), F(0))),
        )
        pairs = choose_wrongs(value, pool, valid=is_probability)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(dec(v)))
        return (values, c, k, coefs, probs, value, pairs, made) if made else None

    values, c, k, coefs, probs, value, pairs, made = retry(build)

    def entry(i: int) -> str:
        return {0: dec(probs[i]), 1: "k"}.get(coefs[i], f"{coefs[i]}k")

    shown = [entry(i) for i in range(4)]
    total_coef = sum(coefs)
    const = sum(p for i, p in enumerate(probs) if coefs[i] == 0)
    kept = [p for x, p in zip(values, probs, strict=True) if x >= c]
    steps = (
        f"مجموع الاحتمالات $1$: ${total_coef}k+{dec(const)}=1$، فـ $k={dec(k)}$",
        f"الاحتمالات: ${table_text(values, [dec(p) for p in probs])}$",
        f"$P(X\\ge {c})=" + "+".join(dec(p) for p in kept) + f"={dec(value)}$",
    )
    linear = [["k", coefs[i], 0] if coefs[i] else probs[i] for i in range(4)]
    return make(
        "8.1",
        f"إذا كان ${table_text(values, shown)}$ توزيعًا احتماليًا للمتغير $X$، فأوجد $P(X\\ge {c})$.",
        made,
        steps,
        "R",
        check("discrete", {"kind": "table", "values": values, "probs": linear}, ["ge", c], value, pairs),
    )


# ---------------------------------------------------------------------------------------------------------------
# الدرس 8.2: القيمة المتوقعة والتباين

HUNDREDTH = "مقرّبًا لأقرب جزء من مئة"


def num(value: Any) -> str:
    """عدد (توقع أو تباين) عشريًا إن انتهى بأربع منازل على الأكثر، وإلا كسرًا."""
    return prob(value)


def moments(values: list[int], probs: list[F]) -> tuple[F, F, F]:
    """(التوقع، توقع المربع، التباين) بجدول الانحرافات كما يُحسب في الدرس."""
    mean = sum((x * p for x, p in zip(values, probs, strict=True)), F(0))
    square = sum((x * x * p for x, p in zip(values, probs, strict=True)), F(0))
    variance = sum(((x - mean) ** 2 * p for x, p in zip(values, probs, strict=True)), F(0))
    return mean, square, variance


def terms(values: list[int], probs: list[str]) -> str:
    """$0(0.1)+1(0.3)+...$: حواصل ضرب القيم في احتمالاتها."""
    return "+".join(
        f"{x}\\left({p}\\right)" if x < 0 else f"{x}({p})" for x, p in zip(values, probs, strict=True)
    )


def payoff_values(rng: random.Random) -> list[int]:
    """قيم X: أربعة أعداد متتالية، أو مكاسب لعبة من قائمة مألوفة."""
    if rng.random() < 0.5:
        start = rng.randint(0, 2)
        return list(range(start, start + 4))
    return sorted(rng.sample([0, 1, 2, 3, 5, 10, 15, 20], 4))


@unit8("8.2", example=1)
def expected_value_table(rng: random.Random) -> Problem:
    """القيمة المتوقعة من جدول التوزيع: مجموع حواصل ضرب القيم في احتمالاتها، وهي متوسط النواتج عند تكرار التجربة."""

    def build() -> tuple | None:
        values = payoff_values(rng)
        probs = tenths_split(rng, 4)
        mean, square, _ = moments(values, probs)
        pool = (
            ("concept", F(sum(values), 4)),
            ("partial", sum((x * p for x, p in zip(values[:3], probs[:3], strict=True)), F(0))),
            ("square", square),
            ("partial", sum((x * p for x, p in zip(values[1:], probs[1:], strict=True)), F(0))),
        )
        pairs = choose_wrongs(mean, pool)
        if pairs is None:
            return None
        made = pick(mean, pairs, lambda v: mathed(num(v)))
        return (values, probs, mean, pairs, made) if made else None

    values, probs, mean, pairs, made = retry(build)
    shown = [dec(p) for p in probs]
    steps = (
        f"$E(X)={terms(values, shown)}={num(mean)}$",
        f"أي إن متوسط قيم $X$ نحو ${num(mean)}$ عند تكرار التجربة مرات كثيرة",
    )
    return make(
        "8.2",
        f"التوزيع الاحتمالي للمتغير $X$: ${table_text(values, shown)}$. أوجد القيمة المتوقعة $E(X)$.",
        made,
        steps,
        "K",
        check("discrete", {"kind": "table", "values": values, "probs": probs}, ["E"], mean, pairs),
    )


def bag(rng: random.Random) -> tuple[int, int, int, str]:
    """(عدد الكرات، الحمراء، غيرها، لون غيرها)."""
    total = rng.randint(5, 10)
    red = rng.randint(2, total - 2)
    return total, red, total - red, rng.choice(COLORS)


def without_replacement(total: int, red: int, other: int) -> tuple[F, F, F]:
    pairs = total * (total - 1)
    return F(other * (other - 1), pairs), F(2 * red * other, pairs), F(red * (red - 1), pairs)


def without_steps(total: int, red: int, other: int, dist: tuple[F, F, F]) -> tuple[str, str]:
    n1 = total - 1
    return (
        f"الأولى حمراء باحتمال $\\frac{{{red}}}{{{total}}}$، وبعدها تتغير الكرات فالمقام ${n1}$ لأن السحب دون إرجاع",
        f"$P(X=0)=\\frac{{{other}}}{{{total}}}\\cdot\\frac{{{other - 1}}}{{{n1}}}={frac(dist[0])}$، "
        f"$P(X=1)=2\\cdot\\frac{{{red}}}{{{total}}}\\cdot\\frac{{{other}}}{{{n1}}}={frac(dist[1])}$، "
        f"$P(X=2)=\\frac{{{red}}}{{{total}}}\\cdot\\frac{{{red - 1}}}{{{n1}}}={frac(dist[2])}$",
    )


def draws_space(red: int, other: int) -> dict[str, Any]:
    return {
        "kind": "draws",
        "items": balls(red, other),
        "draws": 2,
        "replace": False,
        "statistic": ["count", "r"],
    }


@unit8("8.2", example=2)
def draws_without_replacement_distribution(rng: random.Random) -> Problem:
    """سحبتان دون إرجاع: احتمال الثانية يتغير بعد الأولى، ومجموع احتمالات التوزيع 1."""

    def build() -> tuple | None:
        total, red, other, color = bag(rng)
        dist = without_replacement(total, red, other)
        size = total * total
        pool = (
            ("formula", (F(other * other, size), F(2 * red * other, size), F(red * red, size))),
            ("swap", dist[::-1]),
            ("partial", (dist[0], dist[1] / 2, dist[2])),
            ("concept", (F(1, 3), F(1, 3), F(1, 3))),
        )
        pairs = choose_wrongs(dist, pool)
        if pairs is None:
            return None
        made = pick(dist, pairs, lambda v: mathed(listing([(x, frac(p)) for x, p in enumerate(v)])))
        return (total, red, other, color, dist, pairs, made) if made else None

    total, red, other, color, dist, pairs, made = retry(build)
    steps = (*without_steps(total, red, other, dist), "مجموع الاحتمالات $1$")
    return make(
        "8.2",
        f"كيس فيه {total} كرات: {red} حمراء و{other} {color}، سُحبت منه كرتان دون إرجاع. "
        "أوجد التوزيع الاحتمالي لـ $X$ عدد الحمراء.",
        made,
        steps,
        "A",
        check("discrete", draws_space(red, other), ["dist", [0, 1, 2]], dist, pairs),
    )


@unit8("8.2", example=2)
def draws_without_replacement_expectation(rng: random.Random) -> Problem:
    """التوقع من توزيع سحبتين دون إرجاع: مجموع حواصل ضرب القيم في احتمالاتها."""

    def build() -> tuple | None:
        total, red, other, color = bag(rng)
        dist = without_replacement(total, red, other)
        mean = dist[1] + 2 * dist[2]
        pool = (
            ("partial", F(red, total)),
            ("formula", F(2 * red, total - 1)),
            ("concept", F(1)),
            ("swap", F(2 * other, total)),
        )
        pairs = choose_wrongs(mean, pool)
        if pairs is None:
            return None
        made = pick(mean, pairs, lambda v: mathed(frac(v)))
        return (total, red, other, color, dist, mean, pairs, made) if made else None

    total, red, other, color, dist, mean, pairs, made = retry(build)
    steps = (
        *without_steps(total, red, other, dist),
        f"$E(X)=0\\cdot{frac(dist[0])}+1\\cdot{frac(dist[1])}+2\\cdot{frac(dist[2])}={frac(mean)}$",
    )
    return make(
        "8.2",
        f"كيس فيه {total} كرات: {red} حمراء و{other} {color}، سُحبت منه كرتان دون إرجاع، و$X$ عدد الحمراء. "
        "أوجد $E(X)$.",
        made,
        steps,
        "A",
        check("discrete", draws_space(red, other), ["E"], mean, pairs),
    )


@unit8("8.2", example=2)
def draws_net_gain(rng: random.Random) -> Problem:
    """توقع الربح الصافي في لعبة سحب دون إرجاع: توقع المكسب ناقص كلفة اللعب، وإشارته تفسّر عدالة اللعبة."""

    def build() -> tuple | None:
        total, red, other, color = bag(rng)
        prize, cost = rng.randint(3, 10), rng.randint(3, 10)
        dist = without_replacement(total, red, other)
        mean = prize * (dist[1] + 2 * dist[2]) - cost
        if mean == 0:
            return None
        pool = (
            ("partial", mean + cost),
            ("sign", -mean),
            ("formula", prize * F(red, total) - cost),
            ("concept", F(prize - cost)),
        )
        pairs = choose_wrongs(mean, pool)
        if pairs is None:
            return None
        made = pick(mean, pairs, lambda v: mathed(num(v)))
        return (total, red, other, color, prize, cost, dist, mean, pairs, made) if made else None

    total, red, other, color, prize, cost, dist, mean, pairs, made = retry(build)
    gain = mean + cost
    verdict = "موجب: يربح اللاعب في المتوسط" if mean > 0 else "سالب: يخسر اللاعب في المتوسط"
    steps = (
        *without_steps(total, red, other, dist),
        f"الربح الصافي ${prize}X-{cost}$، و$E(X)={frac(dist[1] + 2 * dist[2])}$",
        f"$E({prize}X-{cost})={prize}\\cdot{frac(dist[1] + 2 * dist[2])}-{cost}={num(gain)}-{cost}={num(mean)}$، {verdict}",
    )
    return make(
        "8.2",
        f"يدفع لاعب {cost} ريالات ليسحب كرتين دون إرجاع من كيس فيه {red} حمراء و{other} {color}، "
        f"ويأخذ {prize} ريالات عن كل حمراء. ما توقع ربحه الصافي؟",
        made,
        steps,
        "R",
        check("discrete", draws_space(red, other), ["lin_E", prize, -cost], mean, pairs),
    )


def spread_table(rng: random.Random) -> tuple[list[int], list[F]]:
    """جدول لحساب التباين: أربع قيم متتالية واحتمالات بمنزلة عشرية واحدة."""
    start = rng.randint(0, 3)
    return list(range(start, start + 4)), tenths_split(rng, 4)


def deviation_steps(values: list[int], probs: list[F], mean: F, variance: F) -> tuple[str, str]:
    shown = [dec(p) for p in probs]
    parts = "+".join(f"({x}-{num(mean)})^{{2}}({p})" for x, p in zip(values, shown, strict=True))
    return (f"$\\mu=E(X)={terms(values, shown)}={num(mean)}$", f"$\\sigma^{{2}}={parts}={num(variance)}$")


@unit8("8.2", example=3)
def variance_from_table(rng: random.Random) -> Problem:
    """التباين: مجموع مربعات الانحرافات عن التوقع مضروبة في الاحتمالات."""

    def build() -> tuple | None:
        values, probs = spread_table(rng)
        mean, square, variance = moments(values, probs)
        pool = (
            ("partial", square),
            ("square", square - mean),
            ("concept", sum(((x - mean) ** 2 for x in values), F(0)) / 4),
            ("formula", square - mean * mean / 2),
        )
        pairs = choose_wrongs(variance, pool)
        if pairs is None:
            return None
        made = pick(variance, pairs, lambda v: mathed(num(v)))
        return (values, probs, mean, variance, pairs, made) if made else None

    values, probs, mean, variance, pairs, made = retry(build)
    return make(
        "8.2",
        f"التوزيع الاحتمالي للمتغير $X$: ${table_text(values, [dec(p) for p in probs])}$. أوجد التباين $\\sigma^{{2}}$.",
        made,
        deviation_steps(values, probs, mean, variance),
        "A",
        check("discrete", {"kind": "table", "values": values, "probs": probs}, ["Var"], variance, pairs),
    )


@unit8("8.2", example=3)
def standard_deviation_table(rng: random.Random) -> Problem:
    """الانحراف المعياري: الجذر التربيعي للتباين، مقرَّبًا."""

    def build() -> tuple | None:
        values, probs = spread_table(rng)
        mean, square, variance = moments(values, probs)

        def root(v: F) -> F:
            return half_up(F(math.sqrt(v)), 2)

        sigma = root(variance)
        pool = (
            ("square", half_up(variance, 2)),
            ("partial", root(square)),
            ("concept", root(sum(((x - mean) ** 2 for x in values), F(0)) / 4)),
            ("formula", root(square - mean) if square >= mean else F(-1)),
        )
        pairs = choose_wrongs(sigma, pool, apart=0.02, valid=lambda v: v >= 0)
        if pairs is None:
            return None
        made = pick(sigma, pairs, lambda v: mathed(dec(v)), apart=0.02)
        return (values, probs, mean, variance, sigma, pairs, made) if made else None

    values, probs, mean, variance, sigma, pairs, made = retry(build)
    steps = (
        *deviation_steps(values, probs, mean, variance),
        f"$\\sigma=\\sqrt{{{num(variance)}}}\\approx {dec(sigma)}$",
    )
    return make(
        "8.2",
        f"توزيع $X$: ${table_text(values, [dec(p) for p in probs])}$. أوجد الانحراف المعياري $\\sigma$ {HUNDREDTH}.",
        made,
        steps,
        "R",
        check(
            "discrete", {"kind": "table", "values": values, "probs": probs}, ["SD"], sigma, pairs, digits=2
        ),
    )


def eighths_table(rng: random.Random) -> tuple[list[int], list[F]]:
    """جدول باحتمالات كسرية: ثلاث قيم أو أربع واحتمالات بأثمان (مختزلة)."""
    size = rng.choice([3, 4])
    start = rng.randint(0, 2)
    return list(range(start, start + size)), [p * 10 / 8 for p in tenths_split(rng, size, total=8)]


def linear_text(a: int, b: int) -> str:
    return f"{a}X{b:+d}"


@unit8("8.2", example=4)
def linear_expectation(rng: random.Random) -> Problem:
    """توقع تحويل خطي: $E(aX+b)=aE(X)+b$."""

    def build() -> tuple | None:
        values, probs = eighths_table(rng)
        a, b = rng.choice([2, 3, 4, 5, -2, -3]), rng.choice([v for v in range(-6, 7) if v])
        mean = moments(values, probs)[0]
        value = a * mean + b
        pool = (
            ("partial", a * mean),
            ("formula", mean + b),
            ("sign", a * mean - b),
            ("concept", a * mean + a * b),
        )
        pairs = choose_wrongs(value, pool)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(frac(v)))
        return (values, probs, a, b, mean, value, pairs, made) if made else None

    values, probs, a, b, mean, value, pairs, made = retry(build)
    shown = [frac(p) for p in probs]
    factor = frac(mean) if mean >= 0 else f"\\left({frac(mean)}\\right)"
    steps = (
        f"$E(X)={terms(values, shown)}={frac(mean)}$",
        f"$E({linear_text(a, b)})={a}E(X){b:+d}={a}\\cdot{factor}{b:+d}={frac(value)}$",
    )
    return make(
        "8.2",
        f"التوزيع الاحتمالي للمتغير $X$: ${table_text(values, shown)}$. أوجد $E({linear_text(a, b)})$.",
        made,
        steps,
        "A",
        check("discrete", {"kind": "table", "values": values, "probs": probs}, ["lin_E", a, b], value, pairs),
    )


@unit8("8.2", example=4)
def linear_variance(rng: random.Random) -> Problem:
    """تباين تحويل خطي: $\\operatorname{Var}(aX+b)=a^2\\operatorname{Var}(X)$، والثابت لا يغيّر التباين."""

    def build() -> tuple | None:
        values, probs = eighths_table(rng)
        a, b = rng.choice([2, 3, 4, -2, -3]), rng.choice([v for v in range(-6, 7) if v])
        mean, square, variance = moments(values, probs)
        value = a * a * variance
        pool = (
            ("square", a * variance),
            ("concept", a * a * variance + b),
            ("partial", variance),
            ("formula", a * a * square),
        )
        pairs = choose_wrongs(value, pool, valid=lambda v: v > 0)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(frac(v)))
        return (values, probs, a, b, mean, square, variance, value, pairs, made) if made else None

    values, probs, a, b, mean, square, variance, value, pairs, made = retry(build)
    shown = [frac(p) for p in probs]
    steps = (
        f"$E(X)={frac(mean)}$، و$E(X^{{2}})={frac(square)}$",
        f"$\\operatorname{{Var}}(X)={frac(square)}-\\left({frac(mean)}\\right)^{{2}}={frac(variance)}$",
        f"$\\operatorname{{Var}}({linear_text(a, b)})=({a})^{{2}}\\cdot{frac(variance)}={frac(value)}$، "
        "والثابت لا يغيّر التباين",
    )
    return make(
        "8.2",
        f"التوزيع الاحتمالي للمتغير $X$: ${table_text(values, shown)}$. أوجد $\\operatorname{{Var}}({linear_text(a, b)})$.",
        made,
        steps,
        "R",
        check(
            "discrete", {"kind": "table", "values": values, "probs": probs}, ["lin_Var", a, b], value, pairs
        ),
    )


# دوال احتمال بصيغة: (الصيغة كما تُكتب بعد k، ونصها للفحص، وقيمتها، والقيم التي تصلح لها)
WEIGHTS: tuple[tuple[str, str, Callable[[int], int], tuple[int, ...]], ...] = (
    ("x", "x", lambda x: x, (1, 2, 3, 4, 5)),
    ("(x+1)", "x+1", lambda x: x + 1, (0, 1, 2, 3, 4)),
    ("(x+2)", "x+2", lambda x: x + 2, (0, 1, 2, 3, 4)),
    ("x^{2}", "x**2", lambda x: x * x, (1, 2, 3, 4)),
    ("(2x+1)", "2*x+1", lambda x: 2 * x + 1, (0, 1, 2, 3, 4)),
    ("(2x-1)", "2*x-1", lambda x: 2 * x - 1, (1, 2, 3, 4)),
    ("(x^{2}+1)", "x**2+1", lambda x: x * x + 1, (0, 1, 2, 3)),
    ("(6-x)", "6-x", lambda x: 6 - x, (1, 2, 3, 4, 5)),
)
# كل حالة (الصيغة وقيم متتالية منها، ثلاث أو أربع) نص مختلف، يُختار منها بالتساوي
FUNCTION_CASES = tuple(
    (shown, formula, rule, domain[start : start + size])
    for shown, formula, rule, domain in WEIGHTS
    for size in (3, 4)
    for start in range(len(domain) - size + 1)
)


def function_case(rng: random.Random) -> tuple[str, str, tuple[int, ...], list[int], F]:
    shown, formula, rule, values = rng.choice(FUNCTION_CASES)
    weights = [rule(x) for x in values]
    return shown, formula, values, weights, F(1, sum(weights))


def function_stem(shown: str, values: tuple[int, ...], ask: str) -> str:
    return (
        f"إذا كانت $P(X=x)=k{shown}$ للقيم $x={', '.join(str(v) for v in values)}$ دالة احتمال للمتغير $X$، "
        f"فأوجد {ask}."
    )


def function_space(formula: str, values: tuple[int, ...]) -> dict[str, Any]:
    return {"kind": "formula", "values": list(values), "weight": formula}


def k_step(weights: list[int], k: F) -> str:
    return f"مجموع الاحتمالات $1$: $k({'+'.join(str(w) for w in weights)})=1$، فـ $k={frac(k)}$"


@unit8("8.2", example=5)
def probability_function_k(rng: random.Random) -> Problem:
    """الثابت في دالة احتمال بصيغة: مجموع احتمالاتها كلها 1."""

    def build() -> tuple | None:
        shown, formula, values, weights, k = function_case(rng)
        pool = (
            ("concept", F(1, len(values))),
            ("partial", F(1, sum(weights) - weights[-1])),
            ("formula", F(1, sum(values)) if sum(values) else F(2)),
            ("nearby", F(1, sum(weights) + 1)),
        )
        pairs = choose_wrongs(k, pool, valid=lambda v: 0 < v <= 1)
        if pairs is None:
            return None
        made = pick(k, pairs, lambda v: mathed(frac(v)))
        return (shown, formula, values, weights, k, pairs, made) if made else None

    shown, formula, values, weights, k, pairs, made = retry(build)
    entries = "، ".join(f"$P(X={x})={'' if w == 1 else w}k$" for x, w in zip(values, weights, strict=True))
    return make(
        "8.2",
        function_stem(shown, values, "$k$"),
        made,
        (f"بالتعويض: {entries}", k_step(weights, k)),
        "A",
        check("discrete", function_space(formula, values), ["k"], k, pairs),
    )


@unit8("8.2", example=5)
def probability_function_interval(rng: random.Random) -> Problem:
    """احتمال فترة من دالة احتمال بصيغة: k من مجموع الاحتمالات ثم جمع احتمالات قيم الفترة."""

    def build() -> tuple | None:
        shown, formula, values, weights, k = function_case(rng)
        low = rng.choice(values[:-1])
        high = rng.choice([v for v in values if v > low])
        if (low, high) == (values[0], values[-1]):
            return None
        inside = sum(w for x, w in zip(values, weights, strict=True) if low <= x <= high)
        value = k * inside
        strict = sum(w for x, w in zip(values, weights, strict=True) if low < x < high)
        pool = (
            ("direction", k * strict),
            ("swap", 1 - value),
            ("concept", F(sum(1 for x in values if low <= x <= high), len(values))),
            ("partial", k * (inside - weights[values.index(high)])),
        )
        pairs = choose_wrongs(value, pool, valid=is_probability)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(frac(v)))
        return (shown, formula, values, weights, k, low, high, inside, value, pairs, made) if made else None

    shown, formula, values, weights, k, low, high, inside, value, pairs, made = retry(build)
    kept = [w for x, w in zip(values, weights, strict=True) if low <= x <= high]
    steps = (
        k_step(weights, k),
        f"$P({low}\\le X\\le {high})=k({'+'.join(str(w) for w in kept)})={frac(k)}\\cdot{inside}={frac(value)}$",
    )
    return make(
        "8.2",
        function_stem(shown, values, f"$P({low}\\le X\\le {high})$"),
        made,
        steps,
        "R",
        check("discrete", function_space(formula, values), ["between", low, high], value, pairs),
    )


@unit8("8.2", example=5)
def probability_function_expectation(rng: random.Random) -> Problem:
    """التوقع من دالة احتمال بصيغة: k أولًا ثم مجموع حواصل ضرب القيم في احتمالاتها."""

    def build() -> tuple | None:
        shown, formula, values, weights, k = function_case(rng)
        probs = [k * w for w in weights]
        mean, square, _ = moments(list(values), probs)
        pool = (
            ("concept", F(sum(values), len(values))),
            ("partial", F(sum(x * w for x, w in zip(values, weights, strict=True)))),
            ("square", square),
            ("nearby", mean - k * weights[-1] * values[-1]),
        )
        pairs = choose_wrongs(mean, pool)
        if pairs is None:
            return None
        made = pick(mean, pairs, lambda v: mathed(frac(v)))
        return (shown, formula, values, weights, k, probs, mean, pairs, made) if made else None

    shown, formula, values, weights, k, probs, mean, pairs, made = retry(build)
    steps = (
        k_step(weights, k),
        f"$E(X)={terms(list(values), [frac(p) for p in probs])}={frac(mean)}$",
    )
    return make(
        "8.2",
        function_stem(shown, values, "$E(X)$"),
        made,
        steps,
        "R",
        check("discrete", function_space(formula, values), ["E"], mean, pairs),
    )


# ---------------------------------------------------------------------------------------------------------------
# الدرس 8.3: التوزيع ذو الحدين

# أوصاف التجربة: (السبب، السياق) بمحاولات وكرات؛ السبب «binomial» أو الشرط الوحيد الذي يخلّ به السياق
SETUP_TEXT = {
    "binomial": "ذات حدين",
    "changing_p": "ليست ذات حدين: احتمال النجاح يتغير من محاولة لأخرى",
    "not_fixed": "ليست ذات حدين: عدد المحاولات غير ثابت",
    "many_outcomes": "ليست ذات حدين: نواتج المحاولة أكثر من نجاح وإخفاق",
}


def setup_cases() -> dict[str, tuple[tuple[str, dict[str, Any]], ...]]:
    """كل حالة (نص التجربة، معطياتها للفحص) لكل سبب؛ يُختار السبب بالتساوي ثم حالته."""
    coin = [
        (f"تُرمى قطعة نقود {n} مرات، و$X$ عدد مرات ظهور الصورة.", {"trials": n, "outcomes": 2, "draw": None})
        for n in range(3, 11)
    ]
    die = [
        (f"يُرمى حجر نرد {n} مرات، و$X$ عدد مرات ظهور العدد {d}.", {"trials": n, "outcomes": 2, "draw": None})
        for n in range(3, 9)
        for d in range(1, 7)
    ]
    bags = [(r, b) for r in range(3, 8) for b in range(3, 8) if r != b]

    def drawn(n: int, r: int, b: int, replace: bool) -> tuple[str, dict[str, Any]]:
        how = "مع الإرجاع" if replace else "دون إرجاع"
        return (
            f"تُسحب {n} كرات {how} من كيس فيه {r} حمراء و{b} زرقاء، و$X$ عدد الحمراء.",
            {"trials": n, "outcomes": 2, "draw": {"success": r, "total": r + b, "replace": replace}},
        )

    until = [
        (f"يُرمى حجر نرد حتى يظهر العدد {d}، و$X$ عدد الرميات.", {"trials": None, "outcomes": 2, "draw": None})
        for d in range(1, 7)
    ] + [
        (
            f"تُسحب كرة مع الإرجاع من كيس فيه {r} حمراء و{b} زرقاء حتى تظهر الحمراء، و$X$ عدد السحبات.",
            {"trials": None, "outcomes": 2, "draw": {"success": r, "total": r + b, "replace": True}},
        )
        for r, b in bags[:12]
    ]
    many = [
        (f"يُرمى حجر نرد {n} مرات، و$X$ مجموع الأعداد الظاهرة.", {"trials": n, "outcomes": 6, "draw": None})
        for n in range(2, 9)
    ] + [
        (f"يُرمى حجر نرد {n} مرات، و$X$ أكبر عدد ظاهر.", {"trials": n, "outcomes": 6, "draw": None})
        for n in range(2, 9)
    ]
    return {
        "binomial": (*coin, *die, *(drawn(n, r, b, True) for n in (2, 3, 4) for r, b in bags)),
        "changing_p": tuple(drawn(n, r, b, False) for n in (2, 3, 4) for r, b in bags),
        "not_fixed": tuple(until),
        "many_outcomes": tuple(many),
    }


SETUP_CASES = setup_cases()


@unit8("8.3", example=1)
def binomial_or_not(rng: random.Random) -> Problem:
    """التجربة ذات الحدين: عدد ثابت من المحاولات المستقلة، لكل منها ناتجان (نجاح وإخفاق) باحتمال نجاح ثابت؛ والسحب
    دون إرجاع يغيّر الاحتمال بعد كل سحبة."""
    reason = rng.choice(list(SETUP_CASES))
    context, facts = rng.choice(SETUP_CASES[reason])
    pool = tuple(("concept", other) for other in SETUP_TEXT if other != reason)
    made = pick(reason, pool, SETUP_TEXT.__getitem__)
    if made is None:  # نصوص الأسباب الأربعة مختلفة دائمًا
        raise RuntimeError(reason)
    explain = {
        "binomial": "عدد المحاولات ثابت، ولكل محاولة ناتجان، والمحاولات مستقلة باحتمال نجاح ثابت",
        "changing_p": "السحب دون إرجاع يغيّر عدد الكرات بعد كل سحبة، فلا يثبت احتمال الحمراء ولا تستقل المحاولات",
        "not_fixed": "التجربة تستمر حتى أول نجاح، فعدد المحاولات غير معلوم مسبقًا",
        "many_outcomes": "$X$ يسجّل العدد الظاهر نفسه لا عدد مرات نجاح، فلكل رمية ستة نواتج",
    }[reason]
    return make(
        "8.3",
        f"{context} حدد هل التجربة ذات حدين، وبرّر إجابتك.",
        made,
        (explain, f"فالتجربة {SETUP_TEXT[reason]}"),
        "K",
        check("binomial_setup", facts, ["kind"], reason, pool),
        mcq_stem=f"{context} أي مما يأتي يصف التجربة؟",
    )


# تجارب ذات حدين: السياق بعدد المحاولات n والاحتمال p، ويعرّف X فيه
BINOMIAL_CONTEXTS = (
    "رمى لاعب {n} رميات حرة مستقلة يسجّل في كل منها باحتمال ${p}$، و$X$ عدد الناجحة منها.",
    "زُرعت {n} بذور تنبت كل منها باحتمال ${p}$، و$X$ عدد النابتة منها.",
    "اختيرت {n} قطع منتَجة، كل منها معيبة باحتمال ${p}$، و$X$ عدد المعيبة منها.",
    "رمى رامٍ {n} رميات مستقلة يصيب الهدف في كل منها باحتمال ${p}$، و$X$ عدد الإصابات.",
)
BINOMIAL_P = (*(F(v, 10) for v in range(1, 10)), F(1, 4))


def binomial_pmf(n: int, p: F, k: int) -> F:
    return math.comb(n, k) * p**k * (1 - p) ** (n - k)


def binomial_context(rng: random.Random, low: int, high: int) -> tuple[str, int, F]:
    text = rng.choice(BINOMIAL_CONTEXTS)
    n, p = rng.randint(low, high), rng.choice(BINOMIAL_P)
    return text.replace("{p}", dec(p)).replace("{n}", str(n)), n, p


def pmf_text(n: int, p: F, k: int) -> str:
    """${}_{n}C_{k}(p)^{k}(q)^{n-k}$."""
    q = 1 - p
    return f"{{}}_{{{n}}}C_{{{k}}}({dec(p)})^{{{k}}}({dec(q)})^{{{n - k}}}"


def rounded_pick(
    value: F, pool: Pairs, digits: int = 4, units: int = 4, text: Callable[[Any], str] | None = None
) -> tuple[F, Pairs, Made] | None:
    """الجواب والمشتتات مقرّبة لـ digits منزلة، والمشتتات تبعد عن الجواب وعن بعضها units وحدة من منزلته على الأقل."""
    shown = half_up(value, digits)
    if not F(1, 1000) <= shown <= F(999, 1000):  # احتمال يقرب من 0 أو 1 يُكتب أصفارًا أو 1 بعد التقريب
        return None
    unit = 10.0**-digits
    pool = tuple((kind, half_up(v, digits)) for kind, v in pool)
    pairs = choose_wrongs(shown, pool, apart=units * unit, valid=lambda v: F(1, 1000) <= v <= F(999, 1000))
    if pairs is None:
        return None
    made = pick(shown, pairs, text or (lambda v: mathed(dec(v))), apart=units * unit)
    return (shown, pairs, made) if made else None


def binomial_space(n: int, p: F) -> dict[str, Any]:
    return {"n": n, "p": p}


@unit8("8.3", example=2)
def binomial_exactly(rng: random.Random) -> Problem:
    """احتمال k نجاحًا بالضبط: ${}_{n}C_{k}\\,p^{k}q^{n-k}$."""

    def build() -> tuple | None:
        context, n, p = binomial_context(rng, 4, 8)
        k = rng.randint(1, n - 1)
        q = 1 - p
        value = binomial_pmf(n, p, k)
        pool = (
            ("partial", p**k * q ** (n - k)),
            ("swap", binomial_pmf(n, q, k)),
            ("formula", math.comb(n, k) * p**k),
            ("nearby", binomial_pmf(n, p, k + 1)),
            ("nearby", binomial_pmf(n, p, k - 1)),
        )
        found = rounded_pick(value, pool)
        return (context, n, p, k, value, *found) if found else None

    context, n, p, k, value, shown, pairs, made = retry(build)
    steps = (
        f"$n={n}$، واحتمال النجاح $p={dec(p)}$، والإخفاق $q=1-p={dec(1 - p)}$",
        f"$P(X={k})={pmf_text(n, p, k)}\\approx {dec(shown)}$",
    )
    return make(
        "8.3",
        f"{context} أوجد $P(X={k})$ {FOUR}.",
        made,
        steps,
        "A",
        check("binomial", binomial_space(n, p), ["eq", k], shown, pairs, digits=4),
    )


@unit8("8.3", example=2)
def binomial_all_or_none(rng: random.Random) -> Problem:
    """النجاح في كل المحاولات $p^{n}$، وفي لا شيء منها $q^{n}$."""

    def build() -> tuple | None:
        context, n, p = binomial_context(rng, 3, 8)
        q, k = 1 - p, rng.choice([0, n])
        value = p**n if k == n else q**n
        pool = (
            ("swap", q**n if k == n else p**n),
            ("direction", 1 - value),
            ("partial", p if k == n else q),
            ("formula", n * (p if k == n else q) ** (n - 1)),
        )
        found = rounded_pick(value, pool)
        return (context, n, p, k, value, *found) if found else None

    context, n, p, k, value, shown, pairs, made = retry(build)
    q = 1 - p
    last = (
        f"نجاح في المحاولات كلها: $P(X={n})=({dec(p)})^{{{n}}}\\approx {dec(shown)}$"
        if k == n
        else f"إخفاق في المحاولات كلها: $P(X=0)=({dec(q)})^{{{n}}}\\approx {dec(shown)}$"
    )
    return make(
        "8.3",
        f"{context} أوجد $P(X={k})$ {FOUR}.",
        made,
        (f"$n={n}$، و$p={dec(p)}$، و$q={dec(q)}$", last),
        "K",
        check("binomial", binomial_space(n, p), ["eq", k], shown, pairs, digits=4),
    )


def tail(n: int, p: F, test: Callable[[int], bool]) -> F:
    return sum((binomial_pmf(n, p, k) for k in range(n + 1) if test(k)), F(0))


def sum_text(ks: list[int]) -> str:
    return "+".join(f"P(X={k})" for k in ks)


@unit8("8.3", example=3)
def binomial_at_least(rng: random.Random) -> Problem:
    """احتمال حد أدنى من النجاحات: جمع احتمالات الحالات المتنافية التي يشملها."""

    def build() -> tuple | None:
        context, n, p = binomial_context(rng, 4, 8)
        k = n - rng.randint(1, 2)
        if any(half_up(binomial_pmf(n, p, j), 4) == 0 for j in range(k, n + 1)):  # حد يُكتب صفرًا بعد التقريب
            return None
        value = tail(n, p, lambda j: j >= k)
        pool = (
            ("partial", binomial_pmf(n, p, k)),
            ("direction", tail(n, p, lambda j: j > k)),
            ("swap", tail(n, p, lambda j: j <= k)),
            ("formula", 1 - binomial_pmf(n, p, k)),
        )
        found = rounded_pick(value, pool)
        return (context, n, p, k, value, *found) if found else None

    context, n, p, k, value, shown, pairs, made = retry(build)
    ks = list(range(k, n + 1))
    parts = "+".join(f"{dec(half_up(binomial_pmf(n, p, j), 4))}" for j in ks)
    steps = (
        f"$X\\ge {k}$ يعني ${'$ أو $'.join(f'X={j}' for j in ks)}$، وهي حالات متنافية",
        f"$P(X\\ge {k})={sum_text(ks)}$، وكل حد ${{}}_{{{n}}}C_{{j}}({dec(p)})^{{j}}({dec(1 - p)})^{{{n}-j}}$",
        f"$P(X\\ge {k})\\approx {parts}\\approx {dec(shown)}$",
    )
    return make(
        "8.3",
        f"{context} أوجد $P(X\\ge {k})$ {FOUR}.",
        made,
        steps,
        "A",
        check("binomial", binomial_space(n, p), ["ge", k], shown, pairs, digits=4),
    )


# اختيار عشوائي من مجتمع كبير: السياق بالعدد n والنسبة المئوية، ويعرّف X فيه
SAMPLE_CONTEXTS = (
    "اختير {n} طالبًا عشوائيًا من مدرسة {pct}% من طلابها رياضيون، و$X$ عدد الرياضيين منهم.",
    "اختير {n} مصباحًا عشوائيًا من إنتاج مصنع {pct}% منه معيب، و$X$ عدد المعيبة منها.",
    "اختير {n} شخصًا عشوائيًا من مدينة يستعمل {pct}% من سكانها الحافلة، و$X$ عدد مستعمليها منهم.",
)
SAMPLE_SIZES = (12, 15, 20, 25, 30, 40, 50, 60, 80)
SAMPLE_PERCENTS = (10, 15, 20, 25, 30, 35, 40, 45, 60, 65, 70, 75, 80, 85, 90)


def sample_context(rng: random.Random) -> tuple[str, int, F]:
    text = rng.choice(SAMPLE_CONTEXTS)
    n, pct = rng.choice(SAMPLE_SIZES), rng.choice(SAMPLE_PERCENTS)
    return text.replace("{pct}", str(pct)).replace("{n}", str(n)), n, F(pct, 100)


@unit8("8.3", example=4)
def binomial_mean(rng: random.Random) -> Problem:
    """القيمة المتوقعة لتوزيع ذي حدين: $\\mu=np$."""

    def build() -> tuple | None:
        context, n, p = sample_context(rng)
        value = n * p
        pool = (
            ("swap", n * (1 - p)),
            ("formula", n * p * (1 - p)),
            ("partial", p),
            ("concept", F(n, 2)),
        )
        pairs = choose_wrongs(value, pool)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(dec(v)))
        return (context, n, p, value, pairs, made) if made else None

    context, n, p, value, pairs, made = retry(build)
    steps = (
        f"اختيار عشوائي مستقل من مجتمع كبير: تجربة ذات حدين بـ $n={n}$ و$p={dec(p)}$",
        f"$\\mu=np={n}\\times{dec(p)}={dec(value)}$",
    )
    return make(
        "8.3",
        f"{context} أوجد القيمة المتوقعة $E(X)$.",
        made,
        steps,
        "K",
        check("binomial", binomial_space(n, p), ["E"], value, pairs),
    )


@unit8("8.3", example=4)
def binomial_variance(rng: random.Random) -> Problem:
    """تباين توزيع ذي حدين: $\\sigma^{2}=npq$."""

    def build() -> tuple | None:
        context, n, p = sample_context(rng)
        q = 1 - p
        value = n * p * q
        pool = (("partial", n * p), ("swap", n * q), ("coefficient", p * q), ("square", n * p * p))
        pairs = choose_wrongs(value, pool)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: mathed(dec(v)))
        return (context, n, p, value, pairs, made) if made else None

    context, n, p, value, pairs, made = retry(build)
    steps = (
        f"$n={n}$، و$p={dec(p)}$، و$q=1-p={dec(1 - p)}$",
        f"$\\sigma^{{2}}=npq={n}\\times{dec(p)}\\times{dec(1 - p)}={dec(value)}$",
    )
    return make(
        "8.3",
        f"{context} أوجد تباين $X$.",
        made,
        steps,
        "A",
        check("binomial", binomial_space(n, p), ["Var"], value, pairs),
    )


@unit8("8.3", example=4)
def binomial_standard_deviation(rng: random.Random) -> Problem:
    """الانحراف المعياري لتوزيع ذي حدين: $\\sigma=\\sqrt{npq}$ مقرَّبًا."""

    def build() -> tuple | None:
        context, n, p = sample_context(rng)
        q = 1 - p
        sigma = half_up(F(math.sqrt(n * p * q)), 2)
        pool = (
            ("square", half_up(n * p * q, 2)),
            ("partial", half_up(F(math.sqrt(n * p)), 2)),
            ("swap", half_up(F(math.sqrt(n * q)), 2)),
            ("formula", half_up(F(math.sqrt(p * q)), 2)),
        )
        pairs = choose_wrongs(sigma, pool, apart=0.02)
        if pairs is None:
            return None
        made = pick(sigma, pairs, lambda v: mathed(dec(v)), apart=0.02)
        return (context, n, p, sigma, pairs, made) if made else None

    context, n, p, sigma, pairs, made = retry(build)
    q = 1 - p
    steps = (
        f"$\\sigma^{{2}}=npq={n}\\times{dec(p)}\\times{dec(q)}={dec(n * p * q)}$",
        f"$\\sigma=\\sqrt{{{dec(n * p * q)}}}\\approx {dec(sigma)}$",
    )
    return make(
        "8.3",
        f"{context} أوجد $\\sigma$ {HUNDREDTH}.",
        made,
        steps,
        "R",
        check("binomial", binomial_space(n, p), ["SD"], sigma, pairs, digits=2),
    )


@unit8("8.3", example=5)
def binomial_at_most(rng: random.Random) -> Problem:
    """احتمال حد أقصى من النجاحات: جمع احتمالات القيم من 0 إلى الحد."""

    def build() -> tuple | None:
        context, n, p = binomial_context(rng, 6, 10)
        k = rng.randint(1, 2)
        if any(half_up(binomial_pmf(n, p, j), 4) == 0 for j in range(k + 1)):  # حد يُكتب صفرًا بعد التقريب
            return None
        value = tail(n, p, lambda j: j <= k)
        pool = (
            ("direction", tail(n, p, lambda j: j < k)),
            ("partial", binomial_pmf(n, p, k)),
            ("swap", tail(n, p, lambda j: j >= k)),
            ("formula", 1 - tail(n, p, lambda j: j <= k)),
        )
        found = rounded_pick(value, pool)
        return (context, n, p, k, value, *found) if found else None

    context, n, p, k, value, shown, pairs, made = retry(build)
    ks = list(range(k + 1))
    parts = "+".join(dec(half_up(binomial_pmf(n, p, j), 4)) for j in ks)
    steps = (
        f"$X\\le {k}$ يعني ${'$ أو $'.join(f'X={j}' for j in ks)}$",
        f"$P(X\\le {k})={sum_text(ks)}\\approx {parts}\\approx {dec(shown)}$",
    )
    return make(
        "8.3",
        f"{context} أوجد $P(X\\le {k})$ {FOUR}.",
        made,
        steps,
        "R",
        check("binomial", binomial_space(n, p), ["le", k], shown, pairs, digits=4),
    )


@unit8("8.3", example=5)
def binomial_at_least_complement(rng: random.Random) -> Problem:
    """احتمال حد أدنى صغير بالمتممة: $P(X\\ge k)=1-P(X<k)$."""

    def build() -> tuple | None:
        context, n, p = binomial_context(rng, 6, 10)
        k = rng.randint(1, 2)
        if any(half_up(binomial_pmf(n, p, j), 4) == 0 for j in range(k)):  # حد يُكتب صفرًا بعد التقريب
            return None
        value = tail(n, p, lambda j: j >= k)
        pool = (
            ("swap", tail(n, p, lambda j: j < k)),
            ("direction", tail(n, p, lambda j: j > k)),
            ("partial", 1 - binomial_pmf(n, p, 0)) if k == 2 else ("partial", binomial_pmf(n, p, 1)),
            ("formula", binomial_pmf(n, p, k)),
            ("concept", 1 - binomial_pmf(n, p, k)),
        )
        found = rounded_pick(value, pool)
        return (context, n, p, k, value, *found) if found else None

    context, n, p, k, value, shown, pairs, made = retry(build)
    below = list(range(k))
    parts = "+".join(dec(half_up(binomial_pmf(n, p, j), 4)) for j in below)
    steps = (
        f"المتممة أقصر: $P(X\\ge {k})=1-P(X<{k})=1-({sum_text(below)})$",
        f"$P(X\\ge {k})\\approx 1-({parts})\\approx {dec(shown)}$",
    )
    return make(
        "8.3",
        f"{context} أوجد $P(X\\ge {k})$ {FOUR}.",
        made,
        steps,
        "R",
        check("binomial", binomial_space(n, p), ["ge", k], shown, pairs, digits=4),
    )


# ---------------------------------------------------------------------------------------------------------------
# الدرس 8.4: التوزيع الطبيعي

STANDARD = NormalDist()
TENTH = "مقرّبًا لأقرب جزء من عشرة"
TABLE_UNITS = 20  # المشتتّ يبعد عن الجواب عشرين وحدة من منزلته الرابعة: أبعد كثيرًا من خطأ تقريب مدخلات الجدول
TABLE_ROWS = tuple(F(m, 100) for m in range(-349, 350))
TENTH_STEP, Z_LOW, Z_HIGH = F(1, 10), F(1, 10), F(5, 2)  # فروق القيم عن الوسط ومدى درجاتها المعيارية


def four(value: Any) -> str:
    """احتمال بأربع منازل ثابتة كما في الجدول: 0.6700 لا 0.67."""
    value = F(value)
    return format(Decimal(value.numerator) / Decimal(value.denominator), ".4f")


def table(z: F) -> F:
    """قيمة جدول التوزيع الطبيعي المعياري $P(Z<z)$ بأربع منازل لدرجة معيارية بمنزلتين، والسالبة بالتناظر
    $1-P(Z<|z|)$ كما يحسبها الطالب."""
    if z < 0:
        return 1 - table(-z)
    return half_up(F(STANDARD.cdf(float(z))), 4)


TABLE = {z: table(z) for z in TABLE_ROWS}


def table_z(p: F) -> F | None:
    """الدرجة المعيارية التي قيمتها في الجدول أقرب إلى p، أو None إن لم ينفرد بالقرب مدخل (كـ 0.95 بين 1.64
    و1.65)، فلا يُسأل عنها."""
    ranked = sorted(TABLE_ROWS, key=lambda z: abs(TABLE[z] - p))
    first, second = (abs(TABLE[z] - p) for z in ranked[:2])
    return ranked[0] if second > first else None


# النسب المئوية التي يُسأل عن القيمة دونها أو فوقها: ما ينفرد فيه مدخل الجدول الأقرب وحده
INVERSE_Z = {
    pct: z
    for pct in (1, 2.5, 5, 10, 15, 20, 25, 30, 40, 60, 70, 75, 80, 85, 90, 95, 97.5, 99)
    if (z := table_z(F(pct) / 100)) is not None
}

# النسب التراكمية للقاعدة التجريبية دون $\mu+m\sigma$، ونسب المساحات بين علامات σ المتتالية
EMPIRICAL = {1: F(68), 2: F(95), 3: F(997, 10)}
CUMULATIVE = {-3: F(15, 100), -2: F(5, 2), -1: F(16), 0: F(50), 1: F(84), 2: F(195, 2), 3: F(9985, 100)}
BANDS = {
    -4: F(15, 100),
    -3: F(235, 100),
    -2: F(27, 2),
    -1: F(34),
    0: F(34),
    1: F(27, 2),
    2: F(235, 100),
    3: F(15, 100),
}

# مقادير تتبع توزيعًا طبيعيًا: الوصف ووسطه الممكن وانحرافه المعياري الممكن (ووسطه أكبر من ثلاثة انحرافات)
NORMAL_SUBJECTS = (
    ("أطوال نباتات بالسنتيمتر", range(30, 91, 5), (2, 3, 4, 5, 6)),
    ("درجات طلاب في اختبار", range(50, 81, 5), (4, 5, 6, 8, 10)),
    ("كتل ثمار تفاح بالجرام", range(150, 251, 10), (5, 8, 10, 12, 15)),
    ("أزمنة رحلة يومية بالدقائق", range(20, 61, 5), (2, 3, 4, 5, 6)),
)
# مقادير بوحدة والسؤال بوحدة أكبر: الوصف ورمز الوحدتين ومعامل التحويل وأكثر منازل القيمة بالوحدة الكبرى
UNIT_CONTEXTS = (
    ("أطوال طلاب بالسنتيمتر", "سم", "م", 100, 2, range(160, 181, 2), (4, 5, 8, 10)),
    ("أطوال حبال بالسنتيمتر", "سم", "م", 100, 2, range(200, 301, 10), (5, 10, 20, 25)),
    ("كتل علب بالجرام", "جم", "كجم", 1000, 3, range(400, 601, 20), (10, 20, 25, 40)),
    ("سعات قوارير بالمليلتر", "مل", "لتر", 1000, 3, range(480, 521, 5), (4, 5, 8, 10)),
    ("أزمنة سباق بالثواني", "ث", "دقيقة", 60, 2, range(120, 301, 30), (10, 12, 15, 20, 30)),
)


def normal_text(mu: Any, var: Any) -> str:
    return rf"X\sim N({dec(mu)}, {dec(var)})"


def normal_setting(rng: random.Random) -> tuple[str, int, int]:
    subject, mus, sigmas = rng.choice(NORMAL_SUBJECTS)
    return subject, rng.choice(mus), rng.choice(sigmas)


def intro(subject: str, mu: int, s: int) -> str:
    return f"{subject}: ${normal_text(mu, s * s)}$."


def normal_space(mu: int, s: int, scale: int = 1) -> dict[str, Any]:
    return {"mu": mu, "var": s * s, "scale": scale}


def sigma_step(s: int) -> str:
    return f"$\\sigma=\\sqrt{{{s * s}}}={s}$"


def offsets(s: int, step: F = TENTH_STEP, low: F = Z_LOW, high: F = Z_HIGH) -> list[F]:
    """فروق موجبة عن الوسط (مضاعفات step) درجتها المعيارية بمنزلتين على الأكثر بين low وhigh."""
    found = []
    for i in range(1, int(high * s / step) + 1):
        z = step * i / s
        digits = places(z)
        if digits is not None and digits <= 2 and low <= z <= high:
            found.append(step * i)
    return found


def below_text(z: F) -> str:
    """$P(Z<z)$ من الجدول، والدرجة السالبة بالتناظر."""
    if z < 0:
        return f"P(Z<{dec(z)})=1-P(Z<{dec(-z)})=1-{four(TABLE[-z])}={four(TABLE[z])}"
    return f"P(Z<{dec(z)})={four(TABLE[z])}"


def above_text(z: F) -> str:
    """$P(Z>z)$ بالمتممة، والدرجة السالبة بالتناظر."""
    if z < 0:
        return f"P(Z>{dec(z)})=P(Z<{dec(-z)})={four(TABLE[-z])}"
    return f"P(Z>{dec(z)})=1-P(Z<{dec(z)})=1-{four(TABLE[z])}={four(1 - TABLE[z])}"


def z_step(x: Any, mu: int, s: int, z: F) -> str:
    return f"$z=\\frac{{{dec(x)}-{mu}}}{{{s}}}={dec(z)}$"


def near_row(z: F, shift: F) -> F | None:
    """درجة صف مجاور في الجدول (قراءة صف خاطئ)، أو None خارجه."""
    moved = z + shift
    return moved if moved in TABLE and moved != 0 else None


def side_value(z: F, side: str) -> F:
    return TABLE[z] if side == "lt" else 1 - TABLE[z]


@unit8("8.4", example=1)
def empirical_interval(rng: random.Random) -> Problem:
    """فترة القاعدة التجريبية: σ جذر التباين، و68% و95% و99.7% على بعد σ و2σ و3σ من الوسط."""

    def build() -> tuple | None:
        subject, mu, s = normal_setting(rng)
        k = rng.choice((1, 2, 3))
        value = (F(mu - k * s), F(mu + k * s))
        pool = [("square", (F(mu - k * s * s), F(mu + k * s * s)))]
        pool += [("nearby", (F(mu - j * s), F(mu + j * s))) for j in (k - 1, k + 1) if j in EMPIRICAL]
        pool += [("partial", (F(mu), F(mu + k * s))), ("direction", (F(mu - k * s), F(mu)))]
        spread, asked = NormalDist(mu, s), float(EMPIRICAL[k])

        def other(v: tuple[F, F]) -> bool:
            """فترة لا تضم النسبة المطلوبة تقريبًا: $\\mu\\pm3\\sigma^{2}$ تضم كل القيم تقريبًا فهي جواب آخر لـ 99.7%."""
            covered = 100 * (spread.cdf(float(v[1])) - spread.cdf(float(v[0])))
            return v[0] >= 0 and abs(covered - asked) >= 2

        pairs = choose_wrongs(value, tuple(pool), valid=other)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: f"$[{dec(v[0])}, {dec(v[1])}]$")
        return (subject, mu, s, k, value, pairs, made) if made else None

    subject, mu, s, k, value, pairs, made = retry(build)
    times = "" if k == 1 else str(k)
    steps = (
        f"$\\mu={mu}$، و{sigma_step(s)}",
        f"نحو {dec(EMPIRICAL[k])}% من القيم على بعد ${times}\\sigma$ من الوسط",
        f"$[{mu}-{k}({s}), {mu}+{k}({s})]=[{dec(value[0])}, {dec(value[1])}]$",
    )
    return make(
        "8.4",
        f"{intro(subject, mu, s)} أوجد بالقاعدة التجريبية فترة تضم نحو {dec(EMPIRICAL[k])}% من القيم.",
        made,
        steps,
        "K",
        check("normal", normal_space(mu, s), ["interval", EMPIRICAL[k]], value, pairs),
    )


# حدود النسبة بمضاعفات σ عن الوسط (None لما لا حد له)، بلا الحالتين اللتين نسبتهما نصف القيم
PERCENT_CASES = tuple(
    (low, high)
    for low in (None, -3, -2, -1, 0, 1, 2, 3)
    for high in (-3, -2, -1, 0, 1, 2, 3, None)
    if (low is None or high is None or low < high) and (low, high) not in ((None, None), (None, 0), (0, None))
)


def cumulative(m: int | None, side: str) -> F:
    if m is None:
        return F(0) if side == "low" else F(100)
    return CUMULATIVE[m]


def band_list(low: int | None, high: int | None) -> list[F]:
    """نسب المساحات بين علامات σ المتتالية من low إلى high (والذيل بعد 3σ)."""
    start, stop = -4 if low is None else low, 4 if high is None else high
    return [BANDS[j] for j in range(start, stop)]


def mark(m: int) -> str:
    return {0: r"\mu", 1: r"\mu+\sigma", -1: r"\mu-\sigma"}.get(
        m, rf"\mu{'+' if m > 0 else '-'}{abs(m)}\sigma"
    )


@unit8("8.4", example=1)
def empirical_percent(rng: random.Random) -> Problem:
    """النسبة المئوية لقيم بين حدين على بعد مضاعفات σ من الوسط (أو في ذيل) بجمع مساحات القاعدة التجريبية."""

    def build() -> tuple | None:
        subject, mu, s = normal_setting(rng)
        low, high = rng.choice(PERCENT_CASES)
        below = cumulative(high, "high")
        value = below - cumulative(low, "low")
        pool = [("direction", 100 - value)]
        if low is not None and high is not None and low < 0 < high:
            pool.append(("partial", below - 50))
        pool += [("concept", EMPIRICAL[abs(m)]) for m in (low, high) if m]
        if high is not None and high + 1 <= 3:
            pool.append(("nearby", cumulative(high + 1, "high") - cumulative(low, "low")))
        if low is not None and low - 1 >= -3:
            pool.append(("nearby", below - cumulative(low - 1, "low")))
        if high is not None and high - 1 >= -3 and (low is None or high - 1 > low):
            pool.append(("nearby", cumulative(high - 1, "high") - cumulative(low, "low")))
        pairs = choose_wrongs(value, tuple(pool), apart=1.5, valid=lambda v: 0 < v < 100)
        if pairs is None:
            return None
        made = pick(value, pairs, lambda v: f"{dec(v)}%", apart=1.5)
        return (subject, mu, s, low, high, value, pairs, made) if made else None

    subject, mu, s, low, high, value, pairs, made = retry(build)
    low_x = None if low is None else F(mu + low * s)
    high_x = None if high is None else F(mu + high * s)
    if low_x is None:
        phrase = f"الأقل من {dec(high_x)}"
    elif high_x is None:
        phrase = f"الأكبر من {dec(low_x)}"
    else:
        phrase = f"بين {dec(low_x)} و{dec(high_x)}"
    marks = "، و".join(f"${dec(x)}={mark(m)}$" for x, m in ((low_x, low), (high_x, high)) if m is not None)
    bands = band_list(low, high)
    steps = (
        f"{sigma_step(s)}، و{marks}",
        "نسب المساحات بين علامات $\\sigma$ المتتالية من الوسط 34% ثم 13.5% ثم 2.35% ثم 0.15%",
        f"النسبة ${'+'.join(dec(b) for b in bands)}={dec(value)}$، أي {dec(value)}%",
    )
    return make(
        "8.4",
        f"{intro(subject, mu, s)} أوجد بالقاعدة التجريبية النسبة المئوية للقيم {phrase}.",
        made,
        steps,
        "A",
        check("normal", normal_space(mu, s), ["pct", low_x, high_x], value, pairs),
    )


Z_INTRO = "$Z$ متغير طبيعي معياري."


def z_pick(value: F, pool: list[tuple[str, F | None]]) -> tuple[F, Pairs, Made] | None:
    kept = tuple((k, v) for k, v in pool if v is not None)
    return rounded_pick(value, kept, units=TABLE_UNITS, text=lambda v: mathed(four(v)))


@unit8("8.4", example=2)
def standard_normal_below(rng: random.Random) -> Problem:
    """$P(Z<z)$ لدرجة موجبة قراءةً مباشرة من جدول المساحات."""

    def build() -> tuple | None:
        z = F(rng.randint(10, 299), 100)
        value = TABLE[z]
        tenths, hundredths = divmod(int(z * 100) % 100, 10)
        swapped = F(int(z) * 100 + hundredths * 10 + tenths, 100)
        up, down = near_row(z, F(1, 10)), near_row(z, F(-1, 10))
        pool = [
            ("direction", 1 - value),
            ("concept", value - F(1, 2)),
            ("swap", TABLE[swapped] if swapped != z else None),
            ("nearby", TABLE[up] if up is not None else None),
            ("nearby", TABLE[down] if down is not None else None),
        ]
        found = z_pick(value, pool)
        return (z, *found) if found else None

    z, shown, pairs, made = retry(build)
    steps = (
        f"$P(Z<{dec(z)})$ المساحة يسار ${dec(z)}$ تحت المنحنى، وتُقرأ من الجدول",
        f"${below_text(z)}$",
    )
    return make(
        "8.4",
        f"{Z_INTRO} أوجد $P(Z<{dec(z)})$ {FOUR}.",
        made,
        steps,
        "K",
        check("normal", normal_space(0, 1), ["prob", None, z], shown, pairs, digits=4),
    )


@unit8("8.4", example=2)
def standard_normal_tail(rng: random.Random) -> Problem:
    """ذيل التوزيع المعياري بالمتممة $P(Z>z)=1-P(Z<z)$ أو بالتناظر $P(Z<-z)=P(Z>z)$."""

    def build() -> tuple | None:
        z = F(rng.randint(10, 299), 100)
        case = rng.choice(("gt", "lt_negative", "gt_negative"))
        value = TABLE[z] if case == "gt_negative" else 1 - TABLE[z]
        up = near_row(z, F(1, 10))
        pool = [
            ("direction", 1 - value),
            ("concept", abs(TABLE[z] - F(1, 2))),
            ("nearby", (TABLE[up] if case == "gt_negative" else 1 - TABLE[up]) if up is not None else None),
            ("sign", F(1, 2) + value if value < F(1, 2) else None),
        ]
        found = z_pick(value, pool)
        return (z, case, *found) if found else None

    z, case, shown, pairs, made = retry(build)
    if case == "gt":
        asked, low, high = f"P(Z>{dec(z)})", z, None
        steps = ("المتممة: المساحة يمين $z$ تساوي واحدًا ناقص المساحة يساره", f"${above_text(z)}$")
    elif case == "lt_negative":
        asked, low, high = f"P(Z<{dec(-z)})", None, -z
        steps = (
            f"التناظر حول الصفر: $P(Z<{dec(-z)})=P(Z>{dec(z)})$",
            f"${above_text(z)}$",
        )
    else:
        asked, low, high = f"P(Z>{dec(-z)})", -z, None
        steps = (f"التناظر حول الصفر: $P(Z>{dec(-z)})=P(Z<{dec(z)})$", f"${below_text(z)}$")
    return make(
        "8.4",
        f"{Z_INTRO} أوجد ${asked}$ {FOUR}.",
        made,
        steps,
        "A",
        check("normal", normal_space(0, 1), ["prob", low, high], shown, pairs, digits=4),
    )


def two_rows(rng: random.Random) -> tuple[F, F]:
    """درجتان معياريتان a<b بمنزلتين بينهما 0.2 على الأقل، على جانبي الصفر أو في جانب واحد."""
    while True:
        a, b = sorted(F(rng.randint(10, 280), 100) * rng.choice((1, -1)) for _ in range(2))
        if b - a >= F(1, 5):
            return a, b


@unit8("8.4", example=2)
def standard_normal_between(rng: random.Random) -> Problem:
    """$P(a<Z<b)=P(Z<b)-P(Z<a)$ من الجدول، والدرجة السالبة بالتناظر."""

    def build() -> tuple | None:
        a, b = two_rows(rng)
        value = TABLE[b] - TABLE[a]
        up = near_row(b, F(1, 10))
        pool = [
            ("partial", TABLE[b]),
            ("sign", TABLE[b] - TABLE[-a]),
            ("direction", 1 - value),
            ("nearby", TABLE[up] - TABLE[a] if up is not None else None),
            ("formula", TABLE[b] + TABLE[a]),
        ]
        found = z_pick(value, pool)
        return (a, b, *found) if found else None

    a, b, shown, pairs, made = retry(build)
    steps = (
        f"$P({dec(a)}<Z<{dec(b)})=P(Z<{dec(b)})-P(Z<{dec(a)})$",
        f"${below_text(b)}$، و${below_text(a)}$",
        f"$P({dec(a)}<Z<{dec(b)})={four(TABLE[b])}-{four(TABLE[a])}={four(shown)}$",
    )
    return make(
        "8.4",
        f"{Z_INTRO} أوجد $P({dec(a)}<Z<{dec(b)})$ {FOUR}.",
        made,
        steps,
        "A",
        check("normal", normal_space(0, 1), ["prob", a, b], shown, pairs, digits=4),
    )


@unit8("8.4", example=2)
def standard_normal_midpoint(rng: random.Random) -> Problem:
    """درجة بثلاث منازل آخرها 5 بين صفين في الجدول: الاحتمال متوسط قيمتيهما، والذيل بالمتممة."""

    def build() -> tuple | None:
        m = rng.randint(10, 199)
        lower, upper = F(m, 100), F(m + 1, 100)
        z = (lower + upper) / 2
        side = rng.choice(("lt", "gt"))
        average = (TABLE[lower] + TABLE[upper]) / 2
        value = average if side == "lt" else 1 - average
        truncated = F(m // 10, 10)
        up = near_row(upper, F(1, 10))
        pool = [
            ("nearby", side_value(lower, side)),
            ("nearby", side_value(upper, side)),
            ("direction", 1 - value),
            ("partial", side_value(truncated, side) if truncated in TABLE else None),
            ("concept", average - F(1, 2)),
            ("nearby", side_value(up, side) if up is not None else None),
        ]
        found = z_pick(value, pool)
        return (z, lower, upper, side, average, *found) if found else None

    z, lower, upper, side, average, shown, pairs, made = retry(build)
    middle = f"P(Z<{dec(z)})\\approx\\frac{{{four(TABLE[lower])}+{four(TABLE[upper])}}}{{2}}={dec(average)}"
    steps = [
        f"${dec(z)}$ بين ${dec(lower)}$ و${dec(upper)}$ في الجدول، فالاحتمال متوسط قيمتيهما",
        f"${middle}$",
    ]
    if side == "gt":
        steps.append(f"$P(Z>{dec(z)})=1-P(Z<{dec(z)})\\approx 1-{dec(average)}\\approx {four(shown)}$")
    elif average != shown:
        steps.append(f"$P(Z<{dec(z)})\\approx {four(shown)}$")
    op = "<" if side == "lt" else ">"
    return make(
        "8.4",
        f"{Z_INTRO} أوجد $P(Z{op}{dec(z)})$ {FOUR}.",
        made,
        tuple(steps),
        "R",
        check(
            "normal",
            normal_space(0, 1),
            ["prob", None, z] if side == "lt" else ["prob", z, None],
            shown,
            pairs,
            digits=4,
        ),
    )


def signed_offset(rng: random.Random, s: int, step: F = TENTH_STEP) -> F:
    return rng.choice(offsets(s, step)) * rng.choice((1, -1))


def variance_z(d: F, s: int) -> F | None:
    """درجة من يقسم على التباين بدل الانحراف المعياري، مقرّبة لمنزلتين، أو None خارج الجدول."""
    z = half_up(d / (s * s), 2)
    return z if z in TABLE and z != 0 else None


@unit8("8.4", example=3)
def normal_below_above(rng: random.Random) -> Problem:
    """$P(X<x)$ أو $P(X>x)$ لمتغير طبيعي بالدرجة المعيارية $z=\\frac{x-\\mu}{\\sigma}$ ثم الجدول."""

    def build() -> tuple | None:
        subject, mu, s = normal_setting(rng)
        d = signed_offset(rng, s)
        z, side = d / s, rng.choice(("lt", "gt"))
        value = side_value(z, side)
        wrong_z, up = variance_z(d, s), near_row(z, F(1, 10))
        pool = [
            ("direction", 1 - value),
            ("square", side_value(wrong_z, side) if wrong_z is not None else None),
            ("concept", abs(TABLE[z] - F(1, 2))),
            ("nearby", side_value(up, side) if up is not None else None),
        ]
        found = z_pick(value, pool)
        return (subject, mu, s, mu + d, z, side, *found) if found else None

    subject, mu, s, x, z, side, shown, pairs, made = retry(build)
    op = "<" if side == "lt" else ">"
    last = below_text(z) if side == "lt" else above_text(z)
    steps = (
        f"{sigma_step(s)}، و{z_step(x, mu, s, z)}",
        f"$P(X{op}{dec(x)})=P(Z{op}{dec(z)})$",
        f"${last}$",
    )
    return make(
        "8.4",
        f"{intro(subject, mu, s)} أوجد $P(X{op}{dec(x)})$ {FOUR}.",
        made,
        steps,
        "A",
        check(
            "normal",
            normal_space(mu, s),
            ["prob", None, x] if side == "lt" else ["prob", x, None],
            shown,
            pairs,
            digits=4,
        ),
    )


def two_offsets(rng: random.Random, s: int, step: F = TENTH_STEP) -> tuple[F, F]:
    """فرقان a<b عن الوسط بدرجتين معياريتين بينهما 0.2 على الأقل."""
    while True:
        a, b = sorted(signed_offset(rng, s, step) for _ in range(2))
        if (b - a) / s >= F(1, 5):
            return a, b


def between_pool(za: F, zb: F, value: F, wrong_a: F | None, wrong_b: F | None) -> list[tuple[str, F | None]]:
    up = near_row(zb, F(1, 10))
    return [
        ("partial", TABLE[zb]),
        ("sign", TABLE[zb] - TABLE[-za]),
        ("direction", 1 - value),
        ("square", TABLE[wrong_b] - TABLE[wrong_a] if wrong_a is not None and wrong_b is not None else None),
        ("nearby", TABLE[up] - TABLE[za] if up is not None else None),
    ]


@unit8("8.4", example=3)
def normal_between(rng: random.Random) -> Problem:
    """$P(a<X<b)$ لمتغير طبيعي بدرجتين معياريتين وفرق قيمتيهما في الجدول."""

    def build() -> tuple | None:
        subject, mu, s = normal_setting(rng)
        da, db = two_offsets(rng, s)
        za, zb = da / s, db / s
        value = TABLE[zb] - TABLE[za]
        found = z_pick(value, between_pool(za, zb, value, variance_z(da, s), variance_z(db, s)))
        return (subject, mu, s, mu + da, mu + db, za, zb, *found) if found else None

    subject, mu, s, a, b, za, zb, shown, pairs, made = retry(build)
    steps = (
        f"{sigma_step(s)}، و{z_step(a, mu, s, za)}، و{z_step(b, mu, s, zb)}",
        f"$P({dec(a)}<X<{dec(b)})=P(Z<{dec(zb)})-P(Z<{dec(za)})$",
        f"${below_text(zb)}$، و${below_text(za)}$",
        f"$P({dec(a)}<X<{dec(b)})={four(TABLE[zb])}-{four(TABLE[za])}={four(shown)}$",
    )
    return make(
        "8.4",
        f"{intro(subject, mu, s)} أوجد $P({dec(a)}<X<{dec(b)})$ {FOUR}.",
        made,
        steps,
        "A",
        check("normal", normal_space(mu, s), ["prob", a, b], shown, pairs, digits=4),
    )


def unit_setting(rng: random.Random) -> tuple | None:
    """سياق بوحدتين وقيمتان بالوحدة الكبرى تقابلان فرقين صحيحين عن الوسط، أو None إن طالت منازلهما."""
    subject, small, large, scale, digits, mus, sigmas = rng.choice(UNIT_CONTEXTS)
    mu, s = rng.choice(mus), rng.choice(sigmas)
    da, db = two_offsets(rng, s, step=F(1))
    a, b = F(mu + da, scale), F(mu + db, scale)
    if any(places(v) is None or places(v) > digits for v in (a, b)):
        return None
    return subject, small, large, scale, mu, s, da, db, a, b


def unit_steps(setting: tuple) -> tuple[str, str]:
    subject, small, large, scale, mu, s, da, db, a, b = setting
    convert = f"توحيد الوحدات: ${dec(a)}$ {large} $={dec(mu + da)}$ {small}، و${dec(b)}$ {large} $={dec(mu + db)}$ {small}"
    zs = f"{sigma_step(s)}، و{z_step(mu + da, mu, s, da / s)}، و{z_step(mu + db, mu, s, db / s)}"
    return convert, zs


@unit8("8.4", example=4)
def normal_units_between(rng: random.Random) -> Problem:
    """احتمال فترة معطاة بوحدة غير وحدة التوزيع: توحيد الوحدات ثم الدرجتان المعياريتان ثم الجدول."""

    def build() -> tuple | None:
        setting = unit_setting(rng)
        if setting is None:
            return None
        s, da, db = setting[5], setting[6], setting[7]
        za, zb = da / s, db / s
        value = TABLE[zb] - TABLE[za]
        found = z_pick(value, between_pool(za, zb, value, variance_z(da, s), variance_z(db, s)))
        return (setting, za, zb, *found) if found else None

    setting, za, zb, shown, pairs, made = retry(build)
    subject, small, large, scale, mu, s, da, db, a, b = setting
    steps = (
        *unit_steps(setting),
        f"$P({dec(za)}<Z<{dec(zb)})={four(TABLE[zb])}-{four(TABLE[za])}={four(shown)}$",
    )
    return make(
        "8.4",
        f"{intro(subject, mu, s)} أوجد احتمال أن تكون بين {dec(a)} و{dec(b)} {large} {FOUR}.",
        made,
        steps,
        "R",
        check("normal", normal_space(mu, s, scale), ["prob", a, b], shown, pairs, digits=4),
    )


@unit8("8.4", example=4)
def normal_two_tails(rng: random.Random) -> Problem:
    """احتمال الذيلين $P(X<a)+P(X>b)=1-P(a<X<b)$ بعد توحيد الوحدات."""

    def build() -> tuple | None:
        setting = unit_setting(rng)
        if setting is None:
            return None
        s, da, db = setting[5], setting[6], setting[7]
        za, zb = da / s, db / s
        inside = TABLE[zb] - TABLE[za]
        value = 1 - inside
        pool = [
            ("direction", inside),
            ("partial", 1 - TABLE[zb]),
            ("partial", TABLE[za]),
            ("formula", 2 * (1 - TABLE[zb])),
            ("sign", 1 - (TABLE[zb] - TABLE[-za])),
        ]
        found = z_pick(value, pool)
        return (setting, za, zb, inside, *found) if found else None

    setting, za, zb, inside, shown, pairs, made = retry(build)
    subject, small, large, scale, mu, s, da, db, a, b = setting
    steps = (
        *unit_steps(setting),
        f"$P({dec(za)}<Z<{dec(zb)})={four(TABLE[zb])}-{four(TABLE[za])}={four(inside)}$",
        f"الذيلان متممة الفترة: $1-{four(inside)}={four(shown)}$",
    )
    return make(
        "8.4",
        f"{intro(subject, mu, s)} أوجد احتمال أن تقل عن {dec(a)} أو تزيد على {dec(b)} {large} {FOUR}.",
        made,
        steps,
        "R",
        check("normal", normal_space(mu, s, scale), ["outside", a, b], shown, pairs, digits=4),
    )


def inverse_build(rng: random.Random, side: str) -> tuple | None:
    """القيمة التي يقع دونها (lt) أو فوقها (gt) جزء معلوم: الدرجة من الجدول ثم $\\mu+z\\sigma$ مقرّبة لعُشر."""
    subject, mu, s = normal_setting(rng)
    pct = rng.choice(tuple(INVERSE_Z))
    below = F(pct) / 100 if side == "lt" else 1 - F(pct) / 100
    z = INVERSE_Z[pct] if side == "lt" else -INVERSE_Z[pct]
    exact = mu + z * s
    shown = half_up(exact, 1)
    pool = (
        ("sign", half_up(mu - z * s, 1)),
        ("square", half_up(mu + z * s * s, 1)),
        ("concept", half_up(mu + below * s, 1)),
        ("coefficient", half_up(mu + z, 1)),
        ("partial", half_up(z * s, 1)),
    )
    apart = 0.03 * s + 0.2
    pairs = choose_wrongs(shown, pool, apart=apart, valid=lambda v: v > 0)
    if pairs is None:
        return None
    made = pick(shown, pairs, lambda v: mathed(dec(v)), apart=apart)
    return (subject, mu, s, pct, below, z, exact, shown, pairs, made) if made else None


def inverse_steps(below: F, z: F, mu: int, s: int, exact: F, shown: F) -> tuple[str, str]:
    rounded = "" if exact == shown else f"\\approx {dec(shown)}"
    return (
        f"أقرب قيمة إلى ${dec(below)}$ في الجدول ${below_text(z)}$، فـ $z\\approx {dec(z)}$",
        f"{sigma_step(s)}، و$x=\\mu+z\\sigma={mu}+({dec(z)})({s})={dec(exact)}{rounded}$",
    )


@unit8("8.4", example=5)
def normal_inverse_below(rng: random.Random) -> Problem:
    """القيمة التي يقع دونها جزء معلوم من القيم: $P(X<x)=p$."""
    subject, mu, s, pct, below, z, exact, shown, pairs, made = retry(lambda: inverse_build(rng, "lt"))
    return make(
        "8.4",
        f"{intro(subject, mu, s)} أوجد القيمة التي يقع دونها {dec(pct)}% من القيم {TENTH}.",
        made,
        (f"$P(X<x)={dec(below)}$", *inverse_steps(below, z, mu, s, exact, shown)),
        "R",
        check("normal", normal_space(mu, s), ["inverse", F(pct) / 100, "lt"], shown, pairs, digits=1),
    )


@unit8("8.4", example=5)
def normal_inverse_top(rng: random.Random) -> Problem:
    """القيمة التي يقع فوقها جزء معلوم من القيم: $P(X>x)=p$ أي $P(X<x)=1-p$."""
    subject, mu, s, pct, below, z, exact, shown, pairs, made = retry(lambda: inverse_build(rng, "gt"))
    return make(
        "8.4",
        f"{intro(subject, mu, s)} أوجد القيمة التي يقع فوقها {dec(pct)}% من القيم {TENTH}.",
        made,
        (
            f"$P(X>x)={dec(F(pct) / 100)}$، أي $P(X<x)=1-{dec(F(pct) / 100)}={dec(below)}$",
            *inverse_steps(below, z, mu, s, exact, shown),
        ),
        "R",
        check("normal", normal_space(mu, s), ["inverse", F(pct) / 100, "gt"], shown, pairs, digits=1),
    )
