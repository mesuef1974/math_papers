"""إنشاء مدرسة أو تحديث اسمها. idempotent: إعادة التشغيل بالاسم نفسه لا تغيّر شيئًا ولا تسجّل تدقيقًا."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from apps.core.services import ensure_school


class Command(BaseCommand):
    help = "ينشئ مدرسة بمعرّفها واسمها كما يُطبع، أو يحدّث اسم مدرسة قائمة."

    def add_arguments(self, parser):
        parser.add_argument("slug")
        parser.add_argument("--name", required=True, help="اسم المدرسة كما يُطبع في الترويسات والأغلفة")

    def handle(self, *args, slug: str, name: str, **options):
        try:
            _, created = ensure_school(slug, name)
        except ValueError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS(f"{'أُنشئت' if created else 'حُدِّثت'} المدرسة {slug}"))
