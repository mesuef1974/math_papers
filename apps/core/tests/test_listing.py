"""قراءة المجلدات تُظهر خطأ النظام ولا تبتلعه (`apps/core/listing.py`).

قبلها كان `source_slugs` بـ `root.glob("*/course.json")`، وglob في بايثون 3.12 يبتلع `OSError` قراءة كل مجلد
مقرر، فسقطت المقررات من القائمة بصمت تحت ضغط حزمتي اختبارات متزامنتين (`test_third_course`: «لا مصدر معرفة
للمقرر g12-sci-s2؛ المتاح: g11-sci-s1»، 2026-12-12). والحارس الأخير يمنع عودة glob إلى شيفرة التطبيق.
"""

import ast
import errno
import os
from pathlib import Path

import pytest

from apps.core import listing
from apps.knowledge.domain import contract

APPS = Path(__file__).resolve().parents[2]
EIO = OSError(errno.EIO, "قراءة متعذّرة")


@pytest.fixture
def courses(tmp_path):
    root = tmp_path / "courses"
    for slug in ("b-course", "a-course"):
        (root / slug / "lessons").mkdir(parents=True)
        (root / slug / "course.json").write_text("{}", encoding="utf-8")
        for name in ("lesson_1_2.json", "lesson_1_1.json", "notes.txt"):
            (root / slug / "lessons" / name).write_text("{}", encoding="utf-8")
    (root / "no-manifest").mkdir()
    (root / "stray.json").write_text("{}", encoding="utf-8")
    return root


def test_listing_matches_glob_when_nothing_fails(courses):
    assert listing.marked_dirs(courses, "course.json") == sorted(
        p.parent for p in courses.glob("*/course.json")
    )
    lessons = courses / "a-course" / "lessons"
    assert listing.files(lessons, "lesson_*.json") == sorted(lessons.glob("lesson_*.json"))
    assert listing.tree(courses, "*.json") == sorted(courses.rglob("*.json"))
    assert contract.source_slugs(courses) == ["a-course", "b-course"]


def test_a_missing_directory_is_an_empty_list(tmp_path):
    missing = tmp_path / "missing"
    assert listing.files(missing, "*.json") == []
    assert listing.marked_dirs(missing, "course.json") == []
    assert listing.tree(missing, "*.json") == []


def test_a_course_whose_manifest_cannot_be_read_raises_instead_of_vanishing(courses, monkeypatch):
    real = os.stat

    def flaky(path, *args, **kwargs):
        if Path(path).name == "course.json" and Path(path).parent.name == "b-course":
            raise EIO
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", flaky)
    with pytest.raises(OSError):
        contract.source_slugs(courses)


def test_an_unreadable_folder_raises_in_every_listing(courses, monkeypatch):
    real = os.scandir

    def flaky(path="."):
        if Path(path).name in {"lessons", "courses"}:
            raise EIO
        return real(path)

    monkeypatch.setattr(os, "scandir", flaky)
    with pytest.raises(OSError):
        listing.files(courses / "a-course" / "lessons", "lesson_*.json")
    with pytest.raises(OSError):
        contract.source_slugs(courses)
    with pytest.raises(OSError):
        listing.tree(courses / "a-course", "*.json")


def test_application_code_never_globs():
    """`glob` و`rglob` يبتلعان أخطاء القراءة: شيفرة التطبيق تعدّد المجلدات بـ `apps.core.listing` وحده."""
    offenders = []
    for path in sorted(APPS.rglob("*.py")):
        if "tests" in path.relative_to(APPS).parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"glob", "rglob", "iglob"}
            ):
                offenders.append(f"{path.relative_to(APPS).as_posix()}:{node.lineno}")
    assert not offenders, offenders
