"""حزمة المعلم البديل (M6.1): صفحة سير الحصة والعرض والورقة الصفية وبطاقة الخروج ومفتاحهما في ملف مضغوط واحد، مفتاحه
مشتق من مدخلاته فإعادة الطلب تعيد الملف نفسه، ويطلبها المعلم لحصصه وحده."""

import io
import zipfile

import pytest
from django.core.cache import cache
from django.test import Client
from docx import Document

from apps.assets.storage import get_storage
from apps.core.models import AuditLog
from apps.curriculum import selectors as curriculum_selectors
from apps.curriculum.courses import GRADE10_SLUG
from apps.papers import pdf
from apps.papers.access import ensure_teacher
from apps.papers.word.builder import CONTENT_CM
from apps.planning import cover_pack, package_build, selectors
from apps.planning.domain.lesson_package import CLASSWORK, EXIT, TITLES
from apps.planning.domain.run_sheet import KEY_NOTE, TITLE, run_sheet
from apps.planning.run_sheet_word import WIDTHS, run_sheet_docx

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses", "local_store")]

LESSON, K = "1.1", 2
URL = f"/api/v1/preps/{GRADE10_SLUG}/{LESSON}/{K}/cover-pack"


@pytest.fixture(autouse=True)
def rendered(monkeypatch):
    cache.clear()
    calls: list[dict] = []

    def render(payload):
        calls.append(payload)
        return b"%PDF-1.7 sheet"

    monkeypatch.setattr(pdf, "render_payload", render)
    yield calls
    cache.clear()


def _teacher(name: str = "teacher"):
    return ensure_teacher(name, "Rasm-Bayani-2026")[0]  # pragma: allowlist secret


def _scope(user) -> cover_pack.CoverScope:
    return cover_pack.CoverScope(user.pk, GRADE10_SLUG, LESSON, K)


def test_pack_key_is_stable(rendered, monkeypatch):
    teacher = _teacher()
    scope = _scope(teacher)
    first = cover_pack.view(teacher, GRADE10_SLUG, LESSON, K).key
    assert first == cover_pack.view(teacher, GRADE10_SLUG, LESSON, K).key
    assert first.startswith(f"{scope.folder}/") and first != f"{scope.folder}/{cover_pack.POINTER}"

    assert cover_pack.build(scope) == first
    calls = len(rendered)
    assert calls and cover_pack.build(scope) == first
    assert len(rendered) == calls  # المفتاح الموجود لا يُبنى ثانية

    # تغيّر ما تُبنى منه مفتاح جديد، والملف السابق يُحذف بعد كتابة الجديد
    monkeypatch.setattr(package_build, "prep_digest", lambda prep: "changed")
    second = cover_pack.view(teacher, GRADE10_SLUG, LESSON, K).key
    assert second != first
    assert cover_pack.build(scope) == second
    storage = get_storage()
    assert storage.exists(second) and not storage.exists(first)

    # معلم آخر بالمدخلات نفسها مفتاح آخر: الحزمة لحصص المعلم وحده
    other = _teacher("teacher2")
    assert cover_pack.view(other, GRADE10_SLUG, LESSON, K).key != second


def test_teacher_builds_and_downloads_the_cover_pack(teacher_client, rendered):
    before = teacher_client.get(URL).json()
    assert before["status"] == "idle"
    assert before["sheets"] == [TITLES[CLASSWORK], TITLES[EXIT]]
    assert teacher_client.get(f"{URL}/download").status_code == 404

    assert teacher_client.post(URL).json()["status"] == "ready"
    response = teacher_client.get(f"{URL}/download")
    assert response.status_code == 200 and response["Content-Type"] == "application/zip"
    assert "cover-" in response["Content-Disposition"] and response["Cache-Control"] == "private, no-store"
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = archive.namelist()
    assert cover_pack.INDEX_NAME in names and package_build.KEY_NAME in names
    assert [n for n in names if n.endswith(".docx")] == [f"سير الحصة {LESSON} الحصة {K}.docx"]
    assert sorted(n for n in names if n.endswith(".pdf") and n != package_build.KEY_NAME) == [
        f"1- {TITLES[CLASSWORK]}.pdf",
        f"2- {TITLES[EXIT]}.pdf",
    ]
    index = archive.read(cover_pack.INDEX_NAME).decode("utf-8-sig")
    assert any(n.endswith(".pptx") for n in names) or "العرض غير مرفق" in index
    assert not [n for n in names if set(n) & set('<>:"/\\|?*')]
    # الأوراق ومفتاحها من لقطة باقة الحصة نفسها، والمفتاح للورقتين وحدهما
    assert [call["package"]["part"] for call in rendered] == ["sheets", "sheets", "key"]
    assert [s["kind"] for s in rendered[-1]["package"]["sheets"]] == [CLASSWORK, EXIT]

    teacher_client.post(URL)
    assert len(rendered) == 3  # الطلب الثاني لا يعيد البناء
    actions = set(AuditLog.objects.filter(action__startswith="cover.").values_list("action", flat=True))
    assert {"cover.request", "cover.build", "cover.download"} <= actions
    build = AuditLog.objects.get(action="cover.build")
    assert set(build.payload) == {"files", "seconds"}


def test_another_teacher_cannot_download_this_pack(teacher_client):
    assert teacher_client.post(URL).json()["status"] == "ready"
    other = Client()
    other.force_login(_teacher("teacher2"))
    assert other.get(f"{URL}/download").status_code == 404


def test_non_lesson_period_has_its_papers_and_no_deck(teacher_client, rendered):
    prep = next(p.prep for p in selectors.non_lesson_preps(GRADE10_SLUG) if p.prep.papers)
    url = f"/api/v1/preps/{GRADE10_SLUG}/{prep.slug}/{prep.k}/cover-pack"
    assert teacher_client.post(url).json()["status"] == "ready"
    names = zipfile.ZipFile(io.BytesIO(teacher_client.get(f"{url}/download").content)).namelist()
    assert any(n.endswith(".docx") for n in names) and not any(n.endswith(".pptx") for n in names)
    assert sum(n.endswith(".pdf") for n in names) == len(rendered) > 0


def test_period_without_sheets_still_builds(teacher_client, rendered, monkeypatch):
    monkeypatch.setattr(cover_pack, "KINDS", ())
    assert teacher_client.post(URL).json()["status"] == "ready"
    names = zipfile.ZipFile(io.BytesIO(teacher_client.get(f"{URL}/download").content)).namelist()
    assert not rendered and package_build.KEY_NAME not in names
    assert any(n.endswith(".docx") for n in names)


def test_build_failure_reaches_the_teacher_and_a_retry_works(teacher_client, monkeypatch):
    def broken(payload):
        raise RuntimeError("net::ERR_CONNECTION_REFUSED at http://localhost:8000/print/secret-token")

    monkeypatch.setattr(pdf, "render_payload", broken)
    detail = teacher_client.post(URL).json()["detail"]
    assert detail == f"{package_build.FAILED} في مرحلة طباعة PDF (RuntimeError net::ERR_CONNECTION_REFUSED)"
    assert "secret-token" not in detail
    monkeypatch.setattr(pdf, "render_payload", lambda payload: b"%PDF-1.7")
    assert teacher_client.post(URL).json()["status"] == "ready"


def test_requires_session_and_teacher_permission(outsider_client):
    assert Client().post(URL).status_code == 401
    assert outsider_client.post(URL).status_code == 403


def test_unknown_period_and_missing_worker(teacher_client, monkeypatch):
    assert teacher_client.get(f"/api/v1/preps/{GRADE10_SLUG}/9.9/1/cover-pack").status_code == 404
    monkeypatch.setattr("apps.planning.services.class_pack_available", lambda: False)
    assert teacher_client.post(URL).status_code == 503


def test_run_sheet_places_hand_outs_and_examples():
    sheet = selectors.teacher_sheet(GRADE10_SLUG, LESSON, K, _teacher()).sheet
    run = run_sheet(sheet, [(CLASSWORK, TITLES[CLASSWORK]), (EXIT, TITLES[EXIT])])
    rows = {row.stage: row for row in run.rows}
    assert [row.stage for row in run.rows] == [stage.label for stage in sheet.stages]
    assert sum(row.minutes for row in run.rows) == sheet.minutes
    assert rows["الممارسة المستقلة المتمايزة"].hand_outs == (TITLES[CLASSWORK],)
    assert rows["التقويم الختامي والغلق"].hand_outs == (TITLES[EXIT],)
    direct = rows["التعليم المباشر"].tasks
    assert [task.split(" (", 1)[0] for task in direct] == [f"مثال {o.example}" for o in sheet.objectives]
    assert len(run.objectives) == 2 and run.notes == (KEY_NOTE,)
    assert all("\n" not in task and "دور المعلم" not in task for row in run.rows for task in row.tasks)
    assert run == run_sheet(sheet, [(CLASSWORK, TITLES[CLASSWORK]), (EXIT, TITLES[EXIT])])


def _pictures(doc) -> int:
    return doc.element.body.xml.count("<wp:docPr ")


def test_run_sheet_word_is_branded_rtl_with_its_graphs():
    sheet = selectors.teacher_sheet(GRADE10_SLUG, LESSON, K, _teacher()).sheet
    run = run_sheet(sheet, [(CLASSWORK, TITLES[CLASSWORK]), (EXIT, TITLES[EXIT])])
    doc = Document(io.BytesIO(run_sheet_docx(run)))
    # محتوى الوثيقة حتمي (الملف المضغوط وحده يختم وقت الحفظ)
    assert doc.element.xml == Document(io.BytesIO(run_sheet_docx(run))).element.xml
    text = "\n".join(p.text for p in doc.paragraphs)
    assert TITLE in text and run.heading in text and f"الواجب: {sheet.homework}" in text
    assert len(doc.tables[0].rows) == len(run.rows) + 1
    assert abs(sum(WIDTHS) - CONTENT_CM) < 0.01
    assert doc.sections[0]._sectPr.xml.count("w:bidi") == 1
    # سؤال التهيئة في هذه الحصة برسم (`test_graph_gate.CHANGED`): الصورة في خلية مرحلته
    graphs = [g for row in run.rows for g in row.graphs]
    assert graphs and _pictures(doc) == len(graphs)


def _course_sheets():
    """ورقة كل حصة في كل مقرر له خطة: الدرس من صفوف خطته مرة واحدة (`teacher_sheet` يعيد بناء الخطة لكل حصة)."""
    for course in curriculum_selectors.courses():
        if not course.has_term_plan:
            continue
        for row in selectors.lesson_preps(course.slug):
            yield course.slug, row.prep.lesson, row.prep.k, selectors._render(course.slug, row, row.prep)
        for item in selectors.non_lesson_preps(course.slug):
            prep = item.prep
            yield (
                course.slug,
                prep.slug,
                prep.k,
                selectors.non_lesson_sheet_of(course.slug, prep.slug, prep.k),
            )


def test_every_period_of_every_planned_course_has_a_run_sheet():
    sheets = list(_course_sheets())
    assert len({course for course, *_ in sheets}) >= 2
    rendered_kinds = set()
    for course, lesson, k, sheet in sheets:
        hand_outs = [(CLASSWORK, TITLES[CLASSWORK]), (EXIT, TITLES[EXIT])] if sheet.kind == "lesson" else []
        run = run_sheet(sheet, hand_outs)
        where = (course, lesson, k)
        assert [row.minutes for row in run.rows] == [stage.minutes for stage in sheet.stages], where
        assert run.objectives and all(row.tasks for row in run.rows), where
        assert all("\n" not in task for row in run.rows for task in row.tasks), where
        # ملف Word لكل حصة برسم ولأول حصة من كل نوع في كل مقرر (رسم الصور أبطأ ما في الحزمة)
        graphs = sum(len(row.graphs) for row in run.rows)
        if graphs or (course, sheet.kind) not in rendered_kinds:
            rendered_kinds.add((course, sheet.kind))
            assert _pictures(Document(io.BytesIO(run_sheet_docx(run)))) == graphs, where
