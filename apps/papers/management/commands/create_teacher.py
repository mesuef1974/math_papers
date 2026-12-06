"""إنشاء معلم أو منح حساب قائم صلاحية التوليد. idempotent: إعادة التشغيل لا تكرر شيئًا."""

from __future__ import annotations

import getpass

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.core.models import School
from apps.core.services import SchoolLockedError, assign_school
from apps.papers.access import ensure_teacher


class Command(BaseCommand):
    help = "ينشئ حساب معلم بصلاحية توليد الأوراق، أو يمنحها لحساب قائم، ويسنده إلى مدرسة إن ذُكرت."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--school", help="معرّف المدرسة: يُسند المعلم الجديد أو القائم بلا مدرسة")

    def handle(self, *args, username: str, school: str | None = None, **options):
        target = None
        if school:
            target = School.objects.filter(slug=school).first()
            if target is None:
                raise CommandError(f"لا مدرسة بالمعرّف {school}: أنشئها بـ create_school أولًا")
        password = None
        if not get_user_model().objects.filter(username=username).exists():
            password = getpass.getpass("كلمة المرور: ")
            if password != getpass.getpass("أعدها: "):
                raise CommandError("كلمتا المرور غير متطابقتين")
        try:
            user, created = ensure_teacher(username, password)
            if target is not None:
                assign_school(user, target)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        except SchoolLockedError as error:
            raise CommandError(str(error)) from error
        suffix = f" في {target.slug}" if target is not None else ""
        self.stdout.write(self.style.SUCCESS(f"{'أُنشئ' if created else 'مُنح'} المعلم {username}{suffix}"))
