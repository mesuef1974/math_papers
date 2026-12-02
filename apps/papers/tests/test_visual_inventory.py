"""جرد المهارات البصرية بلا صيغة رسم (قرار المالك 2026-12-02).

المثال البياني: وسم «بياني» في تمثيلاته بالفهرس (العاشر) أو حقل `representation` (الثاني عشر)، خارج الدروس والأمثلة
الإثرائية. صيغة الرسم: صيغة مولّد مسجَّلة لمثاله تعيد `graph` أو `option_graphs` أو `answer_graph`.
`PENDING_VISUAL` جدول ثابت بما ليس له صيغة رسم بعد، ومطابق لجدول الجرد في `docs/grade10_figures_plan.md`:
إضافة صيغة رسم لمثال مدرج تُفشل الاختبار حتى يُحذف سطره ويُحدَّث جدول الوثيقة، ومثال بياني جديد بلا صيغة يُفشله باسمه.
"""

import random

import pytest

from apps.curriculum.courses import GRADE10_SLUG, GRADE12_SLUG
from apps.knowledge.domain.contract import read_source
from apps.papers.domain.generators import REGISTRY, SKILL_EXAMPLES

SEEDS = range(8)
GRAPHIC = "بياني"

# (الدرس، المثال) بلا صيغة رسم، المقيس على 8b4d1ca: العاشر 39 مثالًا بيانيًا اختباريًا، 20 لها صيغة رسم و19 بلا؛
# والثاني عشر 22 مثالًا، 6 لها و16 بلا. الأمثلة السبعة بلا مولّد أصلًا في قائمة المالك (2.5/5 و2.9/4 و3.3/1 و3.3/2
# و3.4/6 و3.5/4 و3.5/5) إثرائية في الخطة الفصلية للعاشر، فهي خارج النطاق بقاعدة الاستثناء نفسها، وكل ما في الجدول له مولّد.
PENDING_VISUAL: dict[str, frozenset[tuple[str, int]]] = {
    GRADE10_SLUG: frozenset(
        {
            ("1.1", 1),
            ("1.1", 5),
            ("1.2", 1),
            ("1.2", 2),
            ("1.2", 4),
            ("1.2", 5),
            ("1.3", 1),
            ("1.3", 4),
            ("2.1", 3),
            ("2.2", 4),
            ("2.5", 1),
            ("2.6", 2),
            ("2.6", 3),
            ("2.7", 3),
            ("2.8", 1),
            ("2.10", 1),
            ("2.10", 3),
            ("3.4", 3),
            ("3.4", 5),
        }
    ),
    GRADE12_SLUG: frozenset(
        {
            ("1.1", 2),
            ("1.1", 4),
            ("1.1", 5),
            ("1.1", 6),
            ("1.2", 5),
            ("1.4", 5),
            ("2.2", 5),
            ("2.3", 5),
            ("2.4", 5),
            ("3.1", 3),
            ("3.1", 4),
            ("3.2", 3),
            ("3.2", 4),
            ("3.2", 5),
            ("3.3", 2),
            ("3.3", 4),
        }
    ),
}


def graphic_examples(course: str) -> set[tuple[str, int]]:
    """الأمثلة البيانية الاختبارية: بياني في التمثيل، لا درس إثرائيًا ولا مثالًا إثرائيًا."""
    source = read_source(course)
    plan = source.term_plan.to_domain(source.course.semester)
    examinable = {ref.code for ref in source.lessons if ref.examinable}
    found = set()
    for profile in source.profiles:
        if profile.lesson not in examinable or profile.lesson in plan.enrichment_lessons:
            continue
        skipped = set(plan.enrichment_examples.get(profile.lesson, ()))
        for example in profile.examples:
            if GRAPHIC in example.representations and example.number not in skipped:
                found.add((profile.lesson, example.number))
    return found


def drawn_examples(course: str) -> set[tuple[str, int]]:
    """الأمثلة التي لها صيغة رسم: مسألة إحدى صيغها المسجَّلة بمثالها تحمل رسمًا أو خيارات رسوم أو رسم إجابة."""
    drawn = set()
    for (registered, lesson), fns in REGISTRY.items():
        if registered != course:
            continue
        for fn in fns:
            example = SKILL_EXAMPLES.get((course, lesson, fn.__name__))
            if example is None:
                continue
            for seed in SEEDS:
                problem = fn(random.Random(seed))  # noqa: S311 — بذور ثابتة لا أمنية
                if problem.graph is not None or problem.option_graphs or problem.answer_graph is not None:
                    drawn.add((lesson, example))
                    break
    return drawn


def pending(course: str) -> set[tuple[str, int]]:
    return graphic_examples(course) - drawn_examples(course)


def label(items) -> str:
    return " ".join(
        f"{lesson}/{n}" for lesson, n in sorted(items, key=lambda k: (*map(int, k[0].split(".")), k[1]))
    )


def test_inventory_counts():
    for course, expected in ((GRADE10_SLUG, (39, 20, 19)), (GRADE12_SLUG, (22, 6, 16))):
        graphic, pending_now = graphic_examples(course), pending(course)
        assert (len(graphic), len(graphic - pending_now), len(pending_now)) == expected, course
        assert len(PENDING_VISUAL[course]) == expected[2], course


def test_every_pending_example_has_a_generator():
    for course, table in PENDING_VISUAL.items():
        covered = {
            (lesson, n) for (registered, lesson, _), n in SKILL_EXAMPLES.items() if registered == course
        }
        assert table <= covered, f"{course}: {label(table - covered)}"


def test_pending_visual_matches_the_examples_without_a_drawing_formula():
    for course, table in PENDING_VISUAL.items():
        now = pending(course)
        added = now - table
        assert not added, (
            f"{course}: مثال بياني جديد بلا صيغة رسم، أضفه إلى PENDING_VISUAL والوثيقة: {label(added)}"
        )
        drawn = table - now
        assert not drawn, (
            f"{course}: صار لها صيغة رسم أو خرجت من النطاق، احذف سطرها من PENDING_VISUAL "
            f"وحدّث جدول الجرد في docs/grade10_figures_plan.md: {label(drawn)}"
        )


def test_guard_fails_when_a_drawing_formula_is_added_to_a_listed_example(monkeypatch):
    """الحارس نفسه: صيغة برسم تُسجَّل لمثال مدرج (1.1/1) تُفشل المطابقة باسمه."""
    drawn_fn = next(
        fn
        for fn in REGISTRY[(GRADE10_SLUG, "1.1")]
        if fn(random.Random(0)).graph is not None  # noqa: S311 — بذرة ثابتة لا أمنية
    )

    def added_variant(rng):
        return drawn_fn(rng)

    key = (GRADE10_SLUG, "1.1")
    monkeypatch.setitem(REGISTRY, key, [*REGISTRY[key], added_variant])
    monkeypatch.setitem(SKILL_EXAMPLES, (*key, "added_variant"), 1)
    assert ("1.1", 1) not in pending(GRADE10_SLUG)
    with pytest.raises(AssertionError, match="1.1/1"):
        test_pending_visual_matches_the_examples_without_a_drawing_formula()


def test_guard_fails_on_a_graphic_example_missing_from_the_table(monkeypatch):
    """مثال بياني بلا صيغة وليس في الجدول يُفشل الحارس برسالة تسمّيه (يُمحى سطر مدرج فيبدو الحاضر جديدًا)."""
    monkeypatch.setitem(PENDING_VISUAL, GRADE10_SLUG, PENDING_VISUAL[GRADE10_SLUG] - {("2.10", 3)})
    with pytest.raises(AssertionError, match="2.10/3"):
        test_pending_visual_matches_the_examples_without_a_drawing_formula()
