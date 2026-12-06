"""تعدد المدارس M10.1 (أ2)، قرار المالك 2026-12-06: إسناد الطاقم بلا مدرسة إلى مدرسة واحدة عند النشر.

بدل تشغيل `assign_school <معرّف> --all-unassigned` يدويًا في الإنتاج: الهجرة تعمل في predeploy وحدها، واسم
المدرسة كما في ترويسة أوراق الطاقم (`PrintProfile.school`) فلا تتغيّر ترويسة ورقة.

نماذج `apps.get_model` وحدها (لقطة ثابتة لا تتبع الخدمات)، وسجل التدقيق كما تكتبه `ensure_school` و`assign_school`.
الحالات الملتبسة لا تكتب شيئًا وتطبع سببها ولا ترفع استثناء، فلا يتعطّل النشر:
  - لا حساب طاقم بلا مدرسة (قاعدة جديدة أو مُسنَدة كلها): لا شيء.
  - مدرسة واحدة قائمة: يُسنَد إليها الطاقم بلا إعادة تسمية.
  - أكثر من مدرسة: لا شيء (أيّها؟) والإسناد بالأمر.
  - لا مدرسة: تُنشأ `school-1` باسم يتفق عليه كل `PrintProfile.school` غير فارغ للطاقم غير المُسنَد؛ وبلا اسم أو
    باختلاف الأسماء لا شيء.
والعكس لا يحذف عضوية: الإسناد ثابت.
"""

from django.conf import settings
from django.db import migrations
from django.db.models import Q

TEACHER_GROUP = "teachers"  # لقطة apps.papers.access.TEACHER_GROUP يوم الهجرة
SCHOOL_SLUG = "school-1"
VIA = "migration papers.0010"


def unassigned_staff(apps):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    return list(
        User.objects.filter(
            Q(groups__name=TEACHER_GROUP) | Q(is_superuser=True), school_membership__isnull=True
        )
        .distinct()
        .order_by("pk")
    )


def school_name(apps, users) -> tuple[str | None, str]:
    PrintProfile = apps.get_model("papers", "PrintProfile")
    names = {
        name.strip()
        for name in PrintProfile.objects.filter(user__in=users).values_list("school", flat=True)
        if name and name.strip()
    }
    if len(names) == 1:
        return names.pop(), ""
    if not names:
        return None, "لا اسم مدرسة في ترويسات الطاقم"
    return None, f"ترويسات الطاقم بـ {len(names)} أسماء مدارس مختلفة"


def assign_staff(apps, schema_editor):
    School = apps.get_model("core", "School")
    SchoolMembership = apps.get_model("core", "SchoolMembership")
    AuditLog = apps.get_model("core", "AuditLog")

    users = unassigned_staff(apps)
    if not users:
        return
    schools = list(School.objects.order_by("pk")[:2])
    if len(schools) > 1:
        print(f"\n  M10.1: لم يُسنَد {len(users)} حسابًا: أكثر من مدرسة، والإسناد بـ assign_school")
        return
    if schools:
        school = schools[0]
    else:
        name, reason = school_name(apps, users)
        if name is None:
            print(
                f"\n  M10.1: لم يُسنَد {len(users)} حسابًا: {reason}، والإسناد بـ create_school ثم assign_school"
            )
            return
        school = School.objects.create(slug=SCHOOL_SLUG, name=name)
        AuditLog.objects.create(action="school.create", target=school.slug, payload={"via": VIA})
    for user in users:
        SchoolMembership.objects.create(user=user, school=school)
        AuditLog.objects.create(
            action="school.assign", target=school.slug, payload={"user": user.pk, "via": VIA}
        )
    print(f"\n  M10.1: أُسند {len(users)} حسابًا إلى {school.slug}")


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_school"),
        ("papers", "0009_arabic_names"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [migrations.RunPython(assign_staff, migrations.RunPython.noop)]
