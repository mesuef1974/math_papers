"""لوحة منسّق المادة (M10.2 أ، قرار المالك 2026-12-06): المنسّق يقارن شعب معلمي مدرسته (ومنها شعبه) على جدول المواصفات
بأعداد بلا أسماء طلاب، والشعبة باسم معلمها؛ معلم مدرسة أخرى لا يظهر أبدًا، والمعلم غير المنسّق 403 ويُسجَّل رفضه.
"""

import io
import json

import pytest
from django.core.management import CommandError, call_command
from django.test import Client

from apps.core.models import AuditLog
from apps.core.selectors import NO_SCHOOL_MESSAGE
from apps.core.services import assign_school, ensure_school, set_coordinator
from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import Lesson
from apps.papers.access import ensure_teacher
from apps.papers.domain.generators import ERROR_KINDS
from apps.planning import selectors
from apps.planning.models import ItemResult, SectionStudent

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

BLUEPRINT = "g10-s1-2026-27-final"
LESSON = "1.1"
SECTION = "10/1"  # الاسم نفسه عند الجميع: الصف (المعلم، الشعبة) لا الشعبة وحدها
PASSWORD = "Munassiq-Lawha-2026"  # pragma: allowlist secret
LIST_URL = "/api/v1/coordinator/readiness"
BOARD_URL = f"{LIST_URL}/{BLUEPRINT}"

# طلاب كل معلم: أسماء وأرقام قيد لا يحملها رد اللوحة
STUDENTS = {
    "coordinator": [("7101", "سالم", "المري"), ("7102", "حمد", "الكعبي")],
    "colleague": [("7201", "فهد", "العطية")],
    "outsider": [("8301", "خليفة", "السويدي"), ("8302", "راشد", "المناعي")],
}


def client_of(user) -> Client:
    client = Client()
    client.force_login(user)
    return client


def teacher(username: str, first: str, last: str):
    user = ensure_teacher(username, PASSWORD)[0]
    user.first_name, user.last_name = first, last
    user.save(update_fields=["first_name", "last_name"])
    return user


def enter(owner, key: str, level: str, marks: list[bool]) -> None:
    lesson = Lesson.objects.get(course__slug=GRADE10_SLUG, code=LESSON)
    for (number, first, last), correct in zip(STUDENTS[key], marks, strict=False):
        student, _ = SectionStudent.objects.get_or_create(
            owner=owner,
            section=SECTION,
            enrollment_no=number,
            defaults={"first_name": first, "last_name": last},
        )
        ItemResult.objects.create(
            student=student,
            lesson=lesson,
            example=1,
            seed=ItemResult.objects.count() + 1,
            choice=0,
            correct=correct,
            error_kind="" if correct else next(iter(ERROR_KINDS)),
            level=level,
        )


@pytest.fixture
def schools(db):
    alif = ensure_school("alif", "مدرسة ألف الثانوية")[0]
    baa = ensure_school("baa", "مدرسة باء الثانوية")[0]
    return alif, baa


@pytest.fixture
def staff(schools):
    alif, baa = schools
    coordinator = teacher("haya", "هيا", "الكواري")
    colleague = teacher("noora", "نورة", "الدوسري")
    outsider = teacher("lulwa", "لولوة", "النعيمي")
    for user, school in ((coordinator, alif), (colleague, alif), (outsider, baa)):
        assign_school(user, school)
    set_coordinator(coordinator, True)
    enter(coordinator, "coordinator", "K", [True, False])
    enter(colleague, "colleague", "K", [True])
    enter(outsider, "outsider", "K", [False, False])
    return coordinator, colleague, outsider


def decoded(response) -> str:
    """نص الرد بعد فك JSON: Ninja يكتب العربية \\uXXXX، فالبحث في البايتات الخام لا يجد اسمًا ولو وُجد."""
    return json.dumps(response.json(), ensure_ascii=False)


def test_coordinator_sees_own_school_only(staff):
    coordinator, colleague, outsider = staff
    # معلم المدرسة الأخرى منسّق أيضًا: لوحته لا تحمل شيئًا من الأولى، ولوحة الأولى لا تحمل شيئًا منه
    set_coordinator(outsider, True)

    response = client_of(coordinator).get(BOARD_URL)
    assert response.status_code == 200
    board = response.json()
    assert board["school"] == "مدرسة ألف الثانوية" and board["teachers"] == 2
    assert board["rows"] == [
        {"teacher": "نورة الدوسري", "section": SECTION},
        {"teacher": "هيا الكواري", "section": SECTION},
    ]

    # كل صف قراءة خريطة جاهزية معلمه نفسها، خانة خانة
    maps = [selectors.readiness_map(user, BLUEPRINT) for user in (colleague, coordinator)]
    assert len(board["cells"]) == len(maps[0]["cells"]) > 0
    for index, cell in enumerate(board["cells"]):
        for row, readiness in enumerate(maps):
            mine = readiness["cells"][index]
            assert (cell["question"], cell["position"], cell["lesson"]) == (
                mine["question"],
                mine["position"],
                mine["lesson"],
            )
            assert cell["readings"][row] == mine["sections"][SECTION]
    measured = [cell["readings"] for cell in board["cells"] if any(r["total"] for r in cell["readings"])]
    assert measured, "لا خانة مقيسة: الدرس خارج الجدول"
    assert {(r["correct"], r["total"]) for r in measured[0]} == {(1, 1), (1, 2)}

    text = decoded(response)
    for key in STUDENTS:
        for number, first, last in STUDENTS[key]:
            assert number not in text and first not in text and last not in text
    assert "لولوة" not in text and "النعيمي" not in text and "مدرسة باء" not in text

    other = client_of(outsider).get(BOARD_URL).json()
    assert other["rows"] == [{"teacher": "لولوة النعيمي", "section": SECTION}]
    assert "هيا" not in decoded(client_of(outsider).get(BOARD_URL))
    assert all(cell["readings"][0]["correct"] == 0 for cell in other["cells"] if cell["readings"][0]["total"])


def test_a_teacher_who_is_not_a_coordinator_gets_403_and_is_recorded(staff):
    _, colleague, _ = staff
    client = client_of(colleague)
    for url in (LIST_URL, BOARD_URL, f"{LIST_URL}/no-such-blueprint"):
        response = client.get(url)
        assert response.status_code == 403, url
        assert response.json()["detail"] == "لوحة المقارنة لمنسّق المادة وحده"
    assert AuditLog.objects.filter(action="coordinator.denied", actor=colleague).count() == 3
    assert not AuditLog.objects.filter(action="coordinator.read").exists()


def test_a_superuser_or_a_teacher_without_a_school_is_not_a_coordinator(staff, django_user_model):
    admin = django_user_model.objects.create_superuser("admin", password=PASSWORD)
    loner = ensure_teacher("loner", PASSWORD)[0]
    refused = {user: client_of(user).get(BOARD_URL) for user in (admin, loner)}
    assert {response.status_code for response in refused.values()} == {403}
    assert refused[admin].json()["detail"] == "لوحة المقارنة لمنسّق المادة وحده"
    # الحساب بلا مدرسة يُرفض قبل فحص المنسّق (M10.1 ب)
    assert refused[loner].json()["detail"] == NO_SCHOOL_MESSAGE
    assert Client().get(BOARD_URL).status_code == 401


def test_the_read_is_audited_with_counts_and_is_not_stored(staff):
    coordinator, _, _ = staff
    response = client_of(coordinator).get(BOARD_URL)
    assert response["Cache-Control"] == "private, no-store"
    log = AuditLog.objects.get(action="coordinator.read")
    assert log.target == f"blueprint:{BLUEPRINT}"
    assert log.payload == {"teachers": 2, "sections": 2, "cells": len(response.json()["cells"])}
    assert client_of(coordinator).get(f"{LIST_URL}/no-such-blueprint").status_code == 404


def test_the_blueprint_list_is_the_readiness_list(staff):
    coordinator, _, _ = staff
    client = client_of(coordinator)
    response = client.get(LIST_URL)
    assert response.status_code == 200
    assert response.json() == client.get("/api/v1/readiness").json()
    assert response["Cache-Control"] == "private, no-store"
    assert AuditLog.objects.get(action="coordinator.read").payload == {"blueprints": len(response.json())}


def test_grant_coordinator_is_idempotent_and_revoke_returns_403(staff):
    _, colleague, _ = staff
    client = client_of(colleague)
    assert client.get("/api/v1/me").json()["is_coordinator"] is False
    for _ in range(2):
        call_command("grant_coordinator", "noora", stdout=io.StringIO())
    assert AuditLog.objects.filter(action="coordinator.grant", payload__user=colleague.pk).count() == 1
    assert client.get("/api/v1/me").json()["is_coordinator"] is True
    assert client.get(BOARD_URL).status_code == 200

    for _ in range(2):
        call_command("grant_coordinator", "noora", "--revoke", stdout=io.StringIO())
    assert AuditLog.objects.filter(action="coordinator.revoke", payload__user=colleague.pk).count() == 1
    assert client.get(BOARD_URL).status_code == 403  # السحب يسري في الطلب التالي بلا إعادة دخول
    assert client.get("/api/v1/me").json()["is_coordinator"] is False


def test_grant_coordinator_refuses_an_account_without_a_school_or_unknown(staff):
    ensure_teacher("loner", PASSWORD)
    before = AuditLog.objects.filter(action__startswith="coordinator.").count()
    with pytest.raises(CommandError, match="بلا مدرسة"):
        call_command("grant_coordinator", "loner", stdout=io.StringIO())
    with pytest.raises(CommandError, match="لا حساب"):
        call_command("grant_coordinator", "ghost", stdout=io.StringIO())
    assert AuditLog.objects.filter(action__startswith="coordinator.").count() == before


def test_a_school_without_results_has_no_rows(schools):
    alif, _ = schools
    lone = teacher("maryam", "مريم", "الهاجري")
    assign_school(lone, alif)
    set_coordinator(lone, True)
    board = client_of(lone).get(BOARD_URL).json()
    assert board["rows"] == [] and board["teachers"] == 0
    assert board["cells"] and all(cell["readings"] == [] for cell in board["cells"])
