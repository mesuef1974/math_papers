"""ورقة التحضير (قرار المالك 2026-11-29): دقيقتا الأهداف في التهيئة، وبطاقة الخروج في الغلق وحده، وتواريخ الأسبوع."""

import pytest

from apps.papers.domain.bidi import isolate_number_ranges
from apps.planning.selectors import (
    lesson_preps,
    non_lesson_preps,
    non_lesson_sheet_of,
    period_sheet,
    term_plan,
)

pytestmark = pytest.mark.usefixtures("loaded_courses")


@pytest.mark.django_db
@pytest.mark.parametrize("course", ["g10-s1", "g12-sci-s1", "g12-sci-s2"])
def test_lesson_sheet_times_and_exit_ticket_placement(course):
    rows = lesson_preps(course)
    assert rows
    for row in rows:
        stages = {s.name: s.minutes for s in row.prep.stages}
        sheet = period_sheet(course, row.prep.lesson, row.prep.k)
        where = (course, row.prep.lesson, row.prep.k)
        assert stages["objectives"] == 2, where
        assert "مناقشة أهداف التعلم (2 د)" in sheet.warmup, where
        assert sheet.warmup_minutes == stages["warmup"] + stages["objectives"], where
        shown = sum(o.teach_minutes + o.check_minutes for o in sheet.objectives)
        assert sheet.warmup_minutes + shown + sheet.closing_minutes == 45, where
        for o in sheet.objectives:
            assert o.check_assessment, where
            assert "بطاقة خروج من مهارة" not in o.check_assessment, where
            assert "سؤال الخروج" not in o.check_assessment, where
        if row.prep.exit_ticket:
            assert "بطاقة خروج من مهارة" in sheet.closing, where
        else:  # قرار المالك 2026-12-13: غلق بلا بطاقة خروج لا يطرح سؤالها ولا يفرز بطاقاتها
            for phrase in ("سؤال الخروج", "البطاقات", "بطاقة الخروج", "بطاقة خروج"):
                assert phrase not in sheet.closing, where


def _expected(course: str, sheet) -> str:
    week = next(w for w in term_plan(course).weeks if w.n == sheet.week)
    span = isolate_number_ranges(f"{week.start.day}/{week.start.month} – {week.end.day}/{week.end.month}")
    return f"الأسبوع {sheet.week} ({span})، الحصة {sheet.k} من {sheet.n}"


@pytest.mark.django_db
def test_day_date_carries_the_week_range():
    first = lesson_preps("g10-s1")[0].prep
    sheet = period_sheet("g10-s1", first.lesson, first.k)
    assert sheet.day_date == _expected("g10-s1", sheet)
    other = non_lesson_preps("g10-s1")[0].prep
    other_sheet = non_lesson_sheet_of("g10-s1", other.slug, other.k)
    assert other_sheet.day_date == _expected("g10-s1", other_sheet)
