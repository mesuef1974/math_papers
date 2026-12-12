"""مسارات وضع الحصة (قرار المالك 2026-12-11): خطة حصة الشعبة بمراحل تحضير المعلم ونصها وأسئلتها بلا إجابة ظاهرة، واقتراح
دقائق الباقي من سجل الواجهة بلا حالة على الخادم، وحفظ التقرير idempotent برقم الحصة؛ و403 لشعبة ليست للمعلم في المسارات
الثلاثة قبل أي قراءة (ويُسجَّل)، و404 لحصة مجهولة، و422 لسجل لا يتبع الخطة؛ وحصة غير الدرس بمراحل ورقتها الثلاث وتقريرها بمفتاح بندها، والتدقيق أعداد بلا أسماء."""

import json

import pytest
from django.test import Client
from django.utils import timezone

from apps.core.models import AuditLog
from apps.core.tests.support import ensure_school_teacher
from apps.curriculum.courses import GRADE10_SLUG
from apps.planning import selectors
from apps.planning.models import LessonRunRecord, SectionStudent

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses", "local_store")]

LESSON, K, SECTION, OTHER = "1.1", 2, "10/3", "10/9"
BASE = f"/api/v1/preps/{GRADE10_SLUG}/{LESSON}/{K}/run"
STARTED = "2026-11-16T07:00:00+03:00"
NAMES = ("سالم", "المري", "1001")


@pytest.fixture
def teacher():
    user = ensure_school_teacher("teacher", "Wad-Alhissa-2026")[0]  # pragma: allowlist secret
    SectionStudent.objects.create(
        owner=user, section=SECTION, enrollment_no=NAMES[2], first_name=NAMES[0], last_name=NAMES[1]
    )
    return user


@pytest.fixture
def client(teacher):
    client = Client()
    client.force_login(teacher)
    return client


def post(client: Client, url: str, body: dict):
    return client.post(url, json.dumps(body), content_type="application/json")


@pytest.fixture
def plan(client):
    response = client.get(BASE, {"section": SECTION})
    assert response.status_code == 200, response.content
    assert "no-store" in response["Cache-Control"]
    return response.json()


def _on_time(plan: dict, upto: int) -> list[dict]:
    return [{"phase": s["name"], "seconds": s["minutes"] * 60} for s in plan["stages"][:upto]]


def test_plan_is_the_teachers_prep_with_questions_kept_apart_from_their_answers(plan, teacher):
    sheet = selectors.teacher_sheet(GRADE10_SLUG, LESSON, K, teacher, SECTION).sheet
    stages = plan["stages"]
    assert [s["name"] for s in stages] == [s.name for s in sheet.stages]
    assert [s["minutes"] for s in stages] == [s.minutes for s in sheet.stages]
    assert sum(s["minutes"] for s in stages) == plan["period_minutes"] == sheet.minutes
    assert all(s["bounds"][0] <= s["minutes"] <= s["bounds"][1] for s in stages)
    assert all(s["tasks"] for s in stages)
    shown = json.dumps([s["tasks"] for s in stages], ensure_ascii=False)
    assert "الإجابة" not in shown
    by_name = {s["name"]: s for s in stages}
    recall = by_name["warmup"]["questions"]
    assert recall and {q["kind"] for q in recall} == {"recall"}
    # التحقّق في الممارسة المستقلة وبطاقة الخروج في الغلق، كشرائحهما في العرض (قرار المالك 2026-12-12)
    check = by_name["independent"]["questions"]
    assert check and {q["kind"] for q in check} == {"check"}
    closing = by_name["closing"]["questions"]
    assert [q["kind"] for q in closing] == ["exit"]
    for q in recall + check + closing:
        assert q["answer"] and q["stem"]
        if q["answer_index"] is not None and q["options"]:
            assert q["options"][q["answer_index"]] == q["answer"]
    # الورقة الصفية في المستقلة، وبطاقة الخروج في الغلق كسير الحصة
    assert by_name["closing"]["hand_outs"] or by_name["independent"]["hand_outs"] or plan["notes"]
    # ملاحظات تجربة 2026-12-12: مرحلة الأهداف تحمل نص الهدفين وحدها، والأسئلة بصيغتها $...$ لا نصها الخطي (LRM)
    assert by_name["objectives"]["objectives"] == [o.text for o in sheet.objectives if o.text]
    assert all(not s["objectives"] for s in stages if s["name"] != "objectives")
    shown = json.dumps(
        [[q["stem"], q["answer"], *q["options"]] for q in recall + check + closing], ensure_ascii=False
    )
    assert "$" in shown and "\u200e" not in shown and "\u200f" not in shown


def test_plan_carries_the_lesson_title_and_kind(plan):
    assert plan["kind"] == "lesson" and plan["title"]


def test_replan_on_time_returns_the_rest_of_the_plan(client, plan):
    for upto in range(len(plan["stages"])):
        body = {"section": SECTION, "closed": _on_time(plan, upto)}
        data = post(client, f"{BASE}/replan", body).json()
        assert data["minutes"] == {s["name"]: s["minutes"] for s in plan["stages"][upto:]}
        assert data["stage"] == plan["stages"][upto]["name"] and not data["overrun"]


def test_overrun_turns_red_and_shrinks_the_rest_and_a_hopeless_one_reports_the_shortfall(client, plan):
    stages = plan["stages"]
    overdue = {"section": SECTION, "closed": _on_time(plan, 2), "elapsed": (stages[2]["minutes"] + 3) * 60}
    data = post(client, f"{BASE}/replan", overdue).json()
    assert data["overrun"] and data["stage"] == stages[2]["name"]
    assert (
        sum(data["minutes"].values())
        == data["left"]
        == plan["period_minutes"] - sum(s["minutes"] for s in stages[:2]) - (stages[2]["minutes"] + 3)
    )
    hopeless = {"section": SECTION, "closed": [{"phase": stages[0]["name"], "seconds": 40 * 60}]}
    data = post(client, f"{BASE}/replan", hopeless).json()
    assert data["minutes"] is None and data["shortfall"] > 0 and data["left"] == plan["period_minutes"] - 40
    # الدقائق المعتمدة تبقى في الواجهة وتُرسل مع السجل
    adopted = {"section": SECTION, "closed": [], "targets": {stages[1]["name"]: stages[1]["minutes"]}}
    assert post(client, f"{BASE}/replan", adopted).status_code == 200


def test_a_log_that_does_not_follow_the_plan_is_rejected(client, plan):
    wrong = {"section": SECTION, "closed": [{"phase": plan["stages"][1]["name"], "seconds": 60}]}
    assert post(client, f"{BASE}/replan", wrong).status_code == 422
    assert post(client, f"{BASE}/report", {**wrong, "started_at": STARTED}).status_code == 422
    unknown = {"section": SECTION, "closed": [], "targets": {"nowhere": 3}}
    assert post(client, f"{BASE}/replan", unknown).status_code == 422
    assert not LessonRunRecord.objects.exists()


def test_report_is_saved_once_per_start_with_its_period_and_counts_only(client, plan):
    stages = plan["stages"]
    closed = _on_time(plan, 2) + [{"phase": stages[2]["name"], "seconds": 90, "skipped": True}]
    body = {"section": SECTION, "started_at": STARTED, "closed": closed}
    first = post(client, f"{BASE}/report", body)
    again = post(client, f"{BASE}/report", body)
    assert first.status_code == again.status_code == 200
    assert first.json()["created"] and not again.json()["created"]
    data = again.json()
    assert not data["finished"] and data["planned_minutes"] == plan["period_minutes"]
    assert [p["phase"] for p in data["phases"]] == [s["name"] for s in stages[:3]]
    assert [p["label"] for p in data["phases"]] == [s["label"] for s in stages[:3]]
    assert data["phases"][2] == {
        "phase": stages[2]["name"],
        "label": stages[2]["label"],
        "planned": stages[2]["minutes"],
        "actual": 1.5,
        "skipped": True,
    }
    record = LessonRunRecord.objects.get()
    assert (record.section, record.lesson.code, record.period) == (SECTION, LESSON, K)
    finished = {**body, "started_at": "2026-11-17T07:00:00+03:00", "closed": _on_time(plan, len(stages))}
    assert post(client, f"{BASE}/report", finished).json()["finished"]
    logs = AuditLog.objects.filter(action="run.report")
    assert logs.count() == 3
    assert not any(name in json.dumps(log.payload, ensure_ascii=False) for log in logs for name in NAMES)


def test_report_start_is_in_server_time_and_checked_after_the_section(client):
    # الخطة تحمل ساعة الخادم فتصحّح الواجهة بها بداية الحصة، فلا يُرفض تقرير جهاز ساعته متقدمة
    before = timezone.now()
    plan = client.get(BASE, {"section": SECTION}).json()
    assert before <= timezone.datetime.fromisoformat(plan["server_time"]) <= timezone.now()
    future = (timezone.now() + timezone.timedelta(hours=1)).isoformat()
    body = {"section": SECTION, "started_at": future, "closed": []}
    assert post(client, f"{BASE}/report", body).status_code == 422
    # وشعبة غيره 403 قبل فحص البداية، ويُسجَّل رفضها كباقي المسارات
    assert post(client, f"{BASE}/report", {**body, "section": OTHER}).status_code == 403
    assert AuditLog.objects.filter(action="run.denied").count() == 1
    assert not LessonRunRecord.objects.exists()


def test_other_section_is_refused_on_every_route_and_logged(client):
    for response in (
        client.get(BASE, {"section": OTHER}),
        post(client, f"{BASE}/replan", {"section": OTHER}),
        post(client, f"{BASE}/report", {"section": OTHER, "started_at": STARTED, "closed": []}),
    ):
        assert response.status_code == 403
    assert AuditLog.objects.filter(action="run.denied").count() == 3
    assert not LessonRunRecord.objects.exists()


def test_without_a_section_the_period_runs_from_the_prep_and_no_report_is_kept(client, plan):
    """الزر دائمًا (قرار المالك 2026-12-13): معلم بلا طلاب يشغّل حصته بتحضيره، والملخص يُعاد ولا يُحفظ تقرير."""
    bare = Client()
    bare.force_login(ensure_school_teacher("no-roster", "Bila-Shuba-2026")[0])  # pragma: allowlist secret
    for query in ({}, {"section": ""}):
        response = bare.get(BASE, query)
        assert response.status_code == 200, response.content
        data = response.json()
        assert data["section"] == ""
        assert [s["name"] for s in data["stages"]] == [s["name"] for s in plan["stages"]]
    replan = post(bare, f"{BASE}/replan", {"closed": _on_time(plan, 1)})
    assert replan.status_code == 200 and replan.json()["stage"] == plan["stages"][1]["name"]
    body = {"started_at": STARTED, "closed": _on_time(plan, len(plan["stages"]))}
    report = post(bare, f"{BASE}/report", body)
    assert report.status_code == 200
    assert report.json()["finished"] and not report.json()["saved"] and not report.json()["created"]
    assert not LessonRunRecord.objects.exists()
    assert AuditLog.objects.get(action="run.report").payload["saved"] is False
    assert not AuditLog.objects.filter(action="run.denied").exists()
    # ومع الشعبة يُحفظ كما كان
    saved = post(client, f"{BASE}/report", {**body, "section": SECTION}).json()
    assert saved["saved"] and saved["created"]


def test_unknown_period_is_404(client):
    assert (
        client.get(f"/api/v1/preps/{GRADE10_SLUG}/{LESSON}/99/run", {"section": SECTION}).status_code == 404
    )
    assert client.get(f"/api/v1/preps/{GRADE10_SLUG}/quiz-u99/1/run", {"section": SECTION}).status_code == 404


def _non_lesson(kind: str):
    return next(p.prep for p in selectors.non_lesson_preps(GRADE10_SLUG) if p.prep.kind == kind)


def test_non_lesson_period_runs_its_three_stages_and_saves_its_report_by_item(client):
    """قرار المالك 2026-12-12: التهيئة والنشاط والغلق بدقائق ورقتها، وصفوف النشاط مهام (العمل ثم تقييمه)، وأوراقها
    المولّدة فيما يوزَّع بلا أسئلة كشف، وتقريرها بمقررها ومفتاح بندها بلا درس."""
    quiz = _non_lesson("quiz")
    url = f"/api/v1/preps/{GRADE10_SLUG}/{quiz.slug}/{quiz.k}/run"
    response = client.get(url, {"section": SECTION})
    assert response.status_code == 200, response.content
    assert "no-store" in response["Cache-Control"]
    plan = response.json()
    assert (plan["title"], plan["kind"]) == (quiz.title, "quiz")
    stages = plan["stages"]
    assert [s["name"] for s in stages] == ["warmup", "activity", "closing"]
    assert [s["minutes"] for s in stages] == [5, 30, 10] and plan["period_minutes"] == 45
    assert all(not s["questions"] for s in stages)
    activity = stages[1]
    assert activity["tasks"][0] == "تعليمات الاختبار وتوزيع الأوراق"
    assert activity["tasks"][1].startswith("الاختبار القصير")
    assert activity["hand_outs"] == [p.label for p in quiz.papers]
    assert not stages[0]["hand_outs"] and not stages[2]["hand_outs"]

    late = [{"phase": "warmup", "seconds": 8 * 60}]
    replan = post(client, f"{url}/replan", {"section": SECTION, "closed": late, "elapsed": 0})
    assert replan.status_code == 200 and replan.json()["stage"] == "activity"
    assert sum(replan.json()["minutes"].values()) == 37

    closed = [{"phase": s["name"], "seconds": s["minutes"] * 60} for s in stages]
    body = {"section": SECTION, "started_at": STARTED, "closed": closed}
    first = post(client, f"{url}/report", body)
    again = post(client, f"{url}/report", body)
    assert first.status_code == again.status_code == 200
    assert first.json()["created"] and not again.json()["created"] and again.json()["finished"]
    assert [p["label"] for p in again.json()["phases"]] == ["التهيئة", "النشاط", "الغلق"]
    record = LessonRunRecord.objects.get()
    assert record.lesson is None and (record.course.slug, record.item, record.period) == (
        GRADE10_SLUG,
        quiz.slug,
        quiz.k,
    )
    lesson_body = {"section": SECTION, "started_at": STARTED, "closed": []}  # البداية نفسها لدرس لا تتعارض
    assert post(client, f"{BASE}/report", lesson_body).status_code == 200
    assert LessonRunRecord.objects.count() == 2


def test_non_lesson_period_still_refuses_another_section(client):
    quiz = _non_lesson("quiz")
    url = f"/api/v1/preps/{GRADE10_SLUG}/{quiz.slug}/{quiz.k}/run"
    assert client.get(url, {"section": OTHER}).status_code == 403
    assert AuditLog.objects.filter(action="run.denied").count() == 1


def test_routes_need_a_session():
    assert Client().get(BASE, {"section": SECTION}).status_code == 401
