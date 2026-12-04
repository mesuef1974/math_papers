"""وسم المشتتات بنوع الخطأ: كل صيغة موسومة (العاشر كله، والثاني عشر بفصليه) تعطي أنواعًا توازي مشتتاتها."""

import random
import re

import pytest

from apps.curriculum.courses import DEFAULT_COURSE, GRADE10_SLUG, GRADE12_S2_SLUG
from apps.papers.domain.generators import ERROR_KINDS, REGISTRY, Problem, tagged_wrongs

TAGGED_LESSONS = tuple(sorted(lesson for course, lesson in REGISTRY if course == GRADE10_SLUG))
SEEDS = range(40)
G12_TAGGED_LESSONS = tuple(
    f"{unit}.{n}" for unit, last in ((1, 4), (2, 9), (3, 5)) for n in range(1, last + 1)
)
TAGGED = (
    [
        pytest.param(fn, id=f"{lesson}-{fn.__name__}")
        for lesson in TAGGED_LESSONS
        for fn in REGISTRY[(GRADE10_SLUG, lesson)]
    ]
    + [
        pytest.param(fn, id=f"g12-{lesson}-{fn.__name__}")
        for lesson in G12_TAGGED_LESSONS
        for fn in REGISTRY.get((DEFAULT_COURSE, lesson), [])
    ]
    + [
        pytest.param(fn, id=f"g12s2-{lesson}-{fn.__name__}")
        for (course, lesson), fns in sorted(REGISTRY.items())
        if course == GRADE12_S2_SLUG
        for fn in fns
    ]
)


def test_every_tagged_lesson_has_variants():
    assert len(TAGGED) >= 150


_MATH = re.compile(r"\$([^$]+)\$")
_RELATION = r"(?:=|<|>|\\(?:sim|cong|approx|neq?|leq?|geq?|parallel|perp)(?![A-Za-z]))"
_DANGLING = re.compile(rf"^\s*{_RELATION}|{_RELATION}\s*$")


@pytest.mark.parametrize("fn", TAGGED)
def test_no_relation_dangles_at_a_formula_edge(fn):
    """علاقة عند طرف المعادلة طرفها الآخر خارجها (فراغ «...» أو كلمة)، وفقرة من اليمين تضعه في الجهة الخطأ:
    الطرفان والفراغ `\\ldots` داخل `$...$` نفسه."""
    for seed in SEEDS:
        problem = fn(random.Random(seed))
        for text in (problem.stem, problem.answer, *problem.wrong):
            dangling = [m for m in _MATH.findall(text) if _DANGLING.search(m)]
            assert not dangling, (seed, dangling)


@pytest.mark.parametrize("fn", TAGGED)
def test_variant_tags_every_distractor(fn):
    for seed in SEEDS:
        problem = fn(random.Random(seed))
        if not problem.wrong:  # صيغة مقالية فقط (mcq_ok=False): لا مشتتات تُوسم
            assert problem.wrong_kinds == ()
            continue
        assert len(problem.wrong_kinds) == len(problem.wrong) == 3, (seed, problem.wrong, problem.wrong_kinds)
        assert set(problem.wrong_kinds) <= ERROR_KINDS.keys(), (seed, problem.wrong_kinds)


def test_tagged_wrongs_keeps_kind_with_its_text_after_dedup():
    texts, kinds = tagged_wrongs("A", ("sign", "A"), ("sign", "B"), ("swap", "C"), ("formula", "D"))
    assert texts == ("B", "C", "D")
    assert kinds == ("sign", "swap", "formula")


def test_tagged_wrongs_pads_numeric_answer_as_nearby():
    texts, kinds = tagged_wrongs(3, ("sign", -3))
    assert len(texts) == 3
    assert kinds[0] == "sign"
    assert set(kinds[1:]) == {"nearby"}


def test_problem_rejects_misaligned_or_unknown_kinds():
    base = ("1.1", "s", "a", ("b", "c", "d"), ("x",), "K")
    with pytest.raises(ValueError):
        Problem(*base, wrong_kinds=("sign",))
    with pytest.raises(ValueError):
        Problem(*base, wrong_kinds=("sign", "sign", "bogus"))
    assert Problem(*base, wrong_kinds=("sign", "swap", "formula")).wrong_kinds == ("sign", "swap", "formula")
