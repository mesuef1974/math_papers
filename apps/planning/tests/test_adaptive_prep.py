"""التهيئة المتكيّفة (M5.1، قرار المالك 2026-12-05): سؤالا تهيئة الحصة التالية من أكثر أمثلة الشعبة خطأً.

السؤال الأول الافتراضي من مهارة آخر أمثلة الحصة السابقة، فالبيانات هنا أكثر أمثلتها خطأً غيره: الاقتراح يخالف الافتراضي
ولا يعيد ما رآه الطلاب، ونفسه في كل استدعاء. والنافذة الدرس الجاري قبل الحصة (ولأول حصة الدرس السابق)، والعتبة عتبة
الإتقان، والصيغة بنوع الخطأ الأشيع، والمعلم لا يقرأ إلا شعبه.
"""

import pytest
from django.contrib.auth import get_user_model

from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import Lesson
from apps.papers.access import ensure_teacher
from apps.papers.domain.generators import ERROR_KINDS
from apps.papers.domain.item_bank import exit_ticket_named
from apps.planning import selectors
from apps.planning.domain.adaptive_prep import (
    COVERED,
    MASTERED,
    NO_ITEM,
    NO_RESULTS,
    ExampleTally,
    adaptive_seed,
    suggest_warmup,
    target_item,
    weak_examples,
)
from apps.planning.domain.check_items import period_items
from apps.planning.models import ItemResult, SectionStudent

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

LESSON, NEXT_LESSON, FIRST_LESSON = "1.2", "1.3", "1.1"
SECTION, OTHER_SECTION = "10/3", "10/1"
PASSWORD = "Tahyia-Mutakayyifa-2026"  # pragma: allowlist secret
STUDENTS = ("1001", "1002", "1003", "1004", "1005")


def prep_of(owner, lesson: str, k: int):
    return next(
        p.prep
        for p in selectors.owner_preps(GRADE10_SLUG, owner)
        if p.prep.lesson == lesson and p.prep.k == k
    )


def kinds_of(item) -> set[str]:
    return {option.kind for option in item.options if option.kind}


@pytest.fixture
def teacher(teacher_client):
    return get_user_model().objects.get(username="teacher")


@pytest.fixture
def roster(teacher):
    return [
        SectionStudent.objects.create(
            owner=teacher, section=SECTION, enrollment_no=no, first_name="سالم", last_name="المري"
        )
        for no in STUDENTS
    ]


def enter(owner, students, lesson: str, k: int, kinds: list[str]) -> tuple[int, int, str]:
    """نتائج بطاقة خروج الحصة `k` كما عُرضت (مثالها وبذرتها وصيغتها من `period_items`): نوع خطأ كل طالب، والفارغ صحيح."""
    prep = prep_of(owner, lesson, k)
    items = period_items(prep)
    example, seed, variant = prep.exit_ticket.example, items.exit_seed, items.exit_variant
    record = Lesson.objects.get(course__slug=GRADE10_SLUG, code=lesson)
    for student, kind in zip(students, kinds, strict=True):
        ItemResult.objects.create(
            student=student,
            lesson=record,
            example=example,
            seed=seed,
            variant=variant,
            choice=0,
            correct=not kind,
            error_kind=kind,
        )
    return example, seed, variant


def test_recall_targets_top_errors(teacher, roster):
    weak = enter(teacher, roster, LESSON, 1, ["direction", "direction", "concept", "", ""])  # 2 من 5
    enter(teacher, roster, LESSON, 2, ["sign", "", "", "", ""])  # 4 من 5: بلغ عتبة الإتقان
    prep = prep_of(teacher, LESSON, 3)
    default = period_items(prep).warmup
    # الافتراضي من آخر أمثلة الحصة السابقة، وأكثر الأمثلة خطأً مثال الحصة الأولى
    assert (default[0].lesson, default[0].example) == (LESSON, prep.previous_examples[-1])
    assert prep.previous_examples[-1] != weak[0]

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 3, SECTION)

    assert [(t.position, t.lesson, t.example, t.kind, t.correct, t.total) for t in suggestion.targets] == [
        (0, LESSON, weak[0], "direction", 2, 5)
    ]
    first = suggestion.warmup[0]
    assert (first.lesson, first.example) == (LESSON, weak[0])
    assert "direction" in kinds_of(first)  # بنوع الخطأ الأشيع للشعبة في المثال
    answered = exit_ticket_named(GRADE10_SLUG, LESSON, weak[0], seed=weak[1], variant=weak[2])
    assert first.fingerprint not in {answered.fingerprint, default[0].fingerprint}
    assert suggestion.warmup[1:] == default[1:]  # الثاني يبقى الاسترجاع المتباعد
    target = suggestion.targets[0]
    rebuilt = exit_ticket_named(GRADE10_SLUG, LESSON, weak[0], seed=target.seed, variant=target.variant)
    assert rebuilt.fingerprint == first.fingerprint  # صيغته وبذرته تعيدانه كما هو
    assert suggestion.seed == adaptive_seed(prep, SECTION) and suggestion.reason is None
    assert selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 3, SECTION) == suggestion


def test_second_question_for_second_weak_example(teacher, roster):
    first = enter(teacher, roster, LESSON, 1, ["direction"] * 4 + [""])  # 1 من 5
    second = enter(teacher, roster, LESSON, 2, ["sign", "sign", "formula", "", ""])  # 2 من 5
    default = period_items(prep_of(teacher, LESSON, 3)).warmup

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 3, SECTION)

    assert [(t.position, t.example, t.kind) for t in suggestion.targets] == [
        (0, first[0], "direction"),
        (1, second[0], "sign"),
    ]
    assert [(item.lesson, item.example) for item in suggestion.warmup] == [
        (LESSON, first[0]),
        (LESSON, second[0]),
    ]
    assert "sign" in kinds_of(suggestion.warmup[1])
    assert suggestion.warmup[1].fingerprint != default[1].fingerprint


def test_first_period_reads_previous_lesson(teacher, roster):
    weak = enter(teacher, roster, LESSON, 1, ["direction"] * 3 + ["", ""])
    enter(teacher, roster, NEXT_LESSON, 1, ["sign"] * 5)  # نتائج الحصة نفسها خارج نافذتها

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, NEXT_LESSON, 1, SECTION)

    assert [(t.lesson, t.example) for t in suggestion.targets] == [(LESSON, weak[0])]
    assert (suggestion.warmup[0].lesson, suggestion.warmup[0].example) == (LESSON, weak[0])


def test_default_already_asks_the_weakest(teacher, roster):
    """الحصة 2: أضعف الأمثلة بطاقة خروج الأمس، وسؤال التهيئة الافتراضي الأول هو سؤالها بصيغتها: لا اقتراح."""
    weak = enter(teacher, roster, LESSON, 1, ["direction"] * 3 + ["", ""])
    default = period_items(prep_of(teacher, LESSON, 2)).warmup
    assert (default[0].lesson, default[0].example, default[0].variant) == (LESSON, weak[0], weak[2])

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 2, SECTION)

    assert (suggestion.targets, suggestion.reason, suggestion.warmup) == ((), COVERED, default)


def test_window_stops_before_the_period(teacher, roster):
    enter(teacher, roster, LESSON, 1, ["", "", "", "", "direction"])  # 4 من 5
    enter(teacher, roster, LESSON, 2, ["sign"] * 5)  # بطاقة خروج الحصة 2 نفسها: بعد بدايتها

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 2, SECTION)

    assert (suggestion.targets, suggestion.reason) == ((), MASTERED)
    assert suggestion.warmup == period_items(prep_of(teacher, LESSON, 2)).warmup


def test_no_results_keeps_default(teacher, roster):
    elsewhere = SectionStudent.objects.create(
        owner=teacher, section=OTHER_SECTION, enrollment_no="2001", first_name="خالد", last_name="المهندي"
    )
    enter(teacher, [elsewhere], LESSON, 1, ["direction"])  # شعبة أخرى لا تدخل

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 2, SECTION)
    assert (suggestion.targets, suggestion.reason) == ((), NO_RESULTS)
    assert suggestion.warmup == period_items(prep_of(teacher, LESSON, 2)).warmup
    first = selectors.adaptive_warmup(teacher, GRADE10_SLUG, FIRST_LESSON, 1, SECTION)
    assert (first.targets, first.reason) == ((), NO_RESULTS)  # أول درس في الخطة بلا نافذة


def test_other_teacher_section_refused(roster):
    other, _ = ensure_teacher("teacher2", PASSWORD)
    with pytest.raises(selectors.SectionNotOwnedError):
        selectors.adaptive_warmup(other, GRADE10_SLUG, LESSON, 3, SECTION)


def test_weak_examples_order_and_threshold():
    tallies = [
        ExampleTally(LESSON, 4, 4, 5),  # 0.8: بلغ عتبة الإتقان
        ExampleTally(LESSON, 3, 3, 5),  # 0.6 بخطأين
        ExampleTally(LESSON, 1, 6, 10),  # 0.6 بأربعة أخطاء: قبل الثالث
        ExampleTally(LESSON, 2, 1, 5),  # الأضعف
        ExampleTally(LESSON, 5, 0, 0),  # لم يُقَس
    ]
    assert [t.example for t in weak_examples(tallies)] == [2, 1, 3]
    tied = ExampleTally(LESSON, 1, 0, 4, {"swap": 2, "sign": 2})
    assert tied.top_kind == min(("swap", "sign"), key=list(ERROR_KINDS).index)
    assert ExampleTally(LESSON, 1, 4, 4).top_kind is None


def test_item_avoids_what_students_saw(teacher):
    prep = prep_of(teacher, NEXT_LESSON, 3)
    first, _ = target_item(prep, NEXT_LESSON, 2, None, 0)
    other, _ = target_item(prep, NEXT_LESSON, 2, None, 0, avoid={first.fingerprint})
    assert other.fingerprint != first.fingerprint and other.example == first.example


def test_suggestion_skips_seen_items(teacher):
    prep = prep_of(teacher, LESSON, 3)
    tallies = [ExampleTally(LESSON, 2, 1, 5, {"direction": 4})]
    plain = suggest_warmup(prep, tallies, section=SECTION).warmup[0]
    seen = {(LESSON, 2): {plain.fingerprint}}
    again = suggest_warmup(prep, tallies, section=SECTION, seen=seen).warmup[0]
    assert again.example == plain.example and again.fingerprint != plain.fingerprint


def test_weak_example_without_item(teacher):
    prep = prep_of(teacher, LESSON, 3)
    suggestion = suggest_warmup(prep, [ExampleTally(LESSON, 99, 0, 5, {"sign": 5})], section=SECTION)
    assert (suggestion.targets, suggestion.reason) == ((), NO_ITEM)
    assert suggestion.warmup == period_items(prep).warmup


@pytest.mark.parametrize("kind", ["swap", "formula"])
def test_item_carries_the_class_error_kind(teacher, kind):
    prep = prep_of(teacher, NEXT_LESSON, 3)
    plain, _ = target_item(prep, NEXT_LESSON, 2, None, 0)
    steered, _ = target_item(prep, NEXT_LESSON, 2, kind, 0)
    assert kind not in kinds_of(plain)  # صيغة الرسم أولًا لا تحمل هذا النوع
    assert kind in kinds_of(steered) and steered.variant != plain.variant
