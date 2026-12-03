"""ملفات دروس عددية لمقرر من مخرج `student_text` (أرقام فقط) وعناوين دروسه من ملف اعتمده المالك: منطق نقي بلا Django ولا ملفات.

ينشئ ملف الدرس (`source: "extracted"`, `status: "draft"`) بمعاييره من سجل الدليل وأمثلته بصفحاتها المطبوعة وصفوف `try` من
«حاول أن تحل»، أو يحدّث الموجود في الحقول العددية وحدها (المعايير إن كانت فارغة، وإضافة المثال الغائب، وصفحة المثال عبر
`book_numbers.annotate`، وصفوف `try` من المصدر وحده عبر `book_numbers.exercise_groups`)، فلا يُحذف حقل نصي ولا يُمسّ صف
`practice`. كل مخالفة ValueError برمز الدرس والسبب بلا نص.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from .book_numbers import MAX_EXAMPLE, PRACTICE, annotate, exercise_groups, template_doks
from .course_index import _clean, _value, standard_pattern
from .schemas import LESSON_CODE

MAX_TITLE = 120  # حد `LessonRef.title`
APPROVED = "approved"
TITLES_SCHEMA = 1
TITLES_KEYS = {"schema_version", "course", "status", "approved", "lessons"}
GROUPS = "exercise_groups"


def _count(value: Any) -> bool:
    """عدد صحيح موجب حقًا: `True` يساوي 1 في بايثون فيُستبعد صراحةً."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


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
        if not _count(number):
            raise ValueError(f"الدرس {code}: رقم مثال غير صالح")
        if not _count(page):
            raise ValueError(f"الدرس {code}: المثال {number} بلا صفحة مطبوعة")
        if number in pages:
            raise ValueError(f"الدرس {code}: المثال {number} مكرر")
        pages[number] = page
    rows = []
    for row in (entry.get("try") or {}).get("value") or []:
        example, exercises = row.get("example"), row.get("exercises") or []
        if not _count(example) or example not in pages:
            raise ValueError(f"الدرس {code}: صف تدريب بمثال {example} ليس من أمثلة الدرس")
        if example > MAX_EXAMPLE:
            raise ValueError(f"الدرس {code}: صف تدريب بمثال {example} فوق الحد {MAX_EXAMPLE}")
        if not isinstance(exercises, list) or not all(_count(x) for x in exercises):
            raise ValueError(f"الدرس {code}: صف تدريب المثال {example} بأرقام تمارين غير صالحة")
        rows.append({"example": example, "exercises": list(exercises)})
    return pages, rows


def _with_groups(lesson: dict[str, Any], groups: list[dict[str, Any]]) -> dict[str, Any]:
    """`exercise_groups` في موضعها إن وُجدت، وإلا قبل `examples` حين لا تكون فارغة (كما يضعها `annotate`)."""
    if GROUPS in lesson:
        return {**lesson, GROUPS: groups}
    if not groups:
        return lesson
    out: dict[str, Any] = {}
    for key, value in lesson.items():
        if key == "examples":
            out[GROUPS] = groups
        out[key] = value
    return out


def build_lesson(
    code: str,
    pages: Mapping[int, int],
    rows: list[dict[str, Any]],
    standards: list[str],
    existing: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """ملف الدرس الجديد أو الموجود محدَّثًا؛ لا يغيّر مدخله.

    صفوف `try` من `rows` وحدها: الصف القديم الذي لم يعد في المصدر يسقط ولو لم يبقَ صف (بخلاف `annotate` التي تُبقي القديم
    حين لا تنتج الروابط صفًّا). وصفوف `practice` تبقى كما هي في الملف بلا إعادة بناء."""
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
    lesson = annotate(lesson, pages, None)  # صفحات الأمثلة وحدها؛ الصفوف كما هي
    known = {e["number"] for e in lesson["examples"]}
    tried = exercise_groups(rows, template_doks(lesson.get("templates", [])), known)
    practice = [dict(row) for row in lesson.get(GROUPS, []) if row.get("kind") == PRACTICE]
    return _with_groups(lesson, tried + practice)


def validate_titles(data: Any, course: str, codes: set[str]) -> dict[str, str]:
    """عناوين ملف اعتمده المالك؛ الرسائل تذكر الرمز والسبب لا العنوان."""
    if not isinstance(data, dict):
        raise ValueError("ملف العناوين ليس كائنًا")
    if set(data) != TITLES_KEYS:
        raise ValueError(f"مفاتيح ملف العناوين يجب أن تكون {', '.join(sorted(TITLES_KEYS))} بالضبط")
    if data["schema_version"] != TITLES_SCHEMA or isinstance(data["schema_version"], bool):
        raise ValueError(f"إصدار ملف العناوين غير مدعوم (المطلوب {TITLES_SCHEMA})")
    if not isinstance(data["approved"], str) or not data["approved"].strip():
        raise ValueError("ملف العناوين بلا نص اعتماد")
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
