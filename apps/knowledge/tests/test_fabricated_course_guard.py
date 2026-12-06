"""حارس: مقرر مختلق يُضاف إلى نسخة من المجلدات لا يكسر المحمِّل ولا فحص الصحة ولا مسار المقررات.

يمنع عودة الاختبارات التي تفترض أن المقررات الحقيقية اثنان بالضبط: المتوقع فيها مشتق من المجلدات المكتشفة.
واختبارات المعرفة والمنهج كلها تُشغَّل هنا مرة ثانية وفي المجلدات المقرر المختلق (`pytest --fabricated-course`)،
فالتوقع الثابت في أي ملف منها يُسقط الحارس.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.core.tests.support import ensure_school_teacher
from apps.curriculum.courses import GRADE10_SLUG, GRADE12_SLUG
from apps.curriculum.models import Course
from apps.knowledge import models as km
from apps.knowledge.domain import contract
from apps.knowledge.domain.contract import source_slugs
from apps.knowledge.selectors import knowledge_state
from apps.knowledge.services import load_all
from apps.knowledge.tests.fabricated_course import FAKE, copy_with_fake, write_fake_course

ROOT = Path(__file__).resolve().parents[3]
GUARDED = ("apps/knowledge/tests", "apps/curriculum/tests")

pytestmark = pytest.mark.django_db


@pytest.fixture
def teacher_client(client):
    teacher, _ = ensure_school_teacher("teacher", "Rasm-Bayani-2026")  # pragma: allowlist secret
    client.force_login(teacher)
    return client


REAL = tuple(s for s in source_slugs() if s != FAKE)  # قبل أي نسخ: المقررات الحقيقية كما في المستودع


@pytest.fixture
def with_fake_course(tmp_path, monkeypatch):
    root = copy_with_fake(tmp_path / "courses")
    monkeypatch.setattr(contract, "COURSES_DIR", root)
    return root


def test_course_tests_pass_beside_a_fabricated_course(tmp_path):
    """اختبارات المعرفة والمنهج الحقيقية نفسها في عملية مستقلة، وفي المجلدات مقرر مختلق إضافي.

    قائمة ثابتة من مقررين، أو عدد مقررات أو مستندات مصدر ثابت، في أي ملف منها تُسقط هذا الاختبار.
    """
    env = {key: value for key, value in os.environ.items() if not key.startswith("COV_CORE_")}
    env["DATABASE_URL"] = f"sqlite:///{(tmp_path / 'guard.db').as_posix()}"
    this = Path(__file__).resolve().relative_to(ROOT).as_posix()
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--fabricated-course",
            *("-p", "no:xdist", "-p", "no:cacheprovider"),
            *("-q", "--no-header", "--create-db", "-x"),
            *GUARDED,
            f"--ignore={this}",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout[-4000:] + proc.stderr[-2000:]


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
