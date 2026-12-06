"""كل معلم في مدرسة (M10.1 ب، contract لـ M10.1 أ، قرار المالك 2026-12-06).

الحساب بلا مدرسة يُرفض من كل مسار خلف `TeacherAuth` بـ 403 برسالة واحدة تحملها `/me` أيضًا فتعرضها الواجهة كما هي،
ويُسجَّل `auth.no_school` والمنفّذ يعرّفه بلا اسم مستخدم في الهدف؛ والمشرف العام بلا مدرسة يمرّ. و`create_teacher`
يلزمه `--school` لكل حساب بلا مدرسة قبل سؤال كلمة المرور وقبل أي كتابة.
"""

import io

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import Client

from apps.core.models import AuditLog
from apps.core.selectors import NO_SCHOOL_MESSAGE, school_of
from apps.core.services import assign_school, ensure_school
from apps.papers.access import TEACHER_GROUP, ensure_teacher

pytestmark = pytest.mark.django_db

PASSWORD = "Rasm-Bayani-2026"  # pragma: allowlist secret
PROTECTED = "/api/v1/courses"


@pytest.fixture
def school():
    return ensure_school("wakra", "مدرسة الوكرة الثانوية للبنين")[0]


def logged_in(user) -> Client:
    client = Client()
    client.force_login(user)
    return client


def no_school_audits() -> list[tuple[int | None, str]]:
    return list(AuditLog.objects.filter(action="auth.no_school").values_list("actor_id", "target"))


def test_teacher_without_school_is_refused_with_the_message_and_audited():
    teacher = ensure_teacher("unassigned", PASSWORD)[0]
    response = logged_in(teacher).get(PROTECTED)
    assert response.status_code == 403
    assert response.json()["detail"] == NO_SCHOOL_MESSAGE
    assert no_school_audits() == [(teacher.pk, "")]


@pytest.mark.parametrize(
    "path",
    ["/api/v1/courses", "/api/v1/results/sections", "/api/v1/decks/periods", "/api/v1/assets/"],
)
def test_every_teacher_router_refuses_an_account_without_school(path):
    teacher = ensure_teacher("unassigned", PASSWORD)[0]
    response = logged_in(teacher).get(path)
    assert response.status_code == 403 and response.json()["detail"] == NO_SCHOOL_MESSAGE


def test_member_and_superuser_without_school_pass(school):
    member = ensure_teacher("member", PASSWORD)[0]
    assign_school(member, school)
    admin = get_user_model().objects.create_superuser("owner", password=PASSWORD)
    assert logged_in(member).get(PROTECTED).status_code == 200
    assert logged_in(admin).get(PROTECTED).status_code == 200
    assert no_school_audits() == []


def test_missing_permission_is_refused_first_without_a_school_audit():
    plain = get_user_model().objects.create_user("plain", password=PASSWORD)
    response = logged_in(plain).get(PROTECTED)
    assert response.status_code == 403 and response.json()["detail"] != NO_SCHOOL_MESSAGE
    assert no_school_audits() == []


def test_me_carries_the_same_message_for_the_interface(school):
    unassigned = ensure_teacher("unassigned", PASSWORD)[0]
    member = ensure_teacher("member", PASSWORD)[0]
    assign_school(member, school)
    admin = get_user_model().objects.create_superuser("owner", password=PASSWORD)
    assert logged_in(unassigned).get("/api/v1/me").json()["school_block"] == NO_SCHOOL_MESSAGE
    assert logged_in(member).get("/api/v1/me").json()["school_block"] is None
    assert logged_in(admin).get("/api/v1/me").json()["school_block"] is None


def test_create_teacher_refuses_an_account_without_school_before_the_password_and_any_write(monkeypatch):
    def no_prompt(prompt=""):
        raise AssertionError("لا سؤال عن كلمة المرور قبل فحص المدرسة")

    monkeypatch.setattr("getpass.getpass", no_prompt)
    with pytest.raises(CommandError, match="--school"):
        call_command("create_teacher", "huda")
    assert not get_user_model().objects.filter(username="huda").exists()

    legacy = get_user_model().objects.create_user("legacy", password=PASSWORD)  # قائم بلا مدرسة
    audited = AuditLog.objects.count()
    with pytest.raises(CommandError, match="--school"):
        call_command("create_teacher", "legacy")
    assert not legacy.groups.filter(name=TEACHER_GROUP).exists()
    assert AuditLog.objects.count() == audited


def test_create_teacher_without_school_option_passes_for_a_member(monkeypatch, school):
    monkeypatch.setattr("getpass.getpass", lambda prompt="": PASSWORD)
    call_command("create_teacher", "huda", "--school", "wakra", stdout=io.StringIO())
    huda = get_user_model().objects.get(username="huda")
    out = io.StringIO()
    call_command("create_teacher", "huda", stdout=out)  # العضو لا يحتاج --school ولا يتغيّر
    assert school_of(huda) == school and "huda" in out.getvalue()
