import shutil
import tempfile
from pathlib import Path

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--fabricated-course",
        action="store_true",
        help="مجلدات المقررات نسخة فيها مقرر مختلق إضافي (apps/knowledge/tests/fabricated_course.py)",
    )


def pytest_configure(config):
    """قبل جمع الاختبارات: فما يستورد `COURSES_DIR` من ملفات الاختبار يرى النسخة لا الأصل."""
    if not config.getoption("--fabricated-course"):
        return
    from apps.knowledge.domain import contract
    from apps.knowledge.tests.fabricated_course import copy_with_fake

    work = Path(tempfile.mkdtemp(prefix="fabricated-courses-"))
    config.add_cleanup(lambda: shutil.rmtree(work, ignore_errors=True))
    contract.COURSES_DIR = copy_with_fake(work / "courses")


@pytest.fixture
def staff_user(django_user_model):
    return django_user_model.objects.create_user(username="staff", password="x" * 12, is_staff=True)


@pytest.fixture
def loaded_courses(db):
    """القاعدة كما في الإنتاج بعد preDeploy: التقاويم وكل المقررات ذات المصدر محمَّلة بالمحمِّل الواحد.

    الجداول مصدر القراءة الوحيد (الفهرس المشتق والخطة الفصلية والتقويم)، فكل اختبار يقرؤها يحتاج هذا التجهيز.
    """
    from apps.knowledge.services import load_all

    load_all()
