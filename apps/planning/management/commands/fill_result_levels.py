"""يملأ مستوى البند لنتائج البنود المحفوظة قبل حفظه (M4.1، قرار المالك 2026-12-05)، لتُقاس بها خانات جدول المواصفات.

المستوى K/A/R من بنك البنود نفسه الذي يصحّح الصف (`services.fill_result_levels`). idempotent: التشغيل الثاني لا يجد ما يملؤه.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.planning import services


class Command(BaseCommand):
    help = "يملأ مستوى البند (K/A/R) لنتائج البنود التي حُفظت بلا مستوى."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="يعدّ ما سيُملأ بلا كتابة")

    def handle(self, *args, dry_run: bool, **options):
        filled = services.fill_result_levels(write=not dry_run)
        verb = "سيُملأ" if dry_run else "مُلئ"
        self.stdout.write(self.style.SUCCESS(f"{verb} مستوى {filled.filled} نتيجة"))
        if filled.missing:
            self.stdout.write(
                self.style.WARNING(f"{filled.missing} نتيجة لم يعد بندها في البنك فبقيت بلا مستوى")
            )
