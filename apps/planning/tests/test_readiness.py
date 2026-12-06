"""خريطة الجاهزية (M4.1، قرار المالك 2026-12-05): خانة جدول المواصفات × شعبة المعلم من نتائج البنود بدرس الخانة ومستواها.

النسبة تطابق النتائج المدخلة، والخانة بلا نتيجة «لم تُقَس» لا صفر، وشعب معلم آخر لا تظهر، والإدخال يحفظ مستوى البند من
البنك، وأمر ملء المستوى للصفوف القديمة idempotent. وشعب الخريطة ما له نتائج في مقرر الجدول (قرار المالك 2026-12-05).

خطة المراجعة (M4.2، قرار المالك 2026-12-05): آخر N أيام تدريس قبل الاختبار من التقويم بلا إغلاق ولا يوم فاقد، وما قبل
اليوم يسقط؛ ووقتها كله دقائق لكل درس بوزن درجة خاناته × ضعف الشعبة فيها بأكبر الباقي، والتي لم تُقَس بمتوسط ضعف الشعبة.
"""

from datetime import date, timedelta
from fractions import Fraction

import pytest
from django.core.management import call_command

from apps.core.models import AuditLog
from apps.core.tests.support import ensure_school_teacher
from apps.curriculum.courses import GRADE10_SLUG, GRADE12_SLUG
from apps.curriculum.models import Blueprint, Lesson
from apps.papers.domain.generators import ERROR_KINDS
from apps.papers.domain.item_bank import exit_ticket_named
from apps.planning import selectors, services
from apps.planning.domain import review_plan as rp
from apps.planning.domain.calendar_engine import Closure, Term, teaching_days
from apps.planning.domain.item_results import Entry
from apps.planning.domain.readiness import Cell, Reading, Tally, readiness
from apps.planning.domain.semester_plan import term_for_plan
from apps.planning.models import ItemResult, SectionStudent

BLUEPRINT = "g10-s1-2026-27-final"
LESSON = "1.1"
FIRST, SECOND, OTHER = "10/1", "10/2", "10/9"
WRONG = next(iter(ERROR_KINDS))
PASSWORD = "Jahiziya-Kharita-2026"  # pragma: allowlist secret


def results(
    owner, section: str, lesson: str, level: str | None, marks: list[bool], course: str = GRADE10_SLUG
) -> None:
    """نتائج مدخلة مباشرة بمستوى معلوم: طالب لكل علامة، وبذرة مختلفة لكل صف."""
    record = Lesson.objects.get(course__slug=course, code=lesson)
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
    return ensure_school_teacher("teacher1", PASSWORD)[0]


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
    other = ensure_school_teacher("teacher2", PASSWORD)[0]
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


@pytest.mark.usefixtures("loaded_courses")
def test_map_shows_only_sections_with_results_in_its_course(teacher, entered):
    twelve = Lesson.objects.filter(course__slug=GRADE12_SLUG).order_by("code").first()
    results(teacher, "12/1", twelve.code, "K", [True], course=GRADE12_SLUG)
    SectionStudent.objects.create(
        owner=teacher, section="10/5", enrollment_no="9999", first_name="ب", last_name="ج"
    )
    assert selectors.readiness_map(teacher, BLUEPRINT)["sections"] == [FIRST, SECOND]
    assert selectors.course_sections(teacher, twelve.course) == ["12/1"]


# ───── خطة المراجعة (M4.2) ─────


def reading(cell: Cell, correct: int, total: int) -> tuple[Cell, Reading]:
    return cell, Reading(correct, total)


def ministry_days() -> tuple[list[date], date]:
    """أيام تدريس فصل الجدول كما يراها محرك التقويم (الخطة الفصلية وأيامها الفاقدة) وحد الاختبار النهائي."""
    term = selectors.calendar_terms("2026-2027")["t1"]
    plan = selectors.term_plan(GRADE10_SLUG)
    lost = [Closure(d, d, "other") for d in plan.lost_days]
    before = rp.exam_boundary(term, "final")
    return [d for d in teaching_days(term_for_plan(term, plan), lost) if d < before], before


@pytest.mark.usefixtures("loaded_courses")
def test_review_plan_respects_calendar(teacher, entered):
    """أربعون حصة قبل الاختبار النهائي (من أواخر سبتمبر): تعبر إجازة منتصف الفصل وأيام الخطة الفاقدة فلا تقع فيها، وكلها
    أيام دوام بعد اليوم وقبل الاختبار، وهي آخر أربعين يوم تدريس قبله، ووقتها كله موزَّع: حصة كاملة لكل يوم."""
    today = date(2026, 9, 1)
    plan = selectors.review_plan(teacher, BLUEPRINT, FIRST, today, periods=40)
    days = [date.fromisoformat(p["date"]) for p in plan["periods"]]
    teaching, before = ministry_days()
    assert plan["exam_before"] == before.isoformat()
    assert days == teaching[-40:] and plan["shortfall"] == 0
    term = selectors.calendar_terms("2026-2027")["t1"]
    breaks = [c for c in term.closures if c.kind in ("break", "holiday")]
    assert breaks and min(days) < breaks[0].start and max(days) > breaks[0].end  # الخطة تعبر الإجازة فعلًا
    lost = selectors.term_plan(GRADE10_SLUG).lost_days
    for day in days:
        assert today <= day < before and day.weekday() in term.weekdays, day
        assert not any(c.covers(day) for c in breaks) and day not in lost, day
    assert all(sum(b["minutes"] for b in p["blocks"]) == 45 for p in plan["periods"])
    assert sum(lesson["minutes"] for lesson in plan["lessons"]) == 40 * 45


@pytest.mark.usefixtures("loaded_courses")
def test_review_plan_defaults_to_plan_review_periods_and_drops_past_days(teacher, entered):
    teaching, _ = ministry_days()
    last_two = teaching[-2:]
    early = selectors.review_plan(teacher, BLUEPRINT, FIRST, date(2026, 11, 1))
    assert early["requested"] == selectors.term_plan(GRADE10_SLUG).periods_of("review:final") == 2
    assert [p["date"] for p in early["periods"]] == [d.isoformat() for d in last_two]
    late = selectors.review_plan(teacher, BLUEPRINT, FIRST, last_two[1])
    assert [p["date"] for p in late["periods"]] == [last_two[1].isoformat()] and late["shortfall"] == 1
    gone = selectors.review_plan(teacher, BLUEPRINT, FIRST, last_two[1] + timedelta(days=1))
    assert gone["periods"] == [] and gone["shortfall"] == 2 and gone["reason"] == rp.NO_DAYS


@pytest.mark.usefixtures("loaded_courses")
def test_midterm_review_ends_before_the_exam_closure(teacher, entered):
    """منتصف الفصل: الحد بداية إغلاق الاختبارات في التقويم (13 أكتوبر) ولو كانت الخطة تعقد حصصًا فيه، فالحصتان قبله."""
    final = Blueprint.objects.get(slug=BLUEPRINT)
    Blueprint.objects.create(
        slug="g10-s1-test-midterm",
        course=final.course,
        title="منتصف الفصل",
        academic_year=final.academic_year,
        semester=final.semester,
        assessment="midterm",
        total_marks=0,
    )
    plan = selectors.review_plan(teacher, "g10-s1-test-midterm", FIRST, date(2026, 10, 1))
    term = selectors.calendar_terms("2026-2027")["t1"]
    exam = min(c.start for c in term.closures if c.kind == "exam")
    assert plan["exam_before"] == exam.isoformat() == "2026-10-13"
    assert plan["requested"] == selectors.term_plan(GRADE10_SLUG).periods_of("review:midterm") == 2
    assert plan["days"] == ["2026-10-11", "2026-10-12"]


@pytest.mark.usefixtures("loaded_courses")
def test_review_plan_weighs_the_sections_results(teacher, entered):
    """الشعبة الأولى أخطأت في الدرس 1.1 بعض الخطأ فينال وزنه من نتائجها، وبقية الدروس لم تُقَس فتأخذ متوسط ضعفها."""
    plan = selectors.review_plan(teacher, BLUEPRINT, FIRST, date(2026, 11, 1))
    lessons = {lesson["lesson"]: lesson for lesson in plan["lessons"]}
    assert lessons[LESSON]["measured"] and not any(v["measured"] for k, v in lessons.items() if k != LESSON)
    measured = [c["weakness"] for c in lessons[LESSON]["cells"] if c["rate"] is not None]
    prior = pytest.approx(sum(measured) / len(measured))
    assert all(c["weakness"] == prior for k, v in lessons.items() if k != LESSON for c in v["cells"])
    assert "سالم" not in str(plan) and "المري" not in str(plan)


@pytest.mark.usefixtures("loaded_courses")
def test_review_plan_refuses_other_sections_and_unknown_blueprints(teacher, entered):
    other = ensure_school_teacher("teacher2", PASSWORD)[0]
    results(other, OTHER, LESSON, "K", [True])
    with pytest.raises(selectors.SectionNotOwnedError):
        selectors.review_plan(teacher, BLUEPRINT, OTHER, date(2026, 11, 1))
    with pytest.raises(selectors.ResultsNotFoundError):
        selectors.review_plan(teacher, "no-such-blueprint", FIRST, date(2026, 11, 1))


def test_minutes_follow_marks_and_weakness():
    """الوزن درجة × ضعف: 2.1 (4 × ½) و2.3 (2 × 1) متساويان وأثقل من 2.2 (2 × ½)، والمتقن 2.4 بلا وقت. ثماني عشرة وحدة
    لحصتين: 7.2 و3.6 و7.2 بأكبر الباقي 7 و4 و7، ثم الرصّ بالأضعف أولًا والتعادل بترتيب الجدول."""
    readings = [
        reading(Cell(1, 1, "2.1", "mcq", 4, "K"), 1, 2),
        reading(Cell(2, 1, "2.2", "mcq", 2, "K"), 1, 2),
        reading(Cell(3, 1, "2.3", "mcq", 2, "A"), 0, 2),
        reading(Cell(4, 1, "2.4", "essay", 4, "R"), 2, 2),
    ]
    days = (date(2027, 3, 16), date(2027, 3, 17))
    plan = rp.review_plan(readings, days, 2)
    assert [(s.lesson, s.minutes) for s in plan.lessons] == [
        ("2.1", 35),
        ("2.3", 35),
        ("2.2", 20),
        ("2.4", 0),
    ]
    assert [(p.day, [(b.lesson, b.minutes) for b in p.blocks]) for p in plan.periods] == [
        (days[0], [("2.1", 35), ("2.3", 10)]),
        (days[1], [("2.3", 25), ("2.2", 20)]),
    ]
    assert plan.reason == "" and plan.shortfall == 0
    assert rp.review_plan(readings, days, 2) == plan  # حتمي


def test_unmeasured_cell_takes_the_section_mean_weakness():
    readings = [
        reading(Cell(1, 1, "2.1", "mcq", 2, "K"), 1, 4),
        reading(Cell(2, 1, "2.2", "mcq", 2, "K"), 3, 4),
        reading(Cell(3, 1, "2.3", "mcq", 2, "A"), 0, 0),
    ]
    weights = rp.weigh(readings)
    assert [w.weakness for w in weights] == [Fraction(3, 4), Fraction(1, 4), Fraction(1, 2)]
    assert [w.measured for w in weights] == [True, True, False]


def test_nothing_measured_plans_by_marks_alone():
    readings = [
        reading(Cell(1, 1, "1.1", "essay", 6, "A"), 0, 0),
        reading(Cell(2, 1, "1.2", "mcq", 3, "K"), 0, 0),
    ]
    plan = rp.review_plan(readings, (date(2027, 3, 16),), 1)
    assert [(s.lesson, s.minutes, s.measured) for s in plan.lessons] == [
        ("1.1", 30, False),
        ("1.2", 15, False),
    ]


def test_empty_plans_say_why():
    cell = Cell(1, 1, "1.1", "mcq", 2, "K")
    day = (date(2027, 3, 16),)
    assert rp.review_plan([reading(cell, 0, 1)], (), 2).reason == rp.NO_DAYS
    assert rp.review_plan([reading(cell, 0, 1)], (), 0).reason == rp.NO_PERIODS
    mastered = rp.review_plan([reading(cell, 1, 1)], day, 1)
    assert mastered.reason == rp.ALL_MASTERED and mastered.periods == () and mastered.lessons[0].minutes == 0


def test_apportion_sums_exactly_and_breaks_ties_by_order():
    assert rp.apportion([Fraction(1)] * 3, 2) == [1, 1, 0]
    assert rp.apportion([Fraction(0), Fraction(0)], 9) == [0, 0]
    shares = rp.apportion([Fraction(n, 7) for n in (5, 3, 3, 1, 0)], 27)
    assert sum(shares) == 27 and shares[-1] == 0


def test_exam_boundary_and_review_days_follow_the_calendar():
    term = Term(
        "t2",
        "الفصل الثاني",
        date(2027, 3, 1),
        date(2027, 4, 15),
        (
            Closure(date(2027, 3, 21), date(2027, 3, 30), "exam"),
            Closure(date(2027, 3, 14), date(2027, 3, 15), "holiday"),
        ),
    )
    assert rp.exam_boundary(term, "midterm") == date(2027, 3, 21)
    assert rp.exam_boundary(term, "final") == rp.exam_boundary(term, "makeup") == date(2027, 4, 16)
    assert rp.exam_boundary(Term("t2", "", date(2027, 3, 1), date(2027, 4, 15)), "midterm") is None
    lost = [Closure(date(2027, 3, 17), date(2027, 3, 17))]  # الأربعاء
    # 1 مارس 2027 اثنين: قبل الاختبار (الأحد 21) تسقط عطلة 14 و15 والفاقد 17 والجمعة والسبت
    expected = (date(2027, 3, 10), date(2027, 3, 11), date(2027, 3, 16), date(2027, 3, 18))
    assert rp.review_days(term, date(2027, 3, 21), 4, date(2027, 3, 1), lost) == expected
    assert rp.review_days(term, date(2027, 3, 21), 4, date(2027, 3, 16), lost) == expected[2:]
    assert rp.review_days(term, date(2027, 3, 21), 0, date(2027, 3, 1), lost) == ()


def test_reading_mastery_uses_the_feedback_thresholds():
    """فئة الخانة في صفحة الجاهزية بعتبتي حلقة ما بعد الحصة نفسيهما (مصدر واحد)، و«لم تُقَس» بلا فئة."""
    from apps.planning.domain.feedback import DEVELOPING_AT, MASTERED_AT, mastery_level

    assert Reading(0, 0).mastery is None
    for correct, total in [(4, 5), (3, 5), (1, 2), (2, 5), (0, 3), (5, 5)]:
        assert Reading(correct, total).mastery == mastery_level(correct / total)
    assert Reading(4, 5).mastery == "mastered" and MASTERED_AT == 0.8
    assert Reading(1, 2).mastery == "developing" and DEVELOPING_AT == 0.5
    assert Reading(2, 5).mastery == "not_yet"
