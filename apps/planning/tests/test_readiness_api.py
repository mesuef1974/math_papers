"""مسارات صفحة الجاهزية (M4.3): قائمة الجداول بجاهزيتها للتوليد، والخريطة، وخطة مراجعة الشعبة (قرار المالك 2026-12-05).

كلها خلف `TeacherAuth` (401 بلا جلسة، 403 بلا صلاحية المعلم)، والخريطة من نتائج المعلم وحده، وخطة المراجعة 403 لشعبة ليست
له ويُسجَّل الرفض، واليوم من الخادم، وكل قراءة في سجل التدقيق أعداد بلا أسماء ولا أرقام قيد، والرد لا يُخزَّن.
"""

from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from apps.core.models import AuditLog
from apps.core.tests.support import ensure_school_teacher
from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import Blueprint, Lesson
from apps.papers import services as paper_services
from apps.papers.domain.generators import ERROR_KINDS
from apps.planning import api, selectors
from apps.planning.models import ItemResult, SectionStudent

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

BLUEPRINT = "g10-s1-2026-27-final"
LESSON = "1.1"
MINE, THEIRS = "10/1", "10/9"
TODAY = date(2026, 11, 1)
FIRST_NAME, LAST_NAME, ENROLLMENT = "سالم", "المري", "7301"
PASSWORD = "Jahiziya-Safha-2026"  # pragma: allowlist secret
MAP_URL = f"/api/v1/readiness/{BLUEPRINT}"
REVIEW_URL = f"{MAP_URL}/review"


def client_of(user) -> Client:
    client = Client()
    client.force_login(user)
    return client


def enter(owner, section: str, level: str, marks: list[bool]) -> None:
    lesson = Lesson.objects.get(course__slug=GRADE10_SLUG, code=LESSON)
    start = ItemResult.objects.count()
    for n, correct in enumerate(marks, start=start + 1):
        student, _ = SectionStudent.objects.get_or_create(
            owner=owner,
            section=section,
            enrollment_no=f"{ENROLLMENT}{n}",
            defaults={"first_name": FIRST_NAME, "last_name": LAST_NAME},
        )
        ItemResult.objects.create(
            student=student,
            lesson=lesson,
            example=1,
            seed=n,
            choice=0,
            correct=correct,
            error_kind="" if correct else next(iter(ERROR_KINDS)),
            level=level,
        )


@pytest.fixture
def teacher(db):
    return ensure_school_teacher("teacher1", PASSWORD)[0]


@pytest.fixture
def other(db):
    return ensure_school_teacher("teacher2", PASSWORD)[0]


@pytest.fixture
def entered(teacher, other):
    enter(teacher, MINE, "K", [True, False, True])
    enter(other, THEIRS, "K", [True, True])


@pytest.fixture
def frozen_today(monkeypatch):
    monkeypatch.setattr(api.timezone, "localdate", lambda: TODAY)


def test_every_route_needs_a_teacher():
    outsider = get_user_model().objects.create_user("outsider", password=PASSWORD)
    for url in ("/api/v1/readiness", MAP_URL, f"{REVIEW_URL}?section={MINE}"):
        assert Client().get(url).status_code == 401, url
        assert client_of(outsider).get(url).status_code == 403, url


def test_blueprints_list_every_blueprint_with_its_generation_readiness(teacher):
    rows = client_of(teacher).get("/api/v1/readiness").json()
    assert {row["slug"] for row in rows} == set(Blueprint.objects.values_list("slug", flat=True))
    ready = {row.slug for row in paper_services.ready_blueprints()}
    assert ready, "لا جدول جاهز للتوليد: الاختبار لا يميز الجاهز من غيره"
    for row in rows:
        assert row["ready"] == (row["slug"] in ready), row["slug"]
    final = next(row for row in rows if row["slug"] == BLUEPRINT)
    assert final["course"] == GRADE10_SLUG and final["course_title"]
    assert final["assessment"] == "final" and final["assessment_label"] == "نهاية الفصل"


def test_map_matches_the_selector_and_keeps_other_teachers_out(teacher, other, entered):
    response = client_of(teacher).get(MAP_URL)
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    board = response.json()
    expected = selectors.readiness_map(teacher, BLUEPRINT)
    assert {c["kind_label"] for c in board["cells"]} <= {"موضوعي", "مقالي"}
    assert [{k: v for k, v in c.items() if k != "kind_label"} for c in board["cells"]] == expected.pop(
        "cells"
    )
    assert {k: v for k, v in board.items() if k != "cells"} == expected
    assert board["sections"] == [MINE]
    assert board["lesson_titles"][LESSON]
    easy = next(c for c in board["cells"] if (c["lesson"], c["level"]) == (LESSON, "K"))
    assert easy["sections"][MINE] == {"rate": 2 / 3, "correct": 2, "total": 3, "mastery": "developing"}
    untouched = [c for c in board["cells"] if c["lesson"] != LESSON]
    assert untouched and all(  # «لم تُقَس» لا صفر ولا فئة إتقان
        c["sections"][MINE]["rate"] is None and c["sections"][MINE]["mastery"] is None for c in untouched
    )
    assert client_of(other).get(MAP_URL).json()["sections"] == [THEIRS]


def test_map_audit_has_counts_without_names(teacher, entered):
    board = client_of(teacher).get(MAP_URL).json()
    log = AuditLog.objects.get(action="readiness.read", actor=teacher)
    assert log.target == f"blueprint:{BLUEPRINT}"
    measured = sum(1 for c in board["cells"] if c["sections"][MINE]["total"])
    assert log.payload == {"sections": 1, "cells": len(board["cells"]), "measured": measured}
    assert measured
    text = f"{log.target} {log.payload}"
    assert FIRST_NAME not in text and LAST_NAME not in text and ENROLLMENT not in text


def test_unknown_blueprint_is_404(teacher, entered):
    client = client_of(teacher)
    assert client.get("/api/v1/readiness/no-such-blueprint").status_code == 404
    assert client.get(f"/api/v1/readiness/no-such-blueprint/review?section={MINE}").status_code == 404


@pytest.mark.usefixtures("frozen_today")
def test_review_plan_uses_the_server_day(teacher, entered):
    response = client_of(teacher).get(REVIEW_URL, {"section": MINE, "periods": 4})
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    plan = response.json()
    assert plan == selectors.review_plan(teacher, BLUEPRINT, MINE, TODAY, periods=4)
    assert plan["section"] == MINE and len(plan["days"]) == 4
    assert all(day > TODAY.isoformat() for day in plan["days"])
    log = AuditLog.objects.get(action="readiness.review.read", actor=teacher)
    assert log.target == f"blueprint:{BLUEPRINT}@{MINE}"
    assert log.payload == {"requested": 4, "days": 4, "lessons": len(plan["lessons"])}
    assert FIRST_NAME not in str(log.payload) and ENROLLMENT not in str(log.payload)


@pytest.mark.usefixtures("frozen_today")
def test_review_plan_of_another_teachers_section_is_403_and_audited(teacher, other, entered):
    response = client_of(teacher).get(REVIEW_URL, {"section": THEIRS})
    assert response.status_code == 403
    denied = AuditLog.objects.get(action="readiness.review.denied", actor=teacher)
    assert denied.target == f"blueprint:{BLUEPRINT}@{THEIRS}"
    assert not AuditLog.objects.filter(action="readiness.review.read").exists()


def test_review_plan_rejects_bad_periods(teacher, entered):
    client = client_of(teacher)
    assert client.get(REVIEW_URL, {"section": MINE, "periods": -1}).status_code == 422
    too_many = api.MAX_REVIEW_PERIODS + 1
    assert client.get(REVIEW_URL, {"section": MINE, "periods": too_many}).status_code == 422
    assert client.get(REVIEW_URL).status_code == 422  # الشعبة مطلوبة
