"""ملفات دروس عددية لمقرر من مخرج `student_text` (أرقام فقط) وعناوين دروسه من ملف اعتمده المالك: منطق نقي بلا Django ولا ملفات.

ينشئ ملف الدرس (`source: "extracted"`, `status: "draft"`) بمعاييره من سجل الدليل وأمثلته بصفحاتها المطبوعة وصفوف `try` من
«حاول أن تحل»، أو يحدّث الموجود في الحقول العددية وحدها (المعايير إن كانت فارغة، وإضافة المثال الغائب، وصفحة المثال وصفوف
`try` عبر `book_numbers.annotate`)، فلا يُحذف حقل نصي ولا صف `practice`. كل مخالفة ValueError برمز الدرس والسبب بلا نص.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from .book_numbers import annotate
from .course_index import _clean, _value, standard_pattern
from .schemas import LESSON_CODE

MAX_TITLE = 120  # حد `LessonRef.title`
APPROVED = "approved"


def lesson_file_name(code: str) -> str:
    return "lesson_{}.json".format(code.replace(".", "_"))


def read_standards(record: Mapping[str, Any], grade: int) -> list[str]:
    """معايير صف المقرر من سجل الدليل كما يقرؤها `build_lesson_index`."""
    return _clean(_value(record.get("standards")), standard_pattern(grade))


def check_entry(code: str, entry: Mapping[str, Any]) -> tuple[dict[int, int], list[dict[str, Any]]]:
    """(رقم المثال → صفحته المطبوعة، صفوف try) من درس في `student_text.json`؛ ValueError بالدرس والسبب."""
    if not isinstance(code, str) or not re.match(LESSON_CODE, code):
        raise ValueError(f"الدرس {code}: رقم الدرس لا يطابق «وحدة.درس»")
    pages: dict[int, int] = {}
    for example in entry.get("examples") or []:
        number, page = example.get("number"), example.get("printed_page")
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise ValueError(f"الدرس {code}: رقم مثال غير صالح")
        if not isinstance(page, int) or isinstance(page, bool):
            raise ValueError(f"الدرس {code}: المثال {number} بلا صفحة مطبوعة")
        if number in pages:
            raise ValueError(f"الدرس {code}: المثال {number} مكرر")
        pages[number] = page
    rows = []
    for row in (entry.get("try") or {}).get("value") or []:
        if row.get("example") not in pages:
            raise ValueError(f"الدرس {code}: صف تدريب بمثال {row.get('example')} ليس من أمثلة الدرس")
        rows.append({"example": row["example"], "exercises": list(row.get("exercises") or [])})
    return pages, rows


def build_lesson(
    code: str,
    pages: Mapping[int, int],
    rows: list[dict[str, Any]],
    standards: list[str],
    existing: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """ملف الدرس الجديد أو الموجود محدَّثًا؛ لا يغيّر مدخله."""
    if existing is None:
        lesson: dict[str, Any] = {
            "lesson": code,
            "source": "extracted",
            "status": "draft",
            "standards": standards,
            "examples": [],
        }
    else:
        lesson = dict(existing)
        if standards and not lesson.get("standards"):
            lesson["standards"] = standards
    have = {e["number"] for e in lesson.get("examples", [])}
    lesson["examples"] = [dict(e) for e in lesson.get("examples", [])] + [
        {"number": n} for n in sorted(set(pages) - have)
    ]
    return annotate(lesson, pages, rows)


def validate_titles(data: Any, course: str, codes: set[str]) -> dict[str, str]:
    """عناوين ملف اعتمده المالك؛ الرسائل تذكر الرمز والسبب لا العنوان."""
    if not isinstance(data, dict):
        raise ValueError("ملف العناوين ليس كائنًا")
    if data.get("course") != course:
        raise ValueError("ملف العناوين لمقرر آخر")
    if data.get("status") != APPROVED:
        raise ValueError(f"ملف العناوين لم يُعتمد (الحالة المطلوبة {APPROVED})")
    lessons = data.get("lessons")
    if not isinstance(lessons, dict):
        raise ValueError("ملف العناوين بلا قاموس دروس")
    missing = sorted(codes - set(lessons))
    if missing:
        raise ValueError(f"دروس غائبة من ملف العناوين: {', '.join(missing)}")
    extra = sorted(set(lessons) - codes)
    if extra:
        raise ValueError(f"رموز في ملف العناوين ليست في student_text.json: {', '.join(map(str, extra))}")
    out: dict[str, str] = {}
    for code, title in lessons.items():
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"الدرس {code}: عنوان فارغ أو ليس نصًا")
        if len(title.strip()) > MAX_TITLE:
            raise ValueError(f"الدرس {code}: عنوان أطول من {MAX_TITLE} محرفًا")
        out[code] = title.strip()
    return out
