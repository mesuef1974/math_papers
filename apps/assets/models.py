"""فهرس الأصول: مقاطع الأمثلة من كتاب الطالب. الملفات في طبقة التخزين لا في القاعدة؛ هنا بياناتها وتجزئتها فقط."""

from __future__ import annotations

from django.db import models

from apps.curriculum.models import Course, Lesson


class Asset(models.Model):
    class Kind(models.TextChoices):
        EXAMPLE = "example", "مثال محلول"
        PRACTICE = "practice", "تدريب"

    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="assets", verbose_name="المقرر")
    lesson = models.ForeignKey(Lesson, on_delete=models.PROTECT, related_name="assets", verbose_name="الدرس")
    kind = models.CharField(max_length=10, choices=Kind.choices, verbose_name="النوع")
    number = models.PositiveSmallIntegerField(verbose_name="رقم المثال")  # رقم المثال أو التدريب في الدرس
    part = models.PositiveSmallIntegerField(
        default=0, verbose_name="الجزء"
    )  # 0 المقطع الأصلي، 1... تتمته إن امتد على صفحة تالية
    key = models.CharField(
        max_length=255, unique=True, verbose_name="مفتاح التخزين"
    )  # مفتاح الملف في التخزين؛ يحمل جزءًا من التجزئة
    sha256 = models.CharField(max_length=64, verbose_name="تجزئة SHA-256")
    size = models.PositiveIntegerField(verbose_name="الحجم بالبايت")
    width = models.PositiveSmallIntegerField(verbose_name="العرض")
    height = models.PositiveSmallIntegerField(verbose_name="الارتفاع")
    content_type = models.CharField(max_length=40, default="image/png", verbose_name="نوع المحتوى")
    # صفوف قص المقطع في شرائح العرض؛ [] لا يحتاج قصًّا، وNULL بالقاعدة الأولى لم تُحسب أو لا فراغ آمن للقص
    cuts = models.JSONField(null=True, blank=True, verbose_name="مواضع القص")
    # القاعدة التي حُسبت بها `cuts` (`planning.domain.deck.CUT_RULE`): 1 الأولى (ما نُشر قبلها يبقى عليها حتى يُعاد قصّه
    # بالنشر)، و2 خطوات بعرض الشريحة (قرار المالك 2026-12-11). النشر يكتبها صراحة
    cut_rule = models.PositiveSmallIntegerField(default=1, verbose_name="قاعدة القص")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="أُنشئ في")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="حُدِّث في")

    class Meta:
        verbose_name = "أصل"
        verbose_name_plural = "الأصول"
        ordering = ["course_id", "lesson_id", "kind", "number", "part"]
        constraints = [
            models.UniqueConstraint(
                fields=["course", "lesson", "kind", "number", "part"], name="unique_asset_slot"
            )
        ]

    def __str__(self) -> str:
        return f"{self.course_id} {self.lesson_id} {self.kind} {self.number}.{self.part}"
