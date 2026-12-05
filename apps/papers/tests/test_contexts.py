"""قوالب السياق (M8.1): القالب يأخذ أعداد الصيغة ولا يغيّر جوابها، ويثبته فحص عددي مستقل لكل قالب.

الفحص المستقل يقرأ الأعداد من نص السؤال بسياقه (لا من check) ويحسب منها الجواب، فقالب يكتب عددًا غير عدد المسألة
يفشل هنا ولو بقي check صحيحًا. والمساواة الحرفية تثبت أن القالب لم يمسّ الجواب ولا البدائل ولا المستوى ولا الحل.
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
from apps.papers.domain.contexts import CONTEXTS, Context, dress, generate_in, within
from apps.papers.domain.generators import REGISTRY, out_of_scope, x, y
from apps.papers.domain.grade10_contexts import PEAK_SCENES
from apps.papers.tests.test_mcq_wording import constructive

SEEDS = range(200)
MIN_ACCEPTED = 10  # أضيق القوالب يقبل نحو مسألة من ثماني، فيقبل نحو 24 من 200 بذرة
RULES = (*standard_transformations, implicit_multiplication_application)
CONTEXT_PARAMS = [pytest.param(context, id=name) for name, context in sorted(CONTEXTS.items())]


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


def read_peak(problem):
    """الدالة من النص: رأسها عند x موجب وقيمته العظمى موجبة هي الجواب، وقيمتها عند الصفر بمعنى مشهدها."""
    f = expression(re.search(r"\$f\(x\)=(.+?)\$", problem.stem).group(1))
    a = sp.Poly(f, x).LC()
    (at,) = sp.solve(sp.diff(f, x), x)
    value = f.subs(x, at)
    assert a < 0 and at > 0 and value > 0
    assert problem.answer == f"قيمة عظمى تساوي ${value}$"
    (scene,) = [key for key, texts in PEAK_SCENES.items() if any(text in problem.stem for text in texts)]
    assert (f.subs(x, 0) < 0) == (scene == "loss")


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
    "peak_from_standard_form": read_peak,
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
            assert not within(context.numbers(base.check), context.bounds)
            continue
        accepted += 1
        assert kept(dressed) == kept(base)
        assert dressed.steps[1:] == base.steps and dressed.steps[0]
        assert dressed.stem != base.stem
        CONTEXT_CHECKS[context.name](dressed)
    assert accepted >= MIN_ACCEPTED, (context.name, accepted)


@pytest.mark.parametrize("context", CONTEXT_PARAMS)
def test_context_numbers_stay_within_their_declared_bounds(context):
    assert context.bounds and all(low <= high for low, high in context.bounds.values())
    for seed in range(40):
        for kind in ("essay", "mcq"):
            problem = generate_in(context, random.Random(seed), kind)
            found = context.numbers(problem.check)
            for name, (low, high) in context.bounds.items():
                assert found[name] is not None and low <= found[name] <= high, (name, found)


@pytest.mark.parametrize("context", CONTEXT_PARAMS)
def test_context_is_deterministic_and_worded_for_each_kind(context):
    for seed in range(20):
        for kind in ("essay", "mcq"):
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


def test_contexts_stay_drafts_until_the_owner_approves_their_wording():
    """قرار المالك 2026-12-05: لا يظهر قالب للمعلمين قبل اعتماد صياغته (M8.2)، والسجل مستقل عن سجل الصيغ."""
    assert not any(context.approved for context in CONTEXTS.values())
    assert not {context.name for context in CONTEXTS.values()} & {
        fn.__name__ for fns in REGISTRY.values() for fn in fns
    }


def test_dress_refuses_a_problem_from_another_variant():
    context = CONTEXTS["service_circle"]
    other = base_variant(CONTEXTS["home_in_service_area"])
    problem = replace(other(random.Random(0)), variant=other.__name__)
    with pytest.raises(ValueError):
        dress(context, problem, random.Random(0))
