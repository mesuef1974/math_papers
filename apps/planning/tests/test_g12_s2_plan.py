"""الخطة الرسمية للثاني عشر ف2 (2026-2027، حلّت محل المؤقتة في 2026-12-20): حصصها وإثرائيها كما في الوثيقة."""

import pytest

from apps.curriculum.courses import GRADE12_S2_SLUG
from apps.curriculum.models import Lesson, TermPlan
from apps.knowledge.domain.contract import read_source
from apps.papers.domain.generators import available_lessons
from apps.planning.selectors import term_plan

UNIT_8 = {"8.1", "8.2", "8.3", "8.4"}
PERIODS = {
    **{"4.1": 4, "4.2": 4, "4.3": 4, "4.4": 4, "4.5": 4},
    **{"5.1": 5, "5.2": 4, "5.3": 4, "5.4": 3, "5.5": 5, "5.6": 4},
    **{"6.1": 5, "6.2": 6, "6.3": 5, "6.4": 5},
    **{"7.1": 5, "7.2": 5, "7.3": 5, "7.4": 5},
}
SHORT_WEEKS = {1: 4, 6: 4, 7: 5, 8: 5, 9: 5, 12: 4, 13: 3, 20: 1, 22: 2}


@pytest.mark.usefixtures("loaded_courses")
def test_the_official_plan_is_loaded_from_its_registered_source():
    plan = term_plan(GRADE12_S2_SLUG)
    assert TermPlan.objects.get(course__slug=GRADE12_S2_SLUG).source.slug == "g12-sci-s2-term-plan"
    assert plan == read_source(GRADE12_S2_SLUG).term_plan.to_domain(2)
    assert {lesson: plan.periods_of(f"lesson:{lesson}") for lesson in plan.lessons()} == PERIODS
    assert (plan.total_periods, len(plan.weeks)) == (105, 21) and 10 not in {w.n for w in plan.weeks}
    assert {w.n: w.periods for w in plan.weeks if w.periods != 6} == SHORT_WEEKS
    assert dict(plan.enrichment_examples) == {"5.6": (5,), "6.3": (5,)}


@pytest.mark.usefixtures("loaded_courses")
def test_unit_eight_is_enrichment_outside_exams():
    """قرار المالك 2026-12-20: الوحدة 8 إثرائية كلها، فلا تدخل اختبارًا ولا مولّد لها."""
    assert term_plan(GRADE12_S2_SLUG).enrichment_lessons == UNIT_8
    closed = Lesson.objects.filter(course__slug=GRADE12_S2_SLUG, examinable=False)
    assert set(closed.values_list("code", flat=True)) == UNIT_8
    assert not UNIT_8 & available_lessons(GRADE12_S2_SLUG)
