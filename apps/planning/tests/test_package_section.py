"""باقة الحصة لشعبة المعلم (M5.2 ب، قرار المالك 2026-12-05): مع شعبة اعتمد تهيئتها عرضها وتحضيرها في الباقة بالتهيئة
المعتمدة، ولمجلدها مكوّن من بصمة أهدافها؛ وبلا شعبة أو بلا قرار أو برفض مفتاح الباقة كما كان حرفًا حرفًا، و403 لشعبة
ليست للمعلم في مسارات الباقة الثلاثة قبل أي قراءة أخرى، وسجل التدقيق أعداد بلا أسماء."""

import hashlib
import html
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
from apps.knowledge.selectors import example_page
from apps.papers import pdf
from apps.planning import package_build, selectors, services
from apps.planning.domain.check_items import item_stem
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
from apps.planning.tests.test_prep_api import document_text

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses", "local_store")]

URL = f"/api/v1/preps/{GRADE10_SLUG}/{LESSON}/{PERIOD}/package"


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


def today_folder(owner) -> str:
    """مجلد الباقة كما يحسبه ما قبل M5.2: المعلم والمقرر والدرس والحصة وحدها."""
    raw = json.dumps([owner.pk, GRADE10_SLUG, LESSON, PERIOD], ensure_ascii=False)
    return f"packages/{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]}"


def with_section(url: str, section: str = SECTION) -> str:
    return f"{url}?{urlencode({'section': section})}"


def archive(response) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(response.content)) as files:
        return {name: files.read(name) for name in files.namelist()}


def one(files: dict[str, bytes], extension: str) -> bytes:
    found = [data for name, data in files.items() if name.endswith(extension)]
    assert len(found) == 1, sorted(files)
    return found[0]


def test_package_with_approved_section_carries_its_warmup(teacher_client, teacher, roster, published):
    suggestion = suggest(teacher, roster)
    decide(teacher, True)
    stem = item_stem(suggestion.warmup[0])
    section_deck = services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION)
    shared_deck = services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, teacher)
    assert section_deck != shared_deck

    assert teacher_client.post(with_section(URL)).json()["status"] == "ready"
    assert teacher_client.get(with_section(URL)).json()["status"] == "ready"
    mine = archive(teacher_client.get(with_section(f"{URL}/download")))
    assert one(mine, ".pptx") == get_storage().get(section_deck)  # عرض الشعبة بلاحقة `-w`
    assert stem in html.unescape(document_text(one(mine, ".docx")))

    # باقة المعلم بلا شعبة كما كانت: مجلدها اليوم وعرضها المشترك وتحضيرها بالتهيئة الافتراضية
    assert teacher_client.get(URL).json()["status"] == "idle"
    assert teacher_client.post(URL).json()["status"] == "ready"
    shared = archive(teacher_client.get(f"{URL}/download"))
    assert one(shared, ".pptx") == get_storage().get(shared_deck)
    assert stem not in html.unescape(document_text(one(shared, ".docx")))

    scope = package_build.scope_of(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)
    assert (scope.section, scope.warmup) == (
        SECTION,
        selectors.warmup_state(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)["digest"],
    )
    assert scope.folder != today_folder(teacher)
    assert get_storage().exists(f"{scope.folder}/{package_build.ZIP_FILE}")
    assert get_storage().exists(f"{today_folder(teacher)}/{package_build.ZIP_FILE}")
    target = f"{GRADE10_SLUG}/{LESSON}/{PERIOD}/{SECTION}"
    for action in ("package.request", "package.build", "package.download"):
        assert AuditLog.objects.filter(action=action, target=target).exists()
    for log in AuditLog.objects.filter(action__startswith="package."):  # أعداد بلا أسماء ولا أرقام قيد
        logged = json.dumps(log.payload, ensure_ascii=False) + log.target
        assert not [name for name in ("سالم", "المري", *STUDENTS) if name in logged]


def test_warmup_targets_carry_the_example_page(teacher, roster):
    suggest(teacher, roster)
    targets = selectors.warmup_state(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)["targets"]
    assert targets and all(
        t["page"] == example_page(GRADE10_SLUG, t["lesson"], t["example"]) for t in targets
    )
    assert any(t["page"] for t in targets)  # صفحات العاشر محمَّلة


def test_package_key_is_todays_without_section_or_approval(teacher_client, teacher, roster):
    expected = today_folder(teacher)
    plain = package_build.scope_of(teacher, GRADE10_SLUG, LESSON, PERIOD)
    assert plain == package_build.Scope(teacher.pk, GRADE10_SLUG, LESSON, PERIOD)
    assert plain.folder == expected and plain.target == f"{GRADE10_SLUG}/{LESSON}/{PERIOD}"

    def section_scope():
        return package_build.scope_of(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)

    assert section_scope() == plain  # شعبة بلا نتائج ولا قرار
    suggest(teacher, roster)
    assert section_scope() == plain  # اقتراح لم يُقرَّر
    decide(teacher, False)
    assert section_scope() == plain  # مرفوض

    # المسار نفسه: الباقة المبنية بلا شعبة هي ما تقرؤه الشعبة بلا اعتماد
    assert teacher_client.post(URL).json()["status"] == "ready"
    assert teacher_client.get(with_section(URL)).json()["status"] == "ready"
    assert get_storage().exists(f"{expected}/{package_build.ZIP_FILE}")
    assert (
        teacher_client.get(with_section(f"{URL}/download")).content
        == teacher_client.get(f"{URL}/download").content
    )


def test_non_lesson_period_with_a_section_is_todays_package(teacher_client, teacher, roster):
    prep = next(p.prep for p in selectors.non_lesson_preps(GRADE10_SLUG) if p.prep.kind == "quiz")
    url = f"/api/v1/preps/{GRADE10_SLUG}/{prep.slug}/{prep.k}/package"
    scope = package_build.scope_of(teacher, GRADE10_SLUG, prep.slug, prep.k, SECTION)
    assert scope == package_build.Scope(teacher.pk, GRADE10_SLUG, prep.slug, prep.k)
    assert teacher_client.get(with_section(url)).status_code == 200
    assert teacher_client.post(with_section(url)).json()["status"] == "ready"
    assert teacher_client.get(with_section(f"{url}/download")).status_code == 200


def test_package_routes_refuse_another_teachers_section(teacher_client, roster, monkeypatch):
    other, _ = ensure_school_teacher("teacher2", PASSWORD)
    SectionStudent.objects.create(
        owner=other, section=OTHER_SECTION, enrollment_no="2001", first_name="سالم", last_name="المري"
    )
    built = []
    monkeypatch.setattr(package_build, "build", lambda scope, **kwargs: built.append(scope))
    for url in (URL, f"/api/v1/preps/{GRADE10_SLUG}/9.9/1/package"):  # قبل أي قراءة: ولو لحصة مجهولة
        foreign = with_section(url, OTHER_SECTION)
        assert teacher_client.get(foreign).status_code == 403
        assert teacher_client.post(foreign).status_code == 403
        assert teacher_client.get(with_section(f"{url}/download", OTHER_SECTION)).status_code == 403
    assert built == []
    denied = AuditLog.objects.filter(action="package.denied")
    assert denied.count() == 6
    assert {log.target for log in denied} == {
        f"{GRADE10_SLUG}/{LESSON}/{PERIOD}/{OTHER_SECTION}",
        f"{GRADE10_SLUG}/9.9/1/{OTHER_SECTION}",
    }
    assert not AuditLog.objects.filter(action__in=["package.request", "package.download"]).exists()
    # بلا شعبة المسار كما كان: لا فحص شعبة ولا رفض
    assert teacher_client.get(URL).status_code == 200
