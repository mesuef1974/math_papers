"""مقرر مختلق بصيغة الثاني عشر العددية، مصدر واحد للحارس ولخيار `pytest --fabricated-course`.

الخيار (في `conftest.py` بالجذر) ينسخ مجلدات المقررات الحقيقية ويضيف إليها هذا المقرر قبل جمع الاختبارات،
فأي اختبار يفترض أن المقررات الحقيقية اثنان بالضبط (عددًا أو قائمةً أو مصادرَ) يفشل في تلك الجولة.
"""

import hashlib
import json
import shutil
from pathlib import Path

from apps.knowledge.domain import contract

FAKE = "g99-test-s2"
FAKE_YEAR = "2026-2027"  # سنة المقررات الحقيقية: فيُسقط الحارس عدد مقررات السنة الثابت أيضًا


def write_fake_course(root: Path) -> Path:
    """درس واحد بلا أي حقل نصي من الدليل، وملف مصدر واحد (تجزئته محسوبة لا مثبتة)."""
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
            "academic_year": FAKE_YEAR,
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
    sources = [
        {
            "slug": f"{FAKE}-teacher-guide",
            "kind": "teacher_guide",
            "title": "دليل مختلق للاختبار",
            "academic_year": FAKE_YEAR,
            "digest": "sha256:" + hashlib.sha256(FAKE.encode()).hexdigest(),
            "pages": 10,
        }
    ]
    files = {"course.json": manifest, "sources.json": sources, "lessons/lesson_4_1.json": lesson}
    for name, data in files.items():
        (folder / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return folder


def copy_with_fake(root: Path) -> Path:
    """نسخة من المجلدات الحقيقية في `root` ومعها المقرر المختلق."""
    shutil.copytree(contract.COURSES_DIR, root)
    write_fake_course(root)
    return root
