"""تعدد المدارس M10.1 (أ)، قرار المالك 2026-12-06: مدرسة ثابتة لكل حساب، واسمها في الطباعة من نموذجها.

الحساب بلا مدرسة ملف طباعته ونصه الحر كما هما؛ ومنذ M10.1 (ب) لا يبلغ المسارات منه إلا المشرف العام
(`test_school_required.py`).
"""

import io
import json

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from docx import Document

from apps.core.models import AuditLog, School, SchoolMembership
from apps.core.selectors import school_of, unassigned_staff
from apps.core.services import SchoolLockedError, assign_school, ensure_school
from apps.papers import pdf
from apps.papers import selectors as paper_selectors
from apps.papers.access import TEACHER_GROUP, ensure_teacher
from apps.papers.models import PrintProfile
from apps.papers.services import save_print_profile
from apps.papers.word.builder import build_docx
from apps.planning.selectors import deck_school

pytestmark = pytest.mark.django_db

PASSWORD = "Rasm-Bayani-2026"  # pragma: allowlist secret
WAKRA = "مدرسة الوكرة الثانوية للبنين"


def actions(prefix: str) -> list[tuple[str, str]]:
    return list(
        AuditLog.objects.filter(action__startswith=prefix).order_by("pk").values_list("action", "target")
    )


@pytest.fixture
def school() -> School:
    return ensure_school("wakra", WAKRA)[0]


@pytest.fixture
def teacher():
    return ensure_teacher("teacher", PASSWORD)[0]


# ---------- الخدمات ----------


def test_ensure_school_creates_then_renames_with_one_audit_per_change():
    school, created = ensure_school("wakra", "  مدرسة الوكرة  ")
    assert created and school.name == "مدرسة الوكرة"
    assert ensure_school("wakra", "مدرسة الوكرة") == (school, False)
    renamed, created = ensure_school("wakra", WAKRA)
    assert not created and renamed.pk == school.pk and renamed.name == WAKRA
    ensure_school("wakra", WAKRA)
    assert actions("school.") == [("school.create", "wakra"), ("school.rename", "wakra")]
    assert str(renamed) == WAKRA


def test_ensure_school_refuses_an_empty_name():
    with pytest.raises(ValueError):
        ensure_school("wakra", "   ")
    assert not School.objects.exists()


def test_assign_school_is_idempotent_and_never_moves_an_account(school, teacher):
    assert school_of(teacher) is None
    assert assign_school(teacher, school) is True
    assert assign_school(teacher, school) is False
    assert school_of(teacher) == school
    other = ensure_school("khor", "مدرسة الخور")[0]
    with pytest.raises(SchoolLockedError):
        assign_school(teacher, other)
    assert SchoolMembership.objects.get(user=teacher).school == school
    assert actions("school.assign") == [("school.assign", "wakra")]
    assert SchoolMembership.objects.get(user=teacher).is_coordinator is False


def test_school_of_an_anonymous_or_unsaved_user_is_none():
    assert school_of(None) is None
    assert school_of(get_user_model()(username="ghost")) is None


# ---------- الأوامر ----------


def test_create_school_command_is_idempotent():
    out = io.StringIO()
    call_command("create_school", "wakra", "--name", WAKRA, stdout=out)
    call_command("create_school", "wakra", "--name", WAKRA, stdout=out)
    assert School.objects.get(slug="wakra").name == WAKRA
    assert actions("school.") == [("school.create", "wakra")]
    with pytest.raises(CommandError):
        call_command("create_school", "wakra", "--name", " ")


def test_assign_all_unassigned_covers_teachers_and_superusers_and_leaves_the_assigned(school, teacher):
    users = get_user_model().objects
    admin = users.create_superuser("owner", password=PASSWORD)
    plain = users.create_user("plain", password=PASSWORD)  # ليس معلمًا ولا مشرفًا: لا يُسند
    elsewhere = ensure_teacher("moved", PASSWORD)[0]
    khor = ensure_school("khor", "مدرسة الخور")[0]
    assign_school(elsewhere, khor)
    assert list(unassigned_staff(TEACHER_GROUP)) == [teacher, admin]

    out = io.StringIO()
    call_command("assign_school", "wakra", "--all-unassigned", "--dry-run", stdout=out)
    assert "2" in out.getvalue() and not SchoolMembership.objects.filter(school=school).exists()

    call_command("assign_school", "wakra", "--all-unassigned", stdout=out)
    assert {m.user for m in SchoolMembership.objects.filter(school=school)} == {teacher, admin}
    assert school_of(elsewhere) == khor and school_of(plain) is None
    before = AuditLog.objects.count()
    call_command("assign_school", "wakra", "--all-unassigned", stdout=out)
    assert AuditLog.objects.count() == before


def test_assign_school_command_needs_an_existing_school():
    with pytest.raises(CommandError):
        call_command("assign_school", "nowhere", "--all-unassigned")


def test_create_teacher_with_school_assigns_new_and_unassigned_but_never_moves(monkeypatch, school):
    monkeypatch.setattr("getpass.getpass", lambda prompt="": PASSWORD)
    call_command("create_teacher", "huda", "--school", "wakra", stdout=io.StringIO())
    huda = get_user_model().objects.get(username="huda")
    assert school_of(huda) == school and huda.groups.filter(name=TEACHER_GROUP).exists()

    legacy = ensure_teacher("legacy", PASSWORD)[0]
    call_command("create_teacher", "legacy", "--school", "wakra", stdout=io.StringIO())
    assert school_of(legacy) == school

    ensure_school("khor", "مدرسة الخور")
    with pytest.raises(CommandError):
        call_command("create_teacher", "huda", "--school", "khor")
    with pytest.raises(CommandError):
        call_command("create_teacher", "huda", "--school", "nowhere")
    assert school_of(huda) == school


# create_teacher بلا --school لحساب بلا مدرسة يُرفض منذ M10.1 (ب): `test_school_required.py`.


# ---------- اسم المدرسة في الطباعة ----------


def test_print_profile_takes_the_school_name_from_the_model_for_a_member(school, teacher):
    PrintProfile.objects.create(user=teacher, school="نص حر قديم")
    assert paper_selectors.print_profile(teacher)["school"] == "نص حر قديم"
    assert paper_selectors.school_locked(teacher) is False
    assign_school(teacher, school)
    assert paper_selectors.print_profile(teacher)["school"] == WAKRA
    assert paper_selectors.school_locked(teacher) is True
    assert set(paper_selectors.print_profile(teacher)) == set(paper_selectors.PROFILE_FIELDS)


def test_print_profile_defaults_carry_the_school_for_a_member_without_a_saved_profile(school, teacher):
    assign_school(teacher, school)
    assert paper_selectors.print_profile(teacher)["school"] == WAKRA
    assert not PrintProfile.objects.filter(user=teacher).exists()  # لا كتابة عند القراءة


def test_saving_the_profile_ignores_the_school_of_a_member(school, teacher):
    assign_school(teacher, school)
    saved = save_print_profile(teacher, {"school": "مدرسة أخرى", "teacher_name": "أ. هدى"})
    assert saved["school"] == WAKRA and saved["teacher_name"] == "أ. هدى"
    assert PrintProfile.objects.get(user=teacher).school == ""
    fields = AuditLog.objects.filter(action="print_profile.save").latest("pk").payload["fields"]
    assert fields == ["teacher_name"]


def test_saving_the_profile_keeps_the_free_text_for_a_non_member(teacher):
    assert save_print_profile(teacher, {"school": "مدرستي"})["school"] == "مدرستي"


def profile_body(school_text: str) -> dict:
    return {
        "school": school_text,
        "teacher_name": "",
        "subject": "الرياضيات",
        "grade": "",
        "exam_minutes": 90,
        "exam_instructions": "",
        "worksheet_instructions": "",
    }


def test_print_profile_api_marks_the_school_locked(client, school, teacher, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner", password=PASSWORD))
    free = client.put(  # المشرف العام بلا مدرسة: النص الحر مقصوصًا وغير مقفل
        "/api/v1/print-profile", json.dumps(profile_body("  مدرسة قطر ")), content_type="application/json"
    ).json()
    assert free["school"] == "مدرسة قطر" and free["school_locked"] is False
    assign_school(teacher, school)
    client.force_login(teacher)
    body = client.put(
        "/api/v1/print-profile", json.dumps(profile_body("مزوّرة")), content_type="application/json"
    )
    assert body.status_code == 200
    assert body.json()["school"] == WAKRA and body.json()["school_locked"] is True
    assert client.get("/api/v1/print-profile").json()["school"] == WAKRA


def test_me_carries_the_school_name_or_null(client, school, teacher):
    client.force_login(teacher)
    assert client.get("/api/v1/me").json()["school"] is None
    assign_school(teacher, school)
    assert client.get("/api/v1/me").json()["school"] == WAKRA


@pytest.mark.parametrize("fmt", ["pdf", "docx"])
def test_printing_forces_the_member_school_over_what_the_client_sends(
    client, monkeypatch, school, teacher, fmt, django_user_model
):
    sent: list[dict] = []

    def capture(owner_id, payload, title, fmt="pdf"):
        sent.append(payload)
        return {"id": "job", "status": "queued", "error": "", "filename": f"x.{fmt}"}

    monkeypatch.setattr(pdf, "create_job", capture)
    assign_school(teacher, school)
    client.force_login(teacher)
    paper = client.get("/api/v1/papers/worksheet", {"lesson": "3.1", "count": 2, "seed": 5}).json()
    body = {"papers": [paper], "profile": profile_body("مدرسة مزوّرة")}
    url = f"/api/v1/{fmt}"
    assert client.post(url, json.dumps(body), content_type="application/json").status_code == 202
    client.force_login(django_user_model.objects.create_superuser("owner", password=PASSWORD))
    assert client.post(url, json.dumps(body), content_type="application/json").status_code == 202
    # المشرف العام بلا مدرسة كما كان
    assert [payload["profile"]["school"] for payload in sent] == [WAKRA, "مدرسة مزوّرة"]


@pytest.mark.parametrize("fmt", ["pdf", "docx"])
def test_the_profile_as_read_goes_back_to_saving_and_printing(client, monkeypatch, school, teacher, fmt):
    """الواجهة ترسل الترويسة كما قرأتها، ومعها school_locked، للحفظ والطباعة: يقبلها الخادم ولا يغيّر شيئًا."""
    monkeypatch.setattr(
        pdf,
        "create_job",
        lambda owner_id, payload, title, fmt="pdf": {
            "id": "job",
            "status": "queued",
            "error": "",
            "filename": "",
        },
    )
    assign_school(teacher, school)
    client.force_login(teacher)
    read = client.get("/api/v1/print-profile").json()
    assert read["school_locked"] is True and read["school"] == WAKRA
    saved = client.put("/api/v1/print-profile", json.dumps(read), content_type="application/json")
    assert saved.status_code == 200 and saved.json() == read
    paper = client.get("/api/v1/papers/worksheet", {"lesson": "3.1", "count": 2, "seed": 5}).json()
    body = {"papers": [paper], "profile": read}
    assert client.post(f"/api/v1/{fmt}", json.dumps(body), content_type="application/json").status_code == 202


@pytest.mark.parametrize("template", ["awraq", "school"])
def test_word_prints_the_school_name_from_the_model(client, school, teacher, template):
    assign_school(teacher, school)
    client.force_login(teacher)
    paper = client.get("/api/v1/papers/worksheet", {"lesson": "3.1", "count": 2, "seed": 5}).json()
    profile = paper_selectors.with_school(teacher, profile_body("مدرسة مزوّرة"))
    doc = Document(io.BytesIO(build_docx({"papers": [paper], "profile": profile, "template": template})))
    text = "".join(doc.element.body.itertext()) + "".join(
        "".join(section.header._element.itertext()) for section in doc.sections
    )
    assert WAKRA in text and "مزوّرة" not in text


def test_deck_cover_school_follows_the_model(school, teacher):
    PrintProfile.objects.create(user=teacher, school="نص حر")
    assert deck_school(teacher) == "نص حر"
    assign_school(teacher, school)
    assert deck_school(teacher) == WAKRA
    assert deck_school(None) == ""
