"""حزمة المعلم البديل لشعبة المعلم (M6.2، قرار المالك 2026-12-05): مع شعبة اعتمد تهيئتها عرضها وسير حصتها بتهيئتها
المعتمدة ومجلدها ببصمة أهدافها كالباقة؛ وبلا شعبة أو بلا قرار أو برفض مفتاحها كما كان، و403 لشعبة ليست للمعلم في
مسارات الحزمة الثلاثة قبل أي قراءة أخرى، والمهمة تبني بالشعبة ما يقرؤه المسار، وسجل التدقيق أعداد بلا أسماء."""

import io
import json
import zipfile
from urllib.parse import urlencode

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache

from apps.assets.storage import get_storage
from apps.core.models import AuditLog
from apps.core.tests.support import ensure_school_teacher
from apps.curriculum.courses import GRADE10_SLUG
from apps.papers import pdf
from apps.planning import cover_pack, package_build, selectors, services, tasks
from apps.planning.models import SectionStudent
from apps.planning.tests.test_adaptive_prep import (
    LESSON,
    OTHER_SECTION,
    PASSWORD,
    PERIOD,
    SECTION,
    STUDENTS,
    decide,
    prep_of,
    suggest,
)
from apps.planning.tests.test_deck_jobs import _publish

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses", "local_store")]

URL = f"/api/v1/preps/{GRADE10_SLUG}/{LESSON}/{PERIOD}/cover-pack"


@pytest.fixture(autouse=True)
def rendered(monkeypatch):
    cache.clear()
    monkeypatch.setattr(pdf, "render_payload", lambda payload: b"%PDF-1.7 sheet")
    yield
    cache.clear()


@pytest.fixture
def teacher(teacher_client):
    return get_user_model().objects.get(username="teacher")


@pytest.fixture
def roster(teacher):
    return [
        SectionStudent.objects.create(
            owner=teacher, section=SECTION, enrollment_no=no, first_name="سالم", last_name="المري"
        )
        for no in STUDENTS
    ]


@pytest.fixture
def published(teacher):
    _publish(LESSON, prep_of(teacher, LESSON, PERIOD).examples)


def with_section(url: str, section: str = SECTION) -> str:
    return f"{url}?{urlencode({'section': section})}"


def archive(response) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(response.content)) as files:
        return {name: files.read(name) for name in files.namelist()}


def deck_of(files: dict[str, bytes]) -> bytes:
    found = [data for name, data in files.items() if name.endswith(".pptx")]
    assert len(found) == 1, sorted(files)
    return found[0]


def warmup_row(current: cover_pack.CoverView) -> tuple[str, ...]:
    return current.run.rows[0].tasks


def test_cover_pack_with_approved_section_carries_its_warmup(teacher_client, teacher, roster, published):
    suggest(teacher, roster)
    decide(teacher, True)
    section_deck = services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION)
    shared_deck = services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, teacher)
    assert section_deck != shared_deck

    mine = cover_pack.view(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)
    plain = cover_pack.view(teacher, GRADE10_SLUG, LESSON, PERIOD)
    warmup = selectors.teacher_sheet(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION).sheet.warmup
    assert warmup_row(mine) == (warmup.split("\n", 1)[0].strip(),)  # سير الحصة بتهيئة الشعبة المعتمدة
    assert warmup_row(mine) != warmup_row(plain)
    assert (mine.scope.section, mine.scope.warmup) == (
        SECTION,
        selectors.warmup_state(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)["digest"],
    )
    assert mine.scope.folder != plain.scope.folder and mine.key != plain.key

    assert teacher_client.post(with_section(URL)).json()["status"] == "ready"
    assert teacher_client.get(with_section(URL)).json()["status"] == "ready"
    assert deck_of(archive(teacher_client.get(with_section(f"{URL}/download")))) == get_storage().get(
        section_deck
    )
    assert get_storage().exists(mine.key)

    # حزمة المعلم بلا شعبة كما كانت: مفتاحها وعرضها المشترك
    assert teacher_client.get(URL).json()["status"] == "idle"
    assert teacher_client.post(URL).json()["status"] == "ready"
    assert deck_of(archive(teacher_client.get(f"{URL}/download"))) == get_storage().get(shared_deck)
    assert get_storage().exists(plain.key) and get_storage().exists(mine.key)  # لكل مجلد مؤشره وملفه

    target = f"{GRADE10_SLUG}/{LESSON}/{PERIOD}/{SECTION}"
    for action in ("cover.request", "cover.build", "cover.download"):
        assert AuditLog.objects.filter(action=action, target=target).exists()
    for log in AuditLog.objects.filter(action__startswith="cover."):  # أعداد بلا أسماء ولا أرقام قيد
        logged = json.dumps(log.payload, ensure_ascii=False) + log.target
        assert not [name for name in ("سالم", "المري", *STUDENTS) if name in logged]


def test_cover_key_is_todays_without_section_or_approval(teacher_client, teacher, roster):
    plain = cover_pack.view(teacher, GRADE10_SLUG, LESSON, PERIOD)
    assert plain.scope == cover_pack.CoverScope(teacher.pk, GRADE10_SLUG, LESSON, PERIOD)

    def section_key():
        return cover_pack.view(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION).key

    assert section_key() == plain.key  # شعبة بلا نتائج ولا قرار
    suggest(teacher, roster)
    assert section_key() == plain.key  # اقتراح لم يُقرَّر
    decide(teacher, False)
    assert section_key() == plain.key  # مرفوض

    # المسار نفسه: الحزمة المبنية بلا شعبة هي ما تقرؤه الشعبة بلا اعتماد
    assert teacher_client.post(URL).json()["status"] == "ready"
    assert teacher_client.get(with_section(URL)).json()["status"] == "ready"
    assert (
        teacher_client.get(with_section(f"{URL}/download")).content
        == teacher_client.get(f"{URL}/download").content
    )


def test_non_lesson_period_with_a_section_is_todays_cover_pack(teacher_client, teacher, roster):
    """اختيار الشعبة يشمل الصفحة كلها فيصل حصص غير الدرس: حزمتها كما هي بلا شعبة."""
    prep = next(p.prep for p in selectors.non_lesson_preps(GRADE10_SLUG) if p.prep.kind == "quiz")
    url = f"/api/v1/preps/{GRADE10_SLUG}/{prep.slug}/{prep.k}/cover-pack"
    current = cover_pack.view(teacher, GRADE10_SLUG, prep.slug, prep.k, SECTION)
    assert current.scope == cover_pack.CoverScope(teacher.pk, GRADE10_SLUG, prep.slug, prep.k)
    assert current.key == cover_pack.view(teacher, GRADE10_SLUG, prep.slug, prep.k).key
    assert teacher_client.get(with_section(url)).status_code == 200
    assert teacher_client.post(with_section(url)).json()["status"] == "ready"
    assert teacher_client.get(with_section(f"{url}/download")).status_code == 200


def test_cover_task_builds_what_the_route_reads(teacher, roster, published):
    """المهمة بالشعبة آخرَ معاملاتها: بلا شعبة مفتاح اليوم، ومعها مفتاح الشعبة المعتمدة الذي يقرؤه المسار."""
    plain = cover_pack.view(teacher, GRADE10_SLUG, LESSON, PERIOD)
    assert tasks.build_cover_pack_task(teacher.pk, GRADE10_SLUG, LESSON, PERIOD) == plain.key
    assert (
        tasks.build_cover_pack_task(teacher.pk, GRADE10_SLUG, LESSON, PERIOD, SECTION) == plain.key
    )  # بلا اعتماد
    suggest(teacher, roster)
    decide(teacher, True)
    mine = cover_pack.view(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)
    assert (
        tasks.build_cover_pack_task(teacher.pk, GRADE10_SLUG, LESSON, PERIOD, SECTION)
        == mine.key
        != plain.key
    )
    assert cover_pack.state(mine.scope, mine)[0] == "ready"
    assert package_build.task_scope(teacher.pk, GRADE10_SLUG, LESSON, PERIOD) == package_build.Scope(
        teacher.pk, GRADE10_SLUG, LESSON, PERIOD
    )


def test_cover_routes_refuse_another_teachers_section(teacher_client, roster, monkeypatch):
    other, _ = ensure_school_teacher("teacher2", PASSWORD)
    SectionStudent.objects.create(
        owner=other, section=OTHER_SECTION, enrollment_no="2001", first_name="سالم", last_name="المري"
    )
    built = []
    monkeypatch.setattr(cover_pack, "build", lambda scope, **kwargs: built.append(scope))
    for url in (URL, f"/api/v1/preps/{GRADE10_SLUG}/9.9/1/cover-pack"):  # قبل أي قراءة: ولو لحصة مجهولة
        foreign = with_section(url, OTHER_SECTION)
        assert teacher_client.get(foreign).status_code == 403
        assert teacher_client.post(foreign).status_code == 403
        assert teacher_client.get(with_section(f"{url}/download", OTHER_SECTION)).status_code == 403
    assert built == []
    denied = AuditLog.objects.filter(action="cover.denied")
    assert denied.count() == 6
    assert {log.target for log in denied} == {
        f"{GRADE10_SLUG}/{LESSON}/{PERIOD}/{OTHER_SECTION}",
        f"{GRADE10_SLUG}/9.9/1/{OTHER_SECTION}",
    }
    assert not AuditLog.objects.filter(action__in=["cover.request", "cover.download"]).exists()
    assert teacher_client.get(URL).status_code == 200  # بلا شعبة المسار كما كان
