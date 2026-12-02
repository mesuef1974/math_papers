"""يكتب ملفات دروس عددية لمقرر من كتاب بلا جدول «تحليل التمارين» (الثاني عشر ف2) من `student_text.json`، ومعها عناوين الدروس.

المصدر مجلد الكتاب خارج المستودع: `student_text.json` (أمثلة الدرس وصفحاتها المطبوعة وصفوف «حاول أن تحل») وسجلات الدروس
`lessons/lesson_X_Y.json` (معايير الصف وحدها). `--titles` ملف عناوين اعتمده المالك (`status: "approved"`)؛ بلا الخيار العنوان مؤقت
«الدرس <رمز>». تُبنى الملفات كلها في الذاكرة ثم تُجرَّب في نسخة مؤقتة بـ`read_course_dir`، ولا يُكتب في مجلد المقرر شيء قبل نجاحها.
لا يُطبع إلا أعداد: لا عنوان ولا نص في أي مخرج. روابط التدريبات يكتبها المحمِّل القائم بمصدر guide وغير معتمدة.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from pydantic import ValidationError

from apps.knowledge.domain.contract import COURSES_DIR, MANIFEST, CourseMeta, read_course_dir
from apps.knowledge.domain.course_manifest import META_OPTIONS, merge_lessons, open_manifest
from apps.knowledge.domain.init_lessons import (
    build_lesson,
    check_entry,
    lesson_file_name,
    read_standards,
    validate_titles,
)
from apps.knowledge.domain.schemas import LESSON_CODE, LessonData, lesson_sort_key

STUDENT_TEXT = "student_text.json"


def _json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CommandError(f"{what} غير موجود أو غير صالح: {path.name}") from error


def _reason(error: Exception) -> str:
    """سبب الخطأ بلا قيمة المدخل: `str(ValidationError)` في pydantic يحمل `input_value`، وقد يكون عنوان مقرر أو درس."""
    if isinstance(error, ValidationError):
        return "؛ ".join(
            f"{'.'.join(map(str, item['loc']))}: {item['msg']}"
            for item in error.errors(include_input=False, include_url=False)
        )
    return str(error)


def _dump(data: Any, indent: int) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=indent) + "\n").encode("utf-8")


def _write_atomic(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(payload)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


class Command(BaseCommand):
    help = "يكتب ملفات دروس عددية لمقرر من student_text.json، وعناوين دروسه من ملف معتمد (--titles)."

    def add_arguments(self, parser):
        parser.add_argument("course", help="معرّف المقرر، مثل g12-sci-s2")
        parser.add_argument("--source", required=True, help="مجلد الكتاب المستخرَج (خارج المستودع)")
        parser.add_argument(
            "--titles", dest="titles_file", help="ملف عناوين الدروس الذي اعتمده المالك (JSON)"
        )
        parser.add_argument("--courses-dir", default=str(COURSES_DIR), help="جذر مجلدات المقررات")
        parser.add_argument("--title", help="عنوان المقرر (لمقرر جديد)")
        parser.add_argument("--grade", type=int, help="الصف (لمقرر جديد)")
        parser.add_argument("--semester", type=int, help="الفصل (لمقرر جديد)")
        parser.add_argument("--academic-year", help="السنة الأكاديمية مثل 2026-2027 (لمقرر جديد)")
        parser.add_argument("--track", help="المسار إن وُجد")
        parser.add_argument("--edition", help="الطبعة إن وُجدت")
        parser.add_argument("--language", help="لغة الكتاب: ar أو en")

    def handle(self, *args, course, source, titles_file=None, courses_dir=None, **options):
        source = Path(source)
        entries = _json(source / STUDENT_TEXT, "ملف student_text.json").get("lessons")
        if not isinstance(entries, dict) or not entries:
            raise CommandError("لا دروس في student_text.json")
        bad = sorted(c for c in entries if not re.match(LESSON_CODE, c))
        if bad:
            raise CommandError(f"الدرس {bad[0]}: رقم الدرس لا يطابق «وحدة.درس»")
        codes = sorted(entries, key=lesson_sort_key)
        titles = None
        if titles_file:
            try:
                titles = validate_titles(_json(Path(titles_file), "ملف العناوين"), course, set(entries))
            except ValueError as error:
                raise CommandError(_reason(error)) from None

        target = Path(courses_dir or COURSES_DIR) / course
        manifest_path = target / MANIFEST
        given = {key: options[key] for key in META_OPTIONS if options.get(key) is not None}
        existing = _json(manifest_path, "course.json") if manifest_path.is_file() else None
        try:
            manifest = open_manifest(course, existing, given)
            meta = CourseMeta(**manifest["course"])
        except (ValueError, ValidationError) as error:
            raise CommandError(_reason(error)) from None
        if meta.slug != course:
            raise CommandError(f"معرّف المقرر في {MANIFEST} ({meta.slug}) لا يطابق {course}")

        built: dict[str, dict[str, Any]] = {}
        old: dict[str, dict[str, Any] | None] = {}
        for code in codes:
            try:
                pages, rows = check_entry(code, entries[code])
            except ValueError as error:
                raise CommandError(_reason(error)) from None
            name = lesson_file_name(code)
            record_path = source / "lessons" / name
            if not record_path.is_file():
                raise CommandError(f"الدرس {code}: لا سجل دليل ({name})")
            standards = read_standards(_json(record_path, f"سجل الدرس {code}"), meta.grade)
            path = target / "lessons" / name
            old[code] = _json(path, f"ملف الدرس {code}") if path.is_file() else None
            lesson = build_lesson(code, pages, rows, standards, old[code])
            try:
                LessonData(**lesson)
            except ValidationError as error:
                raise CommandError(f"الدرس {code}: {_reason(error)}") from None
            built[code] = lesson
        merged, counts = merge_lessons(
            manifest, meta, [(code, int(code.split(".")[0])) for code in codes], titles
        )

        files: dict[Path, tuple[Any, int]] = {
            Path("lessons") / lesson_file_name(c): (built[c], 1) for c in codes
        }
        files[Path(MANIFEST)] = (merged, 2)
        with tempfile.TemporaryDirectory() as scratch:
            trial = Path(scratch) / course
            if target.is_dir():
                shutil.copytree(target, trial)
            for relative, (data, indent) in files.items():
                (trial / relative).parent.mkdir(parents=True, exist_ok=True)
                (trial / relative).write_bytes(_dump(data, indent))
            try:
                read_course_dir(trial)  # العقد كاملًا يصحّ قبل أي كتابة في المجلد الحقيقي
            except (ValidationError, ValueError) as error:
                raise CommandError(_reason(error)) from None

        fresh = updated = same = 0
        for code in codes:
            if old[code] is None:
                fresh += 1
            elif old[code] != built[code]:
                updated += 1
            else:
                same += 1
        for relative, (data, indent) in files.items():
            path = target / relative
            current = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
            if current != data:
                _write_atomic(path, _dump(data, indent))

        tries = sum(
            row.get("kind", "try") == "try"
            for lesson in built.values()
            for row in lesson.get("exercise_groups", [])
        )
        examples = sum(len(lesson["examples"]) for lesson in built.values())
        loose = [code for code in codes if entries[code].get("monotone") is False]
        self.stdout.write(
            f"دروس {course}: جديدة {fresh}، محدَّثة {updated}، بلا تغيير {same}؛ أمثلة {examples}، صفوف try {tries}؛ "
            f"عناوين كُتبت {counts.written}، أُبقيت {counts.kept}"
            + (f"؛ دروس غير رتيبة (الاعتماد من صفحة الروابط): {', '.join(loose)}" if loose else "")
        )
