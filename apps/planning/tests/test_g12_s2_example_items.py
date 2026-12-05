"""كل مثال من أمثلة الوحدة 4 في الثاني عشر ف2 (الدروس 4.1 إلى 4.5، خمسة أمثلة لكل درس بمهارات اعتمدها المالك في
2026-12-04) له صيغة موضوعية على الأقل، وبند كل صيغة منه يصلح للشريحة بمحاولات `check_items._seeded_item` نفسها:
منها بطاقة الخروج وبند التحقق في الحصة، فلا يغيب مثال عن بنود حصته."""

import pytest

from apps.curriculum.courses import GRADE12_S2_SLUG
from apps.papers.domain.item_bank import example_variants, exit_ticket
from apps.planning.domain.check_items import SEED_TRIES, fits_slide

LESSONS = ("4.1", "4.2", "4.3", "4.4", "4.5")
EXAMPLES = range(1, 6)
SEEDS = range(20)


def fits_with_retries(lesson: str, example: int, variant: int, seed: int) -> bool:
    return any(
        fits_slide(exit_ticket(GRADE12_S2_SLUG, lesson, example, seed=seed + 2 * k, variant=variant))
        for k in range(SEED_TRIES)
    )


@pytest.mark.parametrize("example", EXAMPLES)
@pytest.mark.parametrize("lesson", LESSONS)
def test_every_unit_four_example_has_variants_whose_items_fit_the_slide(lesson, example):
    count = example_variants(GRADE12_S2_SLUG, lesson, example)
    assert count >= 1, (lesson, example)
    for variant in range(count):
        assert all(fits_with_retries(lesson, example, variant, seed) for seed in SEEDS), (
            lesson,
            example,
            variant,
        )
