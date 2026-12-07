"""مصطلحات الدروس: اسم المصطلح بالعربية والإنجليزية وحده، من سجلات مرحلة `lesson` أو من ملف صياغتنا اعتمده المالك.

منطق نقي بلا Django ولا ملفات. كل مخالفة ValueError بموضعها (الدرس) وسببها، بلا قيمة المدخل.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from .init_lessons import APPROVED
from .schemas import LESSON_CODE, TermData, safe_text

OURS_SCHEMA = 1
OURS_KEYS = {"schema_version", "course", "status", "approved", "lessons"}
TERM_KEYS = {"ar", "en"}


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split())


def terms_of(record: Mapping[str, Any], ok_only: bool = False) -> list[dict[str, str]]:
    """أزواج ar/en من حقل `vocabulary` في سجل الدرس. `ok_only`: يُسقط ما في `terms_review` (مصطلح لم يوافق OCR الرؤيةَ فيه)؛
    الافتراضي كل المصطلحات كما في مقرر الفهرس المشتق."""
    value = record.get("vocabulary") or []
    held: set[str] = set()
    if isinstance(value, dict):
        held = {_clean(x) for x in value.get("terms_review") or []}
        value = value.get("value") or []
    out: dict[str, dict[str, str]] = {}
    for item in value:
        ar = _clean(item.get("ar"))
        if ar and not (ok_only and ar in held):
            out.setdefault(ar, TermData(ar=ar, en=_clean(item.get("en"))).model_dump())
    return list(out.values())


def _ours_entry(code: str, entries: Any) -> list[dict[str, str]]:
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"الدرس {code}: مصطلحاته قائمة غير فارغة")
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for position, entry in enumerate(entries, 1):
        where = f"الدرس {code} المصطلح {position}"
        if not isinstance(entry, dict) or set(entry) != TERM_KEYS:
            raise ValueError(f"{where}: مفتاحا المصطلح ar وen وحدهما")
        if not all(isinstance(entry[key], str) for key in TERM_KEYS):
            raise ValueError(f"{where}: العربي والإنجليزي نصان")
        pair = {key: _clean(entry[key]) for key in ("ar", "en")}
        if not pair["ar"] or not pair["en"]:
            raise ValueError(f"{where}: مصطلح فارغ")
        try:
            for text in pair.values():
                safe_text(text)
        except ValueError as error:
            raise ValueError(f"{where}: {error}") from None  # رسائل safe_text بلا النص
        if pair["ar"] in seen:
            raise ValueError(f"{where}: مصطلح مكرر")
        seen.add(pair["ar"])
        out.append(pair)
    return out


def validate_ours(
    data: Any, course: str, lessons: set[str], from_book: Mapping[str, Any]
) -> dict[str, list[dict[str, str]]]:
    """{درس: مصطلحات} من ملف صياغتنا المعتمد. `lessons` دروس المقرر، و`from_book` دروسه التي لها مصطلحات `ok` من الكتاب."""
    if not isinstance(data, dict):
        raise ValueError("ملف المصطلحات ليس كائنًا")
    if set(data) != OURS_KEYS:
        raise ValueError(f"مفاتيح ملف المصطلحات يجب أن تكون {', '.join(sorted(OURS_KEYS))} بالضبط")
    if data["schema_version"] != OURS_SCHEMA or isinstance(data["schema_version"], bool):
        raise ValueError(f"إصدار ملف المصطلحات غير مدعوم (المطلوب {OURS_SCHEMA})")
    if data["course"] != course:
        raise ValueError("ملف المصطلحات لمقرر آخر")
    if data["status"] != APPROVED:
        raise ValueError(f"ملف المصطلحات لم يُعتمد (الحالة المطلوبة {APPROVED})")
    if not isinstance(data["approved"], str) or not data["approved"].strip():
        raise ValueError("ملف المصطلحات بلا نص اعتماد")
    if not isinstance(data["lessons"], dict):
        raise ValueError("ملف المصطلحات بلا قاموس دروس")
    out: dict[str, list[dict[str, str]]] = {}
    for code, entries in data["lessons"].items():
        # الرمز غير المطابق للنمط لا يُردَّد: قد يكون نصًا وُضع في غير موضعه
        if not isinstance(code, str) or not re.match(LESSON_CODE, code):
            raise ValueError("ملف المصطلحات: رمز درس لا يطابق «وحدة.درس»")
        if code not in lessons:
            raise ValueError(f"الدرس {code}: ليس من دروس المقرر")
        if code in from_book:
            raise ValueError(f"الدرس {code}: له مصطلحات من الكتاب فلا تُستبدل بصياغتنا")
        out[code] = _ours_entry(code, entries)
    return out


def merge_terms(lesson: Mapping[str, Any], terms: list[dict[str, str]]) -> dict[str, Any]:
    """ملف الدرس بمصطلحاته؛ بقية الحقول كما هي، ولا يغيّر مدخله."""
    return {**lesson, "terms": terms}
