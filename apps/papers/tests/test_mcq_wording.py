"""صياغة السؤال ببدائل: لا فعل إنشائي («اكتب»، «صف»، «برر») في سؤال يُجاب باختيار رمز. الصيغة التي نصها المقالي
إنشائي تحمل صياغة موضوعية في `Problem.mcq_stem`، و`stem_for` المصدر الواحد لما تعرضه الورقة وبنك البنود."""

import random
import re
from dataclasses import replace
from functools import cache

import pytest

from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import BlueprintItem
from apps.papers import services
from apps.papers.domain.generators import NO_LIMIT, REGISTRY, Problem, choose
from apps.papers.domain.item_bank import build_item

SEEDS = range(40)
VARIANTS = [
    pytest.param(fn, id=f"{course}-{lesson}-{fn.__name__}")
    for (course, lesson), fns in sorted(REGISTRY.items())
    for fn in fns
]
_MATH = re.compile(r"\$[^$]*\$")
_LETTER = "ء-ْ"  # الحروف العربية وحركاتها
# أفعال تطلب إنشاء جواب لا اختياره. «بين» ظرفًا و«مثل» اسمًا و«أُنشئ» مبنيًا للمجهول ليست منها، فالمشدَّد والمهموز وحدهما
_VERBS = "اكتب|ارسم|مثّل|صف|اشرح|فسّر|فسر|علّل|علل|برّر|برر|بيّن|أثبت|برهن|وضّح|وضح|أنشئ|كوّن|استنتج|ناقش"
_CONSTRUCTIVE = re.compile(rf"(?<![{_LETTER}])[وف]?(?:{_VERBS})(?![{_LETTER}])")


def constructive(text: str) -> list[str]:
    """الأفعال الإنشائية في الكلام خارج المعادلات."""
    return _CONSTRUCTIVE.findall(_MATH.sub(" ", text))


def test_the_detector_knows_verbs_from_their_lookalikes():
    assert constructive("اكتب $\\sqrt{8}$ في أبسط صورة.") == ["اكتب"]
    assert constructive("أوجد النهاية وفسّر الناتج.") == ["وفسّر"]
    assert constructive("عند أي قيمة تبدأ المبيعات بالتناقص؟ برر إجابتك.") == ["برر"]
    assert constructive("أُنشئ جدول قيم. بين أيّ عددين صحيحين متتاليين يقع الحل؟") == []
    assert constructive("أيّ العبارات الآتية تصف التمثيل البياني؟") == []


def test_every_variant_is_checked():
    assert len(VARIANTS) >= 230


@cache
def generated(fn) -> tuple[Problem, ...]:
    """مسائل الصيغة ببذورها مرة واحدة لكل فحوص الملف (المسألة ثابتة لا تتغير)."""
    return tuple(fn(random.Random(seed)) for seed in SEEDS)


@pytest.mark.parametrize("fn", VARIANTS)
def test_no_question_with_options_asks_to_construct(fn):
    for seed, problem in zip(SEEDS, generated(fn), strict=True):
        if problem.mcq_ok:
            asked = problem.stem_for("mcq")
            assert constructive(asked) == [], (seed, asked)


_INFINITE = re.compile(r"^\$[+-]?\\infty\$$")


@pytest.mark.parametrize("fn", VARIANTS)
def test_options_and_key_follow_the_book_notation(fn):
    """اصطلاح الكتاب في السؤال والبدائل والمفتاح (قرار المالك 2026-12-05): الفترتان المنفصلتان بـ «و» بينهما لا ∪
    (ص 150)، والنهاية اللانهائية رمزها ∞± وحده صحيح فلا «غير موجودة» مموّهًا معها (الدليل ص 7)."""
    for seed, problem in zip(SEEDS, generated(fn), strict=True):
        texts = (problem.stem, problem.mcq_stem, problem.answer, *problem.wrong, *problem.steps)
        assert not [t for t in texts if r"\cup" in t or "∪" in t], (seed, problem.answer)
        if _INFINITE.match(problem.answer):
            assert NO_LIMIT not in problem.wrong, (seed, problem.wrong)


@pytest.mark.parametrize("fn", VARIANTS)
def test_objective_wording_exists_only_where_the_essay_wording_constructs(fn):
    """صياغة ثانية بلا حاجة ترقيع: تُكتب للصيغة التي نصها المقالي إنشائي وتصلح للنوعين، وتبقي المعطيات نفسها."""
    for seed, problem in zip(SEEDS, generated(fn), strict=True):
        if not problem.mcq_stem:
            continue
        assert problem.mcq_ok and problem.essay_ok, seed
        assert constructive(problem.stem), (seed, problem.stem)
        assert problem.mcq_stem.rstrip().endswith(("؟", ".")), (seed, problem.mcq_stem)
        assert sorted(_MATH.findall(problem.mcq_stem)) == sorted(_MATH.findall(problem.stem)), seed
        assert problem.stem_for("essay") == problem.stem


def test_choice_wording_is_built_from_the_asked_thing_itself():
    what = "معادلة الدائرة التي مركزها $(1,2)$"
    assert choose(what) == f"أيّ مما يأتي {what}؟"
    assert choose("$\\sqrt{8}$ في أبسط صورة", "يساوي") == "أيّ مما يأتي يساوي $\\sqrt{8}$ في أبسط صورة؟"
    assert (
        choose("كيف ينتج التمثيل", "يصف", "، ويحدّد رأسه") == "أيّ مما يأتي يصف كيف ينتج التمثيل، ويحدّد رأسه؟"
    )
    assert constructive(choose(what, "يصف")) == []


def sample(lesson: str, name: str, seed: int = 3) -> Problem:
    fn = next(fn for fn in REGISTRY[(GRADE10_SLUG, lesson)] if fn.__name__ == name)
    return replace(fn(random.Random(seed)), variant=name)


def test_objective_wording_stays_out_of_identity():
    problem = sample("2.3", "simplify_square_root")
    plain = replace(problem, mcq_stem="")
    assert problem == plain
    assert (problem.key, problem.fingerprint) == (plain.key, plain.fingerprint)
    assert plain.stem_for("mcq") == plain.stem


@pytest.mark.django_db
def test_paper_part_asks_by_its_kind(loaded_courses):
    problem = sample("1.2", "vertex_form_rule_from_graph")
    shown = {}
    for kind in (BlueprintItem.Kind.MCQ, BlueprintItem.Kind.ESSAY):
        slot = services.PartSlot("", "1.2", "درس", kind, 2, problem.level, course=GRADE10_SLUG)
        shown[kind] = services.render_part(problem, slot, random.Random(1))
    mcq, essay = shown[BlueprintItem.Kind.MCQ], shown[BlueprintItem.Kind.ESSAY]
    assert essay["stem"] == problem.stem and "اكتب" in essay["stem"]
    assert mcq["stem"] == problem.mcq_stem and mcq["stem"].endswith(
        "أيّ مما يأتي قاعدة الدالة $f$ بصيغة الرأس؟"
    )
    assert len(mcq["options"]) == 4 and essay["options"] == []
    assert mcq["fingerprint"] == essay["fingerprint"]


def test_bank_item_asks_as_a_choice():
    problem = sample("2.10", "circle_equation_from_center_and_radius")
    item = build_item(problem, course=GRADE10_SLUG, example=None, position=0, rng=random.Random(1))
    assert item.stem == problem.mcq_stem and item.stem.startswith("أيّ مما يأتي معادلة الدائرة")
    assert item.fingerprint == problem.fingerprint
