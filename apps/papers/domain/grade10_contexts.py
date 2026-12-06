"""قوالب السياق القطري لصيغ العاشر (M8.1 وM8.2، قرارا المالك 2026-12-05).

كل قالب أصلي لا يُنقل من كتاب ولا اختبار، ويلبس صيغة مجرّدة قائمة بأعدادها؛ الوحدة في نص السؤال والجواب حرفيًا.
لا يكرر قالبٌ سياقَ صيغة لفظية في درسه (الكرة المقذوفة في 1.2 و1.3 و2.1، وتكلفة التبليط في 1.1، والقاعة في 2.2،
والبطاقة في 2.3، والجسم المقذوف في 2.6، والطابعتان في 2.7، والكرة والمسيّرة في 2.8، والحديقة في 2.10،
والظلال في 3.3، والممر والسور والدعامة على الوتر في 3.4، والشوارع والأسلاك والقنوات في 3.5).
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

# الدرس 2.1: مستوى الماء بالنسبة إلى علامة، وجدول قيم يحصر لحظة وصوله إليها (solution_between_consecutive_integers).
# الماء تحت العلامة عند البدء (f(0)<0) وينخفض ثم يرتفع (رأس القطع بعد البدء)، فللمعادلة حل موجب واحد هو لحظة الوصول،
# وساعات الجدول غير سالبة.
LEVEL_SCENES = (
    "مستوى الماء بالسنتيمترات في خزان مزرعة بالنسبة إلى علامة على جداره بعد $x$ ساعة من السادسة صباحًا",
    "مستوى الماء بالسنتيمترات في حوض مزرعة سمكية بالنسبة إلى علامة على جداره بعد $x$ ساعة من بدء تبديل مائه",
)
VALUES = re.compile(r"فكانت: (.+?)\. بين")


def level_numbers(problem: Problem) -> Numbers:
    f = problem.check["f"]
    _, turn, _ = vertex_of(f)
    return {"turn": turn, "low": int(problem.check["low"]), "start": whole(f.subs(x, 0))}


def level_phrase(found: Numbers, problem: Problem, scene: str) -> Dressing:
    f = tex(problem.check["f"])
    table = VALUES.search(problem.stem).group(1)
    return Dressing(
        f"يُعطى {scene} بالدالة $f(x)={f}$، والقيمة السالبة تعني أن الماء تحت العلامة. أُنشئ جدول قيم للدالة، "
        f"فكانت: {table}. بين أيّ عددين صحيحين متتاليين يقع حل المعادلة ${f}=0$ الذي يمثّل لحظة وصول الماء إلى "
        "العلامة؟",
        "",
        "يصل الماء إلى العلامة حين $f(x)=0$، وتقع هذه اللحظة بين عددين متتاليين في الجدول تتغير بينهما إشارة "
        "$f(x)$ من سالبة إلى موجبة.",
    )


register(
    Context(
        "water_reaches_mark",
        G10,
        "2.1",
        "solution_between_consecutive_integers",
        {"turn": (1, 3), "low": (1, 6), "start": (-13, -1)},
        level_numbers,
        LEVEL_SCENES,
        level_phrase,
    )
)

# الدرس 2.2: قدما قوس أو حافتا قناة ومحور التماثل من الصيغة التحليلية (intercepts_and_axis_from_factored_form). x من
# مرجع خارج القوس أو القناة فالمقطعان غير سالبين، وأعلى القوس أو أعمق القناة 9 أمتار على الأكثر.
# (الاتجاه، ما يمثّله القطع، المرجع، معنى f، ما يمثّله المقطعان، أبعد نقطة عن الأرض)
FEET_SCENES = (
    (
        DOWN,
        "قوس مدخل نفق للمشاة",
        "عمود إنارة على الرصيف",
        "ارتفاع القوس بالأمتار عن سطح الأرض",
        "قدما القوس على الأرض",
        "أعلى نقطة فيه",
    ),
    (
        UP,
        "المقطع العرضي لقناة تصريف مياه الأمطار",
        "علامة على حافة الطريق",
        "ارتفاع جدار القناة وقاعها بالأمتار بالنسبة إلى سطح الطريق، والقيمة السالبة تحته",
        "حافتا القناة عند سطح الطريق",
        "أعمق نقطة فيها",
    ),
)
RULE = re.compile(r"\$f\(x\)=(.+?)\$")


def feet_numbers(problem: Problem) -> Numbers:
    check = problem.check
    a = whole(sp.Poly(check["f"], x).LC())
    p, q = check["roots"]
    return {"a": a, "p": p, "q": q, "depth": abs(a) * (q - p) ** 2 // 4}


def feet_fits(found: Numbers, scene: tuple[str, ...]) -> bool:
    return (found["a"] < 0) == (scene[0] == DOWN)


def feet_phrase(found: Numbers, problem: Problem, scene: tuple[str, ...]) -> Dressing:
    _, what, origin, height, feet, far = scene
    rule = RULE.search(problem.stem).group(1)
    return Dressing(
        f"يمثّل التمثيل البياني للدالة $f(x)={rule}$ {what}، حيث $x$ المسافة الأفقية بالأمتار من {origin}، "
        f"و$f(x)$ {height}. أوجد المقطعين $x$ ومعادلة محور التماثل.",
        "",
        f"المقطعان $x$ {feet} حيث $f(x)=0$، ومحور التماثل المستقيم الرأسي المارّ بمنتصف المسافة بينهما "
        f"وب{far}.",
    )


register(
    Context(
        "feet_and_axis_in_context",
        G10,
        "2.2",
        "intercepts_and_axis_from_factored_form",
        {"a": (-2, 2), "p": (0, 6), "q": (2, 8), "depth": (1, 6)},
        feet_numbers,
        FEET_SCENES,
        feet_phrase,
        feet_fits,
    )
)

# الدرس 2.2: قاعدة مسار كرة مركولة بالصيغة التحليلية من موضعي ركلها وهبوطها ونقطة تمرّ بها فوق رأس لاعب
# (factored_form_from_intercepts_and_point). الموضع من خط منتصف الملعب فيصلح بأي إشارة، والنقطة بين الموضعين فوق الأرض.
KICK_PITCHES = ("ملعب كرة قدم",)


def kick_numbers(problem: Problem) -> Numbers:
    check = problem.check
    a = whole(sp.Poly(check["f"], x).LC())
    p, q = check["roots"]
    s, t = check["point"]
    return {"a": a, "p": p, "q": q, "gap": min(s - p, q - s), "t": t, "top": math.ceil(-a * (q - p) ** 2 / 4)}


def kick_phrase(found: Numbers, problem: Problem, scene: str) -> Dressing:
    p, q = found["p"], found["q"]
    s, t = problem.check["point"]
    given = (
        f"في {scene}، ركل لاعب كرة من الأرض عند $x={p}$ فهبطت إلى الأرض عند $x={q}$، ومرّت فوق لاعب آخر وهي "
        f"عند النقطة $({s},{t})$، حيث $x$ الموضع الأفقي للكرة بعشرات الأمتار بالنسبة إلى خط منتصف الملعب، و$f(x)$ "
        "ارتفاعها بالأمتار."
    )
    what = "قاعدة الدالة التربيعية التي تمثّل مسار الكرة في الصيغة التحليلية"
    return Dressing(
        f"{given} اكتب {what}.",
        f"{given} {choose(what)}",
        "موضعا الركل والهبوط مقطعا $x$ لمسار الكرة لأن ارتفاعها فيهما صفر، والنقطة التي مرّت بها تحقق قاعدته.",
    )


register(
    Context(
        "kicked_ball_rule",
        G10,
        "2.2",
        "factored_form_from_intercepts_and_point",
        {"a": (-3, -1), "p": (-5, 4), "q": (-4, 5), "gap": (1, 9), "t": (2, 20), "top": (2, 20)},
        kick_numbers,
        KICK_PITCHES,
        kick_phrase,
    )
)

# الدرس 2.3: طول ضلع مربع من مساحته في أبسط صورة جذرية (simplify_square_root).
# (الشكل، وحدة المساحة، وحدة الطول)
SQUARE_SCENES = (
    ("ساحة مربعة الشكل في حديقة عامة", "الأمتار المربعة", "بالأمتار"),
    ("بلاطة رخام مربعة الشكل", "السنتيمترات المربعة", "بالسنتيمترات"),
)


def square_numbers(problem: Problem) -> Numbers:
    return {"area": int(problem.check["square"])}


def square_phrase(found: Numbers, problem: Problem, scene: tuple[str, str, str]) -> Dressing:
    what, area, unit = scene
    given = f"{what} مساحتها ${found['area']}$ من {area}."
    asked = f"طول ضلعها {unit} في أبسط صورة جذرية"
    return Dressing(
        f"{given} اكتب {asked}.",
        f"{given} {choose(asked)}",
        "طول ضلع المربع الجذر التربيعي لمساحته.",
    )


register(
    Context(
        "square_side_as_radical",
        G10,
        "2.3",
        "simplify_square_root",
        {"area": (18, 1053)},
        square_numbers,
        SQUARE_SCENES,
        square_phrase,
    )
)

# الدرس 2.5: صيغة الرأس بإكمال المربع وأخفض نقطة (vertex_form_by_completing_the_square): القطع يفتح إلى الأعلى ورأسه
# في الربع الأول. (ما تمثّله الدالة، معنى الإحداثي x للرأس، معنى الإحداثي y)
LOWEST_SCENES = (
    (
        "ارتفاع سطح الأرض بالأمتار عن مستوى سطح البحر في مقطع عرضي لوادٍ، على المسافة الأفقية $x$ بعشرات الأمتار "
        "من علامة على حافته",
        "بُعد أخفض نقطة في الوادي عن العلامة",
        "ارتفاعها عن مستوى سطح البحر",
    ),
    (
        "متوسط تكلفة إنتاج القطعة الواحدة بمئات الريالات في مصنع أثاث حين يُنتج $x$ مئات من القطع يوميًّا",
        "عدد القطع الذي تكون عنده التكلفة أقل ما يمكن",
        "أقل تكلفة للقطعة",
    ),
)


def lowest_numbers(problem: Problem) -> Numbers:
    h, k = problem.check["vertex"]
    return {"h": h, "k": k}


def lowest_phrase(found: Numbers, problem: Problem, scene: tuple[str, str, str]) -> Dressing:
    what, where, value = scene
    given = f"تمثّل الدالة $f(x)={tex(problem.check['f'])}$ {what}."
    asked = "الدالة في صيغة الرأس بإكمال المربع"
    return Dressing(
        f"{given} اكتب {asked}، ثم حدّد رأس القطع المكافئ.",
        f"{given} {choose(asked, 'يعطي', '، مع رأس القطع المكافئ')}",
        f"الإحداثي $x$ لرأس القطع المكافئ {where}، والإحداثي $y$ له {value}.",
    )


register(
    Context(
        "lowest_point_by_completing_square",
        G10,
        "2.5",
        "vertex_form_by_completing_the_square",
        {"h": (1, 6), "k": (1, 9)},
        lowest_numbers,
        LOWEST_SCENES,
        lowest_phrase,
    )
)

# الدرس 2.6: عدد مرات التقاء مسار بسطح الماء من المميز (discriminant_and_number_of_solutions): x من عوّامة فيصلح بأي
# إشارة، ومسار الدلفين يفتح إلى الأسفل ومسار الطائر البحري إلى الأعلى، وكل عدد للحلول له معنى في مشهده.
# (الاتجاه، ما يمثّله القطع، معنى الحلول)
SURFACE_SCENES = (
    (
        DOWN,
        "مسار قفزة دلفين في مياه الخليج",
        "مواضع التقاء مسار الدلفين بسطح الماء: حلّان إن قفز فوقه، وحل واحد إن لامسه، ولا حل إن بقي تحته",
    ),
    (
        UP,
        "مسار طائر بحري ينقضّ نحو الماء لصيد سمكة",
        "مواضع التقاء مسار الطائر بسطح الماء: حلّان إن غاص تحته، وحل واحد إن لامسه، ولا حل إن بقي فوقه",
    ),
)


def surface_numbers(problem: Problem) -> Numbers:
    a, b, c = (whole(n) for n in sp.Poly(problem.check["f"], x).all_coeffs())
    return {"a": a, "b": b, "c": c}


def surface_fits(found: Numbers, scene: tuple[str, ...]) -> bool:
    return (found["a"] < 0) == (scene[0] == DOWN)


def surface_phrase(found: Numbers, problem: Problem, scene: tuple[str, ...]) -> Dressing:
    _, what, meaning = scene
    f = tex(problem.check["f"])
    return Dressing(
        f"يمثّل التمثيل البياني للدالة $f(x)={f}$ {what}، حيث $x$ المسافة الأفقية بالأمتار من عوّامة، و$f(x)$ "
        f"الارتفاع بالأمتار عن سطح الماء. أوجد قيمة المميز للمعادلة ${f}=0$، ثم حدّد عدد حلولها الحقيقية.",
        "",
        f"حلول المعادلة $f(x)=0$ {meaning}.",
    )


register(
    Context(
        "water_surface_crossings",
        G10,
        "2.6",
        "discriminant_and_number_of_solutions",
        {"a": (-9, 9), "b": (-30, 30), "c": (-25, 25)},
        surface_numbers,
        SURFACE_SCENES,
        surface_phrase,
        surface_fits,
    )
)

# الدرس 2.7: تساوي زمنين بمسافتين وسرعتين (rational_equation_as_proportion): الزمن المسافة على السرعة، والحل عدد صحيح
# تكون عنده السرعتان بين 4 و40 كم/س. (المكان، المتسابق، جمعه)
PACE_SCENES = (
    ("في سباق للقوارب الشراعية في خليج الدوحة", "القارب", "القاربين"),
    ("على مسار الدراجات الهوائية في لوسيل", "الدراج", "الدراجين"),
)
PROPORTION = re.compile(r"\$\\dfrac\{(\d+)\}\{([^}]+)\}=\\dfrac\{(\d+)\}\{([^}]+)\}\$")


def pace_numbers(problem: Problem) -> Numbers:
    check = problem.check
    (value,) = check["solutions"]
    value = whole(value)
    first, second = (sp.fraction(side)[1] for side in (check["lhs"], check["rhs"]))
    return {
        "x": value,
        "first": None if value is None else whole(first.subs(x, value)),
        "second": None if value is None else whole(second.subs(x, value)),
    }


def pace_phrase(found: Numbers, problem: Problem, scene: tuple[str, str, str]) -> Dressing:
    where, racer, both = scene
    found_equation = PROPORTION.search(problem.stem)
    equation, (a, first, c, second) = found_equation.group(0), found_equation.groups()
    return Dressing(
        f"{where}، سرعة {racer} الأول ${first}$ كم/س، وسرعة {racer} الثاني ${second}$ كم/س. يقطع "
        f"الأول ${a}$ كم في الزمن نفسه الذي يقطع فيه الثاني ${c}$ كم، فتتحقق المعادلة {equation}. حلّ المعادلة "
        "لإيجاد قيمة $x$.",
        "",
        f"الزمن يساوي المسافة مقسومة على السرعة، فطرفا المعادلة زمنا {both}، وهما متساويان.",
    )


register(
    Context(
        "equal_times_at_two_speeds",
        G10,
        "2.7",
        "rational_equation_as_proportion",
        {"x": (1, 40), "first": (4, 40), "second": (4, 40)},
        pace_numbers,
        PACE_SCENES,
        pace_phrase,
    )
)

# الدرس 2.8: نقطتا تقاطع قوس أو سطح تل مع مستقيم بالتعويض (solve_system_by_substitution): القطع يفتح إلى الأسفل،
# والنقطتان فوق الأرض وإحداثياهما x غير سالبين. (ما يمثّله القطع، ما يمثّله المستقيم، النقطتان)
CROSSING_SCENES = (
    (
        "قوس بوابة احتفالية",
        "حبل زينة مستقيمًا مشدودًا بين نقطتين على القوس",
        "نقطتي تثبيت الحبل على القوس",
    ),
    ("سطح تلّ في مقطع عرضي", "نفقًا مستقيمًا يخترق التل", "نقطتي دخول النفق وخروجه"),
)
SYSTEM = re.compile(r"\$y=(.+?)\$ و\$y=(.+?)\$")


def crossing_numbers(problem: Problem) -> Numbers:
    (x1, y1), (x2, y2) = sorted(problem.check["solutions"])
    lead = sp.Poly(problem.check["equations"][0], x).coeff_monomial(x**2)
    return {"lead": -whole(lead), "x1": x1, "y1": y1, "x2": x2, "y2": y2}


def crossing_phrase(found: Numbers, problem: Problem, scene: tuple[str, str, str]) -> Dressing:
    shape, straight, ends = scene
    line, parabola = SYSTEM.search(problem.stem).groups()
    return Dressing(
        f"يمثّل التمثيل البياني للمعادلة $y={parabola}$ {shape}، ويمثّل التمثيل البياني للمعادلة $y={line}$ "
        f"{straight}، حيث $x$ المسافة الأفقية بالأمتار من علامة على الأرض، و$y$ الارتفاع بالأمتار عن سطح الأرض. "
        f"حلّ النظام المكوّن من المعادلتين بطريقة التعويض لإيجاد {ends}.",
        "",
        "النقطتان المطلوبتان نقطتا تقاطع التمثيلين البيانيين، فإحداثيا كل منهما يحققان المعادلتين معًا.",
    )


register(
    Context(
        "rope_or_tunnel_crossing",
        G10,
        "2.8",
        "solve_system_by_substitution",
        {"lead": (-3, -1), "x1": (0, 5), "y1": (1, 26), "x2": (0, 5), "y2": (1, 26)},
        crossing_numbers,
        CROSSING_SCENES,
        crossing_phrase,
    )
)

# الدرس 2.9: حل متباينة تربيعية من مقطعيها بمعنى السياق (quadratic_inequality_from_x_intercepts): الحل بين المقطعين
# دائمًا وأصغرهما موجب. ربح الكشك يفتح إلى الأسفل والمطلوب حيث يزيد على الصفر أو يساويه، وارتفاع الطائر عن الماء يفتح
# إلى الأعلى والمطلوب حيث يقل عن الصفر أو يساويه. (الاتجاه، ما تمثّله الدالة، معنى المقطعين والإشارة)
INTERVAL_SCENES = (
    (
        DOWN,
        "الربح اليومي لكشك عصير في سوق الوكرة بمئات الريالات حين يكون سعر الكوب $x$ ريالات",
        "قيم $f(x)$ الموجبة ربح والسالبة خسارة، والمقطعان سعرا التعادل حيث الربح صفر",
    ),
    (
        UP,
        "ارتفاع طائر بحري بالأمتار عن سطح الماء بعد $x$ ثانية من بدء انقضاضه نحو الماء",
        "قيم $f(x)$ السالبة تعني أن الطائر تحت سطح الماء، والمقطعان لحظتا دخوله الماء وخروجه منه",
    ),
)
INEQUALITY = re.compile(r"المتباينة (\$.+?\$)")
OPENINGS = {DOWN: "الأسفل", UP: "الأعلى"}


def interval_numbers(problem: Problem) -> Numbers:
    ((f, op),) = problem.check["conditions"]
    lead = whole(sp.Poly(f, x).LC())
    r1, r2 = sorted(whole(r) for r in sp.solve(f, x))
    return {"lead": lead, "r1": r1, "r2": r2, "above": int(op in (">", ">="))}


def interval_fits(found: Numbers, scene: tuple[str, ...]) -> bool:
    down = scene[0] == DOWN
    return (found["lead"] < 0) == down and bool(found["above"]) == down


def interval_phrase(found: Numbers, problem: Problem, scene: tuple[str, ...]) -> Dressing:
    direction, what, meaning = scene
    rule = RULE.search(problem.stem).group(1)
    inequality = INEQUALITY.search(problem.stem).group(1)
    return Dressing(
        f"تمثّل الدالة $f(x)={rule}$ {what}. يقطع تمثيلها البياني المحور $x$ عند $x={found['r1']}$ "
        f"و$x={found['r2']}$، ويفتح القطع المكافئ إلى {OPENINGS[direction]}. ما حل المتباينة {inequality}؟",
        "",
        f"{meaning}.",
    )


register(
    Context(
        "interval_in_context",
        G10,
        "2.9",
        "quadratic_inequality_from_x_intercepts",
        {"lead": (-2, 2), "r1": (1, 6), "r2": (2, 7), "above": (0, 1)},
        interval_numbers,
        INTERVAL_SCENES,
        interval_phrase,
        interval_fits,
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

# الدرس 2.10: مركز دائرة رشاش أو بقعة ضوء ونصف قطرها من معادلتها (center_and_radius_from_circle_equation)، ونصف القطر
# عدد صحيح. (الحدود، المركز، نصف القطر)
REACH_SCENES = (
    (
        "على مخطط إحداثي لمزرعة وحدته متر واحد، حدود المنطقة التي يرويها رشاش ماء دوّار هي",
        "موقع الرشاش",
        "أبعد مسافة يصل إليها الماء",
    ),
    (
        "على مخطط إحداثي لساحة وحدته متر واحد، حدود بقعة الضوء التي يلقيها مصباح على أرض الساحة هي",
        "النقطة التي تقع تحت المصباح مباشرة",
        "بُعد حافة البقعة عن مركزها",
    ),
)
CIRCLE = re.compile(r"الدائرة (\$[^$]+\$)")


def reach_numbers(problem: Problem) -> Numbers:
    (h, k), r2 = problem.check["center"], problem.check["radius2"]
    r = math.isqrt(r2)
    return {"h": h, "k": k, "r": r if r * r == r2 else None}


def reach_phrase(found: Numbers, problem: Problem, scene: tuple[str, str, str]) -> Dressing:
    bounded, centre, radius_meaning = scene
    return Dressing(
        f"{bounded} الدائرة {CIRCLE.search(problem.stem).group(1)}. أوجد مركز الدائرة وطول نصف قطرها.",
        "",
        f"مركز الدائرة {centre}، وطول نصف قطرها {radius_meaning}.",
    )


register(
    Context(
        "reach_center_and_radius",
        G10,
        "2.10",
        "center_and_radius_from_circle_equation",
        {"h": (-7, 7), "k": (-7, 7), "r": (2, 9)},
        reach_numbers,
        REACH_SCENES,
        reach_phrase,
    )
)

# الدرس 2.10: معادلة الحافة الخارجية لدوّار مروري من مركزه ونقطة عليها (circle_equation_from_center_and_point). وحدة
# المخطط عشرة أمتار، فنصف القطر بين نحو 14 و85 مترًا.
ROUNDABOUT_MAPS = ("على مخطط إحداثي لحيّ في الدوحة وحدته عشرة أمتار",)


def roundabout_numbers(problem: Problem) -> Numbers:
    (h, k), ((p, q),) = problem.check["center"], problem.check["points"]
    return {"h": h, "k": k, "p": p, "q": q, "r2": problem.check["radius2"]}


def roundabout_phrase(found: Numbers, problem: Problem, scene: str) -> Dressing:
    h, k, p, q = found["h"], found["k"], found["p"], found["q"]
    setting = (
        f"{scene}، يقع مركز دوّار مروري عند النقطة $({h},{k})$، وتمرّ حافته "
        f"الخارجية بإشارة مرور عند النقطة $({p},{q})$."
    )
    what = "معادلة الدائرة التي تمثّل الحافة الخارجية للدوّار"
    return Dressing(
        f"{setting} اكتب {what}.",
        f"{setting} {choose(what)}",
        "الحافة الخارجية للدوّار دائرة مركزها مركزه، وطول نصف قطرها المسافة بينه وبين الإشارة الواقعة عليها.",
    )


register(
    Context(
        "roundabout_edge",
        G10,
        "2.10",
        "circle_equation_from_center_and_point",
        {"h": (-6, 6), "k": (-6, 6), "p": (-12, 12), "q": (-12, 12), "r2": (2, 72)},
        roundabout_numbers,
        ROUNDABOUT_MAPS,
        roundabout_phrase,
    )
)

# الوحدة 3 (الدفعة 3): أطوال بالسنتيمتر كما في جواب الصيغة، فالمشاهد أشياء بحجم اليد أو الأثاث. أسماء الرؤوس من نص
# الصيغة نفسه لأن خطوات الحل تسمّيها، وكلها داخل المعادلات فلا تختلف الصياغة باختلافها.
GIVEN = re.compile(r"إذا كان (.+?)، فما طول (\$[^$]+\$)؟")
TRIANGLE = re.compile(r"المثلث \$(\w)(\w)(\w)\$")


def given_and_asked(problem: Problem) -> tuple[str, str]:
    """(المعطيات كما كتبتها الصيغة بأطوالها ووحدتها، القطعة المطلوبة) من نص الصيغة."""
    facts, asked = GIVEN.search(problem.stem).groups()
    return facts, asked


# الدرس 3.3: ضلع في نسخة مكبّرة من شعار مثلث (missing_side_in_similar_triangles): معامل التشابه أكبر من 1 دائمًا، فالمثلث
# الثاني هو المكبَّر. (الشكل الأصلي وموضعه، النسخة المكبّرة وموضعها)
LOGO_SCENES = (("في دفتره شعارًا لنادي العلوم", "على لوحة الإعلانات في الفصل نسخة مكبّرة منه"),)
SIMILAR = re.compile(r"\$\\triangle (\w+)\\sim\\triangle (\w+)\$")


def logo_numbers(problem: Problem) -> Numbers:
    (p, q), (big_p, big_q) = problem.check["first"], problem.check["second"]
    return {"p": p, "q": q, "P": whole(big_p), "Q": whole(big_q)}


def logo_phrase(found: Numbers, problem: Problem, scene: tuple[str, str]) -> Dressing:
    small, big = scene
    first, second = SIMILAR.search(problem.stem).groups()
    (a1, b1, c1), (a2, b2, c2) = first, second
    return Dressing(
        f"رسم طالب {small} على شكل المثلث ${first}$، ثم رسم {big} على شكل المثلث ${second}$، حيث "
        f"$\\triangle {first}\\sim\\triangle {second}$. إذا كان ${a1}{b1}={found['p']}$ سم و${b1}{c1}={found['q']}$ سم "
        f"في الشعار، و${a2}{b2}={found['P']}$ سم في النسخة المكبّرة، فما طول ${b2}{c2}$؟",
        "",
        "الشعار ونسخته المكبّرة مثلثان متشابهان، فأضلاعهما المتناظرة متناسبة، ومعامل التكبير معامل التشابه.",
    )


register(
    Context(
        "enlarged_logo_side",
        G10,
        "3.3",
        "missing_side_in_similar_triangles",
        {"p": (4, 14), "q": (4, 14), "P": (6, 56), "Q": (6, 56)},
        logo_numbers,
        LOGO_SCENES,
        logo_phrase,
    )
)

# الدرس 3.3: شريط يحيط بمثلث مكبّر (perimeter_of_similar_triangle): المثلث الثاني أكبر دائمًا، والجواب محيطه وهو طول
# الشريط. (من يقصّ، ولأي غرض، وما يُلصق على الحافة)
TRIM_SCENES = (("معلمة الفنون", "لزينة اليوم الوطني", "شريطًا ذهبيًا"),)
SIMILAR_TO = re.compile(r"المثلث \$(\w+)\$ أطوال أضلاعه .+ يشابه المثلث \$(\w+)\$")


def trim_numbers(problem: Problem) -> Numbers:
    base, scaled = problem.check["first"], problem.check["second"]
    perimeter, big_perimeter = problem.check["perimeter"]
    return {"s": max(base), "S": whole(max(scaled)), "p": perimeter, "P": whole(big_perimeter)}


def trim_phrase(found: Numbers, problem: Problem, scene: tuple[str, str, str]) -> Dressing:
    who, why, trim = scene
    first, second = SIMILAR_TO.search(problem.stem).groups()
    sides, scaled = problem.check["first"], problem.check["second"]
    return Dressing(
        f"قصّت {who} من الورق الملوّن مثلثًا ${first}$ أطوال أضلاعه ${sides[0]}$ سم و${sides[1]}$ سم و${sides[2]}$ سم، "
        f"وتريد أن تقصّ {why} مثلثًا أكبر ${second}$ يشابهه، ضلعه ${second[:2]}$ يناظر ${first[:2]}$ وطوله "
        f"${tex(scaled[0])}$ سم، ثم تلصق على حافته {trim} يحيط به مرة واحدة. ما طول الشريط اللازم؟",
        "",
        "طول الشريط اللازم محيط المثلث الأكبر، وهو يشابه المثلث الأول.",
    )


register(
    Context(
        "trim_around_enlarged_triangle",
        G10,
        "3.3",
        "perimeter_of_similar_triangle",
        {"s": (5, 22), "S": (10, 55), "p": (12, 54), "P": (24, 135)},
        trim_numbers,
        TRIM_SCENES,
        trim_phrase,
    )
)

# الدرس 3.4: حافة لوح قُصّ على العمود من رأس الزاوية القائمة (leg_from_projection): الساق المطلوبة تجاور القطعة المعطاة
# على الوتر، وخط القصّ ليس دعامة تُنشأ كالممر في الصيغة اللفظية. (ما يُقصّ، ومن يقصّه)
RIGHT = re.compile(r"في المثلث \$(\w)(\w)(\w)\$ القائم الزاوية في \$\w\$ رُسم العمود \$\w(\w)\$")
BOARD_SCENES = (("لوحًا خشبيًا", "نجّار"),)


def right_names(problem: Problem) -> tuple[str, str, str, str]:
    a, b, c, d = RIGHT.search(problem.stem).groups()
    return a, b, c, d


def board_numbers(problem: Problem) -> Numbers:
    (part,) = (value for name, value in problem.check["given"].items() if name != "AB")
    return {"part": part, "hyp": problem.check["given"]["AB"], "leg": problem.check["value"]}


def board_phrase(found: Numbers, problem: Problem, scene: tuple[str, str]) -> Dressing:
    what, who = scene
    a, b, c, d = right_names(problem)
    facts, asked = given_and_asked(problem)
    return Dressing(
        f"قصّ {who} {what} على شكل مثلث قائم الزاوية ${a}{b}{c}$ زاويته القائمة عند ${c}$، بخط مستقيم ${c}{d}$ من "
        f"${c}$ عموديًا على الحافة الأطول ${a}{b}$، فانقسم إلى قطعتين. إذا كان {facts}، فما طول الحافة {asked}؟",
        "",
        "خط القصّ هو العمود من رأس الزاوية القائمة على الوتر، والحافة المطلوبة ساق في المثلث القائم.",
    )


register(
    Context(
        "edge_of_cut_board",
        G10,
        "3.4",
        "leg_from_projection",
        {"part": (9, 64), "hyp": (25, 100), "leg": (15, 80)},
        board_numbers,
        BOARD_SCENES,
        board_phrase,
    )
)

# الدرس 3.4: قطعة على الوتر من تشابه قطعتي ورق مقوّى قُصّ على العمود (segment_from_similar_right_triangles): القطعتان
# مثلثان قائمان متشابهان، والساقان حتى 40 سم كلوح يقصّه طالب. (ما يُقصّ، ومن يقصّه)
CARD_SCENES = (("قطعة من الورق المقوّى", "طالب"),)
SIMILAR_PIECES = re.compile(
    r"إذا كان (.+?)، فاستعمل تشابه المثلثين (\$\w+\$) و(\$\w+\$) لإيجاد طول (\$\w+\$)\."
)


def card_numbers(problem: Problem) -> Numbers:
    given = problem.check["given"]
    return {"ac": given["AC"], "bc": given["BC"], "cd": given["CD"], "part": problem.check["value"]}


def card_phrase(found: Numbers, problem: Problem, scene: tuple[str, str]) -> Dressing:
    what, who = scene
    a, b, c, d = right_names(problem)
    facts, one, two, asked = SIMILAR_PIECES.search(problem.stem).groups()
    return Dressing(
        f"قصّ {who} {what} على شكل مثلث قائم الزاوية ${a}{b}{c}$ زاويته القائمة عند ${c}$، بخط مستقيم ${c}{d}$ من "
        f"${c}$ عموديًا على الوتر ${a}{b}$، فحصل على قطعتين مثلثتين {one} و{two}. إذا كان {facts}، فاستعمل تشابه "
        f"القطعتين لإيجاد طول {asked}.",
        "",
        "كل قطعة مثلث قائم الزاوية عند نقطة القصّ على الوتر، والقطعتان متشابهتان، فأضلاعهما المتناظرة متناسبة.",
    )


register(
    Context(
        "cardboard_cut_segment",
        G10,
        "3.4",
        "segment_from_similar_right_triangles",
        {"ac": (15, 40), "bc": (15, 40), "cd": (12, 24), "part": (9, 32)},
        card_numbers,
        CARD_SCENES,
        card_phrase,
    )
)

# الدرس 3.4: أقصر مسافة من ركن رف الزاوية إلى حافته الأمامية (altitude_from_two_legs): العمود مسافة تُقاس لا دعامة
# تُنشأ كالممر في الصيغة اللفظية، والساقان حتى 60 سم كرف حقيقي. (ما على شكل المثلث، وأين زاويته القائمة)
SHELF_SCENES = (("رف زاوية", "في ركن الغرفة"),)


def shelf_numbers(problem: Problem) -> Numbers:
    first, second = problem.check["legs"]
    return {"first": first, "second": second, "cd": problem.check["value"]}


def shelf_phrase(found: Numbers, problem: Problem, scene: tuple[str, str]) -> Dressing:
    what, where = scene
    a, b, c, d = right_names(problem)
    facts, asked = given_and_asked(problem)
    return Dressing(
        f"{what} على شكل مثلث قائم الزاوية ${a}{b}{c}$، زاويته القائمة ${c}$ {where}، وحافتاه ${a}{c}$ و${b}{c}$ "
        f"ملاصقتان للجدارين، وحافته الأمامية ${a}{b}$، والنقطة ${d}$ على الحافة الأمامية حيث ${c}{d}\\perp {a}{b}$. "
        f"إذا كان {facts}، فما أقصر مسافة {asked} من ركن الرف إلى حافته الأمامية؟",
        "",
        "أقصر مسافة من ركن الرف إلى حافته الأمامية طول العمود من رأس الزاوية القائمة على الوتر.",
    )


register(
    Context(
        "corner_shelf_distance",
        G10,
        "3.4",
        "altitude_from_two_legs",
        {"first": (15, 60), "second": (15, 60), "cd": (12, 36)},
        shelf_numbers,
        SHELF_SCENES,
        shelf_phrase,
    )
)

# الدرس 3.5: شريط على راية مثلثة يوازي إحدى حوافها (segment_from_parallel_line): القطع حتى 21 سم كراية زينة.
# (ما على شكل المثلث، ومناسبته، وما يوازي الحافة)
PARALLEL_SIDE = re.compile(r"\$(\w)(\w)\$ توازي")
PENNANT_SCENES = (("راية زينة مثلثة", "لاحتفالات اليوم الوطني", "شريط مستقيم"),)


def parallel_numbers(problem: Problem) -> Numbers:
    values = problem.check["values"]
    return {"ad": values["AD"], "db": values["DB"], "ae": values["AE"], "ec": values["EC"]}


def pennant_phrase(found: Numbers, problem: Problem, scene: tuple[str, str, str]) -> Dressing:
    what, when, stripe = scene
    a, b, c = TRIANGLE.search(problem.stem).groups()
    d, e = PARALLEL_SIDE.search(problem.stem).groups()
    facts, asked = given_and_asked(problem)
    return Dressing(
        f"{what} ${a}{b}{c}$ {when}، خِيط عليها {stripe} ${d}{e}$ يوازي حافتها ${b}{c}$، حيث ${d}$ على الحافة "
        f"${a}{b}$ و${e}$ على الحافة ${a}{c}$. إذا كان {facts}، فما طول {asked}؟",
        "",
        "الشريط يوازي إحدى حواف الراية، فهو يقسم الحافتين الأخريين إلى أجزاء متناسبة.",
    )


register(
    Context(
        "pennant_stripe",
        G10,
        "3.5",
        "segment_from_parallel_line",
        {"ad": (2, 21), "db": (2, 21), "ae": (2, 21), "ec": (2, 21)},
        parallel_numbers,
        PENNANT_SCENES,
        pennant_phrase,
    )
)

# الدرس 3.5: قطعة زجاج مثلثة قُصّت بخط يوازي إحدى حوافها (parallel_line_with_whole_side): المعطى حافة كاملة، والقطع
# حتى 18 سم. (ما يُقصّ، ومن يقصّه)
GLASS_SCENES = (("قطعة زجاج ملوّن مثلثة", "زجّاج"),)


def glass_phrase(found: Numbers, problem: Problem, scene: tuple[str, str]) -> Dressing:
    what, who = scene
    a, b, c = TRIANGLE.search(problem.stem).groups()
    d, e = PARALLEL_SIDE.search(problem.stem).groups()
    facts, asked = given_and_asked(problem)
    return Dressing(
        f"{what} ${a}{b}{c}$ قصّها {who} بخط مستقيم ${d}{e}$ يوازي الحافة ${b}{c}$، حيث ${d}$ على الحافة ${a}{b}$ "
        f"و${e}$ على الحافة ${a}{c}$. إذا كان {facts}، فما طول {asked}؟",
        "",
        "خط القصّ يوازي إحدى حواف القطعة، فهو يقسم الحافتين الأخريين إلى أجزاء متناسبة.",
    )


register(
    Context(
        "glass_cut_parallel",
        G10,
        "3.5",
        "parallel_line_with_whole_side",
        {"ad": (2, 18), "db": (2, 18), "ae": (2, 18), "ec": (2, 18)},
        parallel_numbers,
        GLASS_SCENES,
        glass_phrase,
    )
)

# الدرس 3.5: عارضة حامل لوحات تصل منتصفي ساقيه (midsegment_length): المسافة بين القدمين من 20 إلى 50 سم كحامل يوضع
# على الطاولة. (ما على شكل المثلث، وأين يقف)
MIDPOINT = re.compile(r"النقطة \$(\w)\$ منتصف")
EASEL_SCENES = (("حامل لوحات صغير", "سطح الطاولة"),)


def easel_numbers(problem: Problem) -> Numbers:
    return {"base": problem.check["base"], "mid": problem.check["mid"]}


def easel_phrase(found: Numbers, problem: Problem, scene: tuple[str, str]) -> Dressing:
    what, where = scene
    a, b, c = TRIANGLE.search(problem.stem).groups()
    d, e = MIDPOINT.findall(problem.stem)
    facts, asked = given_and_asked(problem)
    return Dressing(
        f"ل{what} ساقان ${a}{b}$ و${a}{c}$ تلتقيان في أعلاه عند ${a}$، وتستندان إلى {where} عند ${b}$ و${c}$، وتصل "
        f"بينهما عارضة ${d}{e}$ مثبّتة في منتصفي الساقين. إذا كان {facts}، فما طول {asked}؟",
        "",
        "العارضة تصل بين منتصفي ساقي الحامل، والمسافة بين قدميه الضلع الثالث في المثلث.",
    )


register(
    Context(
        "easel_crossbar",
        G10,
        "3.5",
        "midsegment_length",
        {"base": (20, 50), "mid": (10, 25)},
        easel_numbers,
        EASEL_SCENES,
        easel_phrase,
    )
)

# الدرس 3.5: شريط زينة رؤوسه منتصفات حواف قطعة قماش مثلثة (medial_triangle_perimeter): الجواب محيط مثلث المنتصفات
# وهو طول الشريط. (ما على شكل المثلث، ومادته)
MIDPOINTS = re.compile(r"النقاط \$(\w)\$ و\$(\w)\$ و\$(\w)\$")
SADU_SCENES = (("قطعة قماش مثلثة", "من نسيج السدو"),)


def sadu_numbers(problem: Problem) -> Numbers:
    ab, bc, ca = problem.check["sides"]
    return {"ab": ab, "bc": bc, "ca": ca}


def sadu_phrase(found: Numbers, problem: Problem, scene: tuple[str, str]) -> Dressing:
    what, material = scene
    a, b, c = TRIANGLE.search(problem.stem).groups()
    d, e, f = MIDPOINTS.search(problem.stem).groups()
    return Dressing(
        f"{what} ${a}{b}{c}$ {material}، أطوال حوافها ${a}{b}={found['ab']}$ سم و${b}{c}={found['bc']}$ سم و${c}{a}={found['ca']}$ "
        f"سم. خِيط عليها شريط زينة على شكل المثلث ${d}{e}{f}$ الذي رؤوسه ${d}$ و${e}$ و${f}$ منتصفات الحواف ${a}{b}$ "
        f"و${b}{c}$ و${c}{a}$ على الترتيب. ما طول شريط الزينة؟",
        "",
        "طول شريط الزينة محيط المثلث الذي رؤوسه منتصفات حواف القطعة.",
    )


register(
    Context(
        "sadu_ribbon_triangle",
        G10,
        "3.5",
        "medial_triangle_perimeter",
        {"ab": (6, 28), "bc": (6, 28), "ca": (6, 28)},
        sadu_numbers,
        SADU_SCENES,
        sadu_phrase,
    )
)
