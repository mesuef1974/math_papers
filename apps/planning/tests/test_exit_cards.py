"""بطاقات الخروج بأسماء الشعبة ورموزها (M7.1 أ): بطاقة لكل طالب، ورمزها يعيد من نص Word ومن حمولة صفحة الطباعة الوصفة
نفسها والبند المطبوع نفسه، ولا اسم ولا رقم قيد في الرمز ولا في السجل، ورمز طالب معلم آخر مرفوض كالمختلق."""

import io
import json

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client
from docx import Document

from apps.core.models import AuditLog
from apps.curriculum.courses import GRADE10_SLUG
from apps.papers import pdf, sheet_code
from apps.papers.access import ensure_teacher
from apps.papers.api import PrintPayload
from apps.papers.domain.generators import generator_version
from apps.papers.domain.item_bank import exit_ticket_named
from apps.papers.sheet_code import InvalidSheetCodeError
from apps.papers.word.builder import build_docx
from apps.planning import exit_cards, selectors, services
from apps.planning.domain.check_items import PeriodItems, period_items
from apps.planning.domain.lesson_package import EXIT
from apps.planning.models import SectionStudent
from apps.planning.selectors import lesson_preps

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

SECTION = "10/3"
PASSWORD = "Rasm-Bayani-2026"  # pragma: allowlist secret
STUDENTS = (("1002", "مريم", "الكواري"), ("1001", "سالم", "المري"))
PRIVATE = ("مريم", "الكواري", "سالم", "المري", "1001", "1002")


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def period():
    """أول حصة في خطة العاشر لبطاقة خروجها بند موضوعي: (الدرس، الحصة، تحضيرها)."""
    prep = next(row.prep for row in lesson_preps(GRADE10_SLUG) if period_items(row.prep).exit is not None)
    return prep.lesson, prep.k, prep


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


def url(lesson: str, k: int) -> str:
    return f"/api/v1/preps/{GRADE10_SLUG}/{lesson}/{k}/exit-cards"


def post(client, lesson: str, k: int, fmt: str = "docx", section: str = SECTION):
    body = json.dumps({"section": section, "format": fmt})
    return client.post(url(lesson, k), body, content_type="application/json")


def docx_codes(data: bytes) -> list[str]:
    """الرموز من نص ملف Word كما يقرؤه أي قارئ: فقرات الجسم والجداول المتداخلة، سطرًا سطرًا."""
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
    return sheet_code.find_codes("\n".join(lines))


def test_card_per_student_carries_its_signed_recipe(teacher, roster, period):
    lesson, k, prep = period
    payload = exit_cards.payload(teacher, GRADE10_SLUG, lesson, k, SECTION)
    parsed = PrintPayload.model_validate(payload)  # الحقول الجديدة لا تسقط في مخطط صفحة الطباعة
    package = parsed.package
    assert package.part == "sheets" and not parsed.show_key and parsed.section == SECTION
    [sheet] = package.sheets
    assert sheet.kind == EXIT and len(sheet.entries) == 1
    # بترتيب رقم القيد، باسم كل طالب
    assert [card.student for card in sheet.cards] == ["سالم المري", "مريم الكواري"]
    items = period_items(prep)
    entry = sheet.entries[0]
    for card, student in zip(sheet.cards, sorted(roster, key=lambda s: s.enrollment_no), strict=True):
        recipe = sheet_code.decode(card.code)
        assert recipe == sheet_code.SheetRecipe(
            "exit",
            GRADE10_SLUG,
            lesson,
            k,
            prep.exit_ticket.example,
            items.exit_seed,
            student.pk,
            generator_version(GRADE10_SLUG),
            items.exit.variant,
        )
        assert card.qr == list(sheet_code.qr_rows(card.code))
        # الوصفة تعيد البند المطبوع نفسه
        rebuilt = exit_ticket_named(
            recipe.course, recipe.lesson, recipe.example, seed=recipe.seed, variant=recipe.variant
        )
        assert [option.text for option in rebuilt.options] == entry.options
        assert rebuilt.answer_index == entry.answer_index


def test_code_carries_no_name_or_enrollment(teacher, roster, period):
    lesson, k, _ = period
    payload = exit_cards.payload(teacher, GRADE10_SLUG, lesson, k, SECTION)
    for card in payload["package"]["sheets"][0]["cards"]:
        recipe = sheet_code.decode(card["code"])
        assert not any(value in card["code"] or value in repr(recipe) for value in PRIVATE)
    # الأسماء في حمولة الطباعة وحدها: لا تدخل لقطة الباقة المحفوظة
    stored = services.lesson_package_payload(teacher, GRADE10_SLUG, lesson, k)
    assert not any(value in json.dumps(stored, ensure_ascii=False) for value in PRIVATE[:4])


def test_word_text_reads_back_the_same_codes(teacher, roster, period):
    lesson, k, _ = period
    payload = exit_cards.payload(teacher, GRADE10_SLUG, lesson, k, SECTION)
    cards = payload["package"]["sheets"][0]["cards"]
    data = build_docx(payload)
    assert docx_codes(data) == [card["code"] for card in cards]
    assert [sheet_code.decode(code).student for code in docx_codes(data)] == [
        sheet_code.decode(card["code"]).student for card in cards
    ]
    text = "\n".join(
        p.text for t in Document(io.BytesIO(data)).tables for c in t._cells for p in c.paragraphs
    )
    assert "سالم المري" in text and "مريم الكواري" in text


def test_code_reads_only_for_its_teacher(teacher, roster, period):
    lesson, k, _ = period
    code = exit_cards.payload(teacher, GRADE10_SLUG, lesson, k, SECTION)["package"]["sheets"][0]["cards"][0][
        "code"
    ]
    assert selectors.read_sheet_code(teacher, code).student == roster[1].pk
    other, _ = ensure_teacher("teacher2", PASSWORD)
    SectionStudent.objects.create(
        owner=other, section=SECTION, enrollment_no="1001", first_name="س", last_name="م"
    )
    with pytest.raises(InvalidSheetCodeError) as foreign:
        selectors.read_sheet_code(other, code)
    roster[1].delete()
    with pytest.raises(InvalidSheetCodeError) as gone:
        selectors.read_sheet_code(teacher, code)
    assert str(foreign.value) == str(gone.value)  # الرفض واحد: لا يكشف وجود الطالب عند غيره


def test_teacher_downloads_word_cards(teacher_client, teacher, roster, period):
    lesson, k, _ = period
    response = post(teacher_client, lesson, k, "docx")
    assert response.status_code == 202, response.content
    job = response.json()
    assert job["status"] == "done" and job["filename"].endswith(".docx")
    assert not any(value in job["filename"] for value in PRIVATE)
    file = teacher_client.get(f"/api/v1/pdf/{job['id']}/file")
    assert file.status_code == 200
    codes = docx_codes(b"".join(file.streaming_content))
    assert sorted(sheet_code.decode(code).student for code in codes) == sorted(s.pk for s in roster)
    # مهمة المعلم لا يراها غيره
    other, _ = ensure_teacher("teacher2", PASSWORD)
    stranger = Client()
    stranger.force_login(other)
    assert stranger.get(f"/api/v1/pdf/{job['id']}").status_code == 404
    logs = AuditLog.objects.filter(action__startswith="exit_cards.")
    assert {log.action for log in logs} == {"exit_cards.request", "exit_cards.build"}
    assert logs.get(action="exit_cards.build").payload == {"cards": 2, "status": "done"}
    written = json.dumps([[log.target, log.payload] for log in logs], ensure_ascii=False)
    assert not any(value in written for value in PRIVATE)


def test_print_page_payload_carries_the_codes(teacher_client, teacher, roster, period, monkeypatch):
    """PDF: صفحة الطباعة تقرأ الحمولة برمزها الموقَّع ومنها الرموز، ثم تُحذف الحمولة بعد الطباعة (فيها أسماء)."""
    lesson, k, _ = period
    seen: dict = {}

    def render(address: str) -> bytes:
        seen["token"] = address.rsplit("/", 1)[-1]
        seen["page"] = Client().get(f"/api/v1/pdf/print/{seen['token']}")
        return b"%PDF-1.7 cards"

    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "render_pdf", render)
    job = post(teacher_client, lesson, k, "pdf").json()
    assert job["status"] == "done" and job["filename"].endswith(".pdf")
    page = seen["page"]
    assert page.status_code == 200
    cards = page.json()["package"]["sheets"][0]["cards"]
    recipes = [sheet_code.decode(card["code"]) for card in cards]
    assert sorted(r.student for r in recipes) == sorted(s.pk for s in roster)
    assert {(r.lesson, r.k) for r in recipes} == {(lesson, k)}
    assert Client().get(f"/api/v1/pdf/print/{seen['token']}").status_code == 404


def test_other_teachers_section_is_403(teacher_client, period):
    lesson, k, _ = period
    other, _ = ensure_teacher("teacher2", PASSWORD)
    SectionStudent.objects.create(
        owner=other, section=SECTION, enrollment_no="1001", first_name="س", last_name="م"
    )
    response = post(teacher_client, lesson, k)
    assert response.status_code == 403
    assert AuditLog.objects.filter(action="exit_cards.denied").exists()


def test_open_exit_question_fails_the_job_with_its_reason(teacher_client, roster, period, monkeypatch):
    lesson, k, _ = period
    monkeypatch.setattr(exit_cards, "period_items", lambda prep: PeriodItems(formative={}, exit=None))
    job = post(teacher_client, lesson, k).json()
    assert (job["status"], job["error"]) == ("error", exit_cards.NO_ITEM)


def test_no_worker_is_503(teacher_client, roster, period, monkeypatch):
    lesson, k, _ = period
    monkeypatch.setattr(services, "class_pack_available", lambda: False)
    response = post(teacher_client, lesson, k)
    assert response.status_code == 503
    assert response.json()["detail"].startswith("بطاقات الخروج بالأسماء غير متاحة")
