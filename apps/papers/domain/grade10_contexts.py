"""قوالب السياق القطري لصيغ العاشر (M8.1، قرار المالك 2026-12-05): ثلاثة قوالب مسودة من الوحدتين 1 و2.

كل قالب أصلي لا يُنقل من كتاب ولا اختبار، ويلبس صيغة مجرّدة قائمة بأعدادها؛ الوحدة في نص السؤال والجواب حرفيًا.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from typing import Any

import sympy as sp

from apps.curriculum.courses import GRADE10_SLUG

from .contexts import Context, Dressing, Numbers, register
from .generators import Problem, choose, tex, x
from .grade10_problems import circle

G10 = GRADE10_SLUG
MAP = "على خريطة إحداثية وحدتها كيلومتر واحد،"

# القيمة العظمى من الصيغة القياسية (1.3): المشهد بحسب قيمة الدالة عند الصفر، فلا يظهر عدد بلا معنى في سياقه.
# الربح عند السعر صفر خسارة (سالب)، والزوار عند الافتتاح وارتفاع الماء عند فوهة النافورة غير سالبين.
PEAK_SCENES: Mapping[str, tuple[str, ...]] = {
    "loss": (
        "الربح الأسبوعي لمتجر صغير في سوق واقف بآلاف الريالات حين يكون سعر القطعة $x$ عشرات من الريالات",
    ),
    "start": (
        "عدد زوار معرض في كتارا بالمئات بعد $x$ ساعة من افتتاحه",
        "ارتفاع الماء بالأمتار في نافورة على كورنيش الدوحة على مسافة أفقية $x$ بالأمتار من فوهتها",
    ),
}


def peak_numbers(check: Mapping[str, Any]) -> Numbers:
    f = check["f"]
    return {
        "a": int(sp.Poly(f, x).LC()),
        "h": int(check["at"]),
        "k": int(check["value"]),
        "c": int(f.subs(x, 0)),
    }


def peak_phrase(found: Numbers, problem: Problem, rng: random.Random) -> Dressing:
    scene = rng.choice(PEAK_SCENES["loss" if found["c"] < 0 else "start"])
    return Dressing(
        f"تمثّل الدالة $f(x)={tex(problem.check['f'])}$ {scene}. هل لهذه الدالة قيمة عظمى أم قيمة صغرى؟ "
        "أوجد هذه القيمة.",
        "",
        "الكمية الموصوفة هي $f(x)$، وأكبر قيمة لها أو أصغرها عند رأس القطع المكافئ.",
    )


register(
    Context(
        "peak_from_standard_form",
        G10,
        "1.3",
        "extreme_value_from_standard_form",
        {"a": (-3, -1), "h": (1, 4), "k": (1, 9)},
        peak_numbers,
        peak_phrase,
    )
)

# دائرة الخدمة (2.10): موقع المرفق ومداه بالكيلومتر، ونصف القطر عدد صحيح وحده (لا جذر في مدى إرسال).
# (موضع المرفق، مداه، المنطقة، اسمه القصير)
SERVICE_SCENES = (
    ("يقع برج اتصالات", "ويصل إرساله إلى كل موقع يبعد عنه", "منطقة تغطية البرج", "البرج"),
    ("تقع محطة إسعاف", "وتخدم كل موقع يبعد عنها", "منطقة خدمة المحطة", "المحطة"),
)


def service_numbers(check: Mapping[str, Any]) -> Numbers:
    (h, k), r2 = check["center"], check["radius2"]
    r = math.isqrt(r2)
    return {"h": h, "k": k, "r": r if r * r == r2 else None}


def service_phrase(found: Numbers, problem: Problem, rng: random.Random) -> Dressing:
    where, reach, region, short = rng.choice(SERVICE_SCENES)
    h, k, r = found["h"], found["k"], found["r"]
    setting = f"{MAP} {where} عند النقطة $({h},{k})$، {reach} ${r}$ كم على الأكثر."
    what = f"معادلة الدائرة التي تحدّ {region}"
    return Dressing(
        f"{setting} اكتب {what}.",
        f"{setting} {choose(what)}",
        f"حدود {region} دائرة مركزها موقع {short} $({h},{k})$ وطول نصف قطرها ${r}$ كم.",
    )


register(
    Context(
        "service_circle",
        G10,
        "2.10",
        "circle_equation_from_center_and_radius",
        {"h": (-7, 7), "k": (-7, 7), "r": (2, 9)},
        service_numbers,
        service_phrase,
    )
)

# موقع منزل من منطقة الخدمة (2.10): النقطة على الدائرة حدّ المنطقة، وداخلها داخل المنطقة.
HOME_REGIONS = ("منطقة تغطية برج اتصالات", "منطقة خدمة محطة إسعاف")


def home_numbers(check: Mapping[str, Any]) -> Numbers:
    (h, k), (p, q) = check["center"], check["point"]
    return {"h": h, "k": k, "r2": check["radius2"], "p": p, "q": q}


def home_phrase(found: Numbers, problem: Problem, rng: random.Random) -> Dressing:
    region = rng.choice(HOME_REGIONS)
    p, q = found["p"], found["q"]
    return Dressing(
        f"{MAP} حدود {region} هي الدائرة {circle(found['h'], found['k'], found['r2'])}، ويقع منزل عند النقطة "
        f"$({p},{q})$. حدّد موقع هذه النقطة بالنسبة إلى الدائرة: هل تقع على الدائرة أم داخلها أم خارجها؟",
        "",
        f"المنزل النقطة $({p},{q})$، والدائرة حدود المنطقة: داخلها داخل المنطقة، وعليها على حدودها.",
    )


register(
    Context(
        "home_in_service_area",
        G10,
        "2.10",
        "point_position_relative_to_circle",
        {"h": (-5, 5), "k": (-5, 5), "r2": (5, 100), "p": (-15, 15), "q": (-15, 15)},
        home_numbers,
        home_phrase,
    )
)
