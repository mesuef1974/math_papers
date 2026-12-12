"""يكتب في ملفات دروس المقرر مهارة كل مثال وتمثيلاته من ملف اعتمده المالك (`status: "approved"`).

الملف خارج المستودع (مسودته من `python -m tools.extraction <كتاب> example_skills`). يُكتب `skill` و`representations` وحدهما،
ويُجرَّب كل شيء بـ`read_course_dir` في نسخة مؤقتة قبل أي كتابة. لا يُطبع إلا أعداد: لا مهارة ولا نص في أي مخرج.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from pydantic import ValidationError

from apps.core import listing
from apps.knowledge.domain.contract import COURSES_DIR, MANIFEST, read_course_dir
from apps.knowledge.domain.example_skills import merge_skills, validate_skills
from apps.knowledge.domain.init_lessons import lesson_file_name
from apps.knowledge.domain.schemas import LessonData
from apps.knowledge.management.course_files import dump_json, error_reason, read_json, write_atomic


class Command(BaseCommand):
    help = "يكتب مهارة كل مثال وتمثيلاته في ملفات الدروس من ملف اعتمده المالك (--skills)."

    def add_arguments(self, parser):
        parser.add_argument("course", help="معرّف المقرر، مثل g12-sci-s2")
        parser.add_argument(
            "--skills", dest="skills_file", required=True, help="ملف example_skills.json المعتمد"
        )
        parser.add_argument("--courses-dir", default=str(COURSES_DIR), help="جذر مجلدات المقررات")

    def handle(self, *args, course, skills_file, courses_dir=None, **options):
        target = Path(courses_dir or COURSES_DIR) / course
        if not (target / MANIFEST).is_file():
            raise CommandError(f"لا مجلد مقرر فيه {MANIFEST}: {course}")
        old: dict[str, dict[str, Any]] = {}
        for path in listing.files(target / "lessons", "lesson_*.json"):
            lesson = read_json(path, f"ملف الدرس {path.name}")
            try:
                LessonData.model_validate(lesson)  # رمز الدرس وأرقام أمثلته مضمونة قبل استعمالها
            except ValidationError as error:
                raise CommandError(f"ملف الدرس {path.name}: {error_reason(error)}") from None
            old[lesson["lesson"]] = lesson
        known = {code: {e["number"] for e in lesson.get("examples", [])} for code, lesson in old.items()}
        try:
            approved = validate_skills(read_json(Path(skills_file), "ملف المهارات"), course, known)
        except ValueError as error:
            raise CommandError(error_reason(error)) from None

        built = {code: merge_skills(old[code], entries) for code, entries in approved.items()}
        files = {Path("lessons") / lesson_file_name(code): lesson for code, lesson in built.items()}
        with tempfile.TemporaryDirectory() as scratch:
            trial = Path(scratch) / course
            shutil.copytree(target, trial)
            for relative, data in files.items():
                (trial / relative).write_bytes(dump_json(data, 1))
            try:
                read_course_dir(trial)  # العقد كاملًا يصحّ قبل أي كتابة في المجلد الحقيقي
            except (ValidationError, ValueError) as error:
                raise CommandError(error_reason(error)) from None

        updated = [code for code in built if built[code] != old[code]]
        for code in updated:
            relative = Path("lessons") / lesson_file_name(code)
            write_atomic(target / relative, dump_json(built[code], 1))

        written = same = 0
        for code, entries in approved.items():
            before = {e["number"]: e for e in old[code].get("examples", [])}
            for number, entry in entries.items():
                if {**before[number], **entry} == before[number]:
                    same += 1
                else:
                    written += 1
        self.stdout.write(
            f"مهارات {course}: دروس محدَّثة {len(updated)}، بلا تغيير {len(built) - len(updated)}؛ "
            f"أمثلة كُتبت {written}، بلا تغيير {same}"
        )
