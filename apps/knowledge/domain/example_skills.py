"""مهارة كل مثال وتمثيلاته من ملف اعتمده المالك (مسودته من مرحلة `example_skills`): منطق نقي بلا Django ولا ملفات.

كل مخالفة ValueError بموضعها (الدرس ورقم المثال) وسببها، بلا قيمة المدخل.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from .init_lessons import APPROVED
from .schemas import LESSON_CODE, REPRESENTATIONS, safe_text

SKILLS_SCHEMA = 1
SKILLS_KEYS = {"schema_version", "course", "status", "approved", "lessons"}
ENTRY_KEYS = {"skill", "representations"}
MAX_SKILL = 160
_NUMBER = re.compile(r"^[1-9][0-9]*$")


def _entry(where: str, entry: Any) -> dict[str, Any]:
    if not isinstance(entry, dict) or set(entry) != ENTRY_KEYS:
        raise ValueError(f"{where}: مفتاحا المدخل skill وrepresentations وحدهما")
    skill = entry["skill"]
    if not isinstance(skill, str) or not skill.strip():
        raise ValueError(f"{where}: مهارة فارغة أو ليست نصًا")
    skill = skill.strip()
    if len(skill) > MAX_SKILL:
        raise ValueError(f"{where}: مهارة أطول من {MAX_SKILL} محرفًا")
    try:
        safe_text(skill)
    except ValueError as error:
        raise ValueError(f"{where}: {error}") from None  # رسائل safe_text بلا النص
    found = entry["representations"]
    if not isinstance(found, list) or not all(isinstance(x, str) and x in REPRESENTATIONS for x in found):
        raise ValueError(f"{where}: تمثيلات المثال قائمة من {'، '.join(REPRESENTATIONS)}")
    if len(set(found)) != len(found):
        raise ValueError(f"{where}: تمثيل مكرر")
    return {"skill": skill, "representations": list(found)}


def validate_skills(
    data: Any, course: str, lessons: Mapping[str, set[int]]
) -> dict[str, dict[int, dict[str, Any]]]:
    """{درس: {رقم مثال: {skill, representations}}} من ملف معتمد؛ `lessons` أمثلة كل درس في مجلد المقرر."""
    if not isinstance(data, dict):
        raise ValueError("ملف المهارات ليس كائنًا")
    if set(data) != SKILLS_KEYS:
        raise ValueError(f"مفاتيح ملف المهارات يجب أن تكون {', '.join(sorted(SKILLS_KEYS))} بالضبط")
    if data["schema_version"] != SKILLS_SCHEMA or isinstance(data["schema_version"], bool):
        raise ValueError(f"إصدار ملف المهارات غير مدعوم (المطلوب {SKILLS_SCHEMA})")
    if data["course"] != course:
        raise ValueError("ملف المهارات لمقرر آخر")
    if data["status"] != APPROVED:
        raise ValueError(f"ملف المهارات لم يُعتمد (الحالة المطلوبة {APPROVED})")
    if not isinstance(data["approved"], str) or not data["approved"].strip():
        raise ValueError("ملف المهارات بلا نص اعتماد")
    if not isinstance(data["lessons"], dict):
        raise ValueError("ملف المهارات بلا قاموس دروس")
    out: dict[str, dict[int, dict[str, Any]]] = {}
    for code, entries in data["lessons"].items():
        # الرمز غير المطابق للنمط لا يُردَّد: قد يكون نصًا وُضع في غير موضعه
        if not re.match(LESSON_CODE, code):
            raise ValueError("ملف المهارات: رمز درس لا يطابق «وحدة.درس»")
        if code not in lessons:
            raise ValueError(f"الدرس {code}: ليس من دروس المقرر")
        if not isinstance(entries, dict):
            raise ValueError(f"الدرس {code}: أمثلته ليست قاموسًا")
        out[code] = {}
        for number, entry in entries.items():
            if not _NUMBER.match(number):
                raise ValueError(f"الدرس {code}: رقم مثال غير صالح")
            if int(number) not in lessons[code]:
                raise ValueError(f"الدرس {code}: المثال {number} ليس من أمثلة الدرس")
            out[code][int(number)] = _entry(f"الدرس {code} المثال {number}", entry)
    return out


def merge_skills(lesson: Mapping[str, Any], entries: Mapping[int, Mapping[str, Any]]) -> dict[str, Any]:
    """ملف الدرس بمهارة أمثلته المذكورة وتمثيلاتها؛ بقية الحقول كما هي، ولا يغيّر مدخله."""
    examples = [{**e, **entries.get(e["number"], {})} for e in lesson.get("examples", [])]
    return {**lesson, "examples": examples}
