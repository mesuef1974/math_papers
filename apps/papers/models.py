"""نماذج نحيلة: ترويسة الطباعة، والأوراق المحفوظة، وفهرس صيغ المولّدات. المنطق في services.py."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel

DEFAULT_SUBJECT = "الرياضيات"
DEFAULT_GRADE = "الصف 12: المسار العلمي / المسار التكنولوجي"
DEFAULT_EXAM_MINUTES = 150  # غلاف اختبار الشهادة الثانوية 2025: ساعتان ونصف
DEFAULT_EXAM_INSTRUCTIONS = (
    "أجب عن جميع الأسئلة. اختر الإجابة الصحيحة في الأسئلة الموضوعية بوضع علامة × في المربع المجاور لها، "
    "وبيّن خطوات الحل في الأسئلة المقالية."
)
DEFAULT_WORKSHEET_INSTRUCTIONS = "حل المسائل الآتية مبيّنًا خطوات الحل."


class PrintProfile(TimeStampedModel):
    """ترويسة الطباعة التي يملؤها المعلم مرة وتظهر على كل ورقة يطبعها."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="print_profile",
        verbose_name="المستخدم",
    )
    school = models.CharField(max_length=160, blank=True, verbose_name="المدرسة")
    teacher_name = models.CharField(max_length=120, blank=True, verbose_name="اسم المعلم")
    subject = models.CharField(max_length=80, default=DEFAULT_SUBJECT, verbose_name="المادة")
    grade = models.CharField(max_length=120, default=DEFAULT_GRADE, verbose_name="الصف")
    exam_minutes = models.PositiveSmallIntegerField(
        default=DEFAULT_EXAM_MINUTES, verbose_name="زمن الاختبار بالدقائق"
    )
    exam_instructions = models.CharField(
        max_length=500, default=DEFAULT_EXAM_INSTRUCTIONS, verbose_name="تعليمات الاختبار"
    )
    worksheet_instructions = models.CharField(
        max_length=500, default=DEFAULT_WORKSHEET_INSTRUCTIONS, verbose_name="تعليمات ورقة العمل"
    )

    class Meta:
        verbose_name = "ترويسة طباعة"
        verbose_name_plural = "ترويسات الطباعة"

    def __str__(self) -> str:
        return f"ترويسة {self.user_id}"


class SavedPaper(TimeStampedModel):
    """ورقة حفظها المعلم: لقطة كاملة تُطبع كما كانت ولو تغيّرت المولّدات، ووصفة تشرح كيف وُلّدت وما استُبدل.

    الأعمدة المختصرة (الدرس، البذرة، العدد...) منسوخة من اللقطة لتُعرض القائمة دون تحميل اللقطات.
    """

    class Kind(models.TextChoices):
        EXAM = "exam", "اختبار"
        WORKSHEET = "worksheet", "ورقة عمل"
        QUIZ = "quiz", "اختبار قصير"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_papers", verbose_name="المعلم"
    )
    # مقرر الورقة (من وصفتها، والفارغ فيها المقرر الحالي يوم الحفظ): تُفرز به قائمة معلم يدرّس أكثر من كتاب.
    course = models.ForeignKey(
        "curriculum.Course", on_delete=models.PROTECT, related_name="saved_papers", verbose_name="المقرر"
    )
    title = models.CharField(max_length=200, verbose_name="العنوان")
    kind = models.CharField(max_length=10, choices=Kind.choices, verbose_name="النوع")
    blueprint = models.CharField(max_length=80, blank=True, verbose_name="جدول المواصفات")
    lesson_code = models.CharField(max_length=10, blank=True, verbose_name="رمز الدرس")
    seed = models.PositiveIntegerField(verbose_name="البذرة")
    total_marks = models.PositiveSmallIntegerField(default=0, verbose_name="مجموع الدرجات")
    question_count = models.PositiveSmallIntegerField(default=0, verbose_name="عدد الأسئلة")
    replacement_count = models.PositiveSmallIntegerField(default=0, verbose_name="عدد الاستبدالات")
    generator_version = models.CharField(max_length=12, blank=True, verbose_name="إصدار المولّد")
    recipe_hash = models.CharField(max_length=40, verbose_name="تجزئة الوصفة")
    snapshot = models.JSONField(verbose_name="اللقطة")
    recipe = models.JSONField(verbose_name="الوصفة")

    class Meta:
        verbose_name = "ورقة محفوظة"
        verbose_name_plural = "الأوراق المحفوظة"
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "recipe_hash"], name="papers_savedpaper_owner_recipe_uniq"
            )
        ]
        indexes = [models.Index(fields=["owner", "-updated_at"])]

    def __str__(self) -> str:
        return self.title


class GeneratorForm(TimeStampedModel):
    """صيغة مولّد في الفهرس. الشيفرة مصدر الحقيقة (`sync_generator_forms`)، والمحذوفة منها تُعطَّل ولا تُحذف."""

    course = models.ForeignKey(
        "curriculum.Course", on_delete=models.PROTECT, related_name="generator_forms", verbose_name="المقرر"
    )
    lesson_code = models.CharField(max_length=10, verbose_name="رمز الدرس")
    name = models.CharField(max_length=80, verbose_name="اسم الصيغة")
    example = models.PositiveSmallIntegerField(
        null=True, blank=True, verbose_name="المثال"
    )  # فارغ لصيغة لم تصرّح بمثالها
    level = models.CharField(max_length=3, verbose_name="المستوى")
    has_item = models.BooleanField(verbose_name="لها بند")
    active = models.BooleanField(default=True, verbose_name="مفعَّلة")

    class Meta:
        verbose_name = "صيغة مولّد"
        verbose_name_plural = "صيغ المولّدات"
        ordering = ["course_id", "lesson_code", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["course", "lesson_code", "name"], name="papers_generatorform_uniq"
            )
        ]

    def __str__(self) -> str:
        return f"{self.lesson_code}:{self.name}"
