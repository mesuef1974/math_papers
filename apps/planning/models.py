"""نماذج نحيلة: نتيجة الصف في الدرس وتقرير الحصة (مستوى الشعبة)، ومراجعة المعلم لأهداف حصته، ونتيجة الطالب لكل بند.

بيانات الطالب الفردية (PDPPL، قرار المالك 2026-11-25) في `SectionStudent` و`ItemResult` وحدهما: رقم قيد واسم مختصر، تُحذف
بنهاية السنة الأكاديمية (`services.purge_ended_results`)، ولا تدخل أسماؤها سجل التدقيق.

السجل يرتبط بالدرس نفسه (`lesson`، ومنه مقرره): الرمز «1.1» درس مختلف في كل كتاب، ومعلم يدرّس صفّين لا تتصادم سجلاته.
`lesson` مطلوب وهو مصدر الرمز الوحيد (`lesson.code`): لا نسخة من الرمز في السجل.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.core.models import TimeStampedModel
from apps.curriculum.models import ACADEMIC_YEAR_LENGTH


class ClassOutcomeRecord(TimeStampedModel):
    """آخر نتيجة بطاقة خروج لشعبة في درس: أعداد ونبض وعوائق بفئات مغلقة. القرار يُشتق منها ولا يُخزَّن."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="class_outcomes",
        verbose_name="المعلم",
    )
    section = models.CharField(max_length=20, verbose_name="الشعبة")
    lesson = models.ForeignKey(
        "curriculum.Lesson", on_delete=models.PROTECT, related_name="class_outcomes", verbose_name="الدرس"
    )
    attempted = models.PositiveSmallIntegerField(verbose_name="عدد المحاولين")
    correct = models.PositiveSmallIntegerField(verbose_name="عدد المصيبين")
    pace = models.CharField(max_length=4, default="ok", verbose_name="الوتيرة")
    obstacles = models.JSONField(default=list, verbose_name="العوائق")

    class Meta:
        verbose_name = "سجل نتائج شعبة"
        verbose_name_plural = "سجلات نتائج الشعب"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "section", "lesson"], name="planning_outcome_one_per_section_lesson_row"
            ),
            models.CheckConstraint(
                condition=Q(attempted__gte=1) & Q(correct__lte=F("attempted")),
                name="planning_outcome_counts_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.section} · {self.lesson.code}: {self.correct}/{self.attempted}"


class LessonRunRecord(TimeStampedModel):
    """تقرير حصة جرت: المخطط مقابل الفعلي لكل طور، كما سجّله وضع الحصة. حصة الدرس بدرسها، وحصة غير الدرس (قرار المالك
    2026-12-12) بمقررها ومفتاح بندها في الخطة («quiz-u1») بلا درس."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lesson_runs", verbose_name="المعلم"
    )
    section = models.CharField(max_length=20, verbose_name="الشعبة")
    lesson = models.ForeignKey(
        "curriculum.Lesson",
        on_delete=models.PROTECT,
        related_name="lesson_runs",
        null=True,
        blank=True,
        verbose_name="الدرس",
    )
    course = models.ForeignKey(
        "curriculum.Course",
        on_delete=models.PROTECT,
        related_name="lesson_runs",
        null=True,
        blank=True,
        verbose_name="المقرر",
    )
    item = models.CharField(max_length=40, blank=True, default="", verbose_name="بند غير الدرس")
    period = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="رقم الحصة في الدرس")
    period_minutes = models.PositiveSmallIntegerField(verbose_name="زمن الحصة بالدقائق")
    started_at = models.DateTimeField(verbose_name="بدأت في")
    finished = models.BooleanField(default=False, verbose_name="انتهت")
    phases = models.JSONField(default=list, verbose_name="المراحل")

    class Meta:
        verbose_name = "سجل تنفيذ حصة"
        verbose_name_plural = "سجلات تنفيذ الحصص"
        ordering = ["-started_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "section", "lesson", "started_at"], name="planning_run_one_per_lesson_start"
            ),
            models.UniqueConstraint(
                fields=["owner", "section", "course", "item", "started_at"],
                condition=Q(lesson__isnull=True),
                name="planning_run_one_per_item_start",
            ),
            models.CheckConstraint(
                condition=Q(lesson__isnull=False, item="")
                | (Q(lesson__isnull=True, course__isnull=False) & ~Q(item="")),
                name="planning_run_lesson_or_item",
            ),
        ]

    def __str__(self) -> str:
        code = self.lesson.code if self.lesson_id else self.item
        return f"{self.section} · {code} @ {self.started_at:%Y-%m-%d %H:%M}"


# ───── مراجعة المعلم لأهداف حصته (docs/teacher_objective_review_plan.md) ─────


class ObjectiveOverride(TimeStampedModel):
    """نسخة المعلم الشخصية لشرط هدف مثال ومعياره؛ السلوك وفعله وعمقه من ملف الوحدة المعتمد."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="objective_overrides",
        verbose_name="المعلم",
    )
    lesson = models.ForeignKey(
        "curriculum.Lesson",
        on_delete=models.PROTECT,
        related_name="objective_overrides",
        verbose_name="الدرس",
    )
    example = models.PositiveSmallIntegerField(verbose_name="المثال")
    condition = models.CharField(max_length=240, verbose_name="الشرط")
    criterion = models.CharField(max_length=240, verbose_name="المعيار")
    base_digest = models.CharField(
        max_length=16, verbose_name="تجزئة النص المعتمد"
    )  # بصمة النص المعتمد حين عُدِّل: تغيّرها يجعل النسخة قديمة

    class Meta:
        verbose_name = "تعديل هدف"
        verbose_name_plural = "تعديلات الأهداف"
        ordering = ["lesson_id", "example"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "lesson", "example"], name="planning_override_one_per_example"
            ),
            models.CheckConstraint(condition=Q(example__gte=1), name="planning_override_example_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.owner_id} · {self.lesson.code} مثال {self.example}"


class ObjectiveSuggestion(TimeStampedModel):
    """لقطة ثابتة من تعديل معلم يقترحه للنسخة المعتمدة، وقرار المالك فيها. «مُطبَّق» مشتق من ملف الوحدة."""

    PENDING, ACCEPTED, REJECTED = "pending", "accepted", "rejected"
    DECISIONS = [(PENDING, "قيد المراجعة"), (ACCEPTED, "مقبول"), (REJECTED, "مرفوض")]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="objective_suggestions",
        verbose_name="المعلم",
    )
    lesson = models.ForeignKey(
        "curriculum.Lesson",
        on_delete=models.PROTECT,
        related_name="objective_suggestions",
        verbose_name="الدرس",
    )
    example = models.PositiveSmallIntegerField(verbose_name="المثال")
    condition = models.CharField(max_length=240, verbose_name="الشرط")
    criterion = models.CharField(max_length=240, verbose_name="المعيار")
    base_digest = models.CharField(max_length=16, verbose_name="تجزئة النص المعتمد")
    note = models.CharField(max_length=240, blank=True, default="", verbose_name="ملاحظة المعلم")
    decision = models.CharField(max_length=8, choices=DECISIONS, default=PENDING, verbose_name="القرار")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="قرّره",
    )
    decided_at = models.DateTimeField(null=True, blank=True, verbose_name="تاريخ القرار")
    decision_note = models.CharField(max_length=240, blank=True, default="", verbose_name="ملاحظة القرار")

    class Meta:
        verbose_name = "اقتراح هدف"
        verbose_name_plural = "اقتراحات الأهداف"
        ordering = ["-created_at", "-id"]
        permissions = [("decide_objective_suggestion", "يقبل اقتراحات المعلمين لنصوص الأهداف أو يرفضها")]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "lesson", "example"],
                condition=Q(decision="pending"),
                name="planning_suggestion_one_pending_per_example",
            ),
            models.CheckConstraint(
                condition=Q(decision__in=["pending", "accepted", "rejected"]),
                name="planning_suggestion_decision_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.lesson.code} مثال {self.example}: {self.get_decision_display()}"


class PrepReview(TimeStampedModel):
    """علامة «راجعتُ أهداف الحصة» بتاريخها وبصمة النصوص التي رآها المعلم؛ تغيّرها يجعل العلامة تحتاج مراجعة."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="prep_reviews", verbose_name="المعلم"
    )
    lesson = models.ForeignKey(
        "curriculum.Lesson", on_delete=models.PROTECT, related_name="prep_reviews", verbose_name="الدرس"
    )
    k = models.PositiveSmallIntegerField(verbose_name="رقم الحصة")
    digest = models.CharField(max_length=16, verbose_name="تجزئة التحضير")
    reviewed_at = models.DateTimeField(verbose_name="تاريخ المراجعة")

    class Meta:
        verbose_name = "مراجعة تحضير"
        verbose_name_plural = "مراجعات التحضير"
        ordering = ["-reviewed_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "lesson", "k"], name="planning_review_one_per_period"),
            models.CheckConstraint(condition=Q(k__gte=1), name="planning_review_period_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.owner_id} · {self.lesson.code} الحصة {self.k}"


class PeriodPrepOverride(TimeStampedModel):
    """تعديل المعلم لتحضير حصص درس، له وحده (`domain/prep_override.py`): توزيع الأمثلة على الحصص، واستراتيجية مرحلة، وحذف
    تمارين. سجل واحد للدرس لأن نقل مثال يمسّ حصتين؛ و`data` بالشكل القانوني (`dump_override`) لا يُحفظ فارغًا."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="prep_overrides",
        verbose_name="المعلم",
    )
    lesson = models.ForeignKey(
        "curriculum.Lesson", on_delete=models.PROTECT, related_name="prep_overrides", verbose_name="الدرس"
    )
    data = models.JSONField(verbose_name="البيانات")

    class Meta:
        verbose_name = "تعديل تحضير حصة"
        verbose_name_plural = "تعديلات تحضير الحصص"
        ordering = ["lesson_id", "owner_id"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "lesson"], name="planning_prep_override_one_per_lesson"),
        ]

    def __str__(self) -> str:
        return f"{self.owner_id} · {self.lesson.code}"


class DeckBuild(TimeStampedModel):
    """آخر عرض طلبه المعلم لحصة: مفتاحه حين طُلب. مخالفته مفتاحَ تحضيره الحالي تعني أن العرض قديم.

    `section` فارغ لعرض المعلم المشترك، وشعبة لعرضها بتهيئتها المعتمدة (M5.2)."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="deck_builds", verbose_name="المعلم"
    )
    lesson = models.ForeignKey(
        "curriculum.Lesson", on_delete=models.PROTECT, related_name="deck_builds", verbose_name="الدرس"
    )
    k = models.PositiveSmallIntegerField(verbose_name="رقم الحصة")
    section = models.CharField(
        max_length=20, blank=True, default="", db_default="", verbose_name="الشعبة"
    )  # قيمة القاعدة فتكتب النسخة السابقة صفوفًا صالحة أثناء النشر
    key = models.CharField(max_length=200, verbose_name="مفتاح العرض")

    class Meta:
        verbose_name = "عرض مبني"
        verbose_name_plural = "العروض المبنية"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "lesson", "k", "section"], name="planning_deck_build_one_per_section_period"
            ),
            models.CheckConstraint(condition=Q(k__gte=1), name="planning_deck_build_period_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.owner_id} · {self.lesson.code} الحصة {self.k}"


class WarmupDecision(TimeStampedModel):
    """قرار المعلم في اقتراح تهيئة حصة لشعبة (M5.2، قرار المالك 2026-12-05): اعتماد بلقطة أهدافه أو رفض، نهائي.

    `targets` لقطة `adaptive_prep.PinnedTarget` (الموضع والدرس والمثال وصيغة البند وبذرته وبصمته وأعداد سببه، بلا أسماء)،
    فارغة للرفض. الرفض يغلق الحصة للشعبة: لا اقتراح بعده ولو جاءت نتائج جديدة. يُحذف مع نتائج سنة درسه
    (`services.purge_ended_results`) فلا يرثه اسم شعبة يتكرر."""

    class Status(models.TextChoices):
        APPROVED = "approved", "معتمد"
        REJECTED = "rejected", "مرفوض"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="warmup_decisions",
        verbose_name="المعلم",
    )
    section = models.CharField(max_length=20, verbose_name="الشعبة")
    lesson = models.ForeignKey(
        "curriculum.Lesson", on_delete=models.PROTECT, related_name="warmup_decisions", verbose_name="الدرس"
    )
    k = models.PositiveSmallIntegerField(verbose_name="رقم الحصة")
    status = models.CharField(max_length=8, choices=Status.choices, verbose_name="القرار")
    targets = models.JSONField(default=list, blank=True, verbose_name="الأهداف المعتمدة")
    decided_at = models.DateTimeField(verbose_name="تاريخ القرار")

    class Meta:
        verbose_name = "قرار تهيئة"
        verbose_name_plural = "قرارات التهيئة"
        ordering = ["-decided_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "section", "lesson", "k"], name="planning_warmup_one_per_section_period"
            ),
            models.CheckConstraint(condition=Q(k__gte=1), name="planning_warmup_period_positive"),
            models.CheckConstraint(
                condition=Q(status__in=["approved", "rejected"]), name="planning_warmup_status_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.section} · {self.lesson.code} الحصة {self.k}: {self.get_status_display()}"


# ───── تشخيص الخطأ: نتيجة الطالب لكل بند (قرار المالك 2026-11-25) ─────

ENROLLMENT_LENGTH = 20
STUDENT_NAME_LENGTH = 30
ITEM_OPTION_COUNT = 4  # رقم الخيار من 0 إلى 3
# الحدود نفسها يفرضها `domain/item_results.py` قبل الكتابة (يحرس تطابقهما `test_student_results.py`)


class SectionStudent(TimeStampedModel):
    """طالب في شعبة معلم: رقم القيد والاسم الأول واسم العائلة فقط، لا اسم رباعي ولا أي بيان آخر (تقليل البيانات)."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="section_students",
        verbose_name="المعلم",
    )
    section = models.CharField(max_length=20, verbose_name="الشعبة")
    enrollment_no = models.CharField(max_length=ENROLLMENT_LENGTH, verbose_name="رقم القيد")
    first_name = models.CharField(max_length=STUDENT_NAME_LENGTH, verbose_name="الاسم الأول")
    last_name = models.CharField(max_length=STUDENT_NAME_LENGTH, verbose_name="اسم العائلة")

    class Meta:
        verbose_name = "طالب شعبة"
        verbose_name_plural = "طلاب الشعب"
        ordering = ["section", "enrollment_no"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "section", "enrollment_no"], name="planning_student_one_per_enrollment"
            ),
        ]

    def __str__(self) -> str:  # بلا اسم: النص يظهر في السجلات ورسائل الأخطاء
        return f"{self.section} · {self.enrollment_no}"


class ItemResult(TimeStampedModel):
    """اختيار طالب في بند من بنك البنود (الدرس والمثال والبذرة تعيّنه). الصحة ونوع الخطأ مشتقان من البنك عند الحفظ."""

    student = models.ForeignKey(
        SectionStudent, on_delete=models.CASCADE, related_name="results", verbose_name="الطالب"
    )
    lesson = models.ForeignKey(
        "curriculum.Lesson", on_delete=models.PROTECT, related_name="item_results", verbose_name="الدرس"
    )
    example = models.PositiveSmallIntegerField(verbose_name="المثال")
    seed = models.PositiveIntegerField(verbose_name="البذرة")
    choice = models.PositiveSmallIntegerField(verbose_name="الاختيار")
    correct = models.BooleanField(verbose_name="صحيح")
    error_kind = models.CharField(
        max_length=16, blank=True, default="", verbose_name="نوع الخطأ"
    )  # مفتاح من ERROR_KINDS، وفارغ للصحيح
    variant = models.CharField(
        max_length=64, null=True, blank=True, default=None, verbose_name="صيغة البند"
    )  # اسم دالة الصيغة (`Item.variant`) يشتقه الخادم؛ الفارغ الصيغة الأولى القديمة
    level = models.CharField(
        max_length=1, null=True, blank=True, default=None, verbose_name="مستوى البند"
    )  # K/A/R من المولّد (`Item.level`) يشتقه الخادم كالصحة؛ الفارغ صف قديم يملؤه `fill_result_levels`

    class Meta:
        verbose_name = "نتيجة بند"
        verbose_name_plural = "نتائج البنود"
        ordering = ["student_id", "lesson_id", "example", "seed"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "lesson", "example", "seed"], name="planning_result_one_per_item"
            ),
            models.CheckConstraint(
                condition=Q(example__gte=1) & Q(choice__lt=ITEM_OPTION_COUNT),
                name="planning_result_item_valid",
            ),
            models.CheckConstraint(
                condition=Q(correct=True, error_kind="") | (Q(correct=False) & ~Q(error_kind="")),
                name="planning_result_kind_iff_wrong",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.student_id} · {self.lesson_id} مثال {self.example}: {self.choice}"


class GuardianConsent(TimeStampedModel):
    """موافقة ولي أمر الطالب على تقاريره لعام دراسي (M9.1، قرار المالك 2026-12-05): المعلم يسجّل وصول النموذج الموقّع
    وتاريخه، والنموذج الورقي عند المدرسة. لا بيان عن ولي الأمر (لا اسم ولا هاتف ولا بريد).

    العام نص `Course.academic_year` نفسه، فتصحّ لعامها وحده وتُطلب كل عام، ويحذفها `services.purge_ended_results` مع نتائج
    سنتها. السحب يُبقي الصف بتاريخه ومن سجّله (`withdrawn_on`)، والسارية ما لا سحب فيها (`selectors.ensure_consent`)."""

    student = models.ForeignKey(
        SectionStudent, on_delete=models.CASCADE, related_name="consents", verbose_name="الطالب"
    )
    academic_year = models.CharField(max_length=ACADEMIC_YEAR_LENGTH, verbose_name="العام الدراسي")
    received_on = models.DateField(verbose_name="تاريخ وصول الموافقة")
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="سجّلها",
    )
    withdrawn_on = models.DateField(null=True, blank=True, verbose_name="تاريخ السحب")
    withdrawn_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="سجّل السحب",
    )

    class Meta:
        verbose_name = "موافقة ولي أمر"
        verbose_name_plural = "موافقات أولياء الأمور"
        ordering = ["student_id", "-academic_year"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "academic_year"], name="planning_consent_one_per_year"
            ),
            models.CheckConstraint(
                condition=Q(withdrawn_on__isnull=True) | Q(withdrawn_on__gte=F("received_on")),
                name="planning_consent_withdrawn_after_received",
            ),
        ]

    def __str__(self) -> str:  # بلا اسم ولا رقم قيد
        return f"{self.student_id} · {self.academic_year}: {'مسحوبة' if self.withdrawn_on else 'سارية'}"


class Assignment(TimeStampedModel):
    """ورقة من باقة حصة كما سُلّمت للمعلم: بنودها لقطات، وتُعاد حين تتغير بصمة تحضيرها (`prep_digest`) أو يملأ التأليف الحالي نقصها."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assignments", verbose_name="المعلم"
    )
    lesson = models.ForeignKey(
        "curriculum.Lesson", on_delete=models.PROTECT, related_name="assignments", verbose_name="الدرس"
    )
    period = models.PositiveSmallIntegerField(verbose_name="رقم الحصة")
    kind = models.CharField(max_length=12, verbose_name="النوع")  # مفاتيح `lesson_package.TITLES`
    order = models.PositiveSmallIntegerField(verbose_name="الترتيب")
    prep_digest = models.CharField(max_length=64, verbose_name="تجزئة التحضير")
    recipe = models.JSONField(verbose_name="الوصفة")  # العنوان وعدد النسخ في الصفحة وأهداف أمثلة الورقة

    class Meta:
        verbose_name = "واجب"
        verbose_name_plural = "الواجبات"
        ordering = ["owner_id", "lesson_id", "period", "order"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "lesson", "period", "kind"], name="planning_assignment_one_per_sheet"
            )
        ]

    def __str__(self) -> str:
        return f"{self.lesson_id}/{self.period}: {self.kind}"


class AssignmentItem(models.Model):
    assignment = models.ForeignKey(
        Assignment, on_delete=models.CASCADE, related_name="items", verbose_name="الواجب"
    )
    order = models.PositiveSmallIntegerField(verbose_name="الترتيب")
    snapshot = models.JSONField(verbose_name="اللقطة")  # `package_print.entry_snapshot`

    class Meta:
        verbose_name = "بند واجب"
        verbose_name_plural = "بنود الواجبات"
        ordering = ["assignment_id", "order"]
        constraints = [
            models.UniqueConstraint(fields=["assignment", "order"], name="planning_assignment_item_order")
        ]

    def __str__(self) -> str:
        return f"{self.assignment_id}#{self.order}"
