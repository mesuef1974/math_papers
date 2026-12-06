"""نماذج نحيلة: حقول وقيود فقط. المنطق في services.py (Skinny Models / Fat Services)."""

from __future__ import annotations

from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="أُنشئ في")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="حُدِّث في")

    class Meta:
        abstract = True


class AuditLog(TimeStampedModel):
    """سجل تدقيق append-only (Audit Trail). لا يُحدَّث ولا يُحذف من الشيفرة."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="المنفِّذ",
    )
    action = models.CharField(max_length=64, verbose_name="الإجراء")
    target = models.CharField(max_length=255, blank=True, verbose_name="المستهدَف")
    payload = models.JSONField(default=dict, blank=True, verbose_name="البيانات")
    request_id = models.CharField(max_length=64, blank=True, db_index=True, verbose_name="معرّف الطلب")

    class Meta:
        verbose_name = "سجل تدقيق"
        verbose_name_plural = "سجلات التدقيق"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["action", "created_at"])]

    def __str__(self) -> str:
        return f"{self.action} {self.target}".strip()


class School(TimeStampedModel):
    """مدرسة في النشر الواحد (M10، قرار المالك 2026-12-06): اسمها كما يُطبع في الترويسات والأغلفة."""

    slug = models.SlugField(max_length=60, unique=True, verbose_name="المعرّف")
    name = models.CharField(max_length=160, verbose_name="الاسم")

    class Meta:
        verbose_name = "مدرسة"
        verbose_name_plural = "المدارس"
        ordering = ["slug"]

    def __str__(self) -> str:
        return self.name


class SchoolMembership(TimeStampedModel):
    """مدرسة الحساب الثابتة: حساب واحد في مدرسة واحدة، والمنتقل يأخذ حسابًا جديدًا فلا نقل."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="school_membership",
        verbose_name="المستخدم",
    )
    school = models.ForeignKey(
        School, on_delete=models.PROTECT, related_name="memberships", verbose_name="المدرسة"
    )
    is_coordinator = models.BooleanField(default=False, verbose_name="منسّق")

    class Meta:
        verbose_name = "عضوية مدرسة"
        verbose_name_plural = "عضويات المدارس"

    def __str__(self) -> str:
        return f"{self.user_id} @ {self.school_id}"


class BoardSnapshot(TimeStampedModel):
    """آخر لقطة لبطاقات المشغّل كما أرسلها جهاز المالك: صف واحد يُستبدل (pk=1)."""

    payload = models.JSONField(default=dict, verbose_name="اللقطة")

    class Meta:
        verbose_name = "لقطة لوحة المشغّل"
        verbose_name_plural = "لقطات لوحة المشغّل"

    def __str__(self) -> str:
        return "لقطة لوحة المشغّل"
