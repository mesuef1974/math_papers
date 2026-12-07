"""نسخ الطلاب من اختبار قصير محفوظ برموزها (M7.1 ب2، قرار المالك 2026-12-06): نسخة لكل طالب بالنموذج المختار ورمز
يعرّف الورقة ونموذجها وصاحبها وما طُبع فعلًا، ومفتاح كل نموذج مرة بلا اسم. النموذج ب من لقطة الورقة لا من بذرتها،
وتعديل الورقة أو حذفها أو تغيّر نسخة نموذجها يُبطل رموزها، ولا اسم ولا رقم قيد في الرمز ولا في السجل."""

import io
import json

import cv2
import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client
from docx import Document
from docx.enum.section import WD_SECTION
from pydantic import ValidationError

from apps.core.models import AuditLog
from apps.core.tests.support import ensure_school_teacher
from apps.papers import pdf, sheet_code
from apps.papers import services as paper_services
from apps.papers.api import PaperOut, PrintPayload
from apps.papers.domain.generators import generator_version
from apps.papers.models import SavedPaper
from apps.papers.sheet_code import InvalidSheetCodeError, SavedCopy
from apps.papers.tests.photo import docx_frames
from apps.papers.word.builder import ANSWER_GRID_CM, build_docx
from apps.planning import selectors, services, student_copies
from apps.planning.models import SectionStudent

pytestmark = pytest.mark.django_db

SECTION = "12/2"
PASSWORD = "Rasm-Bayani-2026"  # pragma: allowlist secret
# أرقام قيد من ثمانية أرقام: لا تقع مصادفةً في رقم ورقة ولا رقم صف ولا بصمة
STUDENTS = (("20269918", "مريم", "الكواري"), ("20269917", "سالم", "المري"), ("20269919", "نورة", "السادة"))
PRIVATE = ("مريم", "الكواري", "سالم", "المري", "نورة", "السادة", "20269917", "20269918", "20269919")
BY_ENROLLMENT = ["سالم المري", "مريم الكواري", "نورة السادة"]


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


def post(client, path, body):
    return client.post(path, json.dumps(body), content_type="application/json")


def patch(client, path, body):
    return client.patch(path, json.dumps(body), content_type="application/json")


def recipe_for(paper, replacements=()):
    return {
        "kind": paper["kind"],
        "blueprint": paper["blueprint"],
        "lesson_code": paper["lesson_code"],
        "count": 0,
        "level": paper["level"],
        "seed": paper["seed"],
        "replacements": list(replacements),
    }


def fingerprints(paper):
    return [part["fingerprint"] for q in paper["questions"] for part in q["parts"]]


@pytest.fixture
def teacher(teacher_client):
    return get_user_model().objects.get(username="teacher")


@pytest.fixture
def roster(teacher):
    return [
        SectionStudent.objects.create(
            owner=teacher, section=SECTION, enrollment_no=number, first_name=first, last_name=last
        )
        for number, first, last in STUDENTS
    ]


@pytest.fixture
def quiz(teacher_client):
    """اختبار قصير محفوظ عبر المسار نفسه الذي يحفظ به المعلم (لقطة بمخطط الورقة): (رقمه، لقطته)."""
    paper = teacher_client.get("/api/v1/papers/quiz", {"lessons": "1.1,1.2", "seed": 4}).json()
    response = post(teacher_client, "/api/v1/saved", {"paper": paper, "recipe": recipe_for(paper)})
    assert response.status_code == 201, response.content
    return response.json()["id"], paper


def replace_first_part(client, pk, paper):
    """استبدال مسألة السؤال الأول كما تفعل صفحة التوليد ثم حفظ الورقة برقمها: (اللقطة الجديدة، الجزء البديل)."""
    part = paper["questions"][0]["parts"][0]
    new = post(
        client,
        "/api/v1/papers/replace-part",
        {"lesson": part["lesson"], "slot": part["slot"], "exclude": fingerprints(paper), "seed": 5},
    ).json()
    seed = new.pop("seed")
    edited = {**paper, "questions": [{**paper["questions"][0], "parts": [new]}, *paper["questions"][1:]]}
    recipe = recipe_for(
        paper, [{"question": 1, "label": "", "seed": seed, "fingerprint": new["fingerprint"]}]
    )
    response = patch(client, f"/api/v1/saved/{pk}", {"paper": edited, "recipe": recipe})
    assert response.status_code == 200, response.content
    return edited, new


def copies_url(pk: int) -> str:
    return f"/api/v1/saved/{pk}/copies"


def request_copies(client, pk, form="alternate", fmt="docx", section=SECTION):
    return post(client, copies_url(pk), {"section": section, "form": form, "format": fmt})


def docx_text(data: bytes) -> str:
    """نص ملف Word كما يقرؤه أي قارئ: فقرات الجسم والجداول المتداخلة، سطرًا سطرًا."""
    document = Document(io.BytesIO(data))
    lines = []

    def walk(container):
        for paragraph in container.paragraphs:
            lines.append(paragraph.text)
        for table in container.tables:
            for row in table.rows:
                for cell in row.cells:
                    walk(cell)

    walk(document)
    return "\n".join(lines)


def test_each_copy_carries_its_students_code_and_form(teacher, roster, quiz):
    pk, paper = quiz
    payload = student_copies.payload(teacher, pk, SECTION, "alternate")
    parsed = PrintPayload.model_validate(payload)  # الحقول الجديدة لا تسقط في مخطط صفحة الطباعة
    assert parsed.students == BY_ENROLLMENT and not parsed.show_key and not parsed.bubble
    assert [p.form for p in parsed.papers] == ["A", "B", "A"]  # تناوب بترتيب رقم القيد
    assert [k.form for k in parsed.keys] == ["A", "B"]  # مفتاح كل نموذج مرة
    row = SavedPaper.objects.get(pk=pk)
    ordered = sorted(roster, key=lambda s: s.enrollment_no)
    for code, student, printed in zip(parsed.codes, ordered, payload["papers"], strict=True):
        recipe = sheet_code.decode(code.code)
        form = printed["form"]
        assert recipe == SavedCopy(
            "quiz",
            pk,
            form,
            student.pk,
            generator_version(row.course.slug),
            paper_services.copy_digest(paper_services.copy_paper(row, form)),
        )
        assert code.qr == list(sheet_code.qr_rows(code.code))
        assert selectors.read_sheet_code(teacher, code.code) == recipe
    # النموذج أ لقطة الورقة كما حُفظت بمسائلها
    assert fingerprints(payload["papers"][0]) == fingerprints(paper)
    # نموذج واحد للجميع: ب وحده ومفتاحه وحده
    only_b = PrintPayload.model_validate(student_copies.payload(teacher, pk, SECTION, "B"))
    assert [p.form for p in only_b.papers] == ["B"] * 3 and [k.form for k in only_b.keys] == ["B"]


def test_form_b_follows_the_saved_snapshot_with_its_replacements(teacher_client, teacher, roster, quiz):
    """النموذج ب من لقطة الورقة نفسها بعد الاستبدال لا من بذرتها: لا يكرر مسألة من أ ولا المسألة البديلة."""
    pk, paper = quiz
    edited, new = replace_first_part(teacher_client, pk, paper)
    row = SavedPaper.objects.get(pk=pk)
    form_b = paper_services.copy_paper(row, "B")
    assert form_b == paper_services.build_form_b(row.snapshot, row.course.slug)
    assert form_b["form"] == "B" and len(form_b["questions"]) == len(edited["questions"])
    assert not set(fingerprints(form_b)) & set(fingerprints(edited))
    assert new["fingerprint"] in fingerprints(edited)


def test_editing_or_deleting_the_paper_invalidates_its_codes(teacher_client, teacher, roster, quiz):
    pk, paper = quiz
    codes = [c["code"] for c in student_copies.payload(teacher, pk, SECTION, "alternate")["codes"]]
    assert all(selectors.read_sheet_code(teacher, code) for code in codes)
    # التسمية لا تغيّر ما طُبع
    assert patch(teacher_client, f"/api/v1/saved/{pk}", {"title": "اختبار الأسبوع"}).status_code == 200
    assert all(selectors.read_sheet_code(teacher, code) for code in codes)
    replace_first_part(teacher_client, pk, paper)
    for code in codes:
        with pytest.raises(InvalidSheetCodeError):
            selectors.read_sheet_code(teacher, code)
    fresh = student_copies.payload(teacher, pk, SECTION, "A")["codes"][0]["code"]
    assert selectors.read_sheet_code(teacher, fresh).paper == pk
    assert teacher_client.delete(f"/api/v1/saved/{pk}").status_code == 204
    with pytest.raises(InvalidSheetCodeError):
        selectors.read_sheet_code(teacher, fresh)


def test_form_b_code_is_rejected_when_its_copy_changes(teacher, roster, quiz, monkeypatch):
    """مولّد تغيّرت به نسخة النموذج ب بعد الطباعة: رمز ب يُرفض فلا يُصحَّح بمفتاح غير مفتاحه، ورمز أ (اللقطة) يبقى."""
    pk, _ = quiz
    codes = [c["code"] for c in student_copies.payload(teacher, pk, SECTION, "alternate")["codes"]]
    real = paper_services.build_form_b

    def changed(snapshot, course, lessons=None):
        paper = real(snapshot, course, lessons)
        return {**paper, "questions": paper["questions"][::-1]}

    monkeypatch.setattr(paper_services, "build_form_b", changed)
    assert selectors.read_sheet_code(teacher, codes[0]).form == "A"
    with pytest.raises(InvalidSheetCodeError):
        selectors.read_sheet_code(teacher, codes[1])


def test_code_carries_no_name_or_enrollment_and_reads_only_for_its_teacher(teacher, roster, quiz):
    pk, _ = quiz
    payload = student_copies.payload(teacher, pk, SECTION, "alternate")
    for card in payload["codes"]:
        assert card["code"].isascii()
        assert card["code"].startswith(f"3/Q/{pk}/")
        assert not any(
            value in card["code"] or value in repr(sheet_code.decode(card["code"])) for value in PRIVATE
        )
    # الأسماء في حمولة الطباعة وحدها: لا تدخل لقطة الورقة المحفوظة
    stored = json.dumps(SavedPaper.objects.get(pk=pk).snapshot, ensure_ascii=False)
    assert not any(value in stored for value in PRIVATE)
    code = payload["codes"][0]["code"]
    other, _ = ensure_school_teacher("teacher2", PASSWORD)
    SectionStudent.objects.create(
        owner=other, section=SECTION, enrollment_no="1001", first_name="س", last_name="م"
    )
    with pytest.raises(InvalidSheetCodeError) as foreign:
        selectors.read_sheet_code(other, code)
    roster[1].delete()  # صاحب النسخة الأولى بترتيب رقم القيد
    with pytest.raises(InvalidSheetCodeError) as gone:
        selectors.read_sheet_code(teacher, code)
    assert str(foreign.value) == str(gone.value)


def test_word_copies_carry_names_codes_and_one_key_per_form(teacher, roster, quiz):
    pk, _ = quiz
    payload = student_copies.payload(teacher, pk, SECTION, "alternate")
    data = build_docx(payload)
    text = docx_text(data)
    assert sheet_code.find_codes(text) == [card["code"] for card in payload["codes"]]
    assert all(name in text for name in BY_ENROLLMENT)
    assert not any(number in text for number in PRIVATE[6:])  # الاسم وحده بلا رقم قيد
    # نموذج كل نسخة في ترويستها مع الاسم، ثم مفتاح كل نموذج مرة بترويسة بلا اسم
    lines = text.splitlines()
    assert lines.count("النموذج") == 5  # ثلاث نسخ ومفتاحان
    assert [line for line in lines if line.startswith("اسم الطالب")] == [
        f"اسم الطالب: {n}" for n in BY_ENROLLMENT
    ]
    assert sum(line.startswith("مفتاح الحل:") for line in lines) == 2


def test_print_payload_keys_belong_to_student_copies_only(teacher, roster, quiz):
    pk, _ = quiz
    payload = student_copies.payload(teacher, pk, SECTION, "A")
    with pytest.raises(ValidationError):
        PrintPayload.model_validate({**payload, "students": [], "codes": []})
    # صفحات الفراغ لنسخ الطلاب وحدها وبعدد أوراقها
    assert PrintPayload.model_validate({**payload, "blank_after": [True, False, True]}).blank_after
    with pytest.raises(ValidationError):
        PrintPayload.model_validate({**payload, "blank_after": [True, False]})
    with pytest.raises(ValidationError):
        PrintPayload.model_validate({**payload, "copies": False, "blank_after": [True, False, True]})


def test_teacher_downloads_word_copies(teacher_client, teacher, roster, quiz):
    pk, _ = quiz
    response = request_copies(teacher_client, pk)
    assert response.status_code == 202, response.content
    job = response.json()
    assert job["status"] == "done" and job["filename"].endswith(".docx")
    assert not any(value in job["filename"] for value in PRIVATE)
    file = teacher_client.get(f"/api/v1/pdf/{job['id']}/file")
    assert file.status_code == 200
    codes = sheet_code.find_codes(docx_text(b"".join(file.streaming_content)))
    recipes = [sheet_code.decode(code) for code in codes]
    assert sorted(r.student for r in recipes) == sorted(s.pk for s in roster)
    assert [r.form for r in recipes] == ["A", "B", "A"]
    stranger = Client()
    stranger.force_login(ensure_school_teacher("teacher2", PASSWORD)[0])
    assert stranger.get(f"/api/v1/pdf/{job['id']}").status_code == 404
    logs = AuditLog.objects.filter(action__startswith="copies.")
    assert {log.action for log in logs} == {"copies.request", "copies.build"}
    assert logs.get(action="copies.request").payload == {"form": "alternate", "format": "docx"}
    assert logs.get(action="copies.build").payload == {
        "copies": 3,
        "forms": {"A": 2, "B": 1},
        "status": "done",
    }
    written = json.dumps([[log.target, log.payload] for log in logs], ensure_ascii=False)
    assert not any(value in written for value in PRIVATE)


def test_repeated_request_reuses_the_running_job(teacher, quiz):
    pk, _ = quiz
    first, new = student_copies.start(teacher, pk, "اختبار", SECTION, "A", "pdf")
    again, repeated = student_copies.start(teacher, pk, "اختبار", SECTION, "A", "pdf")
    assert new and not repeated and again["id"] == first["id"]
    other, other_new = student_copies.start(teacher, pk, "اختبار", SECTION, "alternate", "pdf")
    assert other_new and other["id"] != first["id"]


COPY_PAGES = {"A": 3, "B": 2}  # نموذج صفحات ثابت: النسخة أ فردية وب زوجية، ومفتاح كل نموذج صفحة


def fake_pdf(payload: dict) -> bytes:
    """ملف بعدد صفحات الحمولة كما يطبعها Chromium: كل نسخة صفحات نموذجها، والفارغة صفحة، ومفتاح كل نموذج صفحة."""
    pages = (
        sum(COPY_PAGES[paper["form"]] for paper in payload["papers"])
        + sum(payload.get("blank_after", []))
        + len(payload.get("keys", []))
    )
    return b"%PDF-1.7 copies" + b" /Type /Page" * pages


@pytest.fixture
def chromium(monkeypatch):
    """Chromium وهمي: كل نسخة منفردة بعدد صفحاتها، والملف الكامل من صفحة الطباعة نفسها برمزها الموقَّع."""
    seen: dict = {"extra": 0, "singles": []}

    def singles(parts):
        seen["singles"].append(len(parts))
        return [fake_pdf(part) for part in parts]

    def render(address: str) -> bytes:
        seen["token"] = address.rsplit("/", 1)[-1]
        seen["page"] = Client().get(f"/api/v1/pdf/print/{seen['token']}")
        return fake_pdf(seen["page"].json()) + b" /Type /Page" * seen["extra"]

    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "render_payloads", singles)
    monkeypatch.setattr(pdf, "render_pdf", render)
    return seen


def test_print_page_payload_carries_codes_and_keys(teacher_client, roster, quiz, chromium):
    """PDF: صفحة الطباعة تقرأ الحمولة برمزها الموقَّع ومنها الرموز ومفتاحا النموذجين، ثم تُحذف الحمولة (فيها أسماء)."""
    pk, _ = quiz
    seen = chromium
    job = request_copies(teacher_client, pk, fmt="pdf").json()
    assert job["status"] == "done" and job["filename"].endswith(".pdf")
    page = seen["page"].json()
    assert page["students"] == BY_ENROLLMENT
    assert [sheet_code.decode(c["code"]).form for c in page["codes"]] == ["A", "B", "A"]
    assert [k["form"] for k in page["keys"]] == ["A", "B"]
    # المفتاح بمخطط الورقة: توزيع درجة كل مقالي مشتق في النموذجين (ب مبني في الخادم بلا توزيع)
    essays = [
        part for k in page["keys"] for q in k["questions"] if q["kind"] == "essay" for part in q["parts"]
    ]
    assert essays and all(part["marking"] for part in essays)
    assert Client().get(f"/api/v1/pdf/print/{seen['token']}").status_code == 404


def test_pdf_copies_start_a_new_sheet_each_on_both_sides(teacher_client, roster, quiz, chromium):
    """الوجهان (قرار المالك 2026-12-06): صفحة فارغة عمدًا بعد كل نسخة صفحاتها فردية، ومنها الأخيرة لأن المفاتيح تليها،
    فتبدأ كل نسخة وأول مفتاح صفحة فردية؛ والعدّ بطباعة كل نسخة منفردة ثم نسخة بمفاتيحها."""
    pk, _ = quiz
    job = request_copies(teacher_client, pk, fmt="pdf").json()
    assert job["status"] == "done", job
    page = chromium["page"].json()
    assert page["copies"] is True
    assert page["blank_after"] == [True, False, True]  # أ ثلاث صفحات، ب صفحتان، وأ الأخيرة قبل المفاتيح
    assert chromium["singles"] == [4]  # ثلاث نسخ منفردة ثم الأولى بمفاتيحها، في متصفح واحد
    starts, page_no = [], 1
    for paper, blank in zip(page["papers"], page["blank_after"], strict=True):
        starts.append(page_no)
        page_no += COPY_PAGES[paper["form"]] + blank
    starts.append(page_no)  # أول مفتاح
    assert all(start % 2 for start in starts), starts
    assert teacher_client.get(f"/api/v1/pdf/{job['id']}").json()["pages"] == page_no - 1 + 2


def test_pdf_copies_with_unexpected_pages_are_refused(teacher_client, roster, quiz, chromium):
    """ملف لا يطابق عدد صفحاته المنتظر يُرفض برسالته ولا يُنزَّل."""
    pk, _ = quiz
    chromium["extra"] = 1
    job = request_copies(teacher_client, pk, fmt="pdf").json()
    assert (job["status"], job["error"]) == ("error", pdf.PAGINATION)
    assert teacher_client.get(f"/api/v1/pdf/{job['id']}/file").status_code == 404


def test_word_copies_start_each_copy_and_the_keys_on_an_odd_page(
    teacher_client, teacher, roster, quiz, monkeypatch
):
    """Word بلا متصفح: كل نسخة بعد الأولى وقسم المفاتيح قسم يبدأ بصفحة فردية، والترقيم متصل؛ وغير النسخ كما كان."""
    pk, _ = quiz

    def no_browser(parts):
        raise AssertionError("Word لا يعدّ الصفحات بالمتصفح")

    monkeypatch.setattr(pdf, "render_payloads", no_browser)
    assert request_copies(teacher_client, pk).json()["status"] == "done"
    payload = student_copies.payload(teacher, pk, SECTION, "alternate")
    document = Document(io.BytesIO(build_docx(payload)))
    assert len(document.sections) == 4  # ثلاث نسخ ثم المفاتيح
    assert {section.start_type for section in document.sections[1:]} == {WD_SECTION.ODD_PAGE}
    assert not document.element.body.xpath(".//w:pgNumType[@w:start]")  # لا ترقيم يبدأ من جديد
    plain = Document(io.BytesIO(build_docx({**payload, "copies": False})))
    assert {section.start_type for section in plain.sections[1:]} == {WD_SECTION.NEW_PAGE}


def test_unbuildable_form_b_fails_the_job_with_its_reason(teacher_client, roster, quiz, monkeypatch):
    pk, _ = quiz

    def broken(snapshot, course, lessons=None):
        raise KeyError("slot")

    monkeypatch.setattr(paper_services, "build_form_b", broken)
    job = request_copies(teacher_client, pk, form="B").json()
    assert (job["status"], job["error"]) == ("error", paper_services.COPY_FORM_B_FAILED)


def test_other_teachers_section_is_403(teacher_client, quiz):
    pk, _ = quiz
    other, _ = ensure_school_teacher("teacher2", PASSWORD)
    SectionStudent.objects.create(
        owner=other, section=SECTION, enrollment_no="1001", first_name="س", last_name="م"
    )
    assert request_copies(teacher_client, pk).status_code == 403
    assert AuditLog.objects.filter(action="copies.denied").exists()


def test_other_teachers_paper_is_404_and_worksheet_is_422(teacher_client, roster, quiz):
    pk, _ = quiz
    stranger = Client()
    other, _ = ensure_school_teacher("teacher2", PASSWORD)
    stranger.force_login(other)
    SectionStudent.objects.create(
        owner=other, section=SECTION, enrollment_no="1001", first_name="س", last_name="م"
    )
    assert request_copies(stranger, pk).status_code == 404
    sheet = teacher_client.get("/api/v1/papers/worksheet", {"lesson": "1.2", "count": 3, "seed": 3}).json()
    recipe = {**recipe_for(sheet), "count": 3}
    worksheet_pk = post(teacher_client, "/api/v1/saved", {"paper": sheet, "recipe": recipe}).json()["id"]
    response = request_copies(teacher_client, worksheet_pk)
    assert response.status_code == 422
    assert response.json()["detail"] == paper_services.COPY_KIND_ONLY


def test_no_worker_is_503(teacher_client, roster, quiz, monkeypatch):
    pk, _ = quiz
    monkeypatch.setattr(services, "class_pack_available", lambda: False)
    response = request_copies(teacher_client, pk)
    assert response.status_code == 503
    assert response.json()["detail"].startswith("نسخ الطلاب غير متاحة")


# ───── الاختبار التجريبي المحفوظ (M7.1 ب3، قرار المالك 2026-12-06) ─────

FINAL = "g10-s1-2026-27-final"  # جدول العاشر بمجموعات الوزارة: النموذج ب يبدّل دروس فروعه داخلها


@pytest.fixture
def exam(teacher_client, loaded_courses):
    """اختبار تجريبي محفوظ من جدول العاشر عبر مسار المعلم نفسه: (رقمه، لقطته)."""
    paper = teacher_client.get("/api/v1/papers/exam", {"blueprint": FINAL, "seed": 7}).json()
    response = post(teacher_client, "/api/v1/saved", {"paper": paper, "recipe": recipe_for(paper)})
    assert response.status_code == 201, response.content
    return response.json()["id"], paper


def lessons_of(paper):
    return [(q["number"], part["lesson"]) for q in paper["questions"] for part in q["parts"]]


def test_exam_copies_rotate_form_b_and_carry_named_bubble_sheets(teacher, roster, exam):
    """نسخة التجريبي: ب كما يولّده جدوله من البذرة، وورقة تظليل لكل نسخة باسم صاحبها ورمزه نفسه، ومفتاح كل نموذج
    ومعه مفتاح ورقة إجابته؛ بلا رقم قيد."""
    pk, paper = exam
    payload = student_copies.payload(teacher, pk, SECTION, "alternate")
    parsed = PrintPayload.model_validate(payload)
    assert parsed.bubble and [p.form for p in parsed.papers] == ["A", "B", "A"]
    generated = PaperOut.model_validate(paper_services.build_exam(FINAL, paper["seed"], "B")).dict()
    form_b = payload["papers"][1]
    assert fingerprints(form_b) == fingerprints(generated)
    assert lessons_of(form_b) == lessons_of(generated) != lessons_of(paper)
    for card in payload["codes"]:
        assert card["code"].startswith(f"3/E/{pk}/")
        assert selectors.read_sheet_code(teacher, card["code"]).kind == "exam"
    data = build_docx(payload)
    text = docx_text(data)
    codes = [card["code"] for card in payload["codes"]]
    assert sheet_code.find_codes(text) == codes  # نص الرمز بعد ختام الورقة
    # وورقة تظليلها (M7.2 ب) رمزها ونصه داخل صورة إطارها؛ والمفاتيح بعد النسخ بلا رمز
    frames = docx_frames(data, ANSWER_GRID_CM)
    assert [cv2.QRCodeDetector().detectAndDecode(frame)[0] for frame in frames] == [*codes, "", ""]
    lines = text.splitlines()
    # الاسم على غلاف الكراسة وفي ترويسة ورقة التظليل مع الشعبة، بلا خانة فارغة
    named = [line.split("  ")[0] for line in lines if line.startswith("اسم الطالب")]
    assert named == [f"اسم الطالب: {name}" for name in BY_ENROLLMENT for _ in range(2)]
    assert sum(line.startswith("مفتاح ورقة الإجابة:") for line in lines) == 2
    assert not any(number in text for number in PRIVATE[6:])


def test_exam_form_b_needs_its_blueprint(teacher, roster, exam, monkeypatch):
    """جدول التجريبي حُذف بعد الطباعة: رمز أ (اللقطة) يبقى، ورمز ب يُرفض، وطلب ب يفشل برسالته للمعلم."""
    pk, _ = exam
    codes = [c["code"] for c in student_copies.payload(teacher, pk, SECTION, "alternate")["codes"]]
    monkeypatch.setattr(paper_services.selectors, "blueprint_with_items", lambda slug: None)
    assert selectors.read_sheet_code(teacher, codes[0]).form == "A"
    with pytest.raises(InvalidSheetCodeError):
        selectors.read_sheet_code(teacher, codes[1])
    with pytest.raises(paper_services.CopyError, match="اختر النموذج أ"):
        student_copies.payload(teacher, pk, SECTION, "B")
