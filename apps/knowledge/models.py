"""معرفة المنهج: أهداف الدروس وتدرّج المفاهيم ودعم المعلم وقوالب الطلب. حقول وقيود فقط.

المحتوى كله بصياغتنا ومستخلص من دليل المعلم؛ لا صفحة خام ولا نص سؤال أو حل. المستويات (K/A/R) ومستويات بلوم
في قوالب الطلب مستنتجة منا من موضع التمرين وتقسيم الدليل، فالدليل لا يطبعها صراحة.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.curriculum.models import Course, Lesson


class Level(models.TextChoices):
    EASY = "K", "سهل"
    MEDIUM = "A", "متوسط"
    HIGHER = "R", "مهارات عليا"


class Bloom(models.TextChoices):
    REMEMBER = "تذكر", "تذكر"
    UNDERSTAND = "فهم", "فهم"
    APPLY = "تطبيق", "تطبيق"
    ANALYZE = "تحليل", "تحليل"
    EVALUATE = "تقويم", "تقويم"
    CREATE = "إبداع", "إبداع"


class Standard(models.Model):
    """معيار من معايير المنهج مثل 12A.3.4."""

    code = models.CharField(
        max_length=16, unique=True, verbose_name="الرمز"
    )  # يحمل صفه في بادئته، ففرادته عامة لكل المقررات

    class Meta:
        verbose_name = "معيار"
        verbose_name_plural = "المعايير"
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code


class Practice(models.Model):
    """ممارسة رياضية من ممارسات المنهج مثل MP.4."""

    code = models.CharField(max_length=8, unique=True, verbose_name="الرمز")

    class Meta:
        verbose_name = "ممارسة رياضية"
        verbose_name_plural = "الممارسات الرياضية"
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code


class Source(models.TextChoices):
    AUTHORED = "authored", "صياغتنا من الدليل"
    EXTRACTED = "extracted", "مستخرج آليًا ومطابق للمعيار الذهبي"


class Status(models.TextChoices):
    DRAFT = "draft", "مسودة"
    REVIEWED = "reviewed", "مراجَع"


class LessonProfile(models.Model):
    lesson = models.OneToOneField(
        Lesson, on_delete=models.CASCADE, related_name="profile", verbose_name="الدرس"
    )
    # أصل ملف الدرس وحالته؛ تنطبق على بنوده كلها (الأهداف والأمثلة والتمارين...).
    source = models.CharField(
        max_length=10, choices=Source.choices, default=Source.AUTHORED, verbose_name="الأصل"
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.REVIEWED, verbose_name="الحالة"
    )
    title_en = models.CharField(max_length=160, blank=True, verbose_name="العنوان بالإنجليزية")
    objective = models.TextField(blank=True, verbose_name="هدف الدرس")
    rationale = models.TextField(blank=True, verbose_name="لماذا نتعلمه")  # لماذا نتعلمه
    motivation = models.TextField(blank=True, verbose_name="التحفيز")  # تحفيز بداية الدرس
    self_assessment = models.JSONField(
        default=list, blank=True, verbose_name="تمارين التقييم الذاتي"
    )  # أرقام تمارين التقييم الذاتي
    standards = models.ManyToManyField(Standard, related_name="lessons", blank=True, verbose_name="المعايير")
    practices = models.ManyToManyField(Practice, related_name="lessons", blank=True, verbose_name="الممارسات")
    # مواصفة الدرس العددية. فارغ = لم يُستخرج (لا يُخمَّن)، وليس صفرًا.
    task_basic = models.CharField(
        max_length=40, blank=True, verbose_name="دليل المهام: الأساسي"
    )  # مدى تمارين دليل المهام الأساسي
    task_advanced = models.CharField(max_length=40, blank=True, verbose_name="دليل المهام: المتقدم")
    quiz_depths = models.JSONField(
        default=list, blank=True, verbose_name="أعماق اختبار الدرس"
    )  # أعماق المعرفة لاختبار الدرس
    exercises_total = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="عدد التمارين")
    vocab_new = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="المصطلحات الجديدة")
    vocab_review = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="مصطلحات المراجعة")
    # صفحات التمارين المطبوعة: مديات {first, last, page} (domain/exercise_pages.py)؛ فارغ = لم تُستخرج
    exercise_pages = models.JSONField(default=list, blank=True, verbose_name="صفحات التمارين")

    class Meta:
        verbose_name = "ملف درس"
        verbose_name_plural = "ملفات الدروس"
        ordering = ["lesson__course_id", "lesson__unit", "lesson__number", "lesson__code"]

    def __str__(self) -> str:
        return f"ملف الدرس {self.lesson_id}"


class LessonItem(models.Model):
    """بند مرتب من معرفة الدرس. النوع يحدد دوره، والترتيب داخل النوع الواحد."""

    class Kind(models.TextChoices):
        LEARNING_GOAL = "learning_goal", "ما سيتعلمه الطالب"
        GUIDE_STEP = "guide_step", "خطوة دليل الدرس"
        PREREQUISITE = "prerequisite", "معرفة سابقة"
        CONCEPT_STEP = "concept_step", "خطوة في تدرّج المفهوم"
        THINK_QUESTION = "think_question", "سؤال للتفكر"
        STRUGGLING = "struggling", "دعم للطلاب الذين يواجهون صعوبات"
        FAST_FINISHER = "fast_finisher", "إثراء لسريعي الإنجاز"
        FOLLOW_UP = "follow_up", "متابعة"
        STUDY_TIP = "study_tip", "مساعدة دراسية"
        CAUTION = "caution", "تنبيه"
        REMINDER = "reminder", "تذكير"
        GUIDANCE = "guidance", "إرشاد"
        REAL_WORLD = "real_world", "ربط بالواقع أو بمادة أخرى"
        HISTORY = "history", "تاريخ الرياضيات"
        NOTE = "note", "ملاحظة"
        EXERCISE_NOTE = "exercise_note", "ملاحظة على التمارين"
        COMMON_ERROR = "common_error", "خطأ شائع"
        TECHNOLOGY = "technology", "استعمال التقنية"
        CONNECTION = "connection", "ارتباط بدرس أو مهارة"
        SOLUTION_STYLE = "solution_style", "أسلوب الحل النموذجي"
        PEARL = "pearl", "درّة للتحضير"

    profile = models.ForeignKey(
        LessonProfile, on_delete=models.CASCADE, related_name="items", verbose_name="ملف الدرس"
    )
    kind = models.CharField(max_length=16, choices=Kind.choices, verbose_name="النوع")
    order = models.PositiveSmallIntegerField(default=1, verbose_name="الترتيب")
    label = models.CharField(
        max_length=80, blank=True, verbose_name="التسمية"
    )  # عنوان الصندوق كما في الدليل إن اختلف عن النوع
    text = models.TextField(verbose_name="النص")

    class Meta:
        verbose_name = "بند درس"
        verbose_name_plural = "بنود الدروس"
        ordering = ["profile_id", "kind", "order"]
        constraints = [
            models.UniqueConstraint(fields=["profile", "kind", "order"], name="unique_lesson_item")
        ]

    def __str__(self) -> str:
        return f"{self.profile_id} {self.kind} {self.order}"


class LessonObjective(models.Model):
    """هدف تعلم مرتب بمستوى بلوم. النص فارغ للمصادر التي لا يدخل نصها المستودع."""

    profile = models.ForeignKey(
        LessonProfile, on_delete=models.CASCADE, related_name="objectives", verbose_name="ملف الدرس"
    )
    order = models.PositiveSmallIntegerField(verbose_name="الترتيب")
    bloom = models.CharField(max_length=12, verbose_name="مستوى بلوم")  # قيم Bloom أو unclassified
    text = models.TextField(blank=True, verbose_name="النص")

    class Meta:
        verbose_name = "هدف درس"
        verbose_name_plural = "أهداف الدروس"
        ordering = ["profile_id", "order"]
        constraints = [models.UniqueConstraint(fields=["profile", "order"], name="unique_lesson_objective")]

    def __str__(self) -> str:
        return f"{self.profile_id} هدف {self.order}"


class ExerciseGroup(models.Model):
    """مجموعة تمارين: مثال الدرس الذي تدرّب عليه وعمقها المعرفي وأرقامها، ونوعها (تمرين المثال أو تمارين قسم «تمارين»)."""

    class Kind(models.TextChoices):
        TRY = "try", "تمرين المثال"
        PRACTICE = "practice", "تمارين الدرس"

    profile = models.ForeignKey(
        LessonProfile, on_delete=models.CASCADE, related_name="exercise_groups", verbose_name="ملف الدرس"
    )
    order = models.PositiveSmallIntegerField(verbose_name="الترتيب")
    example = models.PositiveSmallIntegerField(verbose_name="المثال")
    dok = models.PositiveSmallIntegerField(verbose_name="مستوى عمق المعرفة")
    exercises = models.JSONField(default=list, verbose_name="أرقام التمارين")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.TRY, verbose_name="النوع")

    class Meta:
        verbose_name = "مجموعة تمارين"
        verbose_name_plural = "مجموعات التمارين"
        ordering = ["profile_id", "order"]
        constraints = [models.UniqueConstraint(fields=["profile", "order"], name="unique_exercise_group")]

    def __str__(self) -> str:
        return f"{self.profile_id} مثال {self.example} عمق {self.dok}"


class BookExerciseLink(models.Model):
    """تمرين من كتاب الطالب ومثاله ومصدر هذا الربط (أرقام فقط). المثال برقمه لأن صفوف `WorkedExample` يعاد إنشاؤها.

    التمرين الواحد قد يتبع مثالين، فالفريد على الأربعة. صف له `reviewed_at` اعتمده المشرف فلا يمسّه المحمِّل."""

    class Provenance(models.TextChoices):
        TEACHER = "teacher", "معتمد من معلم"
        AI_UNREVIEWED = "ai_unreviewed", "آلي لم يُراجَع"
        DERIVED = "derived", "مشتق"
        GUIDE = "guide", "دليل المعلم"

    lesson = models.ForeignKey(
        Lesson, on_delete=models.CASCADE, related_name="exercise_links", verbose_name="الدرس"
    )
    kind = models.CharField(max_length=10, choices=ExerciseGroup.Kind.choices, verbose_name="النوع")
    number = models.PositiveSmallIntegerField(verbose_name="رقم التمرين")
    example = models.PositiveSmallIntegerField(verbose_name="المثال")
    dok = models.PositiveSmallIntegerField(verbose_name="مستوى عمق المعرفة")
    provenance = models.CharField(max_length=16, choices=Provenance.choices, verbose_name="مصدر الربط")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="راجعه",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="تاريخ المراجعة")

    class Meta:
        verbose_name = "ربط تمرين كتاب"
        verbose_name_plural = "روابط تمارين الكتاب"
        ordering = ["lesson_id", "kind", "number", "example"]
        constraints = [
            models.UniqueConstraint(
                fields=["lesson", "kind", "number", "example"], name="unique_exercise_link"
            )
        ]

    def __str__(self) -> str:
        return f"تمرين {self.number} لمثال {self.example} في {self.lesson_id}"


class Term(models.Model):
    profile = models.ForeignKey(
        LessonProfile, on_delete=models.CASCADE, related_name="terms", verbose_name="ملف الدرس"
    )
    ar = models.CharField(max_length=120, verbose_name="بالعربية")
    en = models.CharField(max_length=120, blank=True, verbose_name="بالإنجليزية")

    class Meta:
        verbose_name = "مصطلح"
        verbose_name_plural = "المصطلحات"
        ordering = ["profile_id", "ar"]
        constraints = [models.UniqueConstraint(fields=["profile", "ar"], name="unique_lesson_term")]

    def __str__(self) -> str:
        return self.ar


class WorkedExample(models.Model):
    """مثال محلول في الدرس: المهارة وطرائقها، لا نصه."""

    profile = models.ForeignKey(
        LessonProfile, on_delete=models.CASCADE, related_name="examples", verbose_name="ملف الدرس"
    )
    number = models.PositiveSmallIntegerField(verbose_name="رقم المثال")
    page = models.PositiveSmallIntegerField(
        null=True, blank=True, verbose_name="الصفحة"
    )  # صفحته المطبوعة في كتاب الطالب إن عُرفت
    skill = models.TextField(verbose_name="المهارة")
    representation = models.CharField(max_length=60, blank=True, verbose_name="التمثيل")
    representations = models.JSONField(
        default=list, blank=True, verbose_name="التمثيلات"
    )  # التمثيلات من قائمة مغلقة
    methods = models.JSONField(default=list, blank=True, verbose_name="الطرائق")

    class Meta:
        verbose_name = "مثال محلول"
        verbose_name_plural = "الأمثلة المحلولة"
        ordering = ["profile_id", "number"]
        constraints = [models.UniqueConstraint(fields=["profile", "number"], name="unique_lesson_example")]

    def __str__(self) -> str:
        return f"مثال {self.number} في {self.profile_id}"


class ExerciseTemplate(models.Model):
    """مجموعة تمارين متجانسة: صيغة الطلب المعيارية ومهارتها وتمثيلها ومستواها المستنتج."""

    class Category(models.TextChoices):
        PRACTICE = "practice", "تدريب"
        STANDARD_TEST = "standard_test", "أسئلة اختبار معيارية"
        EXPLORATION = "exploration", "استكشاف"
        WRITING = "writing", "الكتابة للتعلم"
        EXTENSION = "extension", "توسيع الأفكار"
        GROUP = "group", "نشاط جماعي"

    profile = models.ForeignKey(
        LessonProfile, on_delete=models.CASCADE, related_name="templates", verbose_name="ملف الدرس"
    )
    order = models.PositiveSmallIntegerField(verbose_name="الترتيب")
    label = models.CharField(max_length=40, verbose_name="التسمية")  # نطاق أرقام التمارين في الدليل
    directive_template = models.TextField(blank=True, verbose_name="قالب التعليمة")
    skill = models.TextField(verbose_name="المهارة")
    representation = models.CharField(max_length=60, blank=True, verbose_name="التمثيل")
    level = models.CharField(max_length=1, choices=Level.choices, blank=True, verbose_name="المستوى")
    bloom = models.CharField(max_length=8, choices=Bloom.choices, blank=True, verbose_name="مستوى بلوم")
    inference_note = models.TextField(
        blank=True, verbose_name="ملاحظة الاستنتاج"
    )  # تحفظ على المستوى أو بلوم المستنتجين
    count = models.PositiveSmallIntegerField(default=1, verbose_name="العدد")
    category = models.CharField(
        max_length=14, choices=Category.choices, default=Category.PRACTICE, verbose_name="الفئة"
    )

    class Meta:
        verbose_name = "قالب تمرين"
        verbose_name_plural = "قوالب التمارين"
        ordering = ["profile_id", "order"]
        constraints = [models.UniqueConstraint(fields=["profile", "order"], name="unique_lesson_template")]

    def __str__(self) -> str:
        return f"{self.profile_id} [{self.label}]"

    @property
    def uses_graph(self) -> bool:
        return "بياني" in self.representation


class UnitProfile(models.Model):
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="units", verbose_name="المقرر")
    unit = models.PositiveSmallIntegerField(verbose_name="الوحدة")
    title = models.CharField(max_length=120, verbose_name="العنوان")
    big_idea = models.TextField(blank=True, verbose_name="الفكرة الكبرى")
    approach = models.TextField(blank=True, verbose_name="المقاربة")
    context = models.TextField(blank=True, verbose_name="السياق")  # تاريخ أو تطبيق يفتتح به الدليل الوحدة

    class Meta:
        verbose_name = "ملف وحدة"
        verbose_name_plural = "ملفات الوحدات"
        ordering = ["course_id", "unit"]
        constraints = [models.UniqueConstraint(fields=["course", "unit"], name="unique_unit_per_course")]

    def __str__(self) -> str:
        return f"الوحدة {self.unit}: {self.title}"


class UnitProject(models.Model):
    unit = models.OneToOneField(
        UnitProfile, on_delete=models.CASCADE, related_name="project", verbose_name="الوحدة"
    )
    goal = models.TextField(verbose_name="الهدف")
    context = models.TextField(blank=True, verbose_name="السياق")
    data_used = models.TextField(blank=True, verbose_name="البيانات المستخدمة")
    tasks = models.JSONField(default=list, blank=True, verbose_name="المهام")

    class Meta:
        verbose_name = "مشروع وحدة"
        verbose_name_plural = "مشاريع الوحدات"

    def __str__(self) -> str:
        return f"مشروع الوحدة {self.unit_id}"


class PedagogyNote(models.Model):
    """مبدأ تربوي عام من تمهيد الدليل، مثل قاعدة الطرائق الأربع. أساس لتحضير الدروس في المرحلة الثانية."""

    course = models.ForeignKey(
        Course, on_delete=models.PROTECT, related_name="pedagogy", verbose_name="المقرر"
    )
    slug = models.SlugField(max_length=48, verbose_name="المعرّف")
    title = models.CharField(max_length=120, verbose_name="العنوان")
    text = models.TextField(verbose_name="النص")
    order = models.PositiveSmallIntegerField(default=1, verbose_name="الترتيب")

    class Meta:
        verbose_name = "ملاحظة تربوية"
        verbose_name_plural = "الملاحظات التربوية"
        ordering = ["course_id", "order", "slug"]
        constraints = [models.UniqueConstraint(fields=["course", "slug"], name="unique_pedagogy_per_course")]

    def __str__(self) -> str:
        return self.title


class KnowledgeRelease(models.Model):
    """إصدار تحميل: ما حُمِّل لمقرر ولأي نسخة مخطط وبأي تجزئة محتوى. صف جديد حين تتغير التجزئة فقط."""

    course = models.ForeignKey(
        Course, on_delete=models.PROTECT, related_name="knowledge_releases", verbose_name="المقرر"
    )
    schema_version = models.PositiveSmallIntegerField(verbose_name="إصدار المخطط")
    content_hash = models.CharField(max_length=64, verbose_name="تجزئة المحتوى")
    report = models.JSONField(default=dict, blank=True, verbose_name="التقرير")  # ما تغيّر في هذا التحميل
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="أُنشئ في")

    class Meta:
        verbose_name = "إصدار معرفة"
        verbose_name_plural = "إصدارات المعرفة"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["course", "-created_at"], name="knowledge_release_latest")]

    def __str__(self) -> str:
        return f"{self.course_id} {self.content_hash[:8]}"


class ExampleObjective(models.Model):
    """هدف مثال من ملف وحدة معتمد. المثال بمفتاح (الدرس، رقمه) لأن صفوف `WorkedExample` يعاد إنشاؤها عند التحميل."""

    lesson = models.ForeignKey(
        Lesson, on_delete=models.CASCADE, related_name="example_objectives", verbose_name="الدرس"
    )
    example = models.PositiveSmallIntegerField(verbose_name="المثال")
    dok = models.PositiveSmallIntegerField(verbose_name="مستوى عمق المعرفة")
    verb = models.CharField(max_length=16, verbose_name="الفعل")
    behavior = models.CharField(max_length=240, verbose_name="السلوك")
    condition = models.CharField(max_length=240, verbose_name="الشرط")
    criterion = models.CharField(max_length=240, verbose_name="المعيار")

    class Meta:
        verbose_name = "هدف مثال"
        verbose_name_plural = "أهداف الأمثلة"
        ordering = ["lesson_id", "example"]
        constraints = [models.UniqueConstraint(fields=["lesson", "example"], name="unique_example_objective")]

    def __str__(self) -> str:
        return f"هدف مثال {self.example} في {self.lesson_id}"


class ExampleStandard(models.Model):
    """معيار يقيسه مثال، بمفتاح المثال نفسه."""

    lesson = models.ForeignKey(
        Lesson, on_delete=models.CASCADE, related_name="example_standards", verbose_name="الدرس"
    )
    example = models.PositiveSmallIntegerField(verbose_name="المثال")
    standard = models.ForeignKey(
        Standard, on_delete=models.PROTECT, related_name="example_links", verbose_name="المعيار"
    )

    class Meta:
        verbose_name = "معيار مثال"
        verbose_name_plural = "معايير الأمثلة"
        ordering = ["lesson_id", "example", "standard_id"]
        constraints = [
            models.UniqueConstraint(fields=["lesson", "example", "standard"], name="unique_example_standard")
        ]

    def __str__(self) -> str:
        return f"معيار {self.standard_id} لمثال {self.example} في {self.lesson_id}"
