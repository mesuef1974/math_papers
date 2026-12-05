"""خريطة الجاهزية (M4.1، قرار المالك 2026-12-05): خانة جدول المواصفات × شعبة المعلم من نتائج البنود بدرس الخانة ومستواها.

النسبة تطابق النتائج المدخلة، والخانة بلا نتيجة «لم تُقَس» لا صفر، وشعب معلم آخر لا تظهر، والإدخال يحفظ مستوى البند من
البنك، وأمر ملء المستوى للصفوف القديمة idempotent.
"""

import pytest
from django.core.management import call_command

from apps.core.models import AuditLog
from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import Lesson
from apps.papers.access import ensure_teacher
from apps.papers.domain.generators import ERROR_KINDS
from apps.papers.domain.item_bank import exit_ticket_named
from apps.planning import selectors, services
from apps.planning.domain.item_results import Entry
from apps.planning.domain.readiness import Cell, Tally, readiness
from apps.planning.models import ItemResult, SectionStudent

BLUEPRINT = "g10-s1-2026-27-final"
LESSON = "1.1"
FIRST, SECOND, OTHER = "10/1", "10/2", "10/9"
WRONG = next(iter(ERROR_KINDS))
PASSWORD = "Jahiziya-Kharita-2026"  # pragma: allowlist secret


def results(owner, section: str, lesson: str, level: str | None, marks: list[bool]) -> None:
    """نتائج مدخلة مباشرة بمستوى معلوم: طالب لكل علامة، وبذرة مختلفة لكل صف."""
    record = Lesson.objects.get(course__slug=GRADE10_SLUG, code=lesson)
    start = ItemResult.objects.count()
    for n, correct in enumerate(marks, start=start + 1):
        student, _ = SectionStudent.objects.get_or_create(
            owner=owner,
            section=section,
            enrollment_no=f"{n:04d}",
            defaults={"first_name": "سالم", "last_name": "المري"},
        )
        ItemResult.objects.create(
            student=student,
            lesson=record,
            example=1,
            seed=n,
            choice=0,
            correct=correct,
            error_kind="" if correct else WRONG,
            level=level,
        )


def cells_of(board: dict) -> dict[tuple[int, int], dict]:
    return {(c["question"], c["position"]): c for c in board["cells"]}


@pytest.fixture
def teacher(db):
    return ensure_teacher("teacher1", PASSWORD)[0]


@pytest.fixture
def entered(teacher):
    """الشعبة الأولى: في 1.1 ثلاث نتائج سهلة (صحيحتان) وواحدة متوسطة خاطئة؛ والثانية سهلة واحدة خاطئة."""
    results(teacher, FIRST, LESSON, "K", [True, False, True])
    results(teacher, FIRST, LESSON, "A", [False])
    results(teacher, SECOND, LESSON, "K", [False])
    return {(LESSON, "K"): {FIRST: (2, 3), SECOND: (0, 1)}, (LESSON, "A"): {FIRST: (0, 1)}}


@pytest.mark.usefixtures("loaded_courses")
def test_cell_rates_match_results(teacher, entered):
    board = selectors.readiness_map(teacher, BLUEPRINT)
    assert board["sections"] == [FIRST, SECOND]
    measured = [c for c in board["cells"] if (c["lesson"], c["level"]) in entered]
    assert measured, "الجدول بلا خانة في الدرس 1.1 بمستوى أُدخلت نتائجه: الاختبار لا يقيس شيئًا"
    for cell in board["cells"]:
        expected = entered.get((cell["lesson"], cell["level"]), {})
        for section in (FIRST, SECOND):
            correct, total = expected.get(section, (0, 0))
            reading = cell["sections"][section]
            assert (reading["correct"], reading["total"]) == (correct, total), (cell["question"], section)
            assert reading["rate"] == (correct / total if total else None), (cell["question"], section)


@pytest.mark.usefixtures("loaded_courses")
def test_unmeasured_cell_is_none_not_zero(teacher, entered):
    board = selectors.readiness_map(teacher, BLUEPRINT)
    easy = next(c for c in board["cells"] if (c["lesson"], c["level"]) == (LESSON, "K"))
    assert easy["sections"][SECOND]["rate"] == 0.0  # قيست وكل نتائجها خاطئة
    untouched = [c for c in board["cells"] if c["lesson"] != LESSON]
    assert untouched and all(s["rate"] is None for c in untouched for s in c["sections"].values())


@pytest.mark.usefixtures("loaded_courses")
def test_other_teachers_sections_and_results_stay_out(teacher, entered):
    other = ensure_teacher("teacher2", PASSWORD)[0]
    results(other, OTHER, LESSON, "K", [True, True])
    results(other, FIRST, LESSON, "K", [True])  # الاسم نفسه شعبة منفصلة لكل معلم
    mine = selectors.readiness_map(teacher, BLUEPRINT)
    assert OTHER not in mine["sections"]
    easy = next(c for c in mine["cells"] if (c["lesson"], c["level"]) == (LESSON, "K"))
    assert (easy["sections"][FIRST]["correct"], easy["sections"][FIRST]["total"]) == (2, 3)
    theirs = selectors.readiness_map(other, BLUEPRINT)
    assert theirs["sections"] == [FIRST, OTHER]
    easy = next(c for c in theirs["cells"] if (c["lesson"], c["level"]) == (LESSON, "K"))
    assert easy["sections"][FIRST]["rate"] == 1.0


@pytest.mark.usefixtures("loaded_courses")
def test_unknown_blueprint_is_not_found(teacher):
    with pytest.raises(selectors.ResultsNotFoundError):
        selectors.readiness_map(teacher, "no-such-blueprint")


def test_cell_without_level_counts_every_level_and_essay_uses_its_level():
    cells = [
        Cell(1, 1, "2.1", "mcq", 2, None),
        Cell(2, 1, "2.1", "essay", 6, "A"),
        Cell(3, 1, "2.2", "mcq", 2, "R"),
    ]
    tallies = [
        Tally("10/1", "2.1", "K", 3, 4),
        Tally("10/1", "2.1", "A", 1, 2),
        Tally("10/1", "2.1", None, 1, 1),  # صف قديم لم يُملأ مستواه: يدخل الخانة بلا مستوى وحدها
        Tally("10/1", "2.2", "A", 2, 2),
    ]
    any_level, essay, higher = readiness(cells, tallies, ["10/1", "10/2"])
    assert (any_level.sections["10/1"].correct, any_level.sections["10/1"].total) == (5, 7)
    assert essay.sections["10/1"].rate == 0.5
    assert higher.sections["10/1"].rate is None  # في الدرس نتائج لكن لا بمستوى الخانة
    assert all(m.sections["10/2"].rate is None for m in (any_level, essay, higher))


@pytest.mark.usefixtures("loaded_courses")
def test_entry_stores_the_item_level_and_fills_an_old_row(teacher):
    def enter(choice: int) -> ItemResult:
        services.record_item_results(
            teacher, GRADE10_SLUG, LESSON, FIRST, [Entry("1001", "سالم", "المري", 2, 3, choice)]
        )
        return ItemResult.objects.get()

    row = enter(0)
    assert row.level == exit_ticket_named(GRADE10_SLUG, LESSON, 2, seed=3, variant=row.variant).level
    assert row.level in {"K", "A", "R"}
    ItemResult.objects.update(level=None)  # صف حُفظ قبل حفظ المستوى
    assert enter(0).level == row.level  # إعادة الإدخال نفسه تملؤه


@pytest.mark.usefixtures("loaded_courses")
def test_fill_result_levels_is_idempotent(teacher):
    services.record_item_results(
        teacher, GRADE10_SLUG, LESSON, FIRST, [Entry("1001", "سالم", "المري", 2, 3, 0)]
    )
    expected = ItemResult.objects.get().level
    ItemResult.objects.update(level=None)
    results(teacher, FIRST, LESSON, None, [True])
    ItemResult.objects.filter(seed__lt=3).update(
        variant="removed_variant"
    )  # صيغة حُذفت من البنك: تبقى بلا مستوى

    assert services.fill_result_levels(write=False) == services.LevelsFilled(1, 1)
    assert not ItemResult.objects.exclude(level=None).exists()
    call_command("fill_result_levels")
    assert ItemResult.objects.get(seed=3).level == expected
    assert ItemResult.objects.get(variant="removed_variant").level is None
    audit = AuditLog.objects.get(action="results.fill_levels")
    assert audit.payload == {"filled": 1, "missing": 1}
    assert services.fill_result_levels() == services.LevelsFilled(0, 1)
    assert AuditLog.objects.filter(action="results.fill_levels").count() == 1
