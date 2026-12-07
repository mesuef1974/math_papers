"""يكتب مصطلحات دروس مقرر من سجلات مرحلة `lesson` خارج المستودع: اسم كل مصطلح بالعربية والإنجليزية وحده.

مقرر الفهرس المشتق (`index.json`): يكتب `terms.json` بجانبه. مقرر بلا فهرس (الثاني عشر): يكتب حقل `terms` وحده في
`lessons/lesson_X_Y.json` بمصطلحات الحالة `ok` وحدها، ومعه `--ours` ملف صياغتنا الذي اعتمده المالك للدروس التي لا مصطلح `ok` لها.
يُجرَّب كل شيء بـ`read_course_dir` في نسخة مؤقتة قبل أي كتابة، ولا يُعاد كتابة درس لم تتغير قيمه. idempotent. لا يطبع نص مصطلح:
أعدادًا ورموز دروس فقط.
"""

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from pydantic import ValidationError

from apps.knowledge.domain.contract import COURSES_DIR, INDEX, MANIFEST, TERMS, read_course_dir
from apps.knowledge.domain.init_lessons import lesson_file_name
from apps.knowledge.domain.lesson_terms import merge_terms, terms_of, validate_ours
from apps.knowledge.domain.schemas import LessonData, lesson_sort_key

from .init_course_lessons import _dump, _json, _reason, _write_atomic


class Command(BaseCommand):
    help = "يكتب أسماء مصطلحات دروس مقرر من مجلد الكتاب خارج المستودع (ولمقرر بلا فهرس من ملف --ours المعتمد أيضًا)"

    def add_arguments(self, parser):
        parser.add_argument("course")
        parser.add_argument("--source", required=True)
        parser.add_argument(
            "--ours", dest="ours_file", help="ملف مصطلحات بصياغتنا اعتمده المالك (لمقرر بلا فهرس)"
        )
        parser.add_argument("--courses-dir", default=str(COURSES_DIR), help="جذر مجلدات المقررات")

    def handle(self, *args, course, source, ours_file=None, courses_dir=None, **options):
        directory = Path(courses_dir or COURSES_DIR) / course
        if (directory / INDEX).is_file():
            if ours_file:
                raise CommandError(f"{course}: --ours لمقرر بلا فهرس مشتق")
            return self._derived_index(course, directory, Path(source))
        if not (directory / MANIFEST).is_file():
            raise CommandError(f"لا مجلد مقرر فيه {MANIFEST}: {course}")
        self._lesson_files(course, directory, Path(source), ours_file)

    def _derived_index(self, course: str, directory: Path, source: Path) -> None:
        codes = [lesson["lesson"] for lesson in json.loads((directory / INDEX).read_text("utf-8"))["lessons"]]
        lessons = {}
        for code in codes:
            path = source / "lessons" / f"lesson_{code.replace('.', '_')}.json"
            if path.is_file() and (terms := terms_of(json.loads(path.read_text("utf-8")))):
                lessons[code] = terms
        if not lessons:
            raise CommandError("لا مصطلحات في المصدر")
        text = json.dumps({"schema_version": 1, "lessons": lessons}, ensure_ascii=False, indent=1)
        (directory / TERMS).write_text(text + "\n", encoding="utf-8", newline="\n")
        self.stdout.write(f"{course}: {len(lessons)} درسًا، {sum(map(len, lessons.values()))} مصطلحًا")

    def _lesson_files(self, course: str, directory: Path, source: Path, ours_file: str | None) -> None:
        old: dict[str, dict[str, Any]] = {}
        for path in sorted((directory / "lessons").glob("lesson_*.json")):
            lesson = _json(path, f"ملف الدرس {path.name}")
            try:
                LessonData.model_validate(lesson)
            except ValidationError as error:
                raise CommandError(f"ملف الدرس {path.name}: {_reason(error)}") from None
            old[lesson["lesson"]] = lesson
        if not old:
            raise CommandError(f"{course}: لا ملفات دروس")

        from_book: dict[str, list[dict[str, str]]] = {}
        for code in old:
            record = source / "lessons" / lesson_file_name(code)
            if record.is_file() and (terms := terms_of(_json(record, "سجل الدرس"), ok_only=True)):
                from_book[code] = terms
        ours: dict[str, list[dict[str, str]]] = {}
        if ours_file:
            try:
                ours = validate_ours(_json(Path(ours_file), "ملف المصطلحات"), course, set(old), from_book)
            except ValueError as error:
                raise CommandError(_reason(error)) from None
        chosen = {**from_book, **ours}
        if not chosen:
            raise CommandError("لا مصطلحات في المصدر")

        built = {code: merge_terms(old[code], terms) for code, terms in chosen.items()}
        with tempfile.TemporaryDirectory() as scratch:
            trial = Path(scratch) / course
            shutil.copytree(directory, trial)
            for code, data in built.items():
                (trial / "lessons" / lesson_file_name(code)).write_bytes(_dump(data, 1))
            try:
                read_course_dir(trial)  # العقد كاملًا يصحّ قبل أي كتابة في المجلد الحقيقي
            except (ValidationError, ValueError) as error:
                raise CommandError(_reason(error)) from None

        updated = [code for code in built if built[code] != old[code]]
        for code in updated:
            _write_atomic(directory / "lessons" / lesson_file_name(code), _dump(built[code], 1))

        bare = sorted((c for c in old if c not in chosen), key=lesson_sort_key)
        self.stdout.write(
            f"{course}: دروس {len(built)} (من الكتاب {len(from_book)}، من صياغتنا {len(ours)})، "
            f"مصطلحات {sum(map(len, chosen.values()))}؛ دروس محدَّثة {len(updated)}، "
            f"بلا تغيير {len(built) - len(updated)}؛ دروس بلا مصطلح ok: {len(bare)}"
            + (f" ({'، '.join(bare)})" if bare else "")
        )
