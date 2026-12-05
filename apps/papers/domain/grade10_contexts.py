"""قوالب السياق القطري لصيغ العاشر (M8.1 وM8.2، قرارا المالك 2026-12-05).

كل قالب أصلي لا يُنقل من كتاب ولا اختبار، ويلبس صيغة مجرّدة قائمة بأعدادها؛ الوحدة في نص السؤال والجواب حرفيًا.
لا يكرر قالبٌ سياقَ صيغة لفظية في درسه (الكرة المقذوفة في 1.2 و1.3، وتكلفة التبليط في 1.1، والحديقة في 2.10).
كل صياغة تختلف بحسب الأعداد مشهد مستقل بشرطه، فنص المشهد بلا أعداده واحد.
"""

from __future__ import annotations

import math
import re
from typing import Any

import sympy as sp

from apps.curriculum.courses import GRADE10_SLUG

from .contexts import Context, Dressing, Numbers, register
from .generators import Problem, choose, tex, x
from .grade10_problems import circle, vertex_form

G10 = GRADE10_SLUG
MAP = "على خريطة إحداثية وحدتها كيلومتر واحد،"
DOWN, UP = "down", "up"
ANY, LOSS, START = "any", "loss", "start"  # قيمة الدالة عند الصفر: أي قيمة، سالبة، غير سالبة


def whole(value: Any) -> int | None:
    """العدد إن كان صحيحًا، وإلا None: القالب لا يصلح لمعامل كسري لم يُعلن حدّه."""
    return int(value) if sp.Integer(value) == value else None


def vertex_of(f: sp.Expr) -> tuple[int | None, int | None, int | None]:
    """(a، h، k) لقطع مكافئ من قاعدته."""
    poly = sp.Poly(f, x)
    a, b = poly.LC(), poly.coeff_monomial(x)
    h = -b / (2 * a)
    return whole(a), whole(h), whole(f.subs(x, h))


# الدرس 1.1: قوس رأسه نقطة الأصل يمرّ بنقطة معلومة (parabola_through_point).
ARCHES = ("قوس مدخل جسر للمشاة على كورنيش الدوحة", "قوس بوابة حديقة عامة في الوكرة")


def arch_numbers(problem: Problem) -> Numbers:
    check = problem.check
    return {"p": int(check["at"]), "q": whole(check["value"])}


def arch_phrase(found: Numbers, problem: Problem, scene: str) -> Dressing:
    p, q = found["p"], found["q"]
    return Dressing(
        f"يأخذ {scene} شكل قطع مكافئ تمثّله الدالة $f(x)=ax^2$، حيث رأس القوس عند نقطة الأصل، و$x$ المسافة الأفقية "
        f"بالأمتار عن محور القوس، و$f(x)$ ارتفاع نقطة القوس بالأمتار بالنسبة إلى رأسه. إذا مرّ القوس بالنقطة "
        f"$({p},{q})$، فأوجد قيمة $a$.",
        "",
        f"النقطة $({p},{q})$ على القوس: تبعد ${abs(p)}$ م أفقيًا عن محوره وتنخفض ${-q}$ م عن رأسه، فإحداثياها "
        "يحققان قاعدة الدالة.",
    )


register(
    Context(
        "arch_through_point",
        G10,
        "1.1",
        "parabola_through_point",
        {"p": (-4, 4), "q": (-9, -2)},
        arch_numbers,
        ARCHES,
        arch_phrase,
    )
)

# الدرس 1.1: جدول نقاط على كابل جسر معلّق (يفتح إلى الأعلى) أو قوس سقف ملعب (إلى الأسفل) (parabola_rule_from_table).
# (الاتجاه، ما تمثّله الدالة، اسمه القصير، المرجع الذي يُقاس منه الارتفاع)
SPANS = (
    (UP, "الكابل الرئيس لجسر معلّق", "الكابل", "أخفض نقطة فيه"),
    (DOWN, "قوس سقف ملعب مغطّى", "القوس", "قمته"),
)
TABLE = re.compile(r"\$\\begin\{array\}.*?\\end\{array\}\$")


def span_numbers(problem: Problem) -> Numbers:
    check = problem.check
    a = check["values"][-1] / check["xs"][-1] ** 2
    return {"at": int(check["at"]), "value": whole(a * check["at"] ** 2)}


def span_fits(found: Numbers, scene: tuple[str, ...]) -> bool:
    return (found["value"] > 0) == (scene[0] == UP)


def span_phrase(found: Numbers, problem: Problem, scene: tuple[str, ...]) -> Dressing:
    _, what, short, origin = scene
    table = TABLE.search(problem.stem).group(0)
    at = found["at"]
    return Dressing(
        f"يأخذ {what} شكل القطع المكافئ $f(x)=ax^2$، حيث $x$ المسافة الأفقية بعشرات الأمتار عن {origin}، "
        f"و$f(x)$ ارتفاع نقطة {short} بالأمتار بالنسبة إلى {origin}. يبيّن الجدول قيمًا للدالة: {table} أوجد "
        f"قيمة $a$، ثم أوجد $f({at})$.",
        "",
        f"كل عمود في الجدول نقطة $(x,f(x))$ على {short}، و$f({at})$ ارتفاع النقطة التي تبعد "
        f"${10 * abs(at)}$ مترًا أفقيًا عن {origin}.",
    )


register(
    Context(
        "span_rule_from_table",
        G10,
        "1.1",
        "parabola_rule_from_table",
        {"at": (-8, 8), "value": (-50, 50)},
        span_numbers,
        SPANS,
        span_phrase,
        span_fits,
    )
)

# الدرس 1.2: المقطع y ونظيره لمسار ماء يخرج من فوهة فوق الأرض (mirror_of_y_intercept).
# (ما يخرج منه الماء، اسمه القصير)
JETS = (
    ("مدفع ري مرفوع على حامل في مزرعة شمال قطر", "المدفع"),
    ("فوهة نافورة على حافة حوض في حديقة البدع", "الفوهة"),
)


def jet_numbers(problem: Problem) -> Numbers:
    check = problem.check
    a, h, k = vertex_of(check["f"])
    return {"a": a, "h": h, "k": k, "c": whole(check["point"][1])}


def jet_phrase(found: Numbers, problem: Problem, scene: tuple[str, str]) -> Dressing:
    source, short = scene
    f = vertex_form(found["a"], found["h"], found["k"])
    return Dressing(
        f"يخرج الماء من {source}، ويُعطى ارتفاعه بالأمتار على المسافة الأفقية $x$ بالأمتار من {short} بالدالة "
        f"$f(x)={f}$. أوجد المقطع $y$ لتمثيلها البياني، والنقطة المناظرة له حول محور التماثل.",
        "",
        f"المقطع $y$ موضع خروج الماء من {short} عند $x=0$، ونظيره حول محور التماثل النقطة التي يعود فيها الماء "
        "إلى الارتفاع نفسه.",
    )


register(
    Context(
        "jet_mirror_point",
        G10,
        "1.2",
        "mirror_of_y_intercept",
        {"a": (-3, -1), "h": (1, 4), "k": (2, 9), "c": (0, 8)},
        jet_numbers,
        JETS,
        jet_phrase,
    )
)

# الدرس 1.2: رأس قوس جسر أو مسار طائرة مسيّرة من صيغة الرأس (vertex_and_axis_from_vertex_form). القوس يُقاس من عمود
# إنارة على ضفة القناة، والقوس موجود بين قدميه وحدهما فيصلح لكل قطع؛ والمسيّرة تقلع من منصتها عند x=0، فلا تصلح لقطع
# قيمته عند الصفر سالبة. (المرجع يقيّد البداية؟، ما يمثّله القطع، أعلى نقطته، وحدة x وf، المرجع الذي تُقاس منه x)
PEAKED_PATHS = (
    (
        ANY,
        "قوس جسر للمشاة فوق قناة في جزيرة اللؤلؤة",
        "أعلى نقطة في القوس",
        "بالأمتار",
        "عمود إنارة على ضفة القناة",
    ),
    (
        START,
        "مسار طائرة مسيّرة في عرض ضوئي فوق كورنيش الدوحة",
        "أعلى نقطة تبلغها",
        "بعشرات الأمتار",
        "منصة إقلاعها",
    ),
)


def peaked_numbers(problem: Problem) -> Numbers:
    check = problem.check
    a, h, k = vertex_of(check["f"])
    return {"a": a, "h": h, "k": k, "c": whole(check["f"].subs(x, 0))}


def peaked_fits(found: Numbers, scene: tuple[str, ...]) -> bool:
    return scene[0] == ANY or found["c"] >= 0


def peaked_phrase(found: Numbers, problem: Problem, scene: tuple[str, ...]) -> Dressing:
    _, what, top, unit, origin = scene
    f = vertex_form(found["a"], found["h"], found["k"])
    return Dressing(
        f"يمثّل التمثيل البياني للدالة $f(x)={f}$ {what}، حيث $x$ المسافة الأفقية {unit} من {origin}، و$f(x)$ "
        f"الارتفاع {unit}. حدّد إحداثيي رأس القطع المكافئ ومعادلة محور التماثل.",
        "",
        f"رأس القطع المكافئ {top}، ومحور التماثل المستقيم الرأسي المارّ بها.",
    )


register(
    Context(
        "peaked_path_vertex",
        G10,
        "1.2",
        "vertex_and_axis_from_vertex_form",
        {"a": (-3, -1), "h": (1, 6), "k": (2, 8)},
        peaked_numbers,
        PEAKED_PATHS,
        peaked_phrase,
        peaked_fits,
    )
)

# الدرس 1.2: قاعدة مسار ماء نافورة (يفتح إلى الأسفل) أو كابل جسر معلّق (إلى الأعلى) من رأسه ونقطة عليه
# (vertex_form_from_vertex_and_point). x وf بالأمتار من قاعدة النافورة أو البرج الأول.
# (الاتجاه، ما تمثّله الدالة، رأسه، النقطة، المرجع)
RULE_SCENES = (
    (
        DOWN,
        "مسار الماء في نافورة بحديقة أسباير",
        "أعلى نقطة يبلغها الماء",
        "يمرّ الماء بالنقطة",
        "قاعدة النافورة",
    ),
    (UP, "الكابل الرئيس لجسر معلّق", "أخفض نقطة في الكابل", "يمرّ الكابل بالنقطة", "قاعدة البرج الأول"),
)


def rule_numbers(problem: Problem) -> Numbers:
    check = problem.check
    a, h, k = vertex_of(check["f"])
    p, q = check["point"]
    return {"a": a, "h": h, "k": k, "p": int(p), "q": int(q)}


def rule_fits(found: Numbers, scene: tuple[str, ...]) -> bool:
    return (found["a"] < 0) == (scene[0] == DOWN)


def rule_phrase(found: Numbers, problem: Problem, scene: tuple[str, ...]) -> Dressing:
    _, what, vertex, through, origin = scene
    h, k, p, q = found["h"], found["k"], found["p"], found["q"]
    given = (
        f"يمثّل قطع مكافئ {what}، حيث $x$ المسافة الأفقية بالأمتار من {origin}، و$f(x)$ الارتفاع بالأمتار. "
        f"{vertex} عند النقطة $({h},{k})$، و{through} $({p},{q})$."
    )
    what_rule = "قاعدة الدالة التربيعية التي تمثّله في صيغة الرأس"
    return Dressing(
        f"{given} اكتب {what_rule}.",
        f"{given} {choose(what_rule)}",
        f"{vertex} رأس القطع المكافئ $({h},{k})$، والنقطة $({p},{q})$ عليه فتحقق قاعدته.",
    )


register(
    Context(
        "rule_from_vertex_in_context",
        G10,
        "1.2",
        "vertex_form_from_vertex_and_point",
        {"a": (-3, 3), "h": (1, 5), "k": (1, 6), "p": (0, 8), "q": (0, 24)},
        rule_numbers,
        RULE_SCENES,
        rule_phrase,
        rule_fits,
    )
)

# الدرس 1.3: القيمة العظمى من الصيغة القياسية: المشهد بحسب قيمة الدالة عند الصفر، فلا يظهر عدد بلا معنى في سياقه.
# الربح عند السعر صفر خسارة (سالب)، والزوار عند الافتتاح وارتفاع الماء عند فوهة النافورة غير سالبين.
PEAK_SCENES = (
    (LOSS, "الربح الأسبوعي لمتجر صغير في سوق واقف بآلاف الريالات حين يكون سعر القطعة $x$ عشرات من الريالات"),
    (START, "عدد زوار معرض في كتارا بالمئات بعد $x$ ساعة من افتتاحه"),
    (START, "ارتفاع الماء بالأمتار في نافورة على كورنيش الدوحة على مسافة أفقية $x$ بالأمتار من فوهتها"),
)


def standard_numbers(problem: Problem) -> Numbers:
    check = problem.check
    a, h, k = vertex_of(check["f"])
    return {"a": a, "h": h, "k": k, "c": whole(check["f"].subs(x, 0))}


def start_fits(found: Numbers, scene: tuple[str, str]) -> bool:
    return (found["c"] < 0) == (scene[0] == LOSS)


def peak_phrase(found: Numbers, problem: Problem, scene: tuple[str, str]) -> Dressing:
    return Dressing(
        f"تمثّل الدالة $f(x)={tex(problem.check['f'])}$ {scene[1]}. هل لهذه الدالة قيمة عظمى أم قيمة صغرى؟ "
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
        standard_numbers,
        PEAK_SCENES,
        peak_phrase,
        start_fits,
    )
)

# الدرس 1.3: محور التماثل والرأس من الصيغة القياسية (axis_and_vertex_from_standard_form)، بمشهد بحسب قيمة الدالة عند
# الصفر كالقالب السابق وبمشاهد غيره. (البداية، ما تمثّله الدالة، المتغير، الكمية)
TURN_SCENES = (
    (
        LOSS,
        "الربح الشهري لمصنع تمور صغير بعشرات آلاف الريالات حين يكون سعر الكيلوغرام $x$ عشرات من الريالات",
        "السعر",
        "الربح",
    ),
    (START, "عدد الركاب في محطة لمترو الدوحة بالمئات بعد $x$ ساعة من السادسة صباحًا", "الوقت", "عدد الركاب"),
)


def turn_phrase(found: Numbers, problem: Problem, scene: tuple[str, ...]) -> Dressing:
    _, what, variable, amount = scene
    return Dressing(
        f"تمثّل الدالة $f(x)={tex(problem.check['f'])}$ {what}. أوجد معادلة محور التماثل وإحداثيي رأس القطع "
        "المكافئ الذي يمثّلها.",
        "",
        f"الإحداثي $x$ للرأس {variable} الذي يبلغ عنده {amount} أكبر قيمة، والإحداثي $y$ للرأس هذه القيمة.",
    )


register(
    Context(
        "turning_point_in_context",
        G10,
        "1.3",
        "axis_and_vertex_from_standard_form",
        {"a": (-3, -1), "h": (1, 4), "k": (1, 9)},
        standard_numbers,
        TURN_SCENES,
        turn_phrase,
        start_fits,
    )
)

# الدرس 1.3: مقارنة قيمتين عظميين، f بقاعدتها وg برأسها (compare_maximum_values). النافورة تبدأ من فوهة فوق الأرض
# (f(0) غير سالبة)، والربح عند السعر صفر خسارة (سالب). (البداية، ما تمثّله f، ما تمثّله g)
COMPARE_SCENES = (
    (
        START,
        "ارتفاع الماء بالأمتار في نافورة أولى على مسافة أفقية $x$ بالأمتار من فوهتها",
        "مسار الماء في نافورة ثانية",
    ),
    (
        LOSS,
        "الربح اليومي لمطعم في الوكرة بآلاف الريالات حين يكون سعر الوجبة $x$ عشرات من الريالات",
        "ربح مطعم ثانٍ بالوحدات نفسها",
    ),
)


VERTEX_G = re.compile(r"ورأسه \$\((-?\d+),(-?\d+)\)\$")  # رأس g في نص الصيغة وحده، لا في check


def compare_numbers(problem: Problem) -> Numbers:
    a, h, k = vertex_of(problem.check["f"])
    h_g, top_g = (int(n) for n in VERTEX_G.search(problem.stem).groups())
    return {"a": a, "h": h, "k": k, "c": whole(problem.check["f"].subs(x, 0)), "h_g": h_g, "top_g": top_g}


def compare_phrase(found: Numbers, problem: Problem, scene: tuple[str, str, str]) -> Dressing:
    _, what_f, what_g = scene
    return Dressing(
        f"تمثّل الدالة $f(x)={tex(problem.check['f'])}$ {what_f}، وتمثّل الدالة التربيعية $g$ {what_g}، ويفتح "
        f"تمثيلها البياني إلى الأسفل ورأسه $({found['h_g']},{found['top_g']})$. أيّ الدالتين قيمتها العظمى "
        "أكبر؟ وما الفرق بين القيمتين العظميين؟",
        "",
        "القيمة العظمى لكل دالة الإحداثي $y$ لرأس قطعها المكافئ، وهي أكبر قيمة للكمية التي تمثّلها.",
    )


register(
    Context(
        "compare_peaks_in_context",
        G10,
        "1.3",
        "compare_maximum_values",
        {"a": (-3, -1), "h": (1, 3), "k": (3, 12), "h_g": (1, 5), "top_g": (1, 15)},
        compare_numbers,
        COMPARE_SCENES,
        compare_phrase,
        start_fits,
    )
)

# الدرس 2.10: دائرة الخدمة: موقع المرفق ومداه بالكيلومتر، ونصف القطر عدد صحيح وحده (لا جذر في مدى إرسال).
# (موضع المرفق، مداه، المنطقة، اسمه القصير)
SERVICE_SCENES = (
    ("يقع برج اتصالات", "ويصل إرساله إلى كل موقع يبعد عنه", "منطقة تغطية البرج", "البرج"),
    ("تقع محطة إسعاف", "وتخدم كل موقع يبعد عنها", "منطقة خدمة المحطة", "المحطة"),
)


def service_numbers(problem: Problem) -> Numbers:
    (h, k), r2 = problem.check["center"], problem.check["radius2"]
    r = math.isqrt(r2)
    return {"h": h, "k": k, "r": r if r * r == r2 else None}


def service_phrase(found: Numbers, problem: Problem, scene: tuple[str, ...]) -> Dressing:
    where, reach, region, short = scene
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
        SERVICE_SCENES,
        service_phrase,
    )
)

# الدرس 2.10: موقع منزل من منطقة الخدمة: النقطة على الدائرة حدّ المنطقة، وداخلها داخل المنطقة.
HOME_REGIONS = ("منطقة تغطية برج اتصالات", "منطقة خدمة محطة إسعاف")


def home_numbers(problem: Problem) -> Numbers:
    (h, k), (p, q) = problem.check["center"], problem.check["point"]
    return {"h": h, "k": k, "r2": problem.check["radius2"], "p": p, "q": q}


def home_phrase(found: Numbers, problem: Problem, scene: str) -> Dressing:
    p, q = found["p"], found["q"]
    return Dressing(
        f"{MAP} حدود {scene} هي الدائرة {circle(found['h'], found['k'], found['r2'])}، ويقع منزل عند النقطة "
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
        HOME_REGIONS,
        home_phrase,
    )
)
