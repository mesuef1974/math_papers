"""قوالب السياق (M8.1 وM8.2): القالب يأخذ أعداد الصيغة ولا يغيّر جوابها، ويثبته فحص عددي مستقل لكل قالب.

الفحص المستقل يقرأ الأعداد من نص السؤال بسياقه (لا من check) ويحسب منها الجواب، ويتحقق من شرط مشهده (معنى الأعداد في
سياقه)، فقالب يكتب عددًا غير عدد المسألة أو يضع مشهدًا في غير موضعه يفشل هنا ولو بقي check صحيحًا. والمساواة الحرفية
تثبت أن القالب لم يمسّ الجواب ولا البدائل ولا المستوى ولا الحل. وبصمة الصياغة تربط اعتماد المالك بما رآه.
"""

import random
import re
from dataclasses import replace

import pytest
import sympy as sp
from sympy.parsing.sympy_parser import (
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from apps.curriculum.courses import GRADE10_SLUG
from apps.knowledge.domain.contract import read_source
from apps.papers.domain.context_approvals import APPROVALS
from apps.papers.domain.contexts import (
    CONTEXTS,
    KINDS,
    Context,
    dress,
    generate_in,
    is_approved,
    scene_texts,
    within,
    wording_digest,
)
from apps.papers.domain.generators import REGISTRY, out_of_scope, tex, x, y
from apps.papers.domain.grade10_contexts import COMPARE_SCENES, LOSS, PEAK_SCENES, TURN_SCENES
from apps.papers.domain.grade10_problems import COUNT_PHRASES, lengths, vertex_form, vertex_text
from apps.papers.tests.test_mcq_wording import constructive

SEEDS = range(400)
MIN_ACCEPTED = 10  # أضيق القوالب يقبل نحو مسألة من اثنتين وعشرين، فيقبل نحو 18 من 400 بذرة
SCENE_SEEDS = range(200)  # أضيق المشاهد يقبل نحو مسألة من ثلاث وأربعين، فيقبل نحو 4 من 200
APPROVED_TARGET = 30  # M8.2 في docs/innovation_plan.yaml
RULES = (*standard_transformations, implicit_multiplication_application)
CONTEXT_PARAMS = [pytest.param(context, id=name) for name, context in sorted(CONTEXTS.items())]
SCENE_PARAMS = [
    pytest.param(context, scene, id=f"{name}-{scene}")
    for name, context in sorted(CONTEXTS.items())
    for scene in range(len(context.scenes))
]


def expression(text: str) -> sp.Expr:
    """عبارة في x وy من نصها في LaTeX: القوى بأقواس أو بدونها والضرب ضمنيّ."""
    text = text.replace("^{", "**(").replace("}", ")").replace("^", "**")
    return parse_expr(text, local_dict={"x": x, "y": y}, transformations=RULES)


def equation(text: str) -> sp.Expr:
    """طرفا معادلة «$أيسر=أيمن$» عبارةً واحدة تساوي صفرًا."""
    left, right = text.strip("$").split("=")
    return sp.expand(expression(left) - expression(right))


def numbers_in(pattern: str, text: str) -> tuple[int, ...]:
    found = re.search(pattern, text)
    assert found, (pattern, text)
    return tuple(int(n) for n in found.groups())


def function_in(stem: str) -> sp.Expr:
    return expression(re.search(r"\$f\(x\)=(.+?)\$", stem).group(1))


def equation_in(stem: str) -> sp.Expr:
    """الطرف الأيسر لمعادلة «المعادلة $…=0$» أو «للمعادلة $…=0$» في النص."""
    return expression(re.search(r"لمعادلة \$(.+?)=0\$", stem).group(1))


def turning_point(f: sp.Expr) -> tuple[sp.Expr, sp.Expr, sp.Expr]:
    """(a، الإحداثي x للرأس، الإحداثي y للرأس) من القاعدة نفسها لا من صيغتها."""
    (at,) = sp.solve(sp.diff(f, x), x)
    return sp.Poly(f, x).LC(), at, f.subs(x, at)


def scene_of(scenes, stem: str):
    (found,) = [scene for scene in scenes if scene[1] in stem]
    return found


def kept(problem) -> tuple:
    """ما لا يمسّه القالب: الجواب والبدائل وأنواع أخطائها والمستوى والفحص والصيغة والنوعان والرسم."""
    return (
        problem.answer,
        problem.wrong,
        problem.wrong_kinds,
        problem.level,
        problem.check,
        problem.variant,
        problem.mcq_ok,
        problem.essay_ok,
        problem.graph,
    )


def base_variant(context: Context):
    return next(fn for fn in REGISTRY[(context.course, context.lesson)] if fn.__name__ == context.variant)


def read_arch(problem):
    """القوس تحت رأسه: النقطة من النص تعطي a = q/p² وهو الجواب."""
    p, q = numbers_in(r"بالنقطة \$\((-?\d+),(-?\d+)\)\$", problem.stem)
    assert q < 0
    assert problem.answer == f"${tex(sp.Rational(q, p * p))}$"


def read_span(problem):
    """الجدول من النص يعطي a وقيمة الدالة المطلوبة، والكابل يفتح إلى الأعلى والقوس إلى الأسفل."""
    xs_text, values_text = re.search(r"x & (.+?) \\\\ \\hline f\(x\) & (.+?) \\end", problem.stem).groups()
    xs, values = ([int(n) for n in row.split(" & ")] for row in (xs_text, values_text))
    a = sp.Rational(values[-1], xs[-1] ** 2)
    assert all(a * v * v == value for v, value in zip(xs, values, strict=True))
    (at,) = numbers_in(r"أوجد \$f\((-?\d+)\)\$", problem.stem)
    assert problem.answer == f"$a={tex(a)}$، و$f({at})={tex(a * at * at)}$"
    assert ("الكابل" in problem.stem) == (a > 0)


def read_jet(problem):
    """مسار الماء من فوهة فوق الأرض: المقطع y قيمة الدالة عند الصفر، ونظيره عند ضعف محور التماثل."""
    a, h, _ = turning_point(function_in(problem.stem))
    c = function_in(problem.stem).subs(x, 0)
    assert a < 0 and h > 0 and c >= 0
    assert problem.answer == f"المقطع $y$ هو $(0,{c})$، ونظيره حول محور التماثل $({2 * h},{c})$"


def read_peaked(problem):
    """رأس قوس الجسر أو مسار المسيّرة أعلى نقطة، والمسيّرة تقلع من منصتها فقيمة الدالة عند الصفر غير سالبة."""
    f = function_in(problem.stem)
    a, h, k = turning_point(f)
    assert a < 0 and h > 0 and k > 0
    assert problem.answer == vertex_text(h, k)
    assert "مسيّرة" not in problem.stem or f.subs(x, 0) >= 0


def read_rule(problem):
    """الرأس والنقطة من النص يعطيان a، والماء يفتح إلى الأسفل والكابل إلى الأعلى."""
    h, k = numbers_in(r"عند النقطة \$\((-?\d+),(-?\d+)\)\$", problem.stem)
    p, q = numbers_in(r"بالنقطة \$\((-?\d+),(-?\d+)\)\$", problem.stem)
    a = sp.Rational(q - k, (p - h) ** 2)
    assert problem.answer == f"$f(x)={vertex_form(a, h, k)}$"
    assert ("الماء" in problem.stem) == (a < 0) and k > 0 and p >= 0 and q >= 0


def read_peak(problem):
    """الدالة من النص: رأسها عند x موجب وقيمته العظمى موجبة هي الجواب، وقيمتها عند الصفر بمعنى مشهدها."""
    f = function_in(problem.stem)
    a, at, value = turning_point(f)
    assert a < 0 and at > 0 and value > 0
    assert problem.answer == f"قيمة عظمى تساوي ${value}$"
    assert (f.subs(x, 0) < 0) == (scene_of(PEAK_SCENES, problem.stem)[0] == LOSS)


def read_turn(problem):
    """محور التماثل والرأس من القاعدة، والربح عند السعر صفر خسارة والركاب في السادسة غير سالب."""
    f = function_in(problem.stem)
    a, h, k = turning_point(f)
    assert a < 0 and h > 0 and k > 0
    assert problem.answer == f"محور التماثل $x={h}$، والرأس $({h},{k})$"
    assert (f.subs(x, 0) < 0) == (scene_of(TURN_SCENES, problem.stem)[0] == LOSS)


def read_compare(problem):
    """القيمة العظمى للدالة f من قاعدتها، وللدالة g من رأسها في النص؛ الجواب الأكبر والفرق."""
    f = function_in(problem.stem)
    a, h, top_f = turning_point(f)
    h_g, top_g = numbers_in(r"ورأسه \$\((-?\d+),(-?\d+)\)\$", problem.stem)
    assert a < 0 and h > 0 and h_g > 0
    larger = "f" if top_f > top_g else "g"
    assert problem.answer == f"الدالة ${larger}$، والفرق ${abs(top_f - top_g)}$"
    assert (f.subs(x, 0) < 0) == (scene_of(COMPARE_SCENES, problem.stem)[0] == LOSS)


def read_service_circle(problem):
    """المركز ونصف القطر بالكيلومتر من النص يعطيان معادلة الجواب، والنص الموضوعي بالمعطيات نفسها."""
    h, k = numbers_in(r"عند النقطة \$\((-?\d+),(-?\d+)\)\$", problem.stem)
    (r,) = numbers_in(r"\$(\d+)\$ كم", problem.stem)
    assert sp.expand(equation(problem.answer) - ((x - h) ** 2 + (y - k) ** 2 - r**2)) == 0
    setting = problem.stem.split(" اكتب ")[0]
    assert problem.stem_for("mcq").startswith(setting)


def read_home_position(problem):
    """موقع المنزل من الدائرة المكتوبة في النص: إشارة طرفها الأيسر ناقص الأيمن عند المنزل هي الجواب."""
    circle_text = re.search(r"الدائرة (\$[^$]+\$)", problem.stem).group(1)
    p, q = numbers_in(r"منزل عند النقطة \$\((-?\d+),(-?\d+)\)\$", problem.stem)
    value = equation(circle_text).subs({x: p, y: q})
    want = "تقع على الدائرة" if value == 0 else ("تقع داخل الدائرة" if value < 0 else "تقع خارج الدائرة")
    assert problem.answer == want


def read_water_level(problem):
    """الجدول من النص يطابق الدالة، والماء تحت العلامة عند البدء ثم ينخفض ثم يرتفع، والجواب يحصر الحل الموجب الوحيد."""
    f = function_in(problem.stem)
    assert sp.expand(equation_in(problem.stem) - f) == 0
    for at, value in re.findall(r"\$f\((-?\d+)\)=(-?\d+)\$", problem.stem):
        assert f.subs(x, int(at)) == int(value) and int(at) >= 0
    _, turn, _ = turning_point(f)
    assert f.subs(x, 0) < 0 and turn > 0
    (positive,) = [r for r in sp.solve(f, x) if r > 0]
    low = int(sp.floor(positive))
    assert problem.answer == f"بين ${low}$ و${low + 1}$"


def read_feet(problem):
    """المقطعان ومحور التماثل من القاعدة في النص، والقوس يفتح إلى الأسفل والقناة إلى الأعلى، وعمقهما 6 أمتار على الأكثر."""
    f = function_in(problem.stem)
    p, q = sorted(sp.solve(f, x))
    axis = (p + q) / 2
    assert problem.answer == f"المقطعان $x$ هما ${p}$ و${q}$، ومحور التماثل $x={axis}$"
    assert p >= 0 and 0 < abs(f.subs(x, axis)) <= 6
    assert ("قوس" in problem.stem) == (sp.Poly(f, x).LC() < 0)


def read_kick(problem):
    """موضعا الركل والهبوط والنقطة من النص تعطي a، والكرة فوق الأرض بين الموضعين؛ قاعدة الجواب نفسها."""
    p, q = numbers_in(r"من الأرض عند \$x=(-?\d+)\$ فهبطت إلى الأرض عند \$x=(-?\d+)\$", problem.stem)
    s, t = numbers_in(r"عند النقطة \$\((-?\d+),(-?\d+)\)\$", problem.stem)
    a = sp.Rational(t, (s - p) * (s - q))
    assert p < s < q and t > 0 and a < 0
    assert sp.expand(function_in(problem.answer) - a * (x - p) * (x - q)) == 0


def read_square(problem):
    """طول الضلع الجذر التربيعي للمساحة في النص، والجواب في أبسط صورة جذرية."""
    (area,) = numbers_in(r"مساحتها \$(\d+)\$", problem.stem)
    side = expression(problem.answer.strip("$").replace("\\sqrt{", "sqrt("))
    assert sp.simplify(side - sp.sqrt(area)) == 0
    (radicand,) = re.findall(r"\\sqrt\{(\d+)\}", problem.answer)
    assert all(power == 1 for power in sp.factorint(int(radicand)).values())


def read_lowest(problem):
    """صيغة الرأس والرأس من القاعدة في النص، والرأس في الربع الأول والقطع يفتح إلى الأعلى."""
    f = function_in(problem.stem)
    a, h, k = (int(n) for n in turning_point(f))
    assert a == 1 and h > 0 and k > 0
    assert problem.answer == f"$f(x)={vertex_form(1, h, k)}$، والرأس $({h},{k})$"


def read_crossings(problem):
    """المميز من معاملات المعادلة في النص وعدد الحلول من إشارته، والدلفين يفتح مساره إلى الأسفل والطائر إلى الأعلى."""
    f = function_in(problem.stem)
    assert sp.expand(equation_in(problem.stem) - f) == 0
    a, b, c = sp.Poly(f, x).all_coeffs()
    disc = b * b - 4 * a * c
    count = 0 if disc < 0 else (1 if disc == 0 else 2)
    assert problem.answer == f"المميز ${disc}$، و{COUNT_PHRASES[count]}"
    assert ("دلفين" in problem.stem) == (a < 0)


def read_speeds(problem):
    """السرعتان والمسافتان من النص تبنيان المعادلة نفسها، وحلها يجعل السرعتين موجبتين."""
    first, second = re.findall(r"سرعة \S+ (?:الأول|الثاني) \$([^$]+)\$ كم/س", problem.stem)
    a, c = numbers_in(
        r"يقطع الأول \$(\d+)\$ كم في الزمن نفسه الذي يقطع فيه الثاني \$(\d+)\$ كم", problem.stem
    )
    assert f"\\dfrac{{{a}}}{{{first}}}=\\dfrac{{{c}}}{{{second}}}" in problem.stem
    speed_1, speed_2 = expression(first), expression(second)
    (value,) = sp.solve(a * speed_2 - c * speed_1, x)
    assert problem.answer == f"$x={value}$"
    assert speed_1.subs(x, value) > 0 and speed_2.subs(x, value) > 0


def read_rope(problem):
    """نقطتا تقاطع القطع والمستقيم من معادلتيهما في النص، فوق الأرض وإلى يمين العلامة، والقطع يفتح إلى الأسفل."""
    parabola, line = (expression(text) for text in re.findall(r"للمعادلة \$y=([^$]+)\$", problem.stem))
    assert sp.Poly(parabola, x).LC() < 0
    found = {(r, line.subs(x, r)) for r in sp.solve(parabola - line, x)}
    answered = {tuple(int(n) for n in pair) for pair in re.findall(r"\((-?\d+),(-?\d+)\)", problem.answer)}
    assert answered == found and all(px >= 0 and py > 0 for px, py in found)


def read_interval(problem):
    """المتباينة من النص: مقطعاها جذرا الدالة، وحلها بين المقطعين بالرمز نفسه؛ الربح يفتح إلى الأسفل والطائر إلى الأعلى."""
    f = function_in(problem.stem)
    left, op = re.search(r"المتباينة \$(.+?)(\\le|\\ge|<|>) 0\$", problem.stem).groups()
    assert sp.expand(expression(left) - f) == 0
    r1, r2 = sorted(sp.solve(f, x))
    assert numbers_in(r"المحور \$x\$ عند \$x=(-?\d+)\$ و\$x=(-?\d+)\$", problem.stem) == (r1, r2)
    strict = op in ("<", ">")
    sign = "< " if strict else "\\le "
    assert problem.answer == f"${r1}{sign}x{sign}{r2}$"
    lead = sp.Poly(f, x).LC()
    assert r1 > 0 and (("الربح" in problem.stem) == (lead < 0 and op in (">", "\\ge")))
    assert ("طائر" in problem.stem) == (lead > 0 and op in ("<", "\\le"))


def read_reach(problem):
    """المركز ونصف القطر من معادلة الدائرة في النص بإكمال المربع، ونصف القطر عدد صحيح."""
    circle_text = re.search(r"الدائرة (\$[^$]+\$)", problem.stem).group(1)
    poly = sp.Poly(equation(circle_text), x, y)
    h, k = -poly.coeff_monomial(x) / 2, -poly.coeff_monomial(y) / 2
    r = sp.sqrt(h * h + k * k - poly.coeff_monomial(1))
    assert r.is_integer and r > 0
    assert sp.expand(poly.as_expr() - ((x - h) ** 2 + (y - k) ** 2 - r**2)) == 0
    assert problem.answer == f"المركز $({h},{k})$، وطول نصف القطر ${r}$"


def read_roundabout(problem):
    """مركز الدوّار والإشارة من النص يعطيان معادلة الجواب، والنص الموضوعي بالمعطيات نفسها."""
    h, k = numbers_in(r"دوّار مروري عند النقطة \$\((-?\d+),(-?\d+)\)\$", problem.stem)
    p, q = numbers_in(r"بإشارة مرور عند النقطة \$\((-?\d+),(-?\d+)\)\$", problem.stem)
    r2 = (p - h) ** 2 + (q - k) ** 2
    assert sp.expand(equation(problem.answer) - ((x - h) ** 2 + (y - k) ** 2 - r2)) == 0
    assert problem.stem_for("mcq").startswith(problem.stem.split(" اكتب ")[0])


def read_logo(problem):
    """أضلاع الشعار ونسخته من النص بأسماء رؤوسهما: المطلوب مناظر الضلع الثاني بمعامل التكبير، والنسخة أكبر."""
    first, second = re.search(r"\$\\triangle (\w{3})\\sim\\triangle (\w{3})\$", problem.stem).groups()
    p, q, big_p = numbers_in(
        rf"\${first[:2]}=(\d+)\$ سم و\${first[1:]}=(\d+)\$ سم في الشعار، و\${second[:2]}=(\d+)\$ سم",
        problem.stem,
    )
    assert re.search(r"فما طول \$(\w+)\$؟", problem.stem).group(1) == second[1:] and big_p > p
    assert problem.answer == lengths(sp.Rational(big_p * q, p))


def read_trim(problem):
    """طول الشريط محيط المثلث الأكبر: أضلاع الأول من النص مضروبة في نسبة الضلعين المتناظرين، والثاني أكبر."""
    first, second = re.search(r"مثلثًا \$(\w{3})\$ .+ مثلثًا أكبر \$(\w{3})\$", problem.stem).groups()
    sides = numbers_in(r"أضلاعه \$(\d+)\$ سم و\$(\d+)\$ سم و\$(\d+)\$ سم", problem.stem)
    (big,) = numbers_in(rf"ضلعه \${second[:2]}\$ يناظر \${first[:2]}\$ وطوله \$(\d+)\$ سم", problem.stem)
    assert big > sides[0]
    assert problem.answer == lengths(sp.Rational(big, sides[0]) * sum(sides))


def right_letters(problem) -> tuple[str, str, str, str]:
    """(A، B، C، D): المثلث القائم في C من النص، وD طرف خط القصّ أو العمود الآخر على الوتر."""
    a, b, c = re.search(r"قائم الزاوية \$(\w)(\w)(\w)\$،? زاويته القائمة", problem.stem).groups()
    (d,) = re.findall(rf"\${c}(\w)\$", problem.stem)[:1]
    return a, b, c, d


def read_board(problem):
    """الحافة المطلوبة ساق تجاور القطعة المعطاة على الوتر، ومربعها جداء القطعة والوتر."""
    a, b, c, d = right_letters(problem)
    part_name, part, hyp = re.search(
        rf"إذا كان \$(\w\w)=(\d+)\$ سم و\${a}{b}=(\d+)\$ سم", problem.stem
    ).groups()
    leg = re.search(r"فما طول الحافة \$(\w\w)\$؟", problem.stem).group(1)
    (end,) = set(part_name) - {d}
    assert set(leg) == {end, c}
    assert problem.answer == lengths(sp.sqrt(int(part) * int(hyp)))


def read_card(problem):
    """القطعتان ACD وCBD متشابهتان: AD/CD = AC/CB، والمطلوب قطعة على الوتر."""
    a, b, c, d = right_letters(problem)
    assert f"${a}{c}{d}$ و${c}{b}{d}$" in problem.stem
    ac, bc, cd = numbers_in(rf"\${a}{c}=(\d+)\$ سم و\${b}{c}=(\d+)\$ سم و\${c}{d}=(\d+)\$ سم", problem.stem)
    asked = re.search(r"لإيجاد طول \$(\w\w)\$", problem.stem).group(1)
    assert asked in (a + d, d + b)
    want = sp.Rational(cd * ac, bc) if asked == a + d else sp.Rational(cd * bc, ac)
    assert problem.answer == lengths(want)


def read_shelf(problem):
    """أقصر مسافة من الركن إلى الحافة الأمامية: جداء الساقين على الوتر، والساقان 60 سم على الأكثر."""
    a, b, c, _ = right_letters(problem)
    d = re.search(r"والنقطة \$(\w)\$ على الحافة الأمامية", problem.stem).group(1)
    first, second = numbers_in(rf"\${a}{c}=(\d+)\$ سم و\${b}{c}=(\d+)\$ سم", problem.stem)
    assert re.search(r"فما أقصر مسافة \$(\w\w)\$", problem.stem).group(1) == c + d
    assert max(first, second) <= 60
    assert problem.answer == lengths(first * second / sp.sqrt(first**2 + second**2))


def read_parallel(problem):
    """المعطيات بأسمائها من النص: الموازي يقسم الحافتين بنسبة واحدة، والحافة الكاملة مجموع قطعتيها."""
    a, b, c = re.search(r"مثلثة \$(\w)(\w)(\w)\$", problem.stem).groups()
    d, e = re.search(rf"مستقيم \$(\w)(\w)\$ يوازي (?:حافتها|الحافة) \${b}{c}\$", problem.stem).groups()
    ad, db, ae, ec = parts = sp.symbols("AD DB AE EC", positive=True)
    lengths_of = {a + d: ad, d + b: db, a + e: ae, e + c: ec, a + b: ad + db, a + c: ae + ec}
    facts = re.findall(r"\$(\w\w)=(\d+)\$ سم", problem.stem)
    asked = re.search(r"فما طول \$(\w\w)\$؟", problem.stem).group(1)
    assert len(facts) == 3 and asked not in dict(facts)
    (solution,) = sp.solve([ad * ec - db * ae, *(lengths_of[n] - int(v) for n, v in facts)], parts, dict=True)
    assert problem.answer == lengths(lengths_of[asked].subs(solution))


def read_easel(problem):
    """العارضة تصل منتصفي الساقين فطولها نصف المسافة بين القدمين؛ المعطى أحدهما والمطلوب الآخر."""
    b, c = re.search(r"عند \$(\w)\$ و\$(\w)\$، وتصل", problem.stem).groups()
    d, e = re.search(r"عارضة \$(\w)(\w)\$ مثبّتة في منتصفي", problem.stem).groups()
    name, value = re.search(r"إذا كان \$(\w\w)=(\d+)\$ سم", problem.stem).groups()
    asked = re.search(r"فما طول \$(\w\w)\$؟", problem.stem).group(1)
    if set(name) == {b, c}:
        assert set(asked) == {d, e}
        assert problem.answer == lengths(sp.Rational(int(value), 2))
    else:
        assert set(name) == {d, e} and set(asked) == {b, c}
        assert problem.answer == lengths(2 * int(value))


def read_sadu(problem):
    """طول الشريط محيط مثلث المنتصفات: نصف مجموع أطوال حواف القطعة في النص."""
    sides = numbers_in(r"حوافها \$\w\w=(\d+)\$ سم و\$\w\w=(\d+)\$ سم و\$\w\w=(\d+)\$ سم", problem.stem)
    assert "منتصفات الحواف" in problem.stem
    assert problem.answer == lengths(sp.Rational(sum(sides), 2))


CONTEXT_CHECKS = {
    "arch_through_point": read_arch,
    "span_rule_from_table": read_span,
    "jet_mirror_point": read_jet,
    "peaked_path_vertex": read_peaked,
    "rule_from_vertex_in_context": read_rule,
    "peak_from_standard_form": read_peak,
    "turning_point_in_context": read_turn,
    "compare_peaks_in_context": read_compare,
    "service_circle": read_service_circle,
    "home_in_service_area": read_home_position,
    "water_reaches_mark": read_water_level,
    "feet_and_axis_in_context": read_feet,
    "kicked_ball_rule": read_kick,
    "square_side_as_radical": read_square,
    "lowest_point_by_completing_square": read_lowest,
    "water_surface_crossings": read_crossings,
    "equal_times_at_two_speeds": read_speeds,
    "rope_or_tunnel_crossing": read_rope,
    "interval_in_context": read_interval,
    "reach_center_and_radius": read_reach,
    "roundabout_edge": read_roundabout,
    "enlarged_logo_side": read_logo,
    "trim_around_enlarged_triangle": read_trim,
    "edge_of_cut_board": read_board,
    "cardboard_cut_segment": read_card,
    "corner_shelf_distance": read_shelf,
    "pennant_stripe": read_parallel,
    "glass_cut_parallel": read_parallel,
    "easel_crossbar": read_easel,
    "sadu_ribbon_triangle": read_sadu,
}


def test_every_context_has_its_own_numeric_check():
    assert CONTEXTS and set(CONTEXTS) == set(CONTEXT_CHECKS)


@pytest.mark.parametrize("context", CONTEXT_PARAMS)
def test_context_keeps_answer(context):
    fn, accepted = base_variant(context), 0
    for seed in SEEDS:
        base = replace(fn(random.Random(seed)), variant=fn.__name__)
        dressed = dress(context, base, random.Random(seed))
        if dressed is None:
            found = context.numbers(base)
            assert not within(found, context.bounds) or not any(
                context.fits(found, scene) for scene in context.scenes
            )
            continue
        accepted += 1
        assert kept(dressed) == kept(base)
        assert dressed.steps[1:] == base.steps and dressed.steps[0]
        assert dressed.stem != base.stem
        CONTEXT_CHECKS[context.name](dressed)
    assert accepted >= MIN_ACCEPTED, (context.name, accepted)


@pytest.mark.parametrize(("context", "scene"), SCENE_PARAMS)
def test_every_scene_reads_one_wording_and_keeps_its_meaning(context, scene):
    """نص المشهد بلا أعداده واحد لكل نوع، فعيّنة واحدة لكل مشهد ونوع تعرض كل ما قد يراه الطالب (ملف المراجعة
    والبصمة)؛ وكل مسألة بالمشهد تجتاز الفحص المستقل بشرط مشهدها."""
    fn = base_variant(context)
    texts: dict[str, set] = {kind: set() for kind in KINDS}
    for seed in SCENE_SEEDS:
        base = replace(fn(random.Random(seed)), variant=fn.__name__)
        dressed = dress(context, base, random.Random(seed), scene)
        if dressed is None:
            continue
        CONTEXT_CHECKS[context.name](dressed)
        for kind in KINDS:
            texts[kind].add(scene_texts(dressed, kind))
    assert all(len(found) == 1 for found in texts.values()), (context.name, scene, texts)


@pytest.mark.parametrize("context", CONTEXT_PARAMS)
def test_context_numbers_stay_within_their_declared_bounds(context):
    assert context.bounds and all(low <= high for low, high in context.bounds.values())
    assert_numbers_within_bounds(context)


def assert_numbers_within_bounds(context: Context) -> None:
    for seed in range(40):
        for kind in KINDS:
            found = context.numbers(generate_in(context, random.Random(seed), kind))
            for name, (low, high) in context.bounds.items():
                assert found[name] is not None and low <= found[name] <= high, (context.name, name, found)


@pytest.mark.parametrize("context", CONTEXT_PARAMS)
def test_context_is_deterministic_and_worded_for_each_kind(context):
    for seed in range(20):
        for kind in KINDS:
            problem = generate_in(context, random.Random(seed), kind)
            assert problem == generate_in(context, random.Random(seed), kind)
            if kind == "mcq":
                assert constructive(problem.stem_for("mcq")) == []


def test_contexts_dress_registered_variants_within_the_exam_scope():
    courses = {context.course for context in CONTEXTS.values()}
    for course in courses:
        plan = read_source(course).term_plan.to_domain(1)
        dressed = {}
        for context in CONTEXTS.values():
            if context.course == course:
                dressed.setdefault((course, context.lesson), []).append(base_variant(context))
        assert out_of_scope(course, plan.enrichment_lessons, plan.enrichment_examples, dressed) == []


def test_context_registry_is_separate_from_the_variants_registry():
    assert not set(CONTEXTS) & {fn.__name__ for fns in REGISTRY.values() for fn in fns}


def test_approvals_match_current_wording():
    """قرار المالك 2026-12-05: الاعتماد ببصمة الصياغة التي رآها؛ القالب الذي تغيّر نصه أو حدوده بعده يعود مسودة،
    فيُعاد اعتماده أو يُحذف سطره."""
    for name, approval in APPROVALS.items():
        assert name in CONTEXTS, f"اعتماد لقالب غير مسجّل: {name}"
        assert wording_digest(CONTEXTS[name]) == approval.digest, (
            f"صياغة القالب {name} تغيّرت بعد اعتماده: أعِد اعتماده أو احذف سطره"
        )
        assert is_approved(CONTEXTS[name]) and approval.note


def test_thirty_approved_contexts():
    """M8.2 (قرار المالك 2026-12-05): ثلاثون قالبًا معتمدًا ببصمة صياغتها الحالية على الأقل، وقالب معتمد لكل درس
    مختبَر من دروس العاشر، وأعداد كل قالب معتمد في حدوده المعلنة بنوعيه."""
    approved = [context for context in CONTEXTS.values() if is_approved(context)]
    assert len(approved) >= APPROVED_TARGET, sorted(context.name for context in approved)
    examinable = {ref.code for ref in read_source(GRADE10_SLUG).lessons if ref.examinable}
    covered = {context.lesson for context in approved if context.course == GRADE10_SLUG}
    assert examinable and examinable <= covered, sorted(examinable - covered)
    for context in approved:
        assert_numbers_within_bounds(context)


def test_wording_digest_follows_words_and_bounds_not_numbers():
    context = CONTEXTS["service_circle"]
    digest = wording_digest(context)
    assert digest == wording_digest(replace(context))
    reworded = tuple((where.replace("برج", "صاري"), *rest) for where, *rest in context.scenes)
    assert wording_digest(replace(context, scenes=reworded)) != digest
    assert wording_digest(replace(context, bounds={**context.bounds, "r": (2, 8)})) != digest
    assert not is_approved(replace(context, name="not_approved_anywhere"))


def test_dress_keeps_a_requested_scene_only_where_it_fits():
    context = CONTEXTS["peak_from_standard_form"]
    fn = base_variant(context)
    for seed in SEEDS:
        base = replace(fn(random.Random(seed)), variant=fn.__name__)
        if dress(context, base, random.Random(seed)) is None:
            continue
        loss = context.numbers(base)["c"] < 0
        assert dress(context, base, random.Random(seed), 0 if loss else 1) is not None
        assert dress(context, base, random.Random(seed), 1 if loss else 0) is None


def test_dress_refuses_a_problem_from_another_variant():
    context = CONTEXTS["service_circle"]
    other = base_variant(CONTEXTS["home_in_service_area"])
    problem = replace(other(random.Random(0)), variant=other.__name__)
    with pytest.raises(ValueError):
        dress(context, problem, random.Random(0))
