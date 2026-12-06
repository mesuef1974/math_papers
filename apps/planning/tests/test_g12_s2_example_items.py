"""كل مثال من أمثلة دروس الثاني عشر ف2 التي لها مولّدات (الوحدتان 4 و5 بمهارات اعتمدها المالك في 2026-12-04) له صيغة
موضوعية على الأقل، وبند كل صيغة منه يصلح للشريحة بمحاولات `check_items._seeded_item` نفسها: منها بطاقة الخروج وبند
التحقق في الحصة، فلا يغيب مثال عن بنود حصته. الأمثلة من ملفات الدروس نفسها بلا الإثرائي في الخطة الفصلية، فدرس تُضاف
مولّداته يدخل هنا بأمثلته كلها دون تعديل القائمة."""

import pytest

from apps.curriculum.courses import GRADE12_S2_SLUG
from apps.knowledge.domain.contract import read_source
from apps.papers.domain.generators import available_lessons
from apps.papers.domain.item_bank import example_variants, exit_ticket
from apps.planning.domain.check_items import SEED_TRIES, fits_slide

SEEDS = range(20)


def lesson_examples() -> list[tuple[str, int]]:
    source = read_source(GRADE12_S2_SLUG)
    plan = source.term_plan.to_domain(2)
    lessons = available_lessons(GRADE12_S2_SLUG) - set(plan.enrichment_lessons)
    return sorted(
        (profile.lesson, example.number)
        for profile in source.profiles
        if profile.lesson in lessons
        for example in profile.examples
        if example.number not in plan.enrichment_examples.get(profile.lesson, ())
    )


EXAMPLES = lesson_examples()


def test_units_four_to_eight_examples_are_all_covered():
    covered = {lesson for lesson, _ in EXAMPLES}
    assert {"4.1", "4.2", "4.3", "4.4", "4.5", "5.1", "5.2", "5.3", "5.4", "5.5", "5.6"} <= covered
    assert {"6.1", "6.2", "6.3", "6.4"} <= covered
    assert {"7.1", "7.2", "7.3", "7.4"} <= covered
    assert {"8.1", "8.2", "8.3", "8.4"} <= covered
    assert ("5.1", 6) in EXAMPLES and ("6.1", 6) in EXAMPLES and ("7.1", 6) in EXAMPLES
    assert ("6.3", 5) not in EXAMPLES  # مثال إثرائي في الخطة الفصلية


def fits_with_retries(lesson: str, example: int, variant: int, seed: int) -> bool:
    return any(
        fits_slide(exit_ticket(GRADE12_S2_SLUG, lesson, example, seed=seed + 2 * k, variant=variant))
        for k in range(SEED_TRIES)
    )


@pytest.mark.parametrize(("lesson", "example"), EXAMPLES, ids=[f"{lesson}-{n}" for lesson, n in EXAMPLES])
def test_every_example_has_variants_whose_items_fit_the_slide(lesson, example):
    count = example_variants(GRADE12_S2_SLUG, lesson, example)
    assert count >= 1, (lesson, example)
    for variant in range(count):
        assert all(fits_with_retries(lesson, example, variant, seed) for seed in SEEDS), (
            lesson,
            example,
            variant,
        )
