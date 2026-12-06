"""رمز الورقة العلاجية (M7.1 ب، قرار المالك 2026-12-05): لكل ورقة في حزمة الشعبة رمز يعرّف صاحبها ودرسها وحدهما، على
ورقته في PDF وWord، بلا اسم ولا رقم قيد ولا بذرة، ويُقرأ لمعلمه وحده. والحزمة ملفان (PDF وWord) يُبنيان ويُحذفان معًا."""

import io
import json

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from docx import Document

from apps.assets.storage import LocalStorage
from apps.core.tests.support import ensure_school_teacher
from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import Lesson
from apps.papers import pdf, sheet_code
from apps.papers.api import PrintPayload
from apps.papers.domain import item_bank
from apps.papers.sheet_code import InvalidSheetCodeError, StudentSheet
from apps.papers.word.builder import build_docx
from apps.planning import selectors, services
from apps.planning.domain.calendar_engine import PlanningError
from apps.planning.models import ItemResult, SectionStudent

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

SECTION = "10/3"
URL = f"/api/v1/remedial-packs/{GRADE10_SLUG}/1.1"
PASSWORD = "Rasm-Bayani-2026"  # pragma: allowlist secret
STUDENTS = (("1001", "سالم", "المري"), ("1002", "مريم", "الكواري"))
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture(autouse=True)
def rendered(monkeypatch):
    cache.clear()
    monkeypatch.setattr(pdf, "render_payload", lambda payload: b"%PDF-1.7 pack")
    yield
    cache.clear()


@pytest.fixture
def teacher(teacher_client):
    return get_user_model().objects.get(username="teacher")


@pytest.fixture
def roster(teacher):
    """طالبان أخطأ كل منهما في بند خروج الدرس 1.1."""
    lesson = Lesson.objects.get(course__slug=GRADE10_SLUG, code="1.1")
    example = item_bank.exit_ticket(GRADE10_SLUG, "1.1", 1).example
    students = []
    for number, first, last in STUDENTS:
        student = SectionStudent.objects.create(
            owner=teacher, section=SECTION, enrollment_no=number, first_name=first, last_name=last
        )
        ItemResult.objects.create(
            student=student,
            lesson=lesson,
            example=example,
            seed=0,
            choice=0,
            correct=False,
            error_kind="sign",
        )
        students.append(student)
    return students


def docx_text(data: bytes) -> str:
    document = Document(io.BytesIO(data))
    cells = (p.text for t in document.tables for c in t._cells for p in c.paragraphs)
    return "\n".join([*(p.text for p in document.paragraphs), *cells])


def test_each_sheet_carries_its_students_code(teacher, roster):
    payload = services.class_pack_payload(teacher, GRADE10_SLUG, "1.1", SECTION)
    assert len(payload["codes"]) == len(payload["papers"]) == len(payload["students"]) == len(roster)
    for student, paper, name, code in zip(
        roster, payload["papers"], payload["students"], payload["codes"], strict=True
    ):
        assert student.first_name in name  # الترتيب واحد: الاسم والورقة والرمز لطالب واحد
        assert sheet_code.decode(code["code"]) == StudentSheet(
            "remedial", GRADE10_SLUG, "1.1", student.pk, paper["generator_version"]
        )
        assert code["qr"] == list(sheet_code.qr_rows(code["code"]))
    # حمولة صفحة الطباعة تقبل الرموز وتحفظ ترتيبها، ولا رموز بلا أسماء
    printed = PrintPayload(**payload)
    assert [c.code for c in printed.codes] == [c["code"] for c in payload["codes"]]
    with pytest.raises(ValueError, match="الرموز"):
        PrintPayload(
            **{**payload, "students": [], "codes": payload["codes"][:1], "papers": payload["papers"][:1]}
        )


def test_code_carries_no_name_enrollment_or_seed(teacher, roster):
    payload = services.class_pack_payload(teacher, GRADE10_SLUG, "1.1", SECTION)
    for paper, code in zip(payload["papers"], payload["codes"], strict=True):
        body = code["code"].rsplit(":", 1)[0]
        assert body.isascii()
        assert not any(number in body.split("/") for number, _, _ in STUDENTS)
        assert str(paper["seed"]) not in body.split("/")  # البذرة تجزئة فيها رقم القيد


def test_code_reads_only_for_its_teacher(teacher, roster):
    code = services.class_pack_payload(teacher, GRADE10_SLUG, "1.1", SECTION)["codes"][0]["code"]
    assert selectors.read_sheet_code(teacher, code).student == roster[0].pk
    other, _ = ensure_school_teacher("teacher2", PASSWORD)
    with pytest.raises(InvalidSheetCodeError):
        selectors.read_sheet_code(other, code)


def test_word_pack_carries_names_and_codes(teacher, roster):
    payload = services.class_pack_payload(teacher, GRADE10_SLUG, "1.1", SECTION)
    text = docx_text(build_docx(payload))
    assert sheet_code.find_codes(text) == [c["code"] for c in payload["codes"]]
    for _, first, last in STUDENTS:
        # الاسم في ترويسة ورقته وترويسة مفتاحها
        assert text.count(f"{first} {last}") >= 2


def test_pack_files_are_built_and_deleted_together(teacher, roster, tmp_path):
    storage = LocalStorage(tmp_path)
    scope = (teacher.pk, GRADE10_SLUG, "1.1", SECTION)
    folder = services._pack_folder(*scope)
    services.build_class_pack(teacher, GRADE10_SLUG, "1.1", SECTION, storage=storage)
    files = [f"{folder}/{name}" for name, _ in services.PACK_FILES.values()]
    assert all(storage.exists(name) for name in files) and storage.exists(f"{folder}/{services.PACK_STAMP}")
    # البصمة نفسها مع ملف ناقص (حزمة بُنيت قبل Word) تعيد البناء
    storage.delete(files[1])
    services.build_class_pack(teacher, GRADE10_SLUG, "1.1", SECTION, storage=storage)
    assert storage.exists(files[1])
    # زوال الأخطاء يحذف الملفين
    ItemResult.objects.update(correct=True, error_kind="")
    with pytest.raises(PlanningError):
        services.build_class_pack(teacher, GRADE10_SLUG, "1.1", SECTION, storage=storage)
    assert not any(storage.exists(name) for name in files)


def test_teacher_downloads_the_word_pack(teacher_client, teacher, roster):
    response = teacher_client.post(URL, json.dumps({"section": SECTION}), content_type="application/json")
    assert response.json() == {"status": "ready", "detail": ""}
    word = teacher_client.get(f"{URL}/download", {"section": SECTION, "format": "docx"})
    assert word.status_code == 200 and word["Content-Type"] == DOCX
    assert word["Content-Disposition"] == f'attachment; filename="remedial-{GRADE10_SLUG}-1.1.docx"'
    assert len(sheet_code.find_codes(docx_text(word.content))) == len(roster)
    pdf_file = teacher_client.get(f"{URL}/download", {"section": SECTION})
    assert pdf_file.status_code == 200 and pdf_file.content == b"%PDF-1.7 pack"
    assert teacher_client.get(f"{URL}/download", {"section": SECTION, "format": "zip"}).status_code == 422
