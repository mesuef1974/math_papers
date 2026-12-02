"""إنشاء `course.json` ودمج دروسه: المنطق المشترك لـ`build_course_index` و`init_course_lessons` (نقي بلا Django ولا ملفات).

مقرر جديد يلزمه `REQUIRED_FOR_NEW`؛ دروسه بعنوان مؤقت «الدرس <رمز>». المقرر القائم يُضاف إليه الدرس الغائب وحده، ولا يُمسّ
عنوان قائم ولا `examinable`، إلا عنوانًا مؤقتًا بحرفه فيستبدله العنوان المعتمد إن أُعطي. الترتيب عددي (`lesson_sort_key`).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .contract import SCHEMA_VERSION, CourseMeta
from .schemas import lesson_sort_key

META_OPTIONS = ("title", "grade", "semester", "academic_year", "track", "edition", "language")
REQUIRED_FOR_NEW = ("title", "grade", "semester", "academic_year")


@dataclass(frozen=True)
class TitleCounts:
    written: int = 0  # عناوين كُتبت: درس جديد بعنوان معتمد، أو مؤقت استُبدل
    kept: int = 0  # عناوين قائمة أُبقيت: معدّلة يدويًا وتخالف العنوان المعتمد (المطابق له لا يُعدّ)


def placeholder_title(code: str) -> str:
    return f"الدرس {code}"


def open_manifest(course: str, existing: dict[str, Any] | None, given: Mapping[str, Any]) -> dict[str, Any]:
    """`course.json` القائم بعد دمج الخيارات المعطاة، أو هيكل مقرر جديد؛ ValueError إن نقص مقرر جديد."""
    if existing is not None:
        manifest = {**existing, "course": {**existing["course"], **given}}
        return manifest
    missing = [f"--{key.replace('_', '-')}" for key in REQUIRED_FOR_NEW if key not in given]
    if missing:
        raise ValueError(f"مقرر جديد يلزمه: {', '.join(missing)}")
    return {"schema_version": SCHEMA_VERSION, "course": {"slug": course, **given}, "lessons": []}


def merge_lessons(
    manifest: dict[str, Any],
    meta: CourseMeta,
    lessons: Iterable[tuple[str, int]],
    titles: Mapping[str, str] | None = None,
) -> tuple[dict[str, Any], TitleCounts]:
    """نسخة من `manifest` بدروس `lessons` (رمز، وحدة) مضافة وبـ`course` من `meta`؛ لا تغيّر مدخلها."""
    known = {ref["code"]: dict(ref) for ref in manifest["lessons"]}
    written = kept = 0
    for code, unit in lessons:
        title = (titles or {}).get(code)
        ref = known.get(code)
        if ref is None:
            known[code] = {
                "code": code,
                "title": title if title is not None else placeholder_title(code),
                "unit": unit,
                "examinable": True,
            }
            written += title is not None
        elif title is not None:
            if ref["title"] == placeholder_title(code):
                written += ref["title"] != title
                ref["title"] = title
            else:
                kept += ref["title"] != title  # المطابق للمعتمد ليس «مُبقًى»: لا شيء يُبلَّغ عنه
    out = {**manifest, "course": meta.model_dump()}
    out["lessons"] = sorted(known.values(), key=lambda ref: lesson_sort_key(ref["code"]))
    return out, TitleCounts(written, kept)
