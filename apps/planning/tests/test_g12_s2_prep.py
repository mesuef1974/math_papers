"""تحضير 12 علمي ف2: حصص الوحدات التي اعتمد المالك أهدافها (prep/unit-<n>.json) تجتاز T2 وT2c، ووصف معاييرها يظهر."""

import json
from pathlib import Path

import pytest

from apps.knowledge.domain.unit_prep import approved_standards
from apps.papers.domain.generators import REGISTRY, skill_example, variant_profile
from apps.planning.domain.check_items import period_items
from apps.planning.domain.deck import build_period_deck
from apps.planning.domain.deck_checks import check_deck
from apps.planning.domain.lesson_package import (
    ADVANCED,
    BASIC,
    HIGH_LEVELS,
    HOMEWORK,
    LOW_LEVELS,
    GeneratedEntry,
    package_problems,
)
from apps.planning.domain.prep import DIFFERENTIATION_SIZE, GENERATED_PRACTICE, generated_text
from apps.planning.domain.prep_checks import PASS
from apps.planning.domain.run_sheet import mentioned_kinds
from apps.planning.selectors import blocked_exercises, lesson_preps, period_package, period_sheet

from .test_period_deck import fake_clips

pytestmark = pytest.mark.usefixtures("loaded_courses")

COURSE = "g12-sci-s2"
# الوحدات 4 إلى 8 اعتمدها المالك في 2026-12-05؛ الوحدة 8 بلا حصص حتى تصل خطة 2026-2027
APPROVED_UNITS = {4, 5, 6, 7, 8}
# أمثلة كل درس في الوحدات الموزعة على حصصه؛ المثال 6.3/5 إثرائي فلا يوزَّع
EXAMPLES = {
    **dict.fromkeys(("4.1", "4.2", "4.3", "4.4", "4.5"), 5),
    **{"5.1": 6, "5.2": 5, "5.3": 5, "5.4": 4, "5.5": 5, "5.6": 5},
    **{"6.1": 6, "6.2": 5, "6.3": 4, "6.4": 5},
    **{"7.1": 6, "7.2": 5, "7.3": 4, "7.4": 5},
}
# أمثلة لم يُربط بها تمرين من قسم «تمارين» في الربط الذي اعتمده المالك (2026-12-07، `exercise_manual.json` في مجلد
# الكتاب)؛ سدّ نقص منها يحذف سطره هنا. ثلاثة منها تمايزها وواجبها مسائل مولّدة (`GENERATED_PRACTICE`، قرار المالك
# 2026-12-07)، و8.1/3 خارج الخطة المؤقتة فلا حصة له
NO_PRACTICE = {("4.3", 5), ("5.5", 5), ("7.2", 3), ("8.1", 3)}
UNPLANNED_GAPS = {("8.1", 3)}
# حصص الأمثلة المعلنة: حصة المثال نفسه والحصة الأخيرة لدرسه (تراجع أمثلته كلها)
GENERATED_PERIODS = {("4.3", 3), ("4.3", 4), ("5.5", 4), ("5.5", 5), ("7.2", 2), ("7.2", 5)}
LESSONS = Path(__file__).resolve().parents[3] / "apps" / "knowledge" / "data" / "courses" / COURSE / "lessons"


def test_approved_units_pass_objectives_and_approval():
    """عدد الحصص من الخطة المؤقتة (2025-2026 مزاحة): 20 للوحدة 4 و25 للوحدة 5 و20 للوحدة 6 و20 للوحدة 7
    ولا شيء للوحدة 8 الخارجة عنها، والأخيرة لتدريبات الدرس بلا مثال."""
    preps = [row for row in lesson_preps(COURSE) if row.prep.unit in APPROVED_UNITS]
    assert len(preps) == 85
    for row in preps:
        by = {r.code: r for r in row.checks}
        assert by["T2"].status == PASS, (row.prep.lesson, row.prep.k, by["T2"])
        assert by["T2c"].status == PASS, (row.prep.lesson, row.prep.k, by["T2c"])
        # التمايز من صفوف practice التي اعتمدها المالك، وللأمثلة المعلنة مسائل مولّدة: يجتاز كل حصة
        assert by["T8"].status == PASS, (row.prep.lesson, row.prep.k, by["T8"])
    placed: dict[str, list[int]] = {}
    for row in preps:
        placed.setdefault(row.prep.lesson, []).extend(e.n for e in row.prep.examples)
    assert placed == {lesson: list(range(1, n + 1)) for lesson, n in EXAMPLES.items()}


def test_examples_without_practice_rows_are_exactly_the_known_gaps():
    """كل مثال في دروس المقرر له صف practice إلا `NO_PRACTICE`، فلا يتسع النقص ولا يبقى في القائمة مثال سُدّ نقصه."""
    missing = set()
    for path in sorted(LESSONS.glob("lesson_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        linked = {g["example"] for g in data["exercise_groups"] if g.get("kind") == "practice"}
        missing |= {(data["lesson"], e["number"]) for e in data["examples"] if e["number"] not in linked}
    assert missing == NO_PRACTICE


def test_standards_of_the_approved_units_appear():
    unit4 = {"12A.5.1", "12A.5.2", "12A.5.4", "12A.5.5", "12A.5.6", "12A.5.7"}
    unit5 = {"12A.5.3", "12A.6.1", "12A.6.2", "12A.4.4", "12A.6.3", "12A.6.4", "12A.6.5", "12A.6.6"}
    unit6 = {"12A.7.1", "12A.7.2", "12A.7.5", "12A.7.4", "12A.7.8", "12A.7.6", "12A.7.7"}
    unit7 = {"12A.1.1", "12A.1.2", "12A.1.4", "12A.1.3", "12A.1.5", "12A.1.7", "12A.1.6"}
    unit8 = {
        "12A.8.1",
        "12A.8.2",
        "12A.8.3",
        "12A.9.1",
        "12A.9.2",
        "12A.9.3",
        "12A.9.4",
        "12A.10.1",
        "12A.10.2",
        "12A.10.3",
    }
    codes = unit4 | unit5 | unit6 | unit7 | unit8
    assert set(approved_standards(COURSE)) == codes


def test_declared_examples_are_the_planned_gaps():
    """الأمثلة المعلنة هي أمثلة النقص التي لها حصص: لا يتسع الثابت لمثال له تمارين، ولا يبقى نقص مخطَّط بلا مسائل."""
    declared = {(lesson, n) for lesson, numbers in GENERATED_PRACTICE[COURSE].items() for n in numbers}
    assert declared == NO_PRACTICE - UNPLANNED_GAPS


def _levels(lesson: str, n: int) -> set[str]:
    fns = [fn for fn in REGISTRY[(COURSE, lesson)] if skill_example(COURSE, lesson, fn.__name__) == n]
    return {level for fn in fns for level in variant_profile(fn)[0]}


def test_generated_practice_prints_two_levels_and_one_homework_problem():
    """لكل مثال معلن في حصصه: ثلاث مسائل لكل مسار من صيغه، الأساسي بأدنى مستوياته والمتقدم بأعلاها (مستويان
    مختلفان)، ومسألة واجب واحدة بالأدنى؛ ومعايير الباقة B1 إلى B6 ناجحة، وT9 لا ينبّه له. يفشل إن نفدت صيغة فنزلت
    مسألة إلى مستوى آخر أو نقص عددها."""
    rows = lesson_preps(COURSE)
    found = {(row.prep.lesson, row.prep.k) for row in rows if row.prep.generated_practice}
    assert found == GENERATED_PERIODS
    for row in rows:
        prep = row.prep
        if not prep.generated_practice:
            continue
        siblings = [r for r in rows if r.prep.lesson == prep.lesson]
        package = period_package(row, siblings)
        blocked = blocked_exercises(COURSE, prep.lesson)
        problems = package_problems(prep, period_items(prep), package, blocked)
        assert not any(problems.values()), (prep.lesson, prep.k, problems)
        t9 = next(r for r in row.checks if r.code == "T9")
        for n in prep.generated_practice:
            levels = _levels(prep.lesson, n)
            low = next(level for level in LOW_LEVELS if level in levels)
            high = next(level for level in HIGH_LEVELS if level in levels)
            assert low != high, (prep.lesson, n, levels)
            for kind, count, level in (
                (BASIC, DIFFERENTIATION_SIZE, low),
                (ADVANCED, DIFFERENTIATION_SIZE, high),
                (HOMEWORK, 1, low),
            ):
                sheet = package.sheet(kind)
                assert sheet is not None, (prep.lesson, prep.k, kind)
                own = [e for e in sheet.entries if isinstance(e, GeneratedEntry) and e.example == n]
                assert [e.problem.level for e in own] == [level] * count, (prep.lesson, prep.k, kind)
            assert not any(f"المثال {n}:" in detail for detail in t9.details), (prep.lesson, prep.k)


def test_generated_practice_reaches_the_deck_the_prep_sheet_and_the_cover_pack():
    """الشريحة وسطر التحضير يحيلان إلى ورقتي المسارين وورقة الواجب، والعرض يجتاز معاييره (S11: عمقها في
    الملاحظات)، وسير الحصة يذكر الأوراق فتدخل حزمة البديل."""
    rows = [row for row in lesson_preps(COURSE) if (row.prep.lesson, row.prep.k) in GENERATED_PERIODS]
    for row in rows:
        prep = row.prep
        clips = fake_clips(prep)
        deck = build_period_deck(prep, clips)
        failed = [(r.code, r.details) for r in check_deck(deck, prep, clips, row.checks) if r.status != PASS]
        assert not failed, (prep.lesson, prep.k, failed)
        tiers = next(s for s in deck.slides if s.kind == "differentiation")
        homework = next(s for s in deck.slides if s.kind == "homework")
        assert generated_text(prep) in tiers.bullets
        assert generated_text(prep, homework=True) in homework.bullets
    sheet = period_sheet(COURSE, "4.3", 3)
    assert generated_text(rows[0].prep, homework=True) in sheet.homework
    assert generated_text(rows[0].prep) in sheet.basic and generated_text(rows[0].prep) in sheet.advanced
    assert any(generated_text(rows[0].prep) in o.check_activity for o in sheet.objectives)
    assert set(mentioned_kinds(sheet)) == {BASIC, ADVANCED, HOMEWORK}
