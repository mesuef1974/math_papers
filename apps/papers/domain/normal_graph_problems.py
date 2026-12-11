"""صيغ رسم لمثالي الوحدة 8 من الثاني عشر العلمي، الفصل الثاني، البيانيين (8.4/2 و8.4/4، قرار المالك 2026-12-07).

المنحنى المرسوم هو منحنى كثافة التوزيع الطبيعي المعياري k·φ(z) بثابت واحد k=4√(2π) (`K`) تقع به قمته على
الشبكة عند $4$، والمحور الأفقي هو الدرجة المعيارية $z$ (اسما المحورين «z» و«f»)، والنافذة بأعداد صحيحة من $-4$ إلى $4$:
الذيل منطقة إلى حافتها. المنطقة المظلّلة بين المنحنى نفسه والمحور الأفقي لا غير، وحدّاها أعداد صحيحة على الشبكة تُقرأ
منها (ومعلَّمة بنقطتين على المحور في صيغ الرسم المعطى)، وغير الصحيح (كـ 1.25) يُكتب في السؤال لا يُقرأ.

تُسجَّل بعد الصيغ الجبرية في `probability_problems.py`، فيبقى بند الصيغة الأولى لكل مثال (بطاقة الخروج الافتراضية
وتصحيح الصفوف القديمة) كما كان، ويأخذ الرسم أولًا ما بعدها. ومساعدات الجدول والترميز والتقريب منها لا نسخة منها.
الحقل `check` يحمل الرسم نفسه ومعه ما يذكره السؤال وحده، فيقرأ الاختبار المنطقة وحدّيها من الرسم ويحسب احتمالها
بالدالة التراكمية لا بالجدول.
"""

from __future__ import annotations

import math
import random
from itertools import combinations
from typing import Any

from . import graph_scene
from .generators import Problem
from .graphs import Graph, Window
from .integration_problems import retry
from .probability_problems import (
    FOUR,
    TABLE,
    UNIT_CONTEXTS,
    Z_INTRO,
    F,
    above_text,
    below_text,
    between_pool,
    dec,
    four,
    half_up,
    intro,
    make,
    near_row,
    places,
    unit8,
    unit_steps,
    variance_z,
    z_pick,
)

EDGE = F(4)  # حافة النافذة: الذيل منطقة إليها
PEAK = 4  # قمة المنحنى على الشبكة
K = PEAK * math.sqrt(2 * math.pi)  # الثابت الواحد: k·φ(0)=4
WINDOW = Window(-int(EDGE), int(EDGE), -1, 5)
AXES = ("z", "f")
POINTS = tuple(F(k) for k in range(-3, 4))  # حدّان صحيحان يُقرآن من الرسم
NONZERO = tuple(z for z in POINTS if z)
LEGIBLE = F(3, 2)  # أبعد نقطة من المنطقة عن الصفر: ارتفاع المنحنى عندها 1.3 فما فوق فيُرى التظليل
MIN_GAP = F(1, 50)  # أقل فرق بين احتمال المنطقة المشتتة والجواب
MIN_WIDTH = F(
    1, 2
)  # أضيق عرض لمنطقة مظلّلة بوحدات z: ما دونه شريحة شبه خفية في الصورة (يفحصه الاختبار بالقيمة نفسها)
Region = tuple[F, F]
Regions = tuple[Region, ...]


def legible(regions: Regions) -> bool:
    """كل منطقة أقرب نقطة منها إلى الصفر في `LEGIBLE` وعرضها `MIN_WIDTH` فأكثر: ما وراء الأول (ذيل عند ±3) والأضيق
    من الثاني (كمشتتّ القسمة على التباين) شريحة لا تُرى في الصورة."""
    return all(
        (0 if low <= 0 <= high else min(abs(low), abs(high))) <= LEGIBLE and high - low >= MIN_WIDTH
        for low, high in regions
    )


def density(z: float) -> float:
    """k·φ(z) = k·e^(-z²/2)/√(2π)."""
    return K * math.exp(-z * z / 2) / math.sqrt(2 * math.pi)


def shade(regions: Regions, marks: tuple[F, ...] = ()) -> dict[str, Any] | None:
    """منحنى الكثافة ومناطقه المظلّلة بين المنحنى والمحور الأفقي، ونقاط معلَّمة على المحور عند `marks`."""

    def draw(g: Graph) -> None:
        g.add_curve(density, -float(EDGE), float(EDGE))
        for low, high in regions:
            g.add_region(density, 0, float(low), float(high))
        for mark in marks:
            g.add_dot(float(mark), 0.0)

    return graph_scene.scene_in(WINDOW, draw, AXES)


def plain(value: Any) -> Any:
    if isinstance(value, tuple | list):
        return [plain(v) for v in value]
    return float(value)


def cum(z: F) -> F:
    """$P(Z<z)$ من الجدول، والحافة صفر أو واحد."""
    return F(0) if z <= -EDGE else F(1) if z >= EDGE else TABLE[z]


def mass(regions: Regions) -> F:
    return sum((cum(high) - cum(low) for low, high in regions), F(0))


def clean(regions: Regions) -> Regions | None:
    """مناطق مرتبة غير متداخلة حدّاها داخل النافذة وفي الجدول؛ None لغير الصالح."""
    ordered = tuple(sorted(regions))
    for low, high in ordered:
        if not low < high or any(abs(z) > EDGE or (abs(z) < EDGE and z not in TABLE) for z in (low, high)):
            return None
    if any(a[1] > b[0] for a, b in zip(ordered, ordered[1:], strict=False)):
        return None
    return ordered


def alternatives(
    rng: random.Random, answer: Regions, candidates: list[tuple[str, Regions]], count: int = 3
) -> tuple | None:
    """`count` مناطق مشتتة صالحة تخالف الجواب شكلًا واحتمالًا (بفرق `MIN_GAP`) تُختار من القائمة كلها بلا انحياز لترتيبها
    (فلا يبقى مشتتّ آخر القائمة غير مبلَّغ أبدًا)، أو None."""
    chosen: list[tuple[str, Regions]] = []
    seen = [answer]
    target = mass(answer)
    for kind, regions in rng.sample(candidates, len(candidates)):
        cleaned = clean(regions)
        if (
            cleaned is None
            or cleaned in seen
            or not legible(cleaned)
            or abs(mass(cleaned) - target) < MIN_GAP
        ):
            continue
        chosen.append((kind, cleaned))
        seen.append(cleaned)
        if len(chosen) == count:
            return tuple(chosen)
    return None


def event_text(regions: Regions) -> str:
    """الحدث بالرمز كما يُكتب في السؤال: $P(Z<z)$ أو $P(Z>z)$ أو $P(a<Z<b)$."""
    ((low, high),) = regions
    if low == -EDGE:
        return f"P(Z<{dec(high)})"
    if high == EDGE:
        return f"P(Z>{dec(low)})"
    return f"P({dec(low)}<Z<{dec(high)})"


def graph_choice(
    stem: str, shown: tuple, drawings: tuple, steps: tuple[str, ...], level: str, kind: str
) -> Problem:
    return graph_scene.option_problem(plain, "8.4", stem, shown, drawings, steps, level, kind)


def finite_bounds(regions: Regions) -> tuple[F, ...]:
    """حدود المناطق التي ليست حافة النافذة، بلا تكرار وبترتيب."""
    return tuple(sorted({z for region in regions for z in region if abs(z) < EDGE}))


def options_of(answer: Regions, extras: tuple | None) -> tuple[tuple, tuple] | None:
    """(الجواب ومشتتاته موسومة، رسومها) أو None إن لم تكتمل الرسوم."""
    if extras is None:
        return None
    shown = (("", answer), *extras)
    # كل حد منتهٍ في كل خيار معلَّم على المحور فيُقرأ (وإلا بدا $P(-1<Z<3)$ كـ $P(Z>-1)$)
    drawings = tuple(shade(regions, finite_bounds(regions)) for _, regions in shown)
    return (shown, drawings) if all(drawings) else None


def _cases(points: tuple[F, ...]) -> tuple[tuple[str, Regions, tuple[F, ...]], ...]:
    """كل منطقة (فترة أو ذيل يمين أو يسار) حدّاها من `points` ومقروءة في الصورة: (نوعها، مناطقها، حدّاها المعلَّمان)."""
    found = [("between", ((a, b),), (a, b)) for a, b in combinations(points, 2)]
    found += [("right", ((a, EDGE),), (a,)) for a in points]
    found += [("left", ((-EDGE, b),), (b,)) for b in points]
    return tuple(case for case in found if legible(case[1]))


# فترتا المثال 4 بحدّ صفر ومساحتهما 0.4987: مشتتات الجدول فيها تتلاصق (أقل من `TABLE_UNITS` من الجواب أو من بعضها)
# أو تخرج من [0.001, 0.999]، ودرجتاهما محسوبتان من المعطيات لا مقروءتان من الرسم فلا يصلح لهما مشتتّ قراءة الرسم
UNITS_NO_DISTRACTORS = frozenset((((F(-3), F(0)),), ((F(0), F(3)),)))
GIVEN_CASES = _cases(POINTS)
CHOICE_CASES = tuple((case, regions) for case, regions, _ in _cases(NONZERO))
# نصف المنحنى والفترة الوسطى مساحات من الوسط: مشتتّ مقروء للجواب القريب من 1 أو من حافة النافذة
HALVES = [("concept", ((-EDGE, F(0)),)), ("concept", ((F(0), EDGE),)), ("concept", ((F(-1), F(1)),))]


def misread(regions: Regions, marks: tuple[F, ...]) -> list[tuple[str, F | None]]:
    """احتمال المنطقة إن قُرئت نقطة معلَّمة على الرسم العدد الصحيح المجاور لها: لكل نقطة وجهة، أو None إن خرجت
    المنطقة عن النافذة أو انطبق حدّاها."""
    found: list[tuple[str, F | None]] = []
    for mark in marks:
        for step in (-1, 1):
            moved = clean(tuple(tuple(mark + step if z == mark else z for z in region) for region in regions))
            found.append(("nearby", mass(moved) if moved else None))
    return found


# ---------------------------------------------------------------------------------------------------------------
# 8.4 مثال 2: احتمالات المتغير الطبيعي المعياري من جدول المساحات


@unit8("8.4", example=2)
def shaded_standard_area(rng: random.Random) -> Problem:
    """منطقة مظلّلة تحت المنحنى المعياري حدّاها نقطتان على المحور: الفترة بالفرق، والذيل بالمتممة أو بالتناظر."""

    def build() -> tuple | None:
        case, regions, marks = rng.choice(GIVEN_CASES)
        ((low, high),), value = regions, mass(regions)
        if case == "between":
            pool = [
                ("partial", cum(high)),
                ("direction", 1 - value),
                ("sign", cum(high) - cum(-low)),
                ("formula", cum(high) + cum(low)),
                ("nearby", cum(up) - cum(low) if (up := near_row(high, F(1, 10))) is not None else None),
                ("concept", cum(high) - F(1, 2)),  # المساحة من الوسط إلى الحد الأعلى
            ]
        elif case == "right":
            pool = [
                ("direction", cum(low)),
                ("concept", abs(cum(low) - F(1, 2))),
                ("sign", 1 - cum(-low)),
                ("nearby", 1 - cum(up) if (up := near_row(low, F(1, 10))) is not None else None),
            ]
        else:
            pool = [
                ("direction", 1 - value),
                ("concept", abs(cum(high) - F(1, 2))),
                ("sign", cum(-high)),
                ("nearby", cum(up) if (up := near_row(high, F(1, 10))) is not None else None),
            ]
        # الجواب القريب من 0.5 أو 1 (منطقة بحدّ صفر أو بحدّ ±3) تتلاصق فيه مشتتات الجدول: قراءة النقطة المجاورة تبقى
        pool += misread(regions, marks)
        found, drawn = z_pick(value, pool), shade(regions, marks)
        return (case, regions, found, drawn) if found and drawn else None

    case, regions, (shown, pairs, made), drawn = retry(build)
    ((low, high),) = regions
    if case == "between":
        steps = (
            f"من الشكل المنطقة المظلّلة بين $z={dec(low)}$ و$z={dec(high)}$ تحت المنحنى: "
            f"$P({dec(low)}<Z<{dec(high)})=P(Z<{dec(high)})-P(Z<{dec(low)})$",
            f"${below_text(high)}$، و${below_text(low)}$",
            f"$P({dec(low)}<Z<{dec(high)})={four(TABLE[high])}-{four(TABLE[low])}={four(shown)}$",
        )
        where = "بين النقطتين"
    elif case == "right":
        steps = (
            f"من الشكل المنطقة المظلّلة يمين $z={dec(low)}$ حتى طرف الشكل، فاحتمالها $P(Z>{dec(low)})$",
            f"${above_text(low)}$",
        )
        where = "يمين النقطة"
    else:
        steps = (
            f"من الشكل المنطقة المظلّلة يسار $z={dec(high)}$ من طرف الشكل، فاحتمالها $P(Z<{dec(high)})$",
            f"${below_text(high)}$",
        )
        where = "يسار النقطة"
    return graph_scene.finish(
        make,
        "8.4",
        f"{Z_INTRO} أوجد احتمال أن تقع $Z$ في المنطقة المظلّلة {where} {FOUR}.",
        made,
        steps,
        "A",
        drawn,
        graph_scene.drawn_check(plain, "drawn_normal_shaded", shown, pairs, digits=4),
    )


@unit8("8.4", example=2)
def shaded_standard_area_choice(rng: random.Random) -> Problem:
    """اختر الرسم الذي تمثل منطقته المظلّلة $P(\\dots)$: المتممة والجهة المعكوسة والإشارة المعكوسة والمساحة من الوسط."""

    def build() -> tuple | None:
        case, answer = rng.choice(CHOICE_CASES)
        ((low, high),) = answer
        if case == "left":
            pool = [
                ("direction", ((high, EDGE),)),
                ("sign", ((-EDGE, -high),)),
                ("concept", ((min(high, F(0)), max(high, F(0))),)),
                ("nearby", ((-EDGE, high + 1),)),
            ]
        elif case == "right":
            pool = [
                ("direction", ((-EDGE, low),)),
                ("sign", ((-low, EDGE),)),
                ("concept", ((min(low, F(0)), max(low, F(0))),)),
                ("nearby", ((low - 1, EDGE),)),
            ]
        else:
            pool = [
                ("partial", ((-EDGE, high),)),
                ("direction", ((-EDGE, low), (high, EDGE))),
                ("sign", ((min(-low, high), max(-low, high)),)),
                ("concept", ((F(0), high),) if high > 0 else ((low, F(0)),)),
                ("nearby", ((low, high + 1),)),
            ]
        built = options_of(answer, alternatives(rng, answer, [*pool, *HALVES]))
        return (answer, *built) if built else None

    answer, shown, drawings = retry(build)
    event = event_text(answer)
    ((low, high),) = answer
    where = (
        f"يسار $z={dec(high)}$"
        if low == -EDGE
        else f"يمين $z={dec(low)}$"
        if high == EDGE
        else f"بين $z={dec(low)}$ و$z={dec(high)}$"
    )
    edge = (
        f"تبدأ منطقته المظلّلة من الطرف الأيسر للمنحنى وتنتهي عند $z={dec(high)}$"
        if low == -EDGE
        else f"تبدأ منطقته المظلّلة عند $z={dec(low)}$ وتمتد إلى الطرف الأيمن للمنحنى"
        if high == EDGE
        else f"تبدأ منطقته المظلّلة عند $z={dec(low)}$ وتنتهي عند $z={dec(high)}$"
    )
    steps = (
        f"${event}$ هي المساحة تحت المنحنى {where}",
        f"الشكل الصحيح هو الذي {edge}",
    )
    if low == -EDGE:
        words = f"احتمال أن تقل $Z$ عن ${dec(high)}$"
    elif high == EDGE:
        words = f"احتمال أن تزيد $Z$ على ${dec(low)}$"
    else:
        words = f"احتمال أن تقع $Z$ بين ${dec(low)}$ و${dec(high)}$"
    return graph_choice(
        f"{Z_INTRO} اختر الشكل الذي تمثل منطقته المظلّلة {words if rng.random() < 0.5 else f'${event}$'}.",
        shown,
        drawings,
        steps,
        "K",
        "drawn_normal_options",
    )


# ---------------------------------------------------------------------------------------------------------------
# 8.4 مثال 4: توحيد الوحدات ثم الدرجتان المعياريتان ثم فترة أو ذيلان


def unit_zs(rng: random.Random) -> tuple | None:
    """سياق بوحدتين ودرجتان معياريتان صحيحتان تقابلان قيمتين بالوحدة الكبرى، أو None إن طالت منازلهما."""
    subject, small, large, scale, digits, mus, sigmas = rng.choice(UNIT_CONTEXTS)
    mu, s = rng.choice(mus), rng.choice(sigmas)
    za, zb = sorted(rng.sample(POINTS, 2))
    a, b = F(mu + int(za) * s, scale), F(mu + int(zb) * s, scale)
    if any(places(v) is None or places(v) > digits for v in (a, b)):
        return None
    return (subject, small, large, scale, mu, s, int(za) * s, int(zb) * s, a, b), za, zb


def unit_phrase(tails: bool, a: F, b: F) -> str:
    if tails:
        return f"تقل عن {dec(a)} أو تزيد على {dec(b)}"
    return f"تكون بين {dec(a)} و{dec(b)}"


@unit8("8.4", example=4)
def units_shaded_area(rng: random.Random) -> Problem:
    """منطقة مظلّلة (فترة أو ذيلان) بدرجتين معياريتين بعد توحيد الوحدات، يُطلب احتمالها من الجدول."""

    def build() -> tuple | None:
        found = unit_zs(rng)
        if found is None:
            return None
        setting, za, zb = found
        s, da, db = setting[5], setting[6], setting[7]
        tails = rng.random() < 0.5
        inside = cum(zb) - cum(za)
        if tails:
            regions = ((-EDGE, za), (zb, EDGE))
            if not legible(regions):
                return None
            pool = [
                ("direction", inside),
                ("partial", 1 - cum(zb)),
                ("partial", cum(za)),
                ("formula", 2 * (1 - cum(zb))),
                ("sign", 1 - (cum(zb) - cum(-za))),
                # المساحة من الوسط إلى حدّ واحد: تبقى للذيلين المتناظرين مشتتّ يخالف الجواب
                ("concept", cum(zb) - F(1, 2)),
                ("concept", F(1, 2) - cum(za)),
            ]
        else:
            regions = ((za, zb),)
            if not legible(regions) or regions in UNITS_NO_DISTRACTORS:
                return None
            pool = between_pool(za, zb, inside, variance_z(F(da), s), variance_z(F(db), s))
            pool += [("concept", cum(zb) - F(1, 2)), ("concept", F(1, 2) - cum(za))]
        drawn = shade(regions, (za, zb))
        picked = z_pick(mass(regions), pool)
        return (setting, tails, za, zb, inside, picked, drawn) if picked and drawn else None

    setting, tails, za, zb, inside, (shown, pairs, made), drawn = retry(build)
    subject, small, large, scale, mu, s, da, db, a, b = setting
    if tails:
        last = (f"$P(Z<{dec(za)})+P(Z>{dec(zb)})={four(TABLE[za])}+{four(1 - TABLE[zb])}={four(shown)}$",)
    else:
        last = (f"$P({dec(za)}<Z<{dec(zb)})={four(TABLE[zb])}-{four(TABLE[za])}={four(shown)}$",)
    return graph_scene.finish(
        make,
        "8.4",
        f"{intro(subject, mu, s)} يظلّل الشكل احتمال أن {unit_phrase(tails, a, b)} {large}. "
        "أوجده لأربع منازل.",
        made,
        (*unit_steps(setting), *last),
        "R",
        drawn,
        graph_scene.drawn_check(plain, "drawn_normal_units_shaded", shown, pairs, digits=4),
    )


def unit_option_pool(tails: bool, za: F, zb: F, s: int) -> list[tuple[str, Regions]]:
    """مشتتات «اختر الشكل» للمثال 4 بأنواعها: الذيلان (`tails`) أو الفترة بين `za` و`zb`، والانحراف المعياري `s`.
    المصدر الواحد للمولّد ولاختبار أن كل نوع مدرج في كل فرع يظهر."""
    low, high = half_up(za / s, 2), half_up(zb / s, 2)  # التقسيم على التباين بدل الانحراف المعياري
    if tails:
        pool = [
            ("direction", ((za, zb),)),
            # القيمتان بالوحدة الكبرى بلا توحيد: درجتاهما دون -4 فالمظلَّل المنحنى كله (وفي الفترة منطقة فارغة لا تُرسم)
            ("coefficient", ((-EDGE, EDGE),)),
            ("partial", ((-EDGE, za),)),
            ("sign", ((-EDGE, za), (-zb, EDGE))),
            ("sign", ((-EDGE, -za), (zb, EDGE))),
            ("formula", ((-EDGE, -zb), (zb, EDGE))),
            ("square", ((-EDGE, low), (high, EDGE))),
        ]
    else:
        pool = [
            ("partial", ((-EDGE, zb),)),
            ("direction", ((-EDGE, za), (zb, EDGE))),
            ("sign", ((min(-za, zb), max(-za, zb)),)),
            ("square", ((low, high),)),
            ("nearby", ((za, zb + 1),)),
        ]
    return [*pool, *HALVES]


@unit8("8.4", example=4)
def units_shaded_choice(rng: random.Random) -> Problem:
    """اختر الرسم الصحيح للمساحة المطلوبة (فترة أو ذيلان) بعد توحيد الوحدات والتحويل إلى درجتين معياريتين."""

    def build() -> tuple | None:
        found = unit_zs(rng)
        if found is None:
            return None
        setting, za, zb = found
        tails = rng.random() < 0.5
        answer = ((-EDGE, za), (zb, EDGE)) if tails else ((za, zb),)
        if not legible(answer):
            return None
        built = options_of(answer, alternatives(rng, answer, unit_option_pool(tails, za, zb, setting[5])))
        return (setting, tails, za, zb, *built) if built else None

    setting, tails, za, zb, shown, drawings = retry(build)
    subject, small, large, scale, mu, s, da, db, a, b = setting
    convert, zs = unit_steps(setting)
    where = f"يسار $z={dec(za)}$ ويمين $z={dec(zb)}$" if tails else f"بين $z={dec(za)}$ و$z={dec(zb)}$"
    steps = (convert, zs, f"المنطقة المطلوبة تحت المنحنى {where}")
    return graph_choice(
        f"{intro(subject, mu, s)} أي الأشكال يظلّل احتمال أن {unit_phrase(tails, a, b)} {large}؟",
        shown,
        drawings,
        steps,
        "A",
        "drawn_normal_units_options",
    )
