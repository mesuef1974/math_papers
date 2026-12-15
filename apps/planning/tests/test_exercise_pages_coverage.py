"""صفحات تمارين الكتاب في كل مقرر مخطط (قرار المالك 2026-12-13): التمرين يُذكر برقمه وصفحته المطبوعة في التحضير والعرض
والأوراق (`book_ref` و`numbers_with_pages`)، والصفحة من بيانات الدرس (`exercise_pages`). كان ف2 من 12 علمي بلا صفحة لأي
تمرين لأن مرحلة استخراجها لم تُشغَّل لكتابه، فلم يظهر رقم صفحة في أي مخرج. الحارس: نسبة التمارين التي تذكرها حصص المقرر
ولها صفحة لا تقل عن الحد، فلا يعود مقرر بلا صفحات بصمت."""

import json

import pytest

from apps.knowledge.domain.contract import COURSES_DIR, TERM_PLAN
from apps.planning.selectors import lesson_preps

MIN_COVERAGE = 0.9
TERM_PLAN_COURSES = sorted(p.name for p in COURSES_DIR.iterdir() if (p / TERM_PLAN).is_file())


def _mentioned(prep) -> set[int]:
    """كل تمرين كتاب تذكره الحصة: التدريب الصفي والمساران والواجب."""
    numbers = {x for c in prep.classwork for x in c.exercises}
    return numbers | set(prep.basic) | set(prep.advanced) | set(prep.homework)


@pytest.mark.parametrize("course", TERM_PLAN_COURSES)
def test_exercises_mentioned_in_periods_have_their_printed_page(course, loaded_courses):
    total = paged = 0
    missing: dict[str, set[int]] = {}
    for row in lesson_preps(course):
        prep = row.prep
        mentioned = _mentioned(prep)
        known = {x for x in mentioned if prep.exercise_pages.get(x)}
        total += len(mentioned)
        paged += len(known)
        if mentioned - known:
            missing.setdefault(prep.lesson, set()).update(mentioned - known)
    assert total, course
    coverage = paged / total
    assert coverage >= MIN_COVERAGE, (
        course,
        round(coverage, 3),
        {k: sorted(v) for k, v in sorted(missing.items())},
    )


@pytest.mark.parametrize("course", sorted(p.name for p in COURSES_DIR.iterdir() if (p / "lessons").is_dir()))
def test_exercise_pages_of_a_lesson_are_consecutive(course):
    """تمارين الدرس في صفحات متتالية: الصفحة المتخطاة تعني أن السلسلة أكملت من مراجعة الوحدة، وترقيمها يبدأ من 1
    (كان ذلك في 2.9 و3.6 من ف1 و4.5 من ف2، 2026-12-15)."""
    skipped = {}
    for path in sorted((COURSES_DIR / course / "lessons").glob("lesson_*.json")):
        ranges = json.loads(path.read_text(encoding="utf-8")).get("exercise_pages") or []
        pages = [r["page"] for r in ranges]
        gaps = [(a, b) for a, b in zip(pages, pages[1:], strict=False) if b - a > 1]
        if gaps:
            skipped[path.stem] = gaps
    assert not skipped, (course, skipped)
