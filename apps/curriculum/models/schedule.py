"""الزمن: التقويم الأكاديمي (فصوله وإغلاقاته) والخطة الفصلية للوزارة لكل مقرر (أسابيعها وبنودها وإثرائيّها).

أعداد وتواريخ وأنواع فقط، بلا نص من وثيقة الوزارة؛ عناوين العرض من عندنا. محرك التخطيط (`apps/planning/domain`) يقرأ
هذه الجداول عبر `apps.curriculum.selectors` ولا يقرأ ملفًا.
"""

from __future__ import annotations

from django.db import models

from .catalog import ACADEMIC_YEAR_LENGTH, Course, Lesson
from .sources import SourceDocument


class AcademicCalendar(models.Model):
    """تقويم سنة أكاديمية واحد يشترك فيه كل المقررات."""

    year = models.CharField(max_length=ACADEMIC_YEAR_LENGTH, unique=True, verbose_name="العام الأكاديمي")
    weekdays = models.JSONField(
        default=list, verbose_name="أيام الدراسة"
    )  # أيام الدوام بأسمائها المختصرة: ["sun", "mon", ...]
    grades = models.JSONField(
        default=list, blank=True, verbose_name="الصفوف"
    )  # الصفوف التي تحقّقنا من تواريخها
    verified_primary = models.BooleanField(
        default=False, verbose_name="موثَّق من المصدر الأصلي"
    )  # أُخذ من نشرة الوزارة نفسها لا من ناقل عنها
    source_note = models.TextField(blank=True, verbose_name="ملاحظة المصدر")
    notes = models.JSONField(default=list, blank=True, verbose_name="ملاحظات")  # ما لم يُعرف بعد

    class Meta:
        verbose_name = "تقويم أكاديمي"
        verbose_name_plural = "التقاويم الأكاديمية"
        ordering = ["-year"]

    def __str__(self) -> str:
        return f"تقويم {self.year}"


class CalendarTerm(models.Model):
    calendar = models.ForeignKey(
        AcademicCalendar, on_delete=models.CASCADE, related_name="terms", verbose_name="التقويم"
    )
    semester = models.PositiveSmallIntegerField(verbose_name="الفصل الدراسي")
    start = models.DateField(verbose_name="البداية")
    end = models.DateField(verbose_name="النهاية")  # آخر يوم يصلح للتدريس (شامل)

    class Meta:
        verbose_name = "فصل دراسي"
        verbose_name_plural = "الفصول الدراسية"
        ordering = ["calendar_id", "semester"]
        constraints = [
            models.UniqueConstraint(fields=["calendar", "semester"], name="unique_calendar_term"),
            models.CheckConstraint(
                condition=models.Q(end__gte=models.F("start")), name="calendar_term_ordered"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.calendar_id} ف{self.semester}"


class CalendarEvent(models.Model):
    """إغلاق داخل الفصل: اختبارات أو إجازة أو عطلة. grades الفارغة = كل الصفوف."""

    class Kind(models.TextChoices):
        EXAM = "exam", "اختبارات"
        BREAK = "break", "إجازة"
        HOLIDAY = "holiday", "عطلة رسمية"
        OTHER = "other", "أخرى"

    term = models.ForeignKey(
        CalendarTerm, on_delete=models.CASCADE, related_name="events", verbose_name="الفصل الدراسي"
    )
    kind = models.CharField(max_length=8, choices=Kind.choices, verbose_name="النوع")
    start = models.DateField(verbose_name="البداية")
    end = models.DateField(verbose_name="النهاية")
    label = models.CharField(max_length=120, blank=True, verbose_name="التسمية")
    grades = models.JSONField(default=list, blank=True, verbose_name="الصفوف")

    class Meta:
        verbose_name = "حدث تقويم"
        verbose_name_plural = "أحداث التقويم"
        ordering = ["term_id", "start", "kind"]
        constraints = [
            models.UniqueConstraint(fields=["term", "kind", "start"], name="unique_calendar_event"),
            models.CheckConstraint(
                condition=models.Q(end__gte=models.F("start")), name="calendar_event_ordered"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.start}"


class TermPlan(models.Model):
    """الخطة الفصلية للوزارة لمقرر: الفصل والسنة من المقرر نفسه."""

    course = models.OneToOneField(
        Course, on_delete=models.PROTECT, related_name="term_plan", verbose_name="المقرر"
    )
    source = models.ForeignKey(
        SourceDocument,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="term_plans",
        verbose_name="المصدر",
    )
    sessions_per_week = models.PositiveSmallIntegerField(default=5, verbose_name="الحصص في الأسبوع")
    # أسبوعا اختبارات تنصّ الخطة على حصص فيهما رغم الإغلاق
    class_during_exams_start = models.DateField(
        null=True, blank=True, verbose_name="بداية الدراسة أثناء الاختبارات"
    )
    class_during_exams_end = models.DateField(
        null=True, blank=True, verbose_name="نهاية الدراسة أثناء الاختبارات"
    )
    lost_days = models.JSONField(
        default=list, blank=True, verbose_name="الأيام المفقودة"
    )  # تواريخ ISO لأيام تنقص فيها الحصص
    notes = models.JSONField(default=list, blank=True, verbose_name="ملاحظات")  # افتراضات موثّقة وما لم يُعرف

    class Meta:
        verbose_name = "خطة فصلية"
        verbose_name_plural = "الخطط الفصلية"
        ordering = ["course_id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(class_during_exams_start__isnull=True, class_during_exams_end__isnull=True)
                | models.Q(class_during_exams_end__gte=models.F("class_during_exams_start")),
                name="term_plan_exam_window_ordered",
            ),
        ]

    def __str__(self) -> str:
        return f"خطة {self.course_id}"


class PlanWeek(models.Model):
    plan = models.ForeignKey(
        TermPlan, on_delete=models.CASCADE, related_name="weeks", verbose_name="الخطة الفصلية"
    )
    number = models.PositiveSmallIntegerField(verbose_name="رقم الأسبوع")
    start = models.DateField(verbose_name="البداية")
    end = models.DateField(verbose_name="النهاية")

    class Meta:
        verbose_name = "أسبوع خطة"
        verbose_name_plural = "أسابيع الخطة"
        ordering = ["plan_id", "number"]
        constraints = [
            models.UniqueConstraint(fields=["plan", "number"], name="unique_plan_week"),
            models.CheckConstraint(condition=models.Q(end__gte=models.F("start")), name="plan_week_ordered"),
        ]

    def __str__(self) -> str:
        return f"{self.plan_id} أسبوع {self.number}"


class PlanEntry(models.Model):
    """بند في أسبوع: درس أو مراجعة أو اختبار وحدة... بعدد حصصه. أنواعه هي `ITEM_KINDS` في محرك التخطيط."""

    class Kind(models.TextChoices):
        LESSON = "lesson", "درس"
        REVIEW = "review", "مراجعة"
        QUIZ = "quiz", "اختبار وحدة"
        ORIENTATION = "orientation", "تهيئة"
        EXAM = "exam", "اختبار"
        PROJECT = "project", "مشروع"
        SUPPORT = "support", "دعم"

    class ExamScope(models.TextChoices):
        MIDTERM = "midterm", "منتصف الفصل"
        FINAL = "final", "نهاية الفصل"

    week = models.ForeignKey(
        PlanWeek, on_delete=models.CASCADE, related_name="entries", verbose_name="الأسبوع"
    )
    order = models.PositiveSmallIntegerField(verbose_name="الترتيب")
    kind = models.CharField(max_length=12, choices=Kind.choices, verbose_name="النوع")
    periods = models.PositiveSmallIntegerField(verbose_name="عدد الحصص")
    lesson = models.ForeignKey(
        Lesson, on_delete=models.PROTECT, null=True, blank=True, related_name="+", verbose_name="الدرس"
    )
    unit = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="الوحدة")  # لاختبار الوحدة
    scope = models.CharField(
        max_length=8, choices=ExamScope.choices, blank=True, verbose_name="النطاق"
    )  # للمراجعة والاختبار
    # مفاتيح خيارات قالب التحضير من صف الدرس في الخطة؛ NULL حين لا بيانات
    competencies = models.JSONField(null=True, blank=True, verbose_name="الكفايات")
    core_values = models.JSONField(null=True, blank=True, verbose_name="القيم")

    class Meta:
        verbose_name = "بند خطة"
        verbose_name_plural = "بنود الخطة"
        ordering = ["week_id", "order"]
        constraints = [
            models.UniqueConstraint(fields=["week", "order"], name="unique_plan_entry"),
            models.CheckConstraint(condition=models.Q(periods__gte=1), name="plan_entry_has_periods"),
            models.CheckConstraint(
                condition=~models.Q(kind="lesson") | models.Q(lesson__isnull=False),
                name="plan_lesson_entry_has_lesson",
            ),
            models.CheckConstraint(
                condition=~models.Q(kind="quiz") | models.Q(unit__isnull=False),
                name="plan_quiz_entry_has_unit",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.week_id} {self.kind} {self.periods}"


class PlanEnrichment(models.Model):
    """ما تجعله الخطة إثرائيًا لا يدخل الاختبار: الدرس كله (example فارغ) أو مثال منه."""

    plan = models.ForeignKey(
        TermPlan, on_delete=models.CASCADE, related_name="enrichments", verbose_name="الخطة الفصلية"
    )
    lesson = models.ForeignKey(Lesson, on_delete=models.PROTECT, related_name="+", verbose_name="الدرس")
    example = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="المثال")

    class Meta:
        verbose_name = "مثال إثرائي"
        verbose_name_plural = "الأمثلة الإثرائية"
        ordering = ["plan_id", "lesson_id", "example"]
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "lesson", "example"], name="unique_plan_enrichment_example"
            ),
            # NULL لا يتساوى في القيد السابق: الدرس الإثرائي كله صف واحد بقيد مستقل
            models.UniqueConstraint(
                fields=["plan", "lesson"],
                condition=models.Q(example__isnull=True),
                name="unique_plan_enrichment_lesson",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.plan_id} {self.lesson_id} {self.example or 'كامل'}"
