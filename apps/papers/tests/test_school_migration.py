"""هجرة إسناد الطاقم إلى مدرسة عند النشر (M10.1 أ2، قرار المالك 2026-12-06).

تُستدعى دالتها الأمامية بسجل التطبيقات الحي (نماذجه اليوم تطابق لقطتها)، والحَكَم بعدها `unassigned_staff`
نفسه الذي يعدّه `assign_school --all-unassigned --dry-run`.
"""

import importlib

import pytest
from django.apps import apps as django_apps
from django.contrib.auth import get_user_model

from apps.core.models import AuditLog, School, SchoolMembership
from apps.core.selectors import unassigned_staff
from apps.core.services import assign_school, ensure_school
from apps.papers.access import TEACHER_GROUP, ensure_teacher
from apps.papers.models import PrintProfile

pytestmark = pytest.mark.django_db

migration = importlib.import_module("apps.papers.migrations.0010_assign_staff_to_school")
PASSWORD = "Rasm-Bayani-2026"  # pragma: allowlist secret
WAKRA = "مدرسة الوكرة الثانوية للبنين"


def run() -> None:
    migration.assign_staff(django_apps, None)


def school_actions() -> list[tuple[str, str]]:
    return list(
        AuditLog.objects.filter(action__startswith="school.").order_by("pk").values_list("action", "target")
    )


def members() -> dict[str, str]:
    return dict(SchoolMembership.objects.values_list("user__username", "school__slug"))


@pytest.fixture
def staff():
    owner = get_user_model().objects.create_superuser("owner", password=PASSWORD)
    first = ensure_teacher("first", PASSWORD)[0]
    second = ensure_teacher("second", PASSWORD)[0]
    PrintProfile.objects.create(user=owner, school=f"  {WAKRA} ")
    PrintProfile.objects.create(user=first, school=WAKRA)
    PrintProfile.objects.create(user=second, school="")
    return owner, first, second


def test_teacher_group_snapshot_matches_access():
    assert migration.TEACHER_GROUP == TEACHER_GROUP


def test_empty_database_writes_nothing():
    run()
    assert not School.objects.exists()
    assert school_actions() == []


def test_agreed_header_name_creates_school_and_assigns_all_staff(staff):
    get_user_model().objects.create_user("visitor", password=PASSWORD)  # ليس معلمًا ولا مشرفًا عامًّا
    run()
    school = School.objects.get()
    assert (school.slug, school.name) == ("school-1", WAKRA)
    assert members() == {"owner": "school-1", "first": "school-1", "second": "school-1"}
    assert list(unassigned_staff(TEACHER_GROUP)) == []
    assert school_actions() == [("school.create", "school-1")] + [("school.assign", "school-1")] * 3
    assigned = AuditLog.objects.filter(action="school.assign").order_by("pk")
    assert [entry.payload["user"] for entry in assigned] == [user.pk for user in staff]


def test_second_run_changes_nothing(staff):
    run()
    before = (members(), school_actions())
    run()
    assert (members(), school_actions()) == before


def test_assigned_account_is_untouched_and_existing_school_reused_without_rename(staff):
    owner, first, _ = staff
    school = ensure_school("wakra", "اسم آخر في النموذج")[0]
    assign_school(first, school)
    audited = AuditLog.objects.count()
    run()
    school.refresh_from_db()
    assert school.name == "اسم آخر في النموذج"
    assert School.objects.count() == 1
    assert members() == {"owner": "wakra", "first": "wakra", "second": "wakra"}
    assert (
        list(AuditLog.objects.order_by("pk")[audited:].values_list("action", "target"))
        == [("school.assign", "wakra")] * 2
    )


def test_disagreeing_header_names_write_nothing(staff):
    _, _, second = staff
    PrintProfile.objects.filter(user=second).update(school="مدرسة أخرى")
    run()
    assert not School.objects.exists()
    assert len(unassigned_staff(TEACHER_GROUP)) == 3
    assert school_actions() == []


def test_no_header_name_writes_nothing(staff):
    PrintProfile.objects.update(school=" ")
    run()
    assert not School.objects.exists()
    assert school_actions() == []


def test_more_than_one_school_writes_nothing(staff):
    ensure_school("wakra", WAKRA)
    ensure_school("doha", "مدرسة الدوحة")
    audited = AuditLog.objects.count()
    run()
    assert not SchoolMembership.objects.exists()
    assert AuditLog.objects.count() == audited
