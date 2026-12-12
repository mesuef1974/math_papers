"""حزمة المعلم البديل (M6.1): صفحة سير الحصة والعرض والورقة الصفية وبطاقة الخروج واختبار الدرس في آخر حصة الدرس
ومفتاحها في ملف مضغوط واحد، مفتاحه مشتق من مدخلاته فإعادة الطلب تعيد الملف نفسه، ويطلبها المعلم لحصصه وحده."""

import io
import zipfile
from dataclasses import replace

import pytest
from django.core.cache import cache
from django.test import Client
from docx import Document

from apps.assets.storage import StorageError, StorageNotFoundError, get_storage
from apps.core.models import AuditLog
from apps.core.tests.support import ensure_school_teacher
from apps.curriculum import selectors as curriculum_selectors
from apps.curriculum.courses import GRADE10_SLUG
from apps.papers import pdf
from apps.papers.word.builder import CONTENT_CM
from apps.planning import cover_pack, package_build, selectors, services
from apps.planning.domain.check_items import period_items, split_check_questions
from apps.planning.domain.deck_phases import slide_phase
from apps.planning.domain.lesson_package import CLASSWORK, EXIT, HOMEWORK, QUIZ, TITLES
from apps.planning.domain.lesson_run import plan_of, replan, replay
from apps.planning.domain.prep import QUIZ_STAGE, STAGE_BOUNDS
from apps.planning.domain.run_content import run_content
from apps.planning.domain.run_sheet import KEY_NOTE, TITLE, left_out_note, mentioned_kinds, run_sheet
from apps.planning.run_sheet_word import WIDTHS, run_sheet_docx

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses", "local_store")]

LESSON, K = "1.1", 2
URL = f"/api/v1/preps/{GRADE10_SLUG}/{LESSON}/{K}/cover-pack"
# أوراق الحصة في الحزمة: واجب مثالها الرابع مسألة مولّدة (قرار المالك 2026-12-08) فورقته يذكرها سير الحصة
HAND_OUTS = [(CLASSWORK, TITLES[CLASSWORK]), (EXIT, TITLES[EXIT]), (HOMEWORK, TITLES[HOMEWORK])]
PACKAGE_URL = f"/api/v1/preps/{GRADE10_SLUG}/{LESSON}/{K}/package"
# ملفا الحصة بطلب واحد (`api._enqueue_build`): المسار ونطاقه ومهمته ورسالتا البناء الجاري والفشل
FILES = {
    "cover": (URL, cover_pack.CoverScope, "build_cover_pack_task", cover_pack.BUSY, cover_pack.FAILED),
    "package": (
        PACKAGE_URL,
        package_build.Scope,
        "build_lesson_package_task",
        package_build.BUSY,
        package_build.FAILED,
    ),
}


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
    return ensure_school_teacher(name, "Rasm-Bayani-2026")[0]  # pragma: allowlist secret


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


def test_worker_death_between_writes_leaves_no_orphan(monkeypatch):
    """المؤشر يذكر المفتاح قبل كتابة ملفه: موت العامل بعد كتابته وقبل تقليص المؤشر يبقي السابق مذكورًا فيحذفه
    البناء التالي، والحالة بينهما «جاهزة» فلا يُعاد البناء."""
    teacher = _teacher()
    scope = _scope(teacher)
    storage = get_storage()
    first = cover_pack.build(scope)
    assert cover_pack._pointed(storage, scope) == [first]

    monkeypatch.setattr(package_build, "prep_digest", lambda prep: "second")
    settle = cover_pack._settle

    def dies(*args):
        raise RuntimeError("worker died")

    monkeypatch.setattr(cover_pack, "_settle", dies)
    with pytest.raises(RuntimeError):
        cover_pack.build(scope)
    second = cover_pack.view(teacher, GRADE10_SLUG, LESSON, K)
    assert storage.exists(first) and storage.exists(second.key)
    assert cover_pack._pointed(storage, scope) == [first, second.key]
    assert cover_pack.state(scope, second) == ("ready", "")

    monkeypatch.setattr(cover_pack, "_settle", settle)
    monkeypatch.setattr(package_build, "prep_digest", lambda prep: "third")
    third = cover_pack.build(scope)
    assert storage.exists(third) and not storage.exists(first) and not storage.exists(second.key)
    assert cover_pack._pointed(storage, scope) == [third]


def test_teachers_own_objective_wording_reaches_the_page_and_the_key():
    """صفحة السير بنسخة المعلم من التحضير: شرطه ومعياره يظهران فيها ويغيّران مفتاح الحزمة."""
    teacher = _teacher()
    before = cover_pack.view(teacher, GRADE10_SLUG, LESSON, K)
    example = next(o.example for o in selectors.period_item(GRADE10_SLUG, LESSON, K).prep.objectives)
    condition, criterion = "باستعمال جدول قيم لدالة معطاة", "بدقة تامة في ثلاث محاولات من أربع"
    services.save_objective(
        teacher, GRADE10_SLUG, LESSON, K, example, condition=condition, criterion=criterion
    )
    after = cover_pack.view(teacher, GRADE10_SLUG, LESSON, K)
    assert any(condition in text for text in after.run.objectives)
    assert not any(condition in text for text in before.run.objectives)
    assert after.key != before.key


def test_teacher_builds_and_downloads_the_cover_pack(teacher_client, rendered):
    before = teacher_client.get(URL).json()
    assert before["status"] == "idle"
    assert before["sheets"] == [title for _, title in HAND_OUTS]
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
        f"2- {TITLES[HOMEWORK]}.pdf",
        f"3- {TITLES[EXIT]}.pdf",
    ]
    index = archive.read(cover_pack.INDEX_NAME).decode("utf-8-sig")
    assert any(n.endswith(".pptx") for n in names) or "العرض غير مرفق" in index
    assert not [n for n in names if set(n) & set('<>:"/\\|?*')]
    # الأوراق ومفتاحها من لقطة باقة الحصة نفسها، والمفتاح لأوراقها الثلاث وحدها
    assert [call["package"]["part"] for call in rendered] == ["sheets", "sheets", "sheets", "key"]
    assert [s["kind"] for s in rendered[-1]["package"]["sheets"]] == [CLASSWORK, HOMEWORK, EXIT]

    teacher_client.post(URL)
    assert len(rendered) == 4  # الطلب الثاني لا يعيد البناء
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
    monkeypatch.setattr(cover_pack, "mentioned_kinds", lambda sheet: ())
    assert teacher_client.post(URL).json()["status"] == "ready"
    names = zipfile.ZipFile(io.BytesIO(teacher_client.get(f"{URL}/download").content)).namelist()
    assert not rendered and package_build.KEY_NAME not in names
    assert any(n.endswith(".docx") for n in names)


def test_build_failure_reaches_the_teacher_and_a_retry_works(teacher_client, monkeypatch):
    def broken(payload):
        raise RuntimeError("net::ERR_CONNECTION_REFUSED at http://localhost:8000/print/secret-token")

    monkeypatch.setattr(pdf, "render_payload", broken)
    detail = teacher_client.post(URL).json()["detail"]
    assert detail == f"{cover_pack.FAILED} في مرحلة طباعة PDF (RuntimeError net::ERR_CONNECTION_REFUSED)"
    assert "secret-token" not in detail
    monkeypatch.setattr(pdf, "render_payload", lambda payload: b"%PDF-1.7")
    assert teacher_client.post(URL).json()["status"] == "ready"


@pytest.mark.parametrize("which", FILES)
def test_transient_deck_storage_error_fails_and_stores_nothing(teacher_client, monkeypatch, which):
    """خطأ التخزين العابر في العرض يُفشل البناء في مرحلته ولا يُحفظ ملف بلا عرض جاهزًا، والإعادة تبنيه."""
    url, _, _, _, failed = FILES[which]
    deck = services.build_period_deck_file

    def unreachable(*args, **kwargs):
        raise StorageError("read timeout")

    monkeypatch.setattr(services, "build_period_deck_file", unreachable)
    body = teacher_client.post(url).json()
    assert body["status"] == "failed" and body["detail"] == f"{failed} في مرحلة العرض (StorageError)"
    assert teacher_client.get(f"{url}/download").status_code == 404
    monkeypatch.setattr(services, "build_period_deck_file", deck)
    assert teacher_client.post(url).json()["status"] == "ready"


@pytest.mark.parametrize("which", FILES)
def test_published_clip_without_its_file_still_delivers_without_the_deck(teacher_client, monkeypatch, which):
    """«لا ملف بالمفتاح» سبب دائم لا يزول بالإعادة: الملف يُسلَّم بلا عرض ويذكر فهرسه السبب كما كان."""
    url = FILES[which][0]

    def missing(*args, **kwargs):
        raise StorageNotFoundError("لا ملف بالمفتاح assets/x.png")

    monkeypatch.setattr(services, "build_period_deck_file", missing)
    assert teacher_client.post(url).json()["status"] == "ready"
    archive = zipfile.ZipFile(io.BytesIO(teacher_client.get(f"{url}/download").content))
    index = cover_pack.INDEX_NAME if which == "cover" else package_build.INDEX_NAME
    assert "العرض غير مرفق: تعذّرت قراءته من التخزين" in archive.read(index).decode("utf-8-sig")


@pytest.mark.parametrize("which", FILES)
def test_request_while_building_stays_pending(teacher_client, which):
    """طلب ثانٍ والقفل بيد بناء جارٍ: الحالة «قيد البناء» بلا فشل (`PackageBusyError` في الوضع الفوري)."""
    url, scope_of, _, busy, _ = FILES[which]
    teacher = _teacher()
    scope = scope_of(teacher.pk, GRADE10_SLUG, LESSON, K)
    prefix = "cover-pack" if which == "cover" else "lesson-package"
    cache.add(f"{prefix}:{scope.folder}", 1, package_build.LOCK_SECONDS)
    body = teacher_client.post(url).json()
    assert (body["status"], body["detail"]) == ("pending", busy)
    assert teacher_client.get(f"{url}/download").status_code == 404


@pytest.mark.parametrize("which", FILES)
def test_unreachable_broker_marks_the_build_failed(teacher_client, monkeypatch, which):
    """الوسيط لا يستلم المهمة: الحالة فشل برسالة ملفها لا «قيد البناء» إلى الأبد."""
    url, _, task, _, failed = FILES[which]

    def refused(*args):
        raise ConnectionError("broker down")

    monkeypatch.setattr(f"apps.planning.api.{task}.delay", refused)
    assert teacher_client.post(url).json()["status"] == "failed"
    assert teacher_client.get(url).json()["detail"] == failed


def _last_period() -> int:
    return next(
        r.prep.k
        for r in selectors.lesson_preps(GRADE10_SLUG)
        if r.prep.lesson == LESSON and r.prep.k == r.prep.n
    )


def test_last_period_hands_out_the_lesson_quiz(teacher_client, rendered):
    """آخر حصة الدرس فيها اختبار الدرس فيدخل الحزمة ومفتاحها (قرار المالك 2026-12-06) ويوزَّع في الممارسة المستقلة (قرار
    المالك 2026-12-12)، فلا سطر «ليس في الحزمة»؛ وما قبلها بلا اختبار ولا سطر له."""
    teacher = _teacher()
    last = _last_period()
    current = cover_pack.view(teacher, GRADE10_SLUG, LESSON, last)
    sheet = selectors.teacher_sheet(GRADE10_SLUG, LESSON, last, teacher).sheet
    independent = next(stage.label for stage in sheet.stages if stage.name == QUIZ_STAGE)
    assert TITLES[QUIZ] in current.sheets
    assert [row.stage for row in current.run.rows if TITLES[QUIZ] in row.hand_outs] == [independent]
    assert not [n for n in current.notes + current.run.notes if n.startswith("ليس في")]
    url = f"/api/v1/preps/{GRADE10_SLUG}/{LESSON}/{last}/cover-pack"
    body = teacher_client.get(url).json()
    assert TITLES[QUIZ] in body["sheets"] and not [n for n in body["notes"] if n.startswith("ليس في")]

    assert teacher_client.post(url).json()["status"] == "ready"
    names = zipfile.ZipFile(io.BytesIO(teacher_client.get(f"{url}/download").content)).namelist()
    assert any(n.endswith(f"- {TITLES[QUIZ]}.pdf") for n in names) and package_build.KEY_NAME in names
    # المفتاح لأوراق الحزمة وحدها، واختبار الدرس منها
    kinds = [kind for kind in (CLASSWORK, EXIT, QUIZ) if TITLES[kind] in current.sheets]
    assert rendered[-1]["package"]["part"] == "key"
    assert [s["kind"] for s in rendered[-1]["package"]["sheets"]] == kinds
    earlier = cover_pack.view(teacher, GRADE10_SLUG, LESSON, K)
    assert TITLES[QUIZ] not in earlier.sheets and not [n for n in earlier.notes if TITLES[QUIZ] in n]


def test_quiz_without_a_sheet_is_one_note(monkeypatch):
    """اختبار درس يذكره سير الحصة ولم تبنِ الباقة ورقته (درس بلا مثال يُقاس): سطر «ليس في الحزمة» وحده، بلا سطر
    «لا ورقة لها» ولا توزيع."""
    teacher = _teacher()
    real = package_build.view

    def without_quiz(*args, **kwargs):
        package = real(*args, **kwargs)
        return replace(package, sheets=tuple(t for t in package.sheets if t != TITLES[QUIZ]))

    monkeypatch.setattr(package_build, "view", without_quiz)
    current = cover_pack.view(teacher, GRADE10_SLUG, LESSON, _last_period())
    note = f"ليس في الحزمة: {TITLES[QUIZ]}."
    assert TITLES[QUIZ] not in current.sheets
    assert [n for n in current.notes if TITLES[QUIZ] in n] == [note] and note in current.run.notes
    assert not any(TITLES[QUIZ] in row.hand_outs for row in current.run.rows)


def test_requires_session_and_teacher_permission(outsider_client):
    assert Client().post(URL).status_code == 401
    assert outsider_client.post(URL).status_code == 403


def test_unknown_period_and_missing_worker(teacher_client, monkeypatch):
    assert teacher_client.get(f"/api/v1/preps/{GRADE10_SLUG}/9.9/1/cover-pack").status_code == 404
    monkeypatch.setattr("apps.planning.services.class_pack_available", lambda: False)
    for url, *_ in FILES.values():
        assert teacher_client.get(url).status_code == 503
        assert teacher_client.post(url).status_code == 503
    assert teacher_client.get(URL).json()["detail"].startswith("حزمة المعلم البديل غير متاحة")


def test_run_sheet_places_hand_outs_and_examples():
    sheet = selectors.teacher_sheet(GRADE10_SLUG, LESSON, K, _teacher()).sheet
    run = run_sheet(sheet, HAND_OUTS)
    rows = {row.stage: row for row in run.rows}
    assert [row.stage for row in run.rows] == [stage.label for stage in sheet.stages]
    assert sum(row.minutes for row in run.rows) == sheet.minutes
    assert rows["الممارسة المستقلة المتمايزة"].hand_outs == (TITLES[CLASSWORK],)
    assert rows["التقويم الختامي والغلق"].hand_outs == (TITLES[EXIT], TITLES[HOMEWORK])
    direct = rows["التعليم المباشر"].tasks
    assert [task.split(" (", 1)[0] for task in direct] == [f"مثال {o.example}" for o in sheet.objectives]
    assert len(run.objectives) == 2 and run.notes == (KEY_NOTE,)
    assert all("\n" not in task and "دور المعلم" not in task for row in run.rows for task in row.tasks)
    assert run == run_sheet(sheet, HAND_OUTS)


def _pictures(doc) -> int:
    return doc.element.body.xml.count("<wp:docPr ")


def test_run_sheet_word_is_branded_rtl_with_its_graphs():
    sheet = selectors.teacher_sheet(GRADE10_SLUG, LESSON, K, _teacher()).sheet
    run = run_sheet(sheet, HAND_OUTS)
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
    """ورقة كل حصة في كل مقرر له خطة وتحضيرها (None لحصة غير الدرس): الدرس من صفوف خطته مرة واحدة (`teacher_sheet`
    يعيد بناء الخطة لكل حصة)."""
    for course in curriculum_selectors.courses():
        if not course.has_term_plan:
            continue
        for row in selectors.lesson_preps(course.slug):
            yield (
                course.slug,
                row.prep.lesson,
                row.prep.k,
                selectors._render(course.slug, row, row.prep),
                row.prep,
            )
        for item in selectors.non_lesson_preps(course.slug):
            prep = item.prep
            yield (
                course.slug,
                prep.slug,
                prep.k,
                selectors.non_lesson_sheet_of(course.slug, prep.slug, prep.k),
                None,
            )


def _runs_on_its_stages(sheet, prep, run, where):
    """وضع الحصة في المرور نفسه (بناء الأوراق أبطأ ما فيه): الحصة في وقتها تعيد خطتها عند كل مرحلة، ونص حصة الدرس
    الظاهر بلا إجابة وأسئلتها بإجاباتها."""
    plan = plan_of(sheet, {s.name: s.bounds for s in prep.stages} if prep else STAGE_BOUNDS)
    assert [s.name for s in plan.stages] == [s.name for s in sheet.stages], where
    assert sum(s.minutes for s in plan.stages) == plan.period_minutes == sheet.minutes, where
    clock = 0
    for i, stage in enumerate(plan.stages):
        played, now = replay(plan, [(s.name, s.minutes * 60, False) for s in plan.stages[:i]])
        assert now == clock * 60 and replan(played, now).minutes == {
            s.name: s.minutes for s in plan.stages[i:]
        }, where
        clock += stage.minutes
    if prep is not None:
        items = period_items(prep)
        stages = run_content(sheet, run, prep, items)
        assert not [t for s in stages for t in s.tasks if "الإجابة" in t], where
        assert all(q.answer for s in stages for q in s.questions), where
        # أسئلة التحقّق والخروج شرائحهما نفسها، ومنها تمرين الكتاب حين لا صيغة: لا مثال يُسأل عنه في العرض والتحضير
        # بلا سؤال في وضع الحصة (قرار المالك 2026-11-28: لا عبارة بلا سؤال)، وكلٌّ في مرحلة شريحته في العرض
        # (`slide_phase`، قرار المالك 2026-12-12): التحقّق في المستقلة (والموجّهة للحصة بلا مثال)، والخروج في الغلق
        with_item, as_open = split_check_questions(prep, items)
        exits = (prep.exit_ticket.example,) if prep.exit_ticket else ()
        expected = {"check": [*with_item, *as_open], "exit": list(exits)}
        for kind, examples in expected.items():
            asked = [
                q.example
                for s in stages
                if s.name == slide_phase(prep, kind)
                for q in s.questions
                if q.kind == kind
            ]
            assert asked == examples, (where, kind)
        asked = [q.kind for s in stages for q in s.questions if q.kind != "recall"]
        assert len(asked) == sum(map(len, expected.values())), where
        # اختبار الدرس في مرحلته وحدها (`QUIZ_STAGE`، قرار المالك 2026-12-12): المصادر الأربعة لا تفترق
        if prep.quiz:
            named = [s.name for s in stages if any(TITLES[QUIZ] in t for t in s.tasks)]
            assert named == [QUIZ_STAGE], where


def test_every_period_of_every_planned_course_has_a_run_sheet():
    sheets = list(_course_sheets())
    assert len({course for course, *_ in sheets}) >= 2
    rendered_kinds = set()
    for course, lesson, k, sheet, prep in sheets:
        hand_outs = [(CLASSWORK, TITLES[CLASSWORK]), (EXIT, TITLES[EXIT])] if sheet.kind == "lesson" else []
        run = run_sheet(sheet, hand_outs)
        where = (course, lesson, k)
        _runs_on_its_stages(sheet, prep, run, where)
        assert [row.minutes for row in run.rows] == [stage.minutes for stage in sheet.stages], where
        assert run.objectives and all(row.tasks for row in run.rows), where
        assert all("\n" not in task for row in run.rows for task in row.tasks), where
        # ما يذكره سير الحصة من الأوراق باسمه وليس في الحزمة له سطر «ليس في الحزمة»
        if any(TITLES[QUIZ] in task for row in run.rows for task in row.tasks):
            assert left_out_note(sheet, hand_outs) in run.notes and run.notes[-1].startswith("ليس في"), where
        # وما يذكره (اختبار الدرس وأوراق المسائل المولّدة) إن دخل الحزمة فلا سطر له
        if mentioned := mentioned_kinds(sheet):
            handed = run_sheet(sheet, [*hand_outs, *((kind, TITLES[kind]) for kind in mentioned)])
            assert not [n for n in handed.notes if n.startswith("ليس في")], where
        # واختبار الدرس في الحزمة يوزَّع في مرحلته ويُذكر فيها وحدها: الممارسة المستقلة (قرار المالك 2026-12-12)
        if sheet.kind == "lesson" and sheet.quiz:
            stage = next(stage.label for stage in sheet.stages if stage.name == QUIZ_STAGE)
            assert [row.stage for row in handed.rows if TITLES[QUIZ] in row.hand_outs] == [stage], where
            assert [row.stage for row in run.rows if any(TITLES[QUIZ] in t for t in row.tasks)] == [stage], (
                where
            )
        # ملف Word لكل حصة برسم ولأول حصة من كل نوع في كل مقرر (رسم الصور أبطأ ما في الحزمة)
        graphs = sum(len(row.graphs) for row in run.rows)
        if graphs or (course, sheet.kind) not in rendered_kinds:
            rendered_kinds.add((course, sheet.kind))
            assert _pictures(Document(io.BytesIO(run_sheet_docx(run)))) == graphs, where
