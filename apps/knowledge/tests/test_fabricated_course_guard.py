"""حارس: مقرر مختلق يُضاف إلى نسخة من المجلدات لا يكسر المحمِّل ولا فحص الصحة ولا مسار المقررات.

يمنع عودة الاختبارات التي تفترض أن المقررات الحقيقية اثنان بالضبط: المتوقع فيها مشتق من المجلدات المكتشفة.
"""

import json
import shutil

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.curriculum.courses import GRADE10_SLUG, GRADE12_SLUG
from apps.curriculum.models import Course
from apps.knowledge import models as km
from apps.knowledge.domain import contract
from apps.knowledge.domain.contract import source_slugs
from apps.knowledge.selectors import knowledge_state
from apps.knowledge.services import load_all
from apps.papers.access import ensure_teacher

pytestmark = pytest.mark.django_db


@pytest.fixture
def teacher_client(client):
    teacher, _ = ensure_teacher("teacher", "Rasm-Bayani-2026")  # pragma: allowlist secret
    client.force_login(teacher)
    return client


FAKE = "g99-test-s2"
REAL = tuple(s for s in source_slugs() if s != FAKE)  # قبل أي نسخ: المقررات الحقيقية كما في المستودع


def write_fake_course(root):
    """مقرر بصيغة الثاني عشر العددية: درس واحد، بلا أي حقل نصي من الدليل."""
    folder = root / FAKE
    (folder / "lessons").mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": 1,
        "exercise_provenance": {"try": "teacher"},
        "course": {
            "slug": FAKE,
            "title": "مقرر مختلق للاختبار",
            "grade": 12,
            "track": "اختبار",
            "semester": 2,
            "academic_year": "2099-2100",
            "edition": "",
            "language": "ar",
        },
        "lessons": [{"code": "4.1", "title": "درس مختلق", "unit": 4, "examinable": True}],
    }
    lesson = {
        "lesson": "4.1",
        "source": "extracted",
        "status": "draft",
        "standards": ["12A.1.1"],
        "examples": [{"number": 1, "page": 5}, {"number": 2, "page": 6}],
        "exercise_groups": [
            {"example": 1, "dok": 1, "exercises": [1, 2]},
            {"example": 2, "dok": 2, "exercises": [3]},
        ],
    }
    (folder / "course.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    (folder / "lessons" / "lesson_4_1.json").write_text(
        json.dumps(lesson, ensure_ascii=False), encoding="utf-8"
    )
    return folder


@pytest.fixture
def with_fake_course(tmp_path, monkeypatch):
    root = tmp_path / "courses"
    shutil.copytree(contract.COURSES_DIR, root)
    write_fake_course(root)
    monkeypatch.setattr(contract, "COURSES_DIR", root)
    return root


def test_fabricated_course_loads_beside_the_real_ones(with_fake_course):
    assert source_slugs() == sorted({*REAL, FAKE})
    load_all()
    again = load_all()
    assert all(report.total == 0 for report in again.values())  # الثانية صفر تغييرات
    assert knowledge_state() == dict.fromkeys(source_slugs(), "ok")
    assert Course.objects.filter(slug=FAKE).exists()
    assert km.KnowledgeRelease.objects.count() == len(source_slugs())
    assert {GRADE10_SLUG, GRADE12_SLUG} <= set(Course.objects.values_list("slug", flat=True))


def test_courses_endpoint_flags_the_fabricated_course_and_keeps_the_real_ones(
    with_fake_course, teacher_client
):
    load_all()
    rows = {row["slug"]: row for row in teacher_client.get("/api/v1/courses").json()}
    assert set(rows) == set(source_slugs())
    assert rows[FAKE]["has_generators"] is False and rows[FAKE]["has_term_plan"] is False
    assert rows[FAKE]["lesson_count"] == 1
    for slug in (GRADE10_SLUG, GRADE12_SLUG):
        assert rows[slug]["has_generators"] is True and rows[slug]["has_term_plan"] is True


def test_courses_endpoint_query_count_does_not_grow_with_courses(with_fake_course, teacher_client):
    root = with_fake_course
    shutil.rmtree(root / FAKE)  # أولًا بالحقيقيين وحدهما
    load_all()
    teacher_client.get("/api/v1/courses")  # يسخّن الجلسة والمستخدم
    with CaptureQueriesContext(connection) as before:
        teacher_client.get("/api/v1/courses")
    write_fake_course(root)
    load_all()
    with CaptureQueriesContext(connection) as after:
        rows = teacher_client.get("/api/v1/courses").json()
    assert len(rows) == len(source_slugs()) == len(REAL) + 1
    assert len(after.captured_queries) == len(before.captured_queries)


def test_query_count_has_an_absolute_ceiling(with_fake_course, teacher_client, django_assert_max_num_queries):
    load_all()
    with django_assert_max_num_queries(6):
        teacher_client.get("/api/v1/courses")
