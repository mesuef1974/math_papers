"""منح صلاحية منسّق المادة لعضو مدرسة أو سحبها (idempotent): إعادة التشغيل لا تغيّر شيئًا ولا تسجّل تدقيقًا."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.core.services import NotSchoolMemberError, set_coordinator


class Command(BaseCommand):
    help = "يمنح عضو المدرسة صلاحية منسّق المادة (لوحة مقارنة شعب مدرسته)، أو يسحبها بـ --revoke."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--revoke", action="store_true", help="سحب الصلاحية بدل منحها")

    def handle(self, *args, username: str, revoke: bool, **options):
        user = get_user_model().objects.filter(username=username).first()
        if user is None:
            raise CommandError(f"لا حساب باسم {username}")
        try:
            changed = set_coordinator(user, not revoke)
        except NotSchoolMemberError as error:
            raise CommandError(str(error)) from error
        state = "سُحبت صلاحية المنسّق من" if revoke else "مُنحت صلاحية المنسّق لـ"
        self.stdout.write(
            self.style.SUCCESS(f"{state} {username}" if changed else f"{username} كما هو بلا تغيير")
        )
