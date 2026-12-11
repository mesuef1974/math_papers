"""صيغ رسم لمثالي الوحدة 8 من الثاني عشر العلمي، الفصل الثاني، البيانيين (8.4/2 و8.4/4، قرار المالك 2026-12-07).

المنحنى المرسوم هو منحنى كثافة التوزيع الطبيعي المعياري $k\\,\\varphi(z)$ بثابت واحد $k=4\\sqrt{2\\pi}$ (`K`) تقع به قمته على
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
from typing import Any

from . import graph_scene
from .generators import Problem, tagged_wrongs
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
K = PEAK * math.sqrt(2 * math.pi)  # الثابت الواحد: $k\varphi(0)=4$
WINDOW = Window(-int(EDGE), int(EDGE), -1, 5)
AXES = ("z", "f")
POINTS = tuple(F(k) for k in range(-3, 4))  # حدّان يُقرآن من الرسم
QUARTERS = tuple(F(k, 4) for k in range(-11, 12) if k)  # حدّان يُكتبان في السؤال ولا يُقرآن
MIN_GAP = F(1, 50)  # أقل فرق بين احتمال المنطقة المشتتة والجواب
Region = tuple[F, F]
Regions = tuple[Region, ...]


def density(z: float) -> float:
    """$k\\varphi(z)=k\\,e^{-z^{2}/2}/\\sqrt{2\\pi}$."""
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


def alternatives(answer: Regions, candidates: list[tuple[str, Regions]], count: int = 3) -> tuple | None:
    """أول `count` مناطق مشتتة صالحة تخالف الجواب شكلًا واحتمالًا (بفرق `MIN_GAP`)، أو None."""
    chosen: list[tuple[str, Regions]] = []
    seen = [answer]
    target = mass(answer)
    for kind, regions in candidates:
        cleaned = clean(regions)
        if cleaned is None or cleaned in seen or abs(mass(cleaned) - target) < MIN_GAP:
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
    """اختر الرسم الصحيح: الأول `shown[0]` هو الجواب والباقي مشتتات موسومة، ورسومها خيارات."""
    wrong, kinds = tagged_wrongs("graph:0", *((k, f"graph:{i}") for i, (k, _) in enumerate(shown) if i))
    return Problem(
        "8.4",
        stem,
        "graph:0",
        wrong,
        steps,
        level,
        {
            **graph_scene.drawn_check(plain, kind, shown[0][1], shown[1:]),
            "stem": stem,
            "options": list(drawings),
        },
        option_graphs=drawings,
        wrong_kinds=kinds,
        essay_ok=False,
    )


def options_of(answer: Regions, extras: tuple | None) -> tuple[tuple, tuple] | None:
    """(الجواب ومشتتاته موسومة، رسومها) أو None إن لم تكتمل الرسوم."""
    if extras is None:
        return None
    shown = (("", answer), *extras)
    drawings = tuple(shade(regions) for _, regions in shown)
    return (shown, drawings) if all(drawings) else None


# ---------------------------------------------------------------------------------------------------------------
# 8.4 مثال 2: احتمالات المتغير الطبيعي المعياري من جدول المساحات


@unit8("8.4", example=2)
def shaded_standard_area(rng: random.Random) -> Problem:
    """منطقة مظلّلة تحت المنحنى المعياري حدّاها نقطتان على المحور: الفترة بالفرق، والذيل بالمتممة أو بالتناظر."""

    def build() -> tuple | None:
        case = rng.choice(("between", "right", "left"))
        if case == "between":
            a, b = sorted(rng.sample(POINTS, 2))
            regions, marks = ((a, b),), (a, b)
            value = mass(regions)
            pool = [
                ("partial", cum(b)),
                ("direction", 1 - value),
                ("sign", cum(b) - cum(-a)),
                ("formula", cum(b) + cum(a)),
                ("nearby", cum(up) - cum(a) if (up := near_row(b, F(1, 10))) is not None else None),
            ]
        elif case == "right":
            a = rng.choice(POINTS)
            regions, marks = ((a, EDGE),), (a,)
            value = mass(regions)
            pool = [
                ("direction", cum(a)),
                ("concept", abs(cum(a) - F(1, 2))),
                ("sign", 1 - cum(-a)),
                ("nearby", 1 - cum(up) if (up := near_row(a, F(1, 10))) is not None else None),
            ]
        else:
            b = rng.choice(POINTS)
            regions, marks = ((-EDGE, b),), (b,)
            value = mass(regions)
            pool = [
                ("direction", 1 - value),
                ("concept", abs(cum(b) - F(1, 2))),
                ("sign", cum(-b)),
                ("nearby", cum(up) if (up := near_row(b, F(1, 10))) is not None else None),
            ]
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
    half = F(1, 2)

    def build() -> tuple | None:
        case = rng.choice(("left", "right", "between"))
        if case == "left":
            b = rng.choice(QUARTERS)
            answer = ((-EDGE, b),)
            pool = [
                ("direction", ((b, EDGE),)),
                ("sign", ((-EDGE, -b),)),
                ("concept", ((min(b, F(0)), max(b, F(0))),)),
                ("nearby", ((-EDGE, b + half),)),
            ]
        elif case == "right":
            a = rng.choice(QUARTERS)
            answer = ((a, EDGE),)
            pool = [
                ("direction", ((-EDGE, a),)),
                ("sign", ((-a, EDGE),)),
                ("concept", ((min(a, F(0)), max(a, F(0))),)),
                ("nearby", ((a - half, EDGE),)),
            ]
        else:
            a, b = sorted(rng.sample(QUARTERS, 2))
            if b - a < 1:
                return None
            answer = ((a, b),)
            pool = [
                ("partial", ((-EDGE, b),)),
                ("direction", ((-EDGE, a), (b, EDGE))),
                ("sign", ((min(-a, b), max(-a, b)),)),
                ("concept", ((F(0), b),) if b > 0 else ((a, F(0)),)),
                ("nearby", ((a, b + half),)),
            ]
        built = options_of(answer, alternatives(answer, pool))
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
    steps = (
        f"${event}$ هي المساحة تحت المنحنى {where}",
        "الشكل الصحيح هو الذي تبدأ منطقته المظلّلة وتنتهي عند هذين الحدّين بالجهة نفسها",
    )
    return graph_choice(
        f"{Z_INTRO} اختر الشكل الذي تمثل منطقته المظلّلة ${event}$.",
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
            pool = [
                ("direction", inside),
                ("partial", 1 - cum(zb)),
                ("partial", cum(za)),
                ("formula", 2 * (1 - cum(zb))),
                ("sign", 1 - (cum(zb) - cum(-za))),
            ]
        else:
            regions = ((za, zb),)
            pool = between_pool(za, zb, inside, variance_z(F(da), s), variance_z(F(db), s))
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


@unit8("8.4", example=4)
def units_shaded_choice(rng: random.Random) -> Problem:
    """اختر الرسم الصحيح للمساحة المطلوبة (فترة أو ذيلان) بعد توحيد الوحدات والتحويل إلى درجتين معياريتين."""

    def build() -> tuple | None:
        found = unit_zs(rng)
        if found is None:
            return None
        setting, za, zb = found
        s = setting[5]
        tails = rng.random() < 0.5
        low, high = half_up(za / s, 2), half_up(zb / s, 2)  # التقسيم على التباين بدل الانحراف المعياري
        if tails:
            answer = ((-EDGE, za), (zb, EDGE))
            pool = [
                ("direction", ((za, zb),)),
                ("partial", ((-EDGE, za),)),
                ("sign", ((-EDGE, za), (-zb, EDGE))),
                ("sign", ((-EDGE, -za), (zb, EDGE))),
                ("formula", ((-EDGE, -zb), (zb, EDGE))),
                ("square", ((-EDGE, low), (high, EDGE))),
            ]
        else:
            answer = ((za, zb),)
            pool = [
                ("partial", ((-EDGE, zb),)),
                ("direction", ((-EDGE, za), (zb, EDGE))),
                ("sign", ((min(-za, zb), max(-za, zb)),)),
                ("square", ((low, high),)),
                ("nearby", ((za, zb + 1),)),
            ]
        built = options_of(answer, alternatives(answer, pool))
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
