"""يكتب مواصفة ورقة التظليل (`answer_grid.spec()`) ملفًا تقرؤه صفحة الطباعة. idempotent: لا يكتب ملفًا لم يتغيّر.

المصدر الواحد للهندسة في `apps/papers/domain/answer_grid.py`؛ والملف مولَّد لا يُعدَّل يدويًا، ويفشل
`test_answer_grid.py` إن خالف الوحدة.
"""

from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.papers.domain.answer_grid import spec_json

SPEC_FILE = Path("frontend") / "src" / "data" / "answerGrid.json"


def spec_path() -> Path:
    return Path(settings.BASE_DIR) / SPEC_FILE


class Command(BaseCommand):
    help = "يكتب مواصفة ورقة التظليل بالمليمتر لصفحة الطباعة (frontend/src/data/answerGrid.json)"

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true", help="يفشل إن خالف الملف الوحدة، بلا كتابة")

    def handle(self, *args, check: bool = False, **options):
        path = spec_path()
        text = spec_json()
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == text:
            self.stdout.write("لم يتغيّر")
            return
        if check:
            raise CommandError(f"{SPEC_FILE.as_posix()} يخالف answer_grid.spec(): شغّل write_answer_grid")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        self.stdout.write(f"كُتب {SPEC_FILE.as_posix()}")
