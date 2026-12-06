"""إسناد الحسابات بلا مدرسة إلى مدرسة دفعة واحدة (idempotent): المُسنَد لا يُمسّ، و--dry-run يعدّ ولا يكتب."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from apps.core.models import School
from apps.core.selectors import unassigned_staff
from apps.core.services import assign_school


class Command(BaseCommand):
    help = "يسند كل معلم (مجموعة teachers) وكل مشرف عام بلا مدرسة إلى المدرسة المذكورة."

    def add_arguments(self, parser):
        parser.add_argument("slug")
        parser.add_argument("--all-unassigned", action="store_true", required=True)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, slug: str, dry_run: bool, **options):
        from apps.papers.access import (
            TEACHER_GROUP,  # هنا لا في رأس الملف: core لا يستورد التطبيقات عند الإقلاع
        )

        school = School.objects.filter(slug=slug).first()
        if school is None:
            raise CommandError(f"لا مدرسة بالمعرّف {slug}: أنشئها بـ create_school أولًا")
        users = list(unassigned_staff(TEACHER_GROUP))
        if dry_run:
            self.stdout.write(f"سيُسنَد {len(users)} حسابًا إلى {slug} (تجربة بلا كتابة)")
            return
        assigned = sum(assign_school(user, school) for user in users)
        self.stdout.write(self.style.SUCCESS(f"أُسند {assigned} حسابًا إلى {slug}"))
