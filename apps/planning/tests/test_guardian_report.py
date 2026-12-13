"""تقرير الطالب الأسبوعي لولي الأمر (M9.2، قرار المالك 2026-12-05).

لكل طالب له موافقة سارية ونتائج في الأسبوع: مستوى كل درس والخطأ الأشيع وورقة من خمس مسائل ومفتاحها، في ملف PDF واحد
للشعبة يطبعه المعلم. الأسبوع من الأحد بتاريخ إدخال النتيجة الأول. لا موافقة فلا صفحة، والسحب يحذف الملف المبني (ولو
وقع أثناء البناء)، والمحو السنوي يحذفه، وأسبوع جديد يستبدله فلا يُقدَّم ملف أسبوع لأسبوع آخر.
"""

import json
from datetime import date, datetime, time, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from apps.assets.storage import get_storage
from apps.core.models import AuditLog
from apps.core.tests.support import ensure_school_teacher
from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import Course, Lesson
from apps.papers import pdf
from apps.papers.api import MAX_BUNDLE_PAPERS
from apps.papers.models import PrintProfile
from apps.planning import services, weekly_report
from apps.planning.domain.calendar_engine import PlanningError
from apps.planning.domain.guardian_report import (
    MIN_ANSWERS,
    REPORT_PARTS,
    Answer,
    WeekError,
    check_week,
    common_error,
    lesson_lines,
    week_of,
    week_recipe,
)
from apps.planning.models import GuardianConsent, ItemResult, SectionStudent

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

SECTION = "10/3"
URL = f"/api/v1/guardian-reports/{GRADE10_SLUG}"
PASSWORD = "Rasm-Bayani-2026"  # pragma: allowlist secret
STUDENTS = {"1001": ("سالم", "المري"), "1002": ("عبد الله", "آل ثاني"), "1003": ("محمد", "الكواري")}


def fake_pdf(payload: dict) -> bytes:
    """ملف بعدد صفحات الحمولة في نموذج ثابت: التقرير صفحة، والورقة ومفتاحها أربع، والفارغة صفحة."""
    pages = sum(
        1 + 4 * bool(report["paper"]) + report.get("blank_after", False)
        for report in payload["guardian"]["reports"]
    )
    return b"%PDF-1.7 guardian" + b" /Type /Page" * pages


@pytest.fixture(autouse=True)
def rendered(monkeypatch):
    """طباعة الملف الكامل تُسجَّل حمولتها، وطباعة كل طالب منفردًا (عدّ الصفحات) لا تُسجَّل."""
    cache.clear()
    calls: list[dict] = []

    def render(payload):
        calls.append(payload)
        return fake_pdf(payload)

    monkeypatch.setattr(pdf, "render_payload", render)
    monkeypatch.setattr(pdf, "render_payloads", lambda payloads: [fake_pdf(one) for one in payloads])
    yield calls
    cache.clear()


@pytest.fixture
def teacher(teacher_client):
    return get_user_model().objects.get(username="teacher")


@pytest.fixture
def week() -> date:
    return week_of(timezone.localdate())


@pytest.fixture
def year() -> str:
    return Course.objects.get(slug=GRADE10_SLUG).academic_year


@pytest.fixture
def roster(teacher) -> dict[str, SectionStudent]:
    return {
        number: SectionStudent.objects.create(
            owner=teacher, section=SECTION, enrollment_no=number, first_name=first, last_name=last
        )
        for number, (first, last) in STUDENTS.items()
    }


def consent(student: SectionStudent, year: str, **extra) -> GuardianConsent:
    return GuardianConsent.objects.create(
        student=student, academic_year=year, received_on=timezone.localdate(), **extra
    )


def answer(
    student, lesson: str, example: int, seed: int, wrong: str = "", day: date | None = None
) -> ItemResult:
    row = ItemResult.objects.create(
        student=student,
        lesson=Lesson.objects.get(course__slug=GRADE10_SLUG, code=lesson),
        example=example,
        seed=seed,
        choice=1 if wrong else 0,
        correct=not wrong,
        error_kind=wrong,
    )
    if day is not None:  # تاريخ الإدخال الأول وحده يحدد الأسبوع
        at = timezone.make_aware(datetime.combine(day, time(10)))
        ItemResult.objects.filter(pk=row.pk).update(created_at=at, updated_at=at)
    return row


def report_file(teacher) -> str:
    return f"{services.guardian_folder(teacher.pk, GRADE10_SLUG, SECTION)}/{services.GUARDIAN_FILE}"


def build(teacher, week: date) -> str:
    return weekly_report.build(weekly_report.ReportScope(teacher.pk, GRADE10_SLUG, SECTION, week))


def current(teacher, week: date) -> weekly_report.ReportView:
    return weekly_report.view(teacher, GRADE10_SLUG, SECTION, week)


def test_weekly_report_from_results(teacher, roster, year, week, rendered):
    """مسبار الخطة: نتائج الأسبوع وحدها (إدخال الأسبوع الماضي خارجها)، ولكل درس مستواه وخطؤه الأشيع بعبارته بلا أعداد،
    وورقة من خمس مسائل؛ ومن لا موافقة له لا صفحة له."""
    salem, abdullah = roster["1001"], roster["1002"]
    consent(salem, year)
    for seed in range(4):  # 1.1: ثلاثة أخطاء من أربعة، أشيعها عكس الإشارة
        answer(salem, "1.1", 1 + seed % 2, seed, wrong="" if seed == 3 else ("sign" if seed < 2 else "swap"))
    for seed in range(5):  # 1.2: كلها صحيحة
        answer(salem, "1.2", 1 + seed % 3, seed)
    answer(salem, "1.3", 1, 0, wrong="sign", day=week - timedelta(days=3))  # الأسبوع الماضي
    answer(abdullah, "1.1", 1, 0, wrong="sign")  # بلا موافقة

    key = build(teacher, week)

    (payload,) = rendered
    guardian = payload["guardian"]
    assert guardian["week_start"] == week.isoformat()
    assert guardian["week_end"] == (week + timedelta(days=4)).isoformat()
    (report,) = guardian["reports"]
    assert (report["student"], report["enrollment_no"]) == ("سالم المري", "1001")
    lines = {line["code"]: line for line in report["lessons"]}
    assert list(lines) == ["1.1", "1.2"]
    assert (lines["1.1"]["level"], lines["1.1"]["label"], lines["1.1"]["error"]) == (
        "not_yet",
        "يحتاج تدريبًا",
        "عكس إشارة",
    )
    assert (lines["1.2"]["level"], lines["1.2"]["error"]) == ("mastered", "")
    assert len(report["paper"]["questions"]) == REPORT_PARTS
    assert get_storage().exists(key)
    assert weekly_report.state(current(teacher, week))[0] == "ready"
    log = AuditLog.objects.get(action="guardian.build")
    assert log.payload == {"reports": 1}
    assert "سالم" not in json.dumps(log.payload, ensure_ascii=False) + log.target


def test_print_page_receives_the_reports_through_its_schema(teacher, roster, year, week, rendered):
    """صفحة الطباعة تقرأ الحمولة بمخطط `PrintPayload` كما يقرؤها Chromium: التقارير وأوراقها تصلها كاملة."""
    consent(roster["1001"], year)
    answer(roster["1001"], "1.1", 1, 0, wrong="sign")
    build(teacher, week)
    (payload,) = rendered
    job = "guardian-print-check"
    cache.set(pdf._key(job, "payload"), payload, pdf.TTL)
    token = signing.dumps({"job": job}, salt=pdf.TOKEN_SALT)

    body = Client().get(f"/api/v1/pdf/print/{token}").json()

    assert body["papers"] == []
    guardian = body["guardian"]
    assert (guardian["week_start"], guardian["section"]) == (week.isoformat(), SECTION)
    assert guardian["grade"]
    (report,) = guardian["reports"]
    assert report["enrollment_no"] == "1001"
    assert (report["lessons"][0]["level"], report["lessons"][0]["label"]) == (
        "unmeasured",
        "لم يكتمل القياس (إجابة واحدة)",
    )
    assert len(report["paper"]["questions"]) == REPORT_PARTS
    assert weekly_report.MAX_REPORT_STUDENTS <= MAX_BUNDLE_PAPERS


def test_each_student_starts_a_new_sheet_when_printed_double_sided(teacher, roster, year, week, rendered):
    """قرار المالك: صفحة فارغة بعد كل طالب صفحاته فردية عدا الأخير، فيبدأ كل تقرير صفحة فردية على الوجهين."""
    for number in ("1001", "1002", "1003"):
        consent(roster[number], year)
        answer(roster[number], "1.1", 1, 0, wrong="sign")

    build(teacher, week)

    (payload,) = rendered
    assert [report["blank_after"] for report in payload["guardian"]["reports"]] == [True, True, False]
    starts, page = [], 1
    for report in payload["guardian"]["reports"]:
        starts.append(page)
        page += 5 + report["blank_after"]
    assert all(start % 2 for start in starts)


def test_a_file_whose_pages_do_not_match_is_not_saved(teacher, roster, year, week, monkeypatch):
    """الملف الكامل بعدد صفحات غير المنتظر (طالب لم يبدأ صفحة فردية) يُرفض ولا يُحفظ."""
    consent(roster["1001"], year)
    answer(roster["1001"], "1.1", 1, 0, wrong="sign")
    monkeypatch.setattr(pdf, "render_payload", lambda payload: fake_pdf(payload) + b" /Type /Page")
    with pytest.raises(PlanningError, match="للطباعة على الوجهين"):
        build(teacher, week)
    assert not get_storage().exists(report_file(teacher))


def test_lesson_levels_and_common_error_are_stable():
    rows = [
        Answer("1.10", 1, 0, None, False, "swap"),
        Answer("1.10", 1, 1, None, False, "sign"),
        Answer("1.10", 2, 2, None, True),
        Answer("1.9", 1, 0, None, True),
        Answer("1.9", 2, 1, None, False, "concept"),
        Answer("1.9", 2, 3, None, True),
    ]
    lines = lesson_lines(rows, {"1.9": "أ", "1.10": "ب"})
    assert [line.lesson for line in lines] == ["1.9", "1.10"]  # ترتيب عددي
    assert [line.level for line in lines] == ["developing", "not_yet"]
    # التعادل بترتيب ERROR_KINDS: عكس الإشارة قبل التبديل
    assert lines[1].error == "عكس إشارة"
    assert common_error([]) == ""


def test_no_level_before_three_answers_in_the_lesson():
    """قرار المالك 2026-12-13: لا وسم مستوى لدرس قبل MIN_ANSWERS إجابات، بل «لم يكتمل القياس» بعددها بلا أرقام،
    والخطأ الأشيع يبقى؛ وعند الثالثة يعود المستوى بعتبتي الإتقان."""
    one = lesson_lines([Answer("1.1", 1, 0, None, False, "sign")], {})
    two = lesson_lines([Answer("1.1", 1, 0, None, True), Answer("1.1", 2, 1, None, True)], {})
    three = lesson_lines(
        [Answer("1.1", example, seed, None, True) for example, seed in ((1, 0), (2, 1), (1, 2))], {}
    )
    assert MIN_ANSWERS == 3
    assert (one[0].level, one[0].label, one[0].error) == (
        "unmeasured",
        "لم يكتمل القياس (إجابة واحدة)",
        "عكس إشارة",
    )
    assert (two[0].level, two[0].label) == ("unmeasured", "لم يكتمل القياس (إجابتان)")
    assert (three[0].level, three[0].label) == ("mastered", "أتقنه")
    assert not any(ch.isdigit() for line in (*one, *two) for ch in line.label)


def test_student_without_errors_gets_five_review_problems():
    answers = [Answer("1.1", example, seed, None, True) for example in (1, 2) for seed in range(2)]
    recipe = week_recipe(GRADE10_SLUG, answers, seed=7)
    assert len(recipe.parts) == REPORT_PARTS
    assert all(part.misses == 0 for part in recipe.parts)
    assert len({part.fingerprint for part in recipe.parts}) == REPORT_PARTS
    assert week_recipe(GRADE10_SLUG, answers, seed=7) == recipe  # حتمي


def test_errors_come_first_then_review_fills_to_five():
    answers = [Answer("1.1", 1, 0, None, False, "sign"), Answer("1.1", 2, 0, None, True)]
    recipe = week_recipe(GRADE10_SLUG, answers, seed=3)
    assert len(recipe.parts) == REPORT_PARTS
    assert (recipe.parts[0].example, recipe.parts[0].misses) == (1, 1)
    assert [part.misses for part in recipe.parts[1:]] == [0] * (REPORT_PARTS - 1)


def test_no_consent_withdrawn_or_other_year_gets_no_report(teacher, roster, year, week):
    salem, abdullah, mohammed = roster["1001"], roster["1002"], roster["1003"]
    consent(abdullah, year, withdrawn_on=timezone.localdate(), withdrawn_by=teacher)
    consent(mohammed, "2025-2026")
    for student in (salem, abdullah, mohammed):
        answer(student, "1.1", 1, 0, wrong="sign")
    view = current(teacher, week)
    assert (view.results.consented, view.reports) == (0, 0)
    with pytest.raises(PlanningError, match="لا تقرير يُبنى"):
        build(teacher, week)
    assert not get_storage().exists(report_file(teacher))


def test_withdrawal_deletes_the_built_file(teacher, roster, year, week):
    consent(roster["1001"], year)
    answer(roster["1001"], "1.1", 1, 0, wrong="sign")
    build(teacher, week)
    assert get_storage().exists(report_file(teacher))

    services.withdraw_consent(teacher, GRADE10_SLUG, SECTION, "1001")

    assert not get_storage().exists(report_file(teacher))
    assert weekly_report.state(current(teacher, week))[0] == "idle"


def test_withdrawal_during_the_build_deletes_the_file_after_writing(teacher, roster, year, week, monkeypatch):
    consent(roster["1001"], year)
    answer(roster["1001"], "1.1", 1, 0, wrong="sign")

    def render_then_withdraw(payload):
        # السحب يلتزم بين قراءة البناء للموافقات وكتابته الملف: حذف السحب لم يجد ملفًا بعد
        GuardianConsent.objects.update(withdrawn_on=timezone.localdate(), withdrawn_by=teacher)
        return fake_pdf(payload)

    monkeypatch.setattr(pdf, "render_payload", render_then_withdraw)
    with pytest.raises(PlanningError, match="سُحبت موافقة أثناء البناء"):
        build(teacher, week)
    assert not get_storage().exists(report_file(teacher))


def test_purge_deletes_the_report_file(teacher, roster, year, week, monkeypatch):
    consent(roster["1001"], year)
    answer(roster["1001"], "1.1", 1, 0, wrong="sign")
    build(teacher, week)
    monkeypatch.setattr(services.curriculum, "ended_academic_years", lambda today: [year])

    services.purge_ended_results()

    assert not get_storage().exists(report_file(teacher))


def test_new_week_replaces_the_file_and_ready_is_per_week(teacher, roster, year, week):
    consent(roster["1001"], year)
    before = week - timedelta(days=7)
    answer(roster["1001"], "1.1", 1, 0, wrong="sign", day=before + timedelta(days=1))
    answer(roster["1001"], "1.2", 1, 0, wrong="swap")
    build(teacher, before)
    assert weekly_report.state(current(teacher, before))[0] == "ready"
    assert weekly_report.state(current(teacher, week))[0] == "idle"  # ملف الأسبوع الماضي لا يُقدَّم لهذا
    assert weekly_report.file(current(teacher, week)) is None

    build(teacher, week)

    assert weekly_report.state(current(teacher, week))[0] == "ready"
    assert weekly_report.state(current(teacher, before))[0] == "idle"


def test_changed_results_make_the_file_stale_and_undownloadable(teacher, roster, year, week):
    consent(roster["1001"], year)
    answer(roster["1001"], "1.1", 1, 0, wrong="sign")
    build(teacher, week)
    answer(roster["1001"], "1.1", 2, 0)
    stale = current(teacher, week)
    assert weekly_report.state(stale)[0] == "stale"
    assert weekly_report.file(stale) is None


def test_changed_header_or_name_makes_the_file_stale(teacher, roster, year, week):
    """ما يُطبع كله في البصمة: ترويسة المعلم واسم الطالب يجعلان الملف قديمًا فيُعاد بناؤه لا يُعاد كما هو."""
    consent(roster["1001"], year)
    answer(roster["1001"], "1.1", 1, 0, wrong="sign")
    build(teacher, week)
    PrintProfile.objects.update_or_create(user=teacher, defaults={"teacher_name": "أ. هدى"})
    assert weekly_report.state(current(teacher, week))[0] == "stale"
    build(teacher, week)
    assert weekly_report.state(current(teacher, week))[0] == "ready"
    SectionStudent.objects.filter(pk=roster["1001"].pk).update(last_name="الكعبي")
    assert weekly_report.state(current(teacher, week))[0] == "stale"


def test_week_must_be_a_sunday_that_has_started():
    today = date(2026, 12, 9)  # أربعاء
    assert check_week(date(2026, 12, 6), today) == date(2026, 12, 6)
    with pytest.raises(WeekError):
        check_week(date(2026, 12, 7), today)
    with pytest.raises(WeekError):
        check_week(date(2026, 12, 13), today)
    assert week_of(date(2026, 12, 12)) == date(2026, 12, 6)  # السبت في أسبوع الأحد قبله
    assert week_of(date(2026, 12, 6)) == date(2026, 12, 6)


def test_api_requests_and_downloads_the_week_file(teacher_client, teacher, roster, year, week):
    consent(roster["1001"], year)
    answer(roster["1001"], "1.1", 1, 0, wrong="sign")
    params = f"?section={SECTION}&week={week.isoformat()}"

    status = teacher_client.get(URL + params).json()
    assert (status["status"], status["consented"], status["reports"]) == ("idle", 1, 1)
    assert status["week_end"] == (week + timedelta(days=4)).isoformat()

    body = json.dumps({"section": SECTION, "week": week.isoformat()})
    assert teacher_client.post(URL, body, content_type="application/json").json()["status"] == "ready"

    response = teacher_client.get(f"{URL}/download{params}")
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-1.7 guardian")
    assert response["Cache-Control"] == "private, no-store"
    logs = AuditLog.objects.filter(action__startswith="guardian.")
    assert {log.action for log in logs} == {"guardian.request", "guardian.build", "guardian.download"}
    assert not any("1001" in json.dumps(log.payload) + log.target for log in logs)


def test_api_rejects_a_bad_week_and_other_sections(teacher_client, teacher, roster, week):
    bad = teacher_client.get(f"{URL}?section={SECTION}&week={(week + timedelta(days=1)).isoformat()}")
    assert bad.status_code == 422
    future = teacher_client.get(f"{URL}?section={SECTION}&week={(week + timedelta(days=7)).isoformat()}")
    assert future.status_code == 422

    other, _ = ensure_school_teacher("teacher2", PASSWORD)
    client = Client()
    client.force_login(other)
    denied = client.get(f"{URL}?section={SECTION}&week={week.isoformat()}")
    assert denied.status_code == 403
    assert AuditLog.objects.filter(action="guardian.denied").count() == 1


def test_download_before_build_is_404(teacher_client, teacher, roster, year, week):
    consent(roster["1001"], year)
    answer(roster["1001"], "1.1", 1, 0, wrong="sign")
    response = teacher_client.get(f"{URL}/download?section={SECTION}&week={week.isoformat()}")
    assert response.status_code == 404
