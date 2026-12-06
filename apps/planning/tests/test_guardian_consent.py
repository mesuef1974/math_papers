"""سجل موافقة ولي الأمر وحق السحب (M9.1، قرار المالك 2026-12-05).

المعلم يسجّل وصول الموافقة الموقّعة لطالب في شعبته لعام المقرر، بلا بيان عن ولي الأمر؛ والسحب يُبقي الصف بتاريخه.
`selectors.ensure_consent` الحارس الواحد قبل أي تقرير (M9.2): لا تقرير لطالب بلا موافقة سارية في عامها. المعلم لا يمسّ
إلا شعبه (403)، وسجل التدقيق أعداد بلا أسماء ولا أرقام قيد، والموافقة تُحذف مع نتائج سنتها المنتهية.
"""

import json
from datetime import date, timedelta

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client
from django.utils import timezone

from apps.core.models import AuditLog
from apps.core.tests.support import ensure_school_teacher
from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import AcademicCalendar, CalendarTerm, Course
from apps.planning import selectors, services
from apps.planning.models import GuardianConsent, SectionStudent

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

URL = f"/api/v1/consents/{GRADE10_SLUG}"
SECTION = "10/3"
STUDENTS = {"1001": ("سالم", "المري"), "1002": ("عبد الله", "آل ثاني")}
PASSWORD = "Rasm-Bayani-2026"  # pragma: allowlist secret
ENDED_YEAR = "2025-2026"


@pytest.fixture
def teacher(db):
    """المعلم نفسه الذي يدخل به `teacher_client` (idempotent)، بلا تسجيل دخول: `client` مشترك مع `outsider_client`."""
    return ensure_school_teacher("teacher", PASSWORD)[0]


@pytest.fixture
def roster(teacher) -> dict[str, SectionStudent]:
    """طلاب شعبة المعلم كما يُنشئهم إدخال النتائج: رقم قيد واسمان."""
    return {
        number: SectionStudent.objects.create(
            owner=teacher, section=SECTION, enrollment_no=number, first_name=first, last_name=last
        )
        for number, (first, last) in STUDENTS.items()
    }


@pytest.fixture
def year() -> str:
    return Course.objects.get(slug=GRADE10_SLUG).academic_year


@pytest.fixture
def other_client(db):
    """معلم ثانٍ بصلاحية المعلم كاملة: الرفض لأن الشعبة ليست له لا لنقص صلاحية."""
    other, _ = ensure_school_teacher("teacher2", PASSWORD)
    client = Client()
    client.force_login(other)
    return client


def post(client, payload: dict, url: str = URL):
    return client.post(url, data=json.dumps(payload), content_type="application/json")


def record(client, *numbers: str, received_on: date | None = None):
    received = (received_on or timezone.localdate()).isoformat()
    return post(client, {"section": SECTION, "received_on": received, "enrollment_nos": list(numbers)})


def withdraw(client, number: str):
    return post(client, {"section": SECTION, "enrollment_no": number}, f"{URL}/withdraw")


def test_no_report_without_consent(teacher_client, teacher, roster, year):
    """لا تقرير لطالب بلا موافقة، ولا بموافقة مسحوبة، ولا بموافقة عام آخر؛ والسارية وحدها تمرّ، وإعادة تسجيلها بعد السحب
    تعيدها سارية."""
    student = roster["1001"]
    with pytest.raises(selectors.ConsentRequiredError):
        selectors.ensure_consent(student, year)

    assert record(teacher_client, "1001").status_code == 200
    assert selectors.ensure_consent(student, year).recorded_by == teacher
    with pytest.raises(selectors.ConsentRequiredError):  # عام آخر: تُطلب كل عام
        selectors.ensure_consent(student, ENDED_YEAR)
    with pytest.raises(selectors.ConsentRequiredError):  # طالب آخر في الشعبة نفسها
        selectors.ensure_consent(roster["1002"], year)
    assert list(selectors.consented_students(teacher, SECTION, year)) == [student]

    assert withdraw(teacher_client, "1001").json() == {"students": 1}
    with pytest.raises(selectors.ConsentRequiredError):
        selectors.ensure_consent(student, year)
    assert not selectors.consented_students(teacher, SECTION, year).exists()
    withdrawn = GuardianConsent.objects.get(student=student)
    assert (withdrawn.withdrawn_on, withdrawn.withdrawn_by) == (timezone.localdate(), teacher)

    earlier = timezone.localdate() - timedelta(days=3)
    assert record(teacher_client, "1001", received_on=earlier).json() == {"students": 1}
    consent = selectors.ensure_consent(student, year)
    assert (consent.received_on, consent.withdrawn_on, consent.withdrawn_by) == (earlier, None, None)
    assert GuardianConsent.objects.count() == 1


def test_consents_require_a_session_and_the_teacher_permission(outsider_client, roster):
    anonymous = Client()
    assert anonymous.get(URL, {"section": SECTION}).status_code == 401
    assert record(anonymous, "1001").status_code == 401
    assert withdraw(anonymous, "1001").status_code == 401
    assert outsider_client.get(URL, {"section": SECTION}).status_code == 403
    assert record(outsider_client, "1001").status_code == 403
    assert not GuardianConsent.objects.exists()


def test_other_teacher_gets_403(teacher_client, other_client, roster):
    """معلم آخر بصلاحية المعلم يطلب شعبة ليست له: 403 بلا أي بيان في القراءة والتسجيل والسحب، ورده لا يختلف عن شعبة
    لا وجود لها."""
    record(teacher_client, "1001")
    responses = [
        other_client.get(URL, {"section": SECTION}),
        record(other_client, "1001", "1002"),
        withdraw(other_client, "1001"),
    ]
    assert [r.status_code for r in responses] == [403, 403, 403]
    for response in responses:
        body = response.content.decode()
        assert "سالم" not in body and "1001" not in body
    assert other_client.get(URL, {"section": "لا-شعبة"}).content == responses[0].content
    assert AuditLog.objects.filter(action="consent.denied", actor__username="teacher2").count() == 4
    assert GuardianConsent.objects.get().withdrawn_on is None
    assert not AuditLog.objects.filter(action="consent.read").exists()


def test_record_and_withdraw_are_idempotent_and_audited_without_names(teacher_client, roster, year):
    assert record(teacher_client, "1001", "1002").json() == {"students": 2}
    assert record(teacher_client, "1001", "1002").json() == {"students": 0}
    assert withdraw(teacher_client, "1002").json() == {"students": 1}
    assert withdraw(teacher_client, "1002").json() == {"students": 0}

    response = teacher_client.get(URL, {"section": SECTION})
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    data = response.json()
    assert (data["academic_year"], data["section"], data["consented"]) == (year, SECTION, 1)
    today = timezone.localdate().isoformat()
    assert [(s["enrollment_no"], s["first_name"], s["status"]) for s in data["students"]] == [
        ("1001", "سالم", "active"),
        ("1002", "عبد الله", "withdrawn"),
    ]
    assert (data["students"][0]["received_on"], data["students"][0]["withdrawn_on"]) == (today, None)
    assert data["students"][1]["withdrawn_on"] == today

    target = services.consent_target(GRADE10_SLUG, SECTION)
    logs = AuditLog.objects.filter(action__startswith="consent.")
    assert sorted((log.action, log.target, json.dumps(log.payload)) for log in logs) == [
        ("consent.read", target, json.dumps({"students": 2, "consented": 1})),
        ("consent.record", target, json.dumps({"students": 2})),
        ("consent.withdraw", target, json.dumps({"students": 1})),
    ]
    for log in logs:
        text = log.target + json.dumps(log.payload, ensure_ascii=False)
        assert not any(number in text or first in text for number, (first, _) in STUDENTS.items())


def test_student_without_consent_is_listed_and_withdrawing_nothing_changes_nothing(teacher_client, roster):
    assert withdraw(teacher_client, "1001").json() == {"students": 0}
    data = teacher_client.get(URL, {"section": SECTION}).json()
    assert [s["status"] for s in data["students"]] == ["none", "none"] and data["consented"] == 0
    assert not GuardianConsent.objects.exists()
    assert not AuditLog.objects.filter(action="consent.withdraw").exists()


def test_bad_date_unknown_student_and_unknown_course(teacher_client, roster):
    tomorrow = timezone.localdate() + timedelta(days=1)
    assert record(teacher_client, "1001", received_on=tomorrow).status_code == 422
    missing = record(teacher_client, "1001", "9999")
    assert missing.status_code == 404 and "9999" not in missing.content.decode()
    assert withdraw(teacher_client, "9999").status_code == 404
    assert teacher_client.get("/api/v1/consents/no-course", {"section": SECTION}).status_code == 404
    assert (
        post(
            teacher_client,
            {"section": SECTION, "received_on": timezone.localdate().isoformat(), "enrollment_nos": ["1001"]},
            "/api/v1/consents/no-course",
        ).status_code
        == 404
    )
    assert record(teacher_client).status_code == 422  # قائمة فارغة
    assert not GuardianConsent.objects.exists()


def test_one_consent_per_student_and_year_withdrawn_not_before_received(roster, year):
    student = roster["1001"]
    GuardianConsent.objects.create(student=student, academic_year=year, received_on=date(2026, 9, 1))
    with pytest.raises(IntegrityError), transaction.atomic():
        GuardianConsent.objects.create(student=student, academic_year=year, received_on=date(2026, 9, 2))
    with pytest.raises(IntegrityError), transaction.atomic():
        GuardianConsent.objects.filter(student=student).update(withdrawn_on=date(2026, 8, 31))
    shown = str(GuardianConsent.objects.get())
    assert "سالم" not in shown and "1001" not in shown


def test_purge_removes_ended_year_consents_and_keeps_students_with_a_live_consent(
    teacher, roster, year, capsys, monkeypatch
):
    """موافقات السنة المنتهية تُحذف مع طلابها، والطالب الذي له موافقة لسنة جارية يبقى ولو بلا نتيجة فيها بعد: حذفه كان
    سيمحو موافقته السارية بالتتالي."""
    calendar = AcademicCalendar.objects.create(year=ENDED_YEAR, weekdays=["sun"])
    CalendarTerm.objects.create(
        calendar=calendar, semester=1, start=date(2025, 8, 24), end=date(2025, 12, 18)
    )
    CalendarTerm.objects.create(calendar=calendar, semester=2, start=date(2026, 1, 4), end=date(2026, 6, 11))
    leaving, staying = roster["1001"], roster["1002"]
    GuardianConsent.objects.create(student=leaving, academic_year=ENDED_YEAR, received_on=date(2025, 9, 1))
    GuardianConsent.objects.create(student=staying, academic_year=ENDED_YEAR, received_on=date(2025, 9, 1))
    GuardianConsent.objects.create(student=staying, academic_year=year, received_on=date(2026, 9, 1))
    today = date(2026, 11, 25)
    assert year not in services.curriculum.ended_academic_years(today)

    preview = services.purge_ended_results(today, write=False)
    assert (preview.years, preview.students, preview.consents) == ((ENDED_YEAR,), 1, 2)
    assert GuardianConsent.objects.count() == 3

    monkeypatch.setattr(services.timezone, "localdate", lambda: today)
    call_command("purge_student_results", "--dry-run")
    assert "2 موافقة ولي أمر" in capsys.readouterr().out
    call_command("purge_student_results")
    assert list(SectionStudent.objects.values_list("enrollment_no", flat=True)) == ["1002"]
    assert list(GuardianConsent.objects.values_list("student__enrollment_no", "academic_year")) == [
        ("1002", year)
    ]
    assert selectors.ensure_consent(staying, year)
    log = AuditLog.objects.get(action="results.purge")
    assert log.payload == {"students": 1, "results": 0, "decisions": 0, "consents": 2}

    again = services.purge_ended_results(today)
    assert (again.students, again.consents) == (0, 0)
    assert AuditLog.objects.filter(action="results.purge").count() == 1
