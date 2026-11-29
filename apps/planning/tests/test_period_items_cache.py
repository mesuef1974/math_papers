"""بنود الحصة تُولَّد مرة لكل تحضير: إعادة الطلب للتحضير نفسه لا تعيد التوليد، وتغيّر التحضير يولّد من جديد."""

from dataclasses import replace

import pytest

from apps.curriculum.courses import GRADE10_SLUG
from apps.planning.domain import check_items
from apps.planning.selectors import lesson_preps


@pytest.fixture
def prep(loaded_courses):
    check_items._cached_items.cache_clear()
    return next(row.prep for row in lesson_preps(GRADE10_SLUG) if row.prep.formative and row.prep.exit_ticket)


def _count_builds(monkeypatch) -> list[int]:
    calls: list[int] = []
    build = check_items._build_items

    def counting(prep):
        calls.append(prep.k)
        return build(prep)

    monkeypatch.setattr(check_items, "_build_items", counting)
    return calls


def test_same_prep_builds_its_items_once(prep, monkeypatch):
    calls = _count_builds(monkeypatch)
    first = check_items.period_items(prep)
    again = check_items.period_items(replace(prep))  # نسخة مساوية لا الكائن نفسه
    assert again is first
    assert len(calls) == 1


def test_changed_prep_builds_again_and_matches_a_fresh_build(prep, monkeypatch):
    calls = _count_builds(monkeypatch)
    check_items.period_items(prep)
    other = replace(prep, formative=prep.formative[:-1])
    assert check_items.period_items(other) == check_items._build_items(other)
    assert check_items.period_items(prep) == check_items._build_items(prep)
    assert calls.count(prep.k) == 4  # تحضيران مختلفان: بناء محفوظ لكل منهما، وبناءان مباشران للمقارنة
