"""صفحة الجاهزية (M4.3): مسارات الجداول والخريطة وخطة المراجعة.

الجداول كلها بعلَم جاهزيتها للتوليد، والخريطة بنطاق كل نسبة مقيسة («لم تُقَس» بلا نطاق)، وخطة المراجعة لشعب المعلم وحده
من اليوم المحلي. كل مسار خلف الجلسة وصلاحية المعلم، وسجل التدقيق أعداد بلا أسماء.
"""

from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from apps.core.models import AuditLog
from apps.curriculum.models import Blueprint
from apps.papers import services as papers
from apps.papers.access import ensure_teacher
from apps.planning import api, selectors
from apps.planning.tests.test_readiness import BLUEPRINT, FIRST, LESSON, OTHER, PASSWORD, SECOND, results

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

MAP = f"/api/v1/readiness/{BLUEPRINT}"
PLAN = f"{MAP}/review-plan"
TODAY = date(2026, 11, 1)
THIRD = "10/4"


@pytest.fixture
def teacher(teacher_client):
    return get_user_model().objects.get(username="teacher")


@pytest.fixture
def entered(teacher):
    """خانة 1.1 السهلة في ثلاث شعب على حدود النطاقات: 1 من 3 لم يتقن، و1 من 2 نامٍ (0.5)، و4 من 5 متقن (0.8)."""
    results(teacher, FIRST, LESSON, "K", [True, False, False])
    results(teacher, SECOND, LESSON, "K", [True, False])
    results(teacher, THIRD, LESSON, "K", [True, True, True, True, False])


@pytest.fixture
def other_client(db):
    """معلم ثانٍ بصلاحية المعلم كاملة وله شعبة باسم آخر ونتائج في الشعبة الأولى باسمها: الرفض لملكية الشعبة."""
    other, _ = ensure_teacher("teacher2", PASSWORD)
    results(other, OTHER, LESSON, "K", [True, True])
    results(other, FIRST, LESSON, "K", [True, True, True, True])
    client = Client()
    client.force_login(other)
    return client


@pytest.fixture
def today(monkeypatch):
    monkeypatch.setattr(api.timezone, "localdate", lambda: TODAY)
    return TODAY


def test_lists_every_blueprint_with_its_ready_flag(teacher_client, monkeypatch):
    rows = {row["slug"]: row for row in teacher_client.get("/api/v1/readiness/blueprints").json()}
    assert set(rows) == set(Blueprint.objects.values_list("slug", flat=True))
    for record in Blueprint.objects.select_related("course"):
        assert rows[record.slug]["ready"] == papers.blueprint_ready(record), record.slug
        assert rows[record.slug]["course"] == record.course.slug
    monkeypatch.setattr(papers, "blueprint_ready", lambda record: record.slug != BLUEPRINT)
    rows = {row["slug"]: row for row in teacher_client.get("/api/v1/readiness/blueprints").json()}
    assert rows[BLUEPRINT]["ready"] is False  # غير الجاهز يبقى في القائمة للقياس


def test_map_bands_each_measured_rate_and_leaves_unmeasured_without_one(teacher_client, entered):
    response = teacher_client.get(MAP)
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    board = response.json()
    assert board["sections"] == [FIRST, SECOND, THIRD]
    expected = {FIRST: (1, 3, "not_yet"), SECOND: (1, 2, "developing"), THIRD: (4, 5, "mastered")}
    easy = [c for c in board["cells"] if (c["lesson"], c["level"]) == (LESSON, "K")]
    assert easy, "الجدول بلا خانة سهلة في الدرس 1.1: الاختبار لا يقيس شيئًا"
    for cell in easy:
        got = {s: (r["correct"], r["total"], r["band"]) for s, r in cell["sections"].items()}
        assert got == expected
    untouched = [r for c in board["cells"] if c["lesson"] != LESSON for r in c["sections"].values()]
    assert untouched and all(r == {"rate": None, "correct": 0, "total": 0, "band": None} for r in untouched)


def test_map_shows_only_the_teachers_own_results(teacher_client, other_client, entered):
    mine = teacher_client.get(MAP).json()
    assert OTHER not in mine["sections"]
    easy = next(c for c in mine["cells"] if (c["lesson"], c["level"]) == (LESSON, "K"))
    assert (easy["sections"][FIRST]["correct"], easy["sections"][FIRST]["total"]) == (1, 3)
    theirs = other_client.get(MAP).json()
    assert theirs["sections"] == [FIRST, OTHER]
    easy = next(c for c in theirs["cells"] if (c["lesson"], c["level"]) == (LESSON, "K"))
    assert easy["sections"][FIRST]["band"] == "mastered"


def test_review_plan_is_the_selectors_plan_for_the_local_day(teacher_client, teacher, entered, today):
    response = teacher_client.get(PLAN, {"section": FIRST, "periods": 4})
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    assert response.json() == selectors.review_plan(teacher, BLUEPRINT, FIRST, today, 4)
    default = teacher_client.get(PLAN, {"section": FIRST}).json()  # بلا عدد: حصص مراجعة النطاق في الخطة
    assert default["requested"] == selectors.review_plan(teacher, BLUEPRINT, FIRST, today)["requested"]


def test_review_plan_refuses_other_sections_before_reading_the_blueprint(
    teacher_client, other_client, entered
):
    response = other_client.get(PLAN, {"section": SECOND})
    assert response.status_code == 403
    assert (
        other_client.get("/api/v1/readiness/no-such-blueprint/review-plan", {"section": SECOND}).status_code
        == 403
    )
    denied = AuditLog.objects.filter(action="readiness.review.denied")
    assert denied.count() == 2 and denied.first().target.endswith(f"@{SECOND}")
    assert teacher_client.get(PLAN, {"section": OTHER}).status_code == 403  # شعبة معلم آخر باسم آخر


def test_unknown_blueprint_is_404(teacher_client, entered, today):
    assert teacher_client.get("/api/v1/readiness/no-such-blueprint").status_code == 404
    url = "/api/v1/readiness/no-such-blueprint/review-plan"
    assert teacher_client.get(url, {"section": FIRST}).status_code == 404


def test_review_periods_are_validated(teacher_client, entered, today):
    assert teacher_client.get(PLAN, {"section": FIRST, "periods": -1}).status_code == 422
    too_many = api.MAX_REVIEW_PERIODS + 1
    assert teacher_client.get(PLAN, {"section": FIRST, "periods": too_many}).status_code == 422
    assert teacher_client.get(PLAN, {"section": FIRST, "periods": 0}).json()["periods"] == []


def test_routes_require_a_session_and_the_teacher_permission(outsider_client):
    urls = ["/api/v1/readiness/blueprints", MAP, f"{PLAN}?section={FIRST}"]
    assert [Client().get(url).status_code for url in urls] == [401, 401, 401]
    assert [outsider_client.get(url).status_code for url in urls] == [403, 403, 403]


def test_audit_log_has_counts_without_names(teacher_client, entered, today):
    teacher_client.get(MAP)
    teacher_client.get(PLAN, {"section": FIRST, "periods": 2})
    read = AuditLog.objects.filter(action="readiness.read").first()
    assert read.target == BLUEPRINT
    board = teacher_client.get(MAP).json()
    measured = sum(1 for c in board["cells"] for r in c["sections"].values() if r["rate"] is not None)
    assert read.payload == {"sections": 3, "cells": len(board["cells"]), "measured": measured} and measured
    review = AuditLog.objects.get(action="readiness.review.read")
    assert review.target == f"{BLUEPRINT}@{FIRST}"
    assert review.payload == {"requested": 2, "periods": 2, "shortfall": 0}
    for entry in (read, review):
        assert "سالم" not in str(entry.payload) and "المري" not in str(entry.payload)
