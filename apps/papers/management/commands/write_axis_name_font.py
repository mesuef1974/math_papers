"""يكتب مواصفة خط أسماء المحاور وتشكيلها (`axis_names.font_spec()`) ملفًا تقرؤه الواجهة. idempotent: لا يكتب ملفًا لم يتغيّر.

المصدر الواحد في `apps/papers/domain/axis_names.py` و`arabic_shaping.py`؛ والملف مولَّد لا يُعدَّل يدويًا، ويفشل
`test_axis_names.py` إن خالف الوحدة.
"""

from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.papers.domain.axis_names import font_spec

SPEC_FILE = Path("frontend") / "src" / "data" / "axisNameFont.json"


def spec_path() -> Path:
    return Path(settings.BASE_DIR) / SPEC_FILE


def spec_json() -> str:
    return json.dumps(font_spec(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


class Command(BaseCommand):
    help = "يكتب مواصفة خط أسماء المحاور وتشكيلها للواجهة (frontend/src/data/axisNameFont.json)"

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
            raise CommandError(
                f"{SPEC_FILE.as_posix()} يخالف axis_names.font_spec(): شغّل write_axis_name_font"
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        self.stdout.write(f"كُتب {SPEC_FILE.as_posix()}")
