"""كل مثال من أمثلة دروس الثاني عشر ف2 التي لها مولّدات (الوحدتان 4 و5 بمهارات اعتمدها المالك في 2026-12-04) له صيغة
موضوعية على الأقل، وبند كل صيغة منه يصلح للشريحة بمحاولات `check_items._seeded_item` نفسها: منها بطاقة الخروج وبند
التحقق في الحصة، فلا يغيب مثال عن بنود حصته. الأمثلة من ملفات الدروس نفسها بلا الإثرائي في الخطة الفصلية، فدرس تُضاف
مولّداته يدخل هنا بأمثلته كلها دون تعديل القائمة."""

import pytest

from apps.curriculum.courses import GRADE12_S2_SLUG
from apps.knowledge.domain.contract import read_source
from apps.papers.domain.generators import REGISTRY, available_lessons, skill_example, variant_profile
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


# الأمثلة التي تمثيلها المعتمد «بياني» في الوحدة 5 (قرار المالك 2026-12-07): لكل منها صيغة موضوعية برسم معطى مسجلة بعد
# كل صيغ النص لمثالها، فتبقى الصيغة الأولى (بطاقة الخروج الافتراضية وتصحيح الصفوف القديمة) نصية والرسم أولًا بعدها
GRAPH_EXAMPLES = [
    ("5.2", 1),
    ("5.2", 2),
    ("5.2", 3),
    ("5.2", 4),
    ("5.2", 5),
    ("5.3", 1),
    ("5.3", 2),
    ("5.3", 3),
    ("5.3", 4),
    ("5.3", 5),
    ("5.4", 1),
    ("5.4", 2),
    ("5.4", 3),
    ("5.4", 4),
    ("5.5", 2),
    ("5.6", 5),
    # الوحدة 7 (قرار المالك 2026-12-07): تمثيلها المستوى المركب باسمي المحورين «حقيقي» و«تخيلي»
    ("7.2", 1),
    ("7.2", 2),
    ("7.2", 4),
    ("7.2", 5),
    ("7.3", 1),
    ("7.3", 3),
    ("7.4", 1),
    ("7.4", 4),
    ("7.4", 5),
    # الوحدة 6 (قرار المالك 2026-12-07): المتجهات في المستوى سهمًا وقطعًا وأقواسًا على شبكة مقياسها واحد
    ("6.1", 1),
    ("6.1", 4),
    ("6.1", 5),
    ("6.1", 6),
    ("6.2", 2),
    ("6.2", 3),
    ("6.2", 4),
    ("6.2", 5),
    ("6.3", 3),
    # الوحدة 8 (قرار المالك 2026-12-07): المساحة المظلّلة تحت المنحنى الطبيعي المعياري على محور الدرجة المعيارية
    ("8.4", 2),
    ("8.4", 4),
]


def test_every_graph_example_has_a_drawn_variant_registered_after_its_text_variants():
    for lesson, example in GRAPH_EXAMPLES:
        forms = [
            fn
            for fn in REGISTRY[GRADE12_S2_SLUG, lesson]
            if skill_example(GRADE12_S2_SLUG, lesson, fn.__name__) == example and variant_profile(fn)[1]
        ]
        drawn = [variant_profile(fn)[3] for fn in forms]
        assert any(drawn), (lesson, example)
        assert not drawn[0], (lesson, example)  # الصيغة الأولى نصية: بطاقة الخروج الافتراضية كما كانت
        first = drawn.index(True)
        assert not any(drawn[:first]) and all(drawn[first:]), (lesson, example)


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
