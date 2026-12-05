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
from apps.papers.domain.grade10_problems import vertex_form, vertex_text
from apps.papers.tests.test_mcq_wording import constructive

SEEDS = range(400)
MIN_ACCEPTED = 10  # أضيق القوالب يقبل نحو مسألة من اثنتين وعشرين، فيقبل نحو 18 من 400 بذرة
SCENE_SEEDS = range(200)  # أضيق المشاهد يقبل نحو مسألة من ثلاث وأربعين، فيقبل نحو 4 من 200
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
    for seed in range(40):
        for kind in KINDS:
            problem = generate_in(context, random.Random(seed), kind)
            found = context.numbers(problem)
            for name, (low, high) in context.bounds.items():
                assert found[name] is not None and low <= found[name] <= high, (name, found)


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
