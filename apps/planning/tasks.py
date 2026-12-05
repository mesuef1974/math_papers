"""مهام Celery لتطبيق planning. idempotent: الناتج مفتاحه مشتق من مدخلاته، فإعادة التنفيذ بعد موت العامل تجد الملف جاهزًا."""

from __future__ import annotations

from datetime import date

from celery import shared_task
from django.contrib.auth import get_user_model

from . import cover_pack, exit_cards, package_build, student_copies, weekly_report
from .services import build_period_deck_file, run_class_pack


@shared_task(name="planning.build_period_deck")
def build_period_deck_task(
    course: str, lesson: str, k: int, owner_id: int | None = None, section: str = ""
) -> str:
    """يبني عرض الحصة (بتحضير المعلم `owner_id` إن أُعطي، وبتهيئة شعبته المعتمدة إن أُعطيت) ويضعه في التخزين ويعيد
    مفتاحه؛ الفشل يُسجَّل في التخزين فتقرؤه الحالة. `section` آخر المعاملات فتبقى المهام المصطفّة قبله صالحة."""
    owner = None if owner_id is None else get_user_model().objects.get(pk=owner_id)
    return build_period_deck_file(course, lesson, k, owner=owner, section=section)


@shared_task(name="planning.build_class_pack")
def build_class_pack_task(owner_id: int, course: str, lesson: str, section: str, date: str = "") -> str:
    """يبني الحزمة العلاجية لشعبة المعلم في درس ويعيد مفتاح ملفها، ويسجّل حالتها (يستدعيها مسار `remedial-packs`).

    تطبع في العامل صفحة الطباعة التي يقدّمها الويب، فيلزم للعامل `PDF_RENDER_BASE_URL` و`REDIS_URL`
    و`SECRET_KEY` و`ASSETS_*` كالويب."""
    return run_class_pack(owner_id, course, lesson, section, date)


@shared_task(name="planning.build_lesson_package")
def build_lesson_package_task(owner_id: int, course: str, lesson: str, k: int, section: str = "") -> str:
    """يبني الملف المضغوط لباقة الحصة (يستدعيها مسار `preps/…/package`). إعدادات العامل كالحزمة العلاجية. مع `section`
    (M5.2) نطاقها من `package_build.scope_of` كالمسار: بتهيئة الشعبة المعتمدة؛ آخر المعاملات فتبقى المهام المصطفّة قبله
    صالحة."""
    return package_build.run(package_build.task_scope(owner_id, course, lesson, k, section))


@shared_task(name="planning.build_cover_pack")
def build_cover_pack_task(owner_id: int, course: str, lesson: str, k: int, section: str = "") -> str:
    """يبني حزمة المعلم البديل (يستدعيها مسار `preps/…/cover-pack`، M6.1). إعدادات العامل كالحزمة العلاجية. مع `section`
    (M6.2) نطاقها بتهيئة الشعبة المعتمدة كالباقة؛ آخر المعاملات فتبقى المهام المصطفّة قبله صالحة."""
    scope = package_build.task_scope(owner_id, course, lesson, k, section, kind=cover_pack.CoverScope)
    return cover_pack.run(scope)


@shared_task(name="planning.build_exit_cards")
def build_exit_cards_task(job_id: str, owner_id: int, course: str, lesson: str, k: int, section: str) -> str:
    """يبني بطاقات الخروج بأسماء شعبة المعلم ورموزها (M7.1) في مهمة الملف `job_id` (يستدعيها مسار
    `preps/…/exit-cards`). إعدادات العامل كالحزمة العلاجية؛ الملف في الكاش المشترك مهلته وحدها."""
    return exit_cards.run(job_id, owner_id, course, lesson, k, section)


@shared_task(name="planning.build_student_copies")
def build_student_copies_task(job_id: str, owner_id: int, pk: int, section: str, form: str) -> str:
    """يبني ملف نسخ الطلاب من الاختبار القصير المحفوظ في مهمة الملف المسجَّلة (يستدعيها مسار `saved/<رقم>/copies`،
    M7.1 ب2). إعدادات العامل كالحزمة العلاجية؛ الملف في الكاش المشترك مهلته وحدها."""
    return student_copies.run(job_id, owner_id, pk, section, form)


@shared_task(name="planning.build_guardian_report")
def build_guardian_report_task(owner_id: int, course: str, section: str, week: str) -> str:
    """يبني ملف تقارير الأسبوع لأولياء أمور شعبة المعلم (يستدعيها مسار `guardian-reports`، M9.2). إعدادات العامل
    كالحزمة العلاجية؛ رسائل الفشل في الحالة مرحلة ونوع بلا بيان طالب."""
    scope = weekly_report.ReportScope(owner_id, course, section, date.fromisoformat(week))
    return weekly_report.run(scope)
