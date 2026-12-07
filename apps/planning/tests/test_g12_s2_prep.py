"""تحضير 12 علمي ف2: حصص الوحدات التي اعتمد المالك أهدافها (prep/unit-<n>.json) تجتاز T2 وT2c، ووصف معاييرها يظهر."""

import json
from pathlib import Path

import pytest

from apps.knowledge.domain.unit_prep import approved_standards
from apps.planning.domain.prep_checks import PASS
from apps.planning.selectors import lesson_preps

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
# الكتاب)، فحصة لا مثال فيها غيرها تفشل T8؛ سدّ نقص منها يحذف سطره هنا
NO_PRACTICE = {("4.3", 5), ("5.5", 5), ("7.2", 3), ("8.1", 3)}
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
        # التمايز من صفوف practice التي اعتمدها المالك: يجتاز كل حصة فيها مثال له تمارين practice
        if any(e.practice for e in row.prep.examples):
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
