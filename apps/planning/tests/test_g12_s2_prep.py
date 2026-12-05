"""تحضير 12 علمي ف2: حصص الوحدات التي اعتمد المالك أهدافها (prep/unit-<n>.json) تجتاز T2 وT2c، ووصف معاييرها يظهر."""

import pytest

from apps.knowledge.domain.unit_prep import approved_standards
from apps.planning.domain.prep_checks import PASS
from apps.planning.selectors import lesson_preps

pytestmark = pytest.mark.usefixtures("loaded_courses")

COURSE = "g12-sci-s2"
APPROVED_UNITS = {4}  # الوحدة 4 اعتمدها المالك في 2026-12-05


def test_approved_units_pass_objectives_and_approval():
    """عدد الحصص من الخطة المؤقتة (2025-2026 مزاحة): أربع لكل درس، والأخيرة لتدريبات الدرس بلا مثال."""
    preps = [row for row in lesson_preps(COURSE) if row.prep.unit in APPROVED_UNITS]
    assert len(preps) == 20
    for row in preps:
        by = {r.code: r for r in row.checks}
        assert by["T2"].status == PASS, (row.prep.lesson, row.prep.k, by["T2"])
        assert by["T2c"].status == PASS, (row.prep.lesson, row.prep.k, by["T2c"])
    placed: dict[str, list[int]] = {}
    for row in preps:
        placed.setdefault(row.prep.lesson, []).extend(e.n for e in row.prep.examples)
    assert placed == {lesson: [1, 2, 3, 4, 5] for lesson in ("4.1", "4.2", "4.3", "4.4", "4.5")}


def test_standards_of_the_approved_unit_appear():
    codes = {"12A.5.1", "12A.5.2", "12A.5.4", "12A.5.5", "12A.5.6", "12A.5.7"}
    assert set(approved_standards(COURSE)) == codes
