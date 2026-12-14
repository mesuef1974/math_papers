"""مسارات التوليد. قراءة فقط: GET يعطي الورقة نفسها لكل بذرة، وكلها للمعلمين المسجّلين، بمعدل محدود لكل مستخدم."""

import io
import math
from datetime import date, datetime
from typing import Annotated, Any, Literal

from django.http import FileResponse, HttpRequest
from ninja import Field, Query, Router, Schema, Status
from ninja.errors import HttpError
from ninja.throttling import UserRateThrottle
from pydantic import SerializerFunctionWrapHandler, model_serializer, model_validator

from apps.core.middleware import request_id_of
from apps.core.services import record_audit
from apps.curriculum import selectors

from . import pdf, services, sheet_code
from . import selectors as paper_selectors
from .access import TeacherAuth
from .domain import answer_grid, answer_sheets
from .domain import axis_names as axis_name_rules
from .domain.book_source import source_cells, source_label
from .domain.contexts import lessons_with_contexts
from .domain.generators import ERROR_KINDS, ExhaustedError, available_lessons, lesson_levels
from .domain.graphs import LABEL_CHARS, LABEL_LENGTH, angle_span, arc_points
from .domain.marking import marking
from .models import SavedPaper
from .word.graph_png import rotation_layout

router = Router(tags=["الأوراق"], auth=TeacherAuth(), throttle=[UserRateThrottle()])
Seed = Annotated[int, Field(ge=0, le=services.MAX_SEED)]
# حد رمز الدرس من عمود الجدول نفسه، حتى لا تقبل الواجهة ما لا يحفظه العمود («1.1,1.2» للاختبار القصير)
LESSON_CODE_MAX = SavedPaper._meta.get_field("lesson_code").max_length


class CourseOut(Schema):
    slug: str
    title: str
    grade: int
    track: str
    semester: int
    academic_year: str
    edition: str
    language: str
    is_current: bool
    lesson_count: int
    has_generators: bool
    has_term_plan: bool


class LessonOut(Schema):
    code: str
    title: str
    unit: int
    examinable: bool
    has_generator: bool
    levels: list[str]
    has_error_spotting: bool
    has_contexts: bool  # لصيغة من الدرس قالب سياق معتمد (M8.3)


class BlueprintOut(Schema):
    slug: str
    title: str
    total_marks: int
    is_forecast: bool
    course: str  # معرّف مقرر الجدول: الواجهة تعرض جداول المقرر المختار وحده

    @staticmethod
    def resolve_course(obj) -> str:
        return obj.course.slug if obj.course_id else ""


class VertexOut(Schema):
    name: str
    x: float
    y: float


class SideLabelOut(Schema):
    side: tuple[str, str]
    text: str


class SideTicksOut(Schema):
    side: tuple[str, str]
    count: int = Field(ge=1, le=3)


class AngleArcsOut(Schema):
    vertex: str
    count: int = Field(ge=1, le=3)
    text: str = ""


class SideArrowsOut(Schema):
    side: tuple[str, str]
    count: int = Field(ge=1, le=2)


class TriangleOut(Schema):
    vertices: list[VertexOut] = Field(min_length=3, max_length=3)
    labels: list[SideLabelOut] = []
    right_angles: list[str] = []
    ticks: list[SideTicksOut] = []
    arcs: list[AngleArcsOut] = []
    parallels: list[SideArrowsOut] = []
    part_labels: list[SideLabelOut] = []  # أجزاء من أضلاع في المثلثين المتداخلين


class CutSegmentOut(Schema):
    ends: tuple[tuple[float, float], tuple[float, float]]
    arrows: int = Field(0, ge=0, le=2)  # أسهم التوازي


class CutSquareOut(Schema):
    vertex: str
    arms: tuple[str, str]


class CutArcsOut(CutSquareOut):
    count: int = Field(ge=1, le=3)


class PointTextOut(Schema):
    x: float
    y: float
    text: str


class CutsOut(Schema):
    """قطع بين نقاط مسماة: قطع المثلث الداخلية، أو المتوازيات والقواطع، أو المستطيل ونموذج المساحة."""

    points: list[VertexOut] = []
    segments: list[CutSegmentOut] = []
    labels: list[SideLabelOut] = []
    ticks: list[SideTicksOut] = []
    squares: list[CutSquareOut] = []
    arcs: list[CutArcsOut] = []
    anchors: list[VertexOut] = []  # نقاط لا يُرسم اسمها
    vertices: list[VertexOut] = []  # رؤوس المستطيل المسماة
    center: tuple[float, float] | None = None
    regions: list[list[tuple[float, float]]] = []  # المناطق المظللة
    texts: list[PointTextOut] = []  # نصوص مثبتة عند نقاطها


class FigureOut(Schema):
    """محتوى الأشكال الهندسية؛ فارغ لرسم المستوى وخط الأعداد."""

    triangles: list[TriangleOut] = []
    cuts: CutsOut = CutsOut()


class GraphOut(Schema):
    kind: str = "plane"  # أو number_line أو triangle؛ الرسوم المحفوظة قبل الحقل رسوم مستوى
    figure: FigureOut = FigureOut()
    intervals: list[tuple[float | None, float | None, bool, bool]] = []  # فترات خط الأعداد
    window: list[int]
    label: str
    curves: list[list[list[float]]]
    dots: list[tuple[float, float, bool]]
    asymptotes: list[float]
    lines: list[list[list[float]]]
    regions: list[list[list[float]]] = []  # مناطق مظلّلة مضلعات مغلقة؛ غائبة في الرد حين لا منطقة
    axes: list[tuple[str, float, str]] = []  # محاور الدوران (x أو y، القيمة، التسمية)؛ غائبة حين لا محور
    axis_names: list[str] | None = None  # اسما المحورين (أفقي، رأسي) بدل x وy؛ غائب حين لا اسمان
    segments: list[
        tuple[float, float, float, float, bool, bool]
    ] = []  # قطع (x0، y0، x1، y1، سهم؟، متقطعة؟)؛ غائبة حين لا قطعة
    dot_labels: list[tuple[float, float, str]] = []  # تسميات النقاط؛ غائبة حين لا تسمية
    angles: list[
        tuple[float, float, float, float, str, float]
    ] = []  # أقواس الزوايا (رأس x، y، بداية°، نهاية°، تسمية، نصف القطر)

    @model_validator(mode="after")
    def _check_axis_names(self) -> "GraphOut":
        """الاسمان من القاعدة الواحدة (`axis_names.check`): فارغ أو أطول مما يتسع أو بمحرف لا يرسمه الخط يرفضه الطلب."""
        if self.axis_names is not None:
            self.axis_names = list(axis_name_rules.check(self.axis_names))
        return self

    @model_validator(mode="after")
    def _check_labels(self) -> "GraphOut":
        """التسميات من محارف الرسم وحدها، وفي الرسم مكان لها بالمقياسين (قاعدة `rotation_layout` الواحدة): حمولة PDF وWord
        من العميل، فما لا يُرسم أو لا موضع له يرفضه الطلب 422 لا العارض 500."""
        for text in [label for _, _, label in self.dot_labels] + [angle[4] for angle in self.angles]:
            if not text.strip() or len(text) > LABEL_LENGTH or not set(text) <= LABEL_CHARS:
                raise ValueError(f"تسمية غير صالحة: {text!r}")
        if len(self.segments) > 40 or len(self.dot_labels) > 20 or len(self.angles) > 10:
            raise ValueError("عناصر الرسم أكثر مما يتسع")
        if len(self.window) != 4:
            raise ValueError("نافذة الرسم أربع قيم")
        x_min, x_max, y_min, y_max = self.window
        inside = lambda px, py: x_min <= px <= x_max and y_min <= py <= y_max  # noqa: E731
        for x0, y0, x1, y1, _, _ in self.segments:  # قاعدتا `Graph.add_segment`: داخل النافذة وغير صفرية
            if not (inside(x0, y0) and inside(x1, y1)) or math.hypot(x1 - x0, y1 - y0) < 1e-9:
                raise ValueError("قطعة خارج النافذة أو صفرية")
        for px, py, _ in self.dot_labels:
            if not inside(px, py):
                raise ValueError("تسمية نقطة خارج النافذة")
        for vx, vy, start, end, _, radius in self.angles:
            if not inside(vx, vy) or angle_span(start, end) == 0 or not 0 < radius <= 10:
                raise ValueError("قوس زاوية خارج النافذة أو صفري")
            if not all(inside(px, py) for px, py in arc_points(vx, vy, radius, start, end)):
                raise ValueError("قوس زاوية خارج النافذة أو صفري")  # قاعدة `Graph._angle_radius` نفسها
        if self.dot_labels or self.angles:
            data = self.model_dump()
            try:
                rotation_layout(data, False)
                rotation_layout(data, True)
            except (ArithmeticError, KeyError, IndexError) as error:
                raise ValueError("رسم لا يصلح للعرض") from error
        return self

    @model_serializer(mode="wrap")
    def _omit_empty_shading(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """الرسم بلا منطقة ولا محور ولا اسمين يخرج بمفاتيحه القديمة بايتًا ببايت (الأوراق المحفوظة ولقطات الباقات)."""
        data = handler(self)
        for key in ("regions", "axes", "axis_names", "segments", "dot_labels", "angles"):
            if not data.get(key):
                data.pop(key, None)
        return data


class SlotOut(Schema):
    """قيود الخانة كما وُلِّدت، لإعادة التوليد أو الاستبدال بالقيود نفسها."""

    kind: str
    level: str
    needs_graph: bool


class MarkItemOut(Schema):
    """بند في توزيع درجة الفرع: خطوة أو خطوات مدموجة بدرجتها، أو الجواب النهائي (steps فارغة)."""

    steps: list[str]
    marks: float
    final: bool = False


class BookSourceOut(Schema):
    """مصدر فكرة الجزء في كتاب الطالب: أرقام فقط (نوع البند ورقمه وصفحته المطبوعة)."""

    kind: Literal["example", "practice"] = "example"
    number: int = Field(ge=1, le=99)
    page: int | None = Field(None, ge=1, le=999)
    exercises: list[int] = Field(default_factory=list, max_length=60)  # تدريبات الكتاب على المثال
    exercise_pages: dict[int, int] = Field(default_factory=dict, max_length=60)


class SpottingOut(Schema):
    """حل «اكتشف الخطأ» المعروض وتشخيصه؛ اسم نوع الخطأ يشتقه الخادم من مفتاحه."""

    steps: list[str] = Field(min_length=1, max_length=12)
    wrong_step: int = Field(ge=1)
    error_kind: str
    correct_step: str
    diagnosis: str = ""

    @model_validator(mode="after")
    def derive_diagnosis(self):
        if self.error_kind not in ERROR_KINDS:
            raise ValueError("نوع خطأ غير معتمد")
        if self.wrong_step > len(self.steps):
            raise ValueError("رقم الخطوة الخاطئة خارج الخطوات")
        self.diagnosis = ERROR_KINDS[self.error_kind]
        return self


class PartOut(Schema):
    label: str
    lesson: str
    lesson_title: str
    marks: int
    level: str
    stem: str
    options: list[str]
    answer: str
    answer_index: int = -1
    steps: list[str]
    marking: list[MarkItemOut] = []
    graph: GraphOut | None = None
    option_graphs: list[GraphOut] = []
    answer_graph: GraphOut | None = None  # رسم الإجابة في المفتاح وحده؛ الأوراق المحفوظة قبله بلا رسم
    variant: str
    source: BookSourceOut | None = None  # الأوراق المحفوظة قبله بلا مصدر
    source_label: str = ""  # «ص 5، مثال 1»: مشتق من source دائمًا
    # خلايا أعمدة المفتاح «الصفحة» و«المثال» و«التدريب»: مشتقة من source دائمًا كالنص، فلا تُقبل من العميل
    source_page: str = ""
    source_example: str = ""
    source_exercises: str = ""
    fingerprint: str
    slot: SlotOut
    spotting: SpottingOut | None = None  # لأجزاء «اكتشف الخطأ» وحدها
    context: str = ""  # اسم قالب السياق الذي لبسه الجزء (M8.3)، وفارغ للمجرّد

    @model_validator(mode="after")
    def derive_marking(self):
        """التوزيع مشتق من الخطوات والدرجة دائمًا، فلا يُقبل من العميل، وتناله الأوراق المحفوظة قبل وجوده.

        ونص المصدر مشتق من أرقامه كذلك، فيطابق المفتاح على الشاشة وفي Word.
        """
        if self.spotting:
            self.level = services.SPOTTING_LEVEL
            self.steps = []
            self.marking = []
        else:
            self.marking = [MarkItemOut(**item) for item in marking(self.slot.kind, self.steps, self.marks)]
        source = self.source.model_dump() if self.source else None
        self.source_label = source_label(source)
        cells = source_cells(source)
        self.source_page, self.source_example, self.source_exercises = (
            cells["page"],
            cells["example"],
            cells["exercises"],
        )
        return self


class QuestionOut(Schema):
    number: int
    kind: str
    marks: int
    parts: list[PartOut]


Form = Literal["A", "B"]


Kind = Literal["exam", "worksheet", "quiz"]


class PaperOut(Schema):
    kind: Kind
    form: Form = "A"
    generator_version: str
    blueprint: str
    lesson_code: str
    title: str
    grade: str = ""  # صف مقرر الورقة؛ الفارغ (ورقة محفوظة قبله) يأخذ صف ملف الطباعة
    seed: int
    total_marks: int
    is_forecast: bool
    level_marks: dict[str, int]
    level_counts: dict[str, int] = {}  # لأوراق الحزمة: عدد المسائل لكل مستوى
    bundle_title: str = ""  # لأوراق الحزمة: عنوان غلافها وتذييلها من فصل مقرر جدولها (services.bundle_title)
    questions: list[QuestionOut]
    level: str = ""

    @model_validator(mode="after")
    def error_spotting_in_worksheets_only(self):
        """قرار المالك 2026-11-27: «اكتشف الخطأ» لا يدخل اختبارًا ولا اختبارًا قصيرًا."""
        if self.kind != "worksheet" and any(p.spotting for q in self.questions for p in q.parts):
            raise ValueError("مسألة «اكتشف الخطأ» لأوراق العمل وحدها")
        return self

    @model_validator(mode="after")
    def contexts_in_worksheets_only(self):
        """قرار المالك 2026-12-06 (M8.3): مسائل السياق لأوراق العمل وحدها."""
        if self.kind != "worksheet" and any(p.context for q in self.questions for p in q.parts):
            raise ValueError("مسائل السياق لأوراق العمل وحدها")
        return self


COURSE_MAX = 48  # حد معرّف المقرر؛ الفارغ هو المقرر الحالي


class ExamQuery(Schema):
    blueprint: str
    seed: Seed | None = None
    form: Form = "A"


class WorksheetQuery(Schema):
    lesson: str
    count: Annotated[int, Field(ge=1, le=20)] = 8
    seed: Seed | None = None
    level: Literal["K", "A", "R"] | None = None
    form: Form = "A"
    purpose: Literal["", "remedial", "enrichment"] = ""
    course: str = Field("", max_length=COURSE_MAX)
    spotting: bool = False  # أضف مسألة «اكتشف الخطأ»
    contexts: bool = False  # مسائل بسياق من قوالبها المعتمدة (M8.3)


class QuizQuery(Schema):
    lessons: str = Field(min_length=3, max_length=LESSON_CODE_MAX)  # «1.1» أو «1.1,1.2»
    seed: Seed | None = None
    form: Form = "A"
    course: str = Field("", max_length=COURSE_MAX)


class BundleEntryOut(Schema):
    lesson: str
    title: str
    count: int
    levels: dict[str, int]


class BundleQuery(Schema):
    blueprint: str


class BundleItemQuery(Schema):
    blueprint: str
    lesson: str
    seed: Seed


class PrintProfileOut(Schema):
    school: str
    school_locked: bool = False  # اسم المدرسة من سجلها (M10) فالحقل للقراءة وحدها
    teacher_name: str
    subject: str
    grade: str
    exam_minutes: int
    exam_instructions: str
    worksheet_instructions: str


class PrintProfileIn(Schema):
    school: str = Field("", max_length=160)
    teacher_name: str = Field("", max_length=120)
    subject: str = Field(min_length=1, max_length=80)
    grade: str = Field("", max_length=120)
    exam_minutes: int = Field(ge=10, le=300)
    exam_instructions: str = Field("", max_length=500)
    worksheet_instructions: str = Field("", max_length=500)


class PresentPartIn(Schema):
    """جزء باقٍ في الاختبار عند استبدال غيره: درسه واسم صيغته، وهما فكرته."""

    lesson: str = Field(max_length=10)
    variant: str = Field(max_length=120)


class ReplacePartIn(Schema):
    """طلب بديل لجزء: الخانة كما حُفظت مع الجزء، وبصمات ما في الورقة حتى لا يتكرر.

    present أجزاء الاختبار الباقية: البديل لا يأخذ فكرة جزء منها ما وُجد غيرها. ورقة العمل لا ترسلها.
    """

    lesson: str = Field(max_length=10)
    label: str = Field("", max_length=1)
    marks: int = Field(0, ge=0, le=20)
    slot: SlotOut
    exclude: list[Annotated[str, Field(max_length=12)]] = Field([], max_length=200)
    present: list[PresentPartIn] = Field([], max_length=200)
    seed: Seed | None = None
    course: str = Field("", max_length=COURSE_MAX)
    spotting: bool = False  # الجزء المستبدَل «اكتشف الخطأ»
    contexts: bool = False  # ورقة العمل بسياق: البديل بسياق قالبه المعتمد كأجزائها


class ReplacedPartOut(PartOut):
    seed: int  # بذرة الاستبدال، تُدوَّن في الوصفة ليُعاد البناء


class ReplacementIn(Schema):
    question: int = Field(ge=1, le=60)
    label: str = Field("", max_length=1)
    seed: Seed
    fingerprint: str = Field(max_length=12)


class RecipeIn(Schema):
    """كيف وُلّدت الورقة: المعاملات ثم الاستبدالات بترتيبها. هوية الورقة المحفوظة."""

    kind: Kind
    form: Form = "A"
    blueprint: str = Field("", max_length=80)
    lesson_code: str = Field("", max_length=LESSON_CODE_MAX)
    count: int = Field(0, ge=0, le=20)
    level: Literal["K", "A", "R", ""] = ""
    purpose: Literal["", "remedial", "enrichment"] = ""
    seed: Seed
    replacements: list[ReplacementIn] = Field([], max_length=60)
    # فارغ = المقرر الحالي؛ لا يدخل الوصفة إلا إن مُلئ فلا تتغير بصمات الأوراق المحفوظة قبل المقررات
    course: str = Field("", max_length=COURSE_MAX)
    spotting: bool = False  # كالمقرر: لا يدخل الوصفة إلا إن اختير
    contexts: bool = False  # كذلك (M8.3)


class SavePaperIn(Schema):
    title: str = Field("", max_length=200)
    paper: PaperOut
    recipe: RecipeIn


class SavedPatchIn(Schema):
    title: str | None = Field(None, max_length=200)
    paper: PaperOut | None = None
    recipe: RecipeIn | None = None


class SavedSummaryOut(Schema):
    id: int
    title: str
    course: str  # معرّف مقرر الورقة؛ فارغ لورقة لم تُربط بعد
    kind: str
    blueprint: str
    lesson_code: str
    seed: int
    total_marks: int
    question_count: int
    replacement_count: int
    generator_version: str
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def resolve_course(obj: SavedPaper) -> str:
        return obj.course.slug if obj.course_id else ""


class SavedPaperOut(SavedSummaryOut):
    paper: PaperOut = Field(alias="snapshot")
    recipe: RecipeIn


EXHAUSTED = "تعذر توليد مسائل مختلفة بهذا العدد. غيّر رقم النموذج أو قلّل العدد."
REPLACE_EXHAUSTED = "تعذر إيجاد مسألة مختلفة لهذه الخانة. جرّب مرة أخرى."
NO_SPOTTING = "لا توجد مسألة «اكتشف الخطأ» لهذا الدرس بعد."
SAVED_LIMIT = f"بلغت الحد الأقصى ({services.MAX_SAVED_PER_USER} ورقة). احذف بعض الأوراق القديمة."
SAVED_CONFLICT = "هذا التعديل يجعل الورقة نسخة من ورقة محفوظة أخرى."
SAVED_COURSE = "مقرر الورقة غير موجود."
KIND_MISMATCH = "نوع الورقة في الوصفة لا يطابق اللقطة."


@router.get("/courses", response=list[CourseOut])
def courses(request: HttpRequest):
    """المقررات المحمَّلة: ما تبني عليه الواجهة اختيار الكتاب، و`has_generators` يميّز ما له مولّدات أوراق."""
    return [
        {
            "slug": row.slug,
            "title": row.title,
            "grade": row.grade,
            "track": row.track,
            "semester": row.semester,
            "academic_year": row.academic_year,
            "edition": row.edition,
            "language": row.language,
            "is_current": row.is_current,
            "lesson_count": row.lesson_count,
            "has_generators": bool(available_lessons(row.slug)),
            "has_term_plan": row.has_term_plan,
        }
        for row in selectors.courses()
    ]


@router.get("/lessons", response=list[LessonOut])
def lessons(request: HttpRequest, course: str = ""):
    try:
        course_row = selectors.course_by_slug(course)
    except selectors.UnknownCourseError as error:
        raise HttpError(404, "المقرر غير موجود") from error
    ready = available_lessons(course_row.slug)
    spotting = services.lessons_offering_error_spotting(course_row.slug)
    contexts = lessons_with_contexts(course_row.slug)
    return [
        {
            "code": row.code,
            "title": row.title,
            "unit": row.unit,
            "examinable": row.examinable,
            "has_generator": row.code in ready,
            "levels": lesson_levels(row.code, course=course_row.slug) if row.code in ready else [],
            "has_error_spotting": row.code in spotting,
            "has_contexts": row.code in contexts and row.code in ready,
        }
        for row in selectors.lessons(course_row)
    ]


@router.get("/blueprints", response=list[BlueprintOut])
def blueprints(request: HttpRequest):
    return services.ready_blueprints()


@router.get("/papers/exam", response=PaperOut)
def exam(request: HttpRequest, query: Query[ExamQuery]):
    try:
        return services.build_exam(query.blueprint, query.seed, query.form)
    except services.UnknownBlueprintError as error:
        raise HttpError(404, "جدول المواصفات غير موجود") from error
    except services.BlueprintShortError as error:
        raise HttpError(
            409, f"جدول المواصفات فيه خانات أكثر من صيغ درسها: {error}. يُعرض بعد إضافة صيغة للدرس."
        ) from error
    except services.BlueprintNotReadyError as error:
        raise HttpError(409, "جدول المواصفات لم تكتمل مولّدات دروسه بعد") from error
    except ExhaustedError as error:
        raise HttpError(409, EXHAUSTED) from error


@router.get("/papers/worksheet", response=PaperOut)
def worksheet(request: HttpRequest, query: Query[WorksheetQuery]):
    try:
        return services.build_worksheet(
            query.lesson,
            query.count,
            query.seed,
            query.level,
            query.form,
            query.purpose,
            query.course,
            query.spotting,
            query.contexts,
        )
    except services.NoErrorSpottingError as error:
        raise HttpError(404, NO_SPOTTING) from error
    except services.UnknownLessonError as error:
        raise HttpError(404, "الدرس غير متاح بهذا المستوى") from error
    except ExhaustedError as error:
        raise HttpError(409, EXHAUSTED) from error


@router.get("/papers/quiz", response=PaperOut)
def quiz(request: HttpRequest, query: Query[QuizQuery]):
    codes = [code.strip() for code in query.lessons.split(",") if code.strip()]
    if not 1 <= len(codes) <= services.QUIZ_MAX_LESSONS:
        raise HttpError(422, "الاختبار القصير لدرس واحد أو درسين.")
    try:
        return services.build_quiz(codes, query.seed, query.form, query.course)
    except services.UnknownLessonError as error:
        raise HttpError(404, "درس غير متاح") from error
    except ExhaustedError as error:
        raise HttpError(409, EXHAUSTED) from error


@router.get("/papers/bundle-plan", response=list[BundleEntryOut])
def bundle_plan(request: HttpRequest, query: Query[BundleQuery]):
    """خطة حزمة كل أوراق العمل من جدول المواصفات؛ الواجهة تطلب أوراقها بالتوازي من bundle-item."""
    try:
        return services.bundle_plan(query.blueprint)
    except services.UnknownBlueprintError as error:
        raise HttpError(404, "جدول المواصفات غير موجود") from error


@router.get("/papers/bundle-item", response=PaperOut)
def bundle_item(request: HttpRequest, query: Query[BundleItemQuery]):
    try:
        return services.build_bundle_item(query.blueprint, query.lesson, query.seed)
    except services.UnknownBlueprintError as error:
        raise HttpError(404, "جدول المواصفات غير موجود") from error
    except services.UnknownLessonError as error:
        raise HttpError(404, "الدرس ليس في الحزمة") from error
    except ExhaustedError as error:
        raise HttpError(409, EXHAUSTED) from error


@router.post("/papers/replace-part", response=ReplacedPartOut)
def replace_part(request: HttpRequest, payload: ReplacePartIn):
    slot = services.PartSlot(
        payload.label,
        payload.lesson,
        "",
        payload.slot.kind,
        payload.marks,
        payload.slot.level,
        payload.slot.needs_graph,
    )
    try:
        return services.replacement_part(
            payload.lesson,
            slot,
            set(payload.exclude),
            payload.seed,
            payload.course,
            payload.spotting,
            [(part.lesson, part.variant) for part in payload.present],
            payload.contexts,
        )
    except services.NoErrorSpottingError as error:
        raise HttpError(404, NO_SPOTTING) from error
    except services.UnknownLessonError as error:
        raise HttpError(404, "الدرس غير متاح") from error
    except ExhaustedError as error:
        raise HttpError(409, REPLACE_EXHAUSTED) from error


def _recipe_dict(recipe: RecipeIn) -> dict:
    data = recipe.dict()
    if not data["course"]:
        del data["course"]  # بصمة الوصفة (recipe_hash) تبقى كما كانت للأوراق بلا مقرر
    if not data["spotting"]:
        del data["spotting"]
    if not data["contexts"]:
        del data["contexts"]
    return data


@router.get("/saved", response=list[SavedSummaryOut])
def saved_list(request: HttpRequest):
    return list(paper_selectors.saved_papers(request.user))


@router.post("/saved", response={200: SavedPaperOut, 201: SavedPaperOut})
def saved_create(request: HttpRequest, payload: SavePaperIn):
    """201 عند الحفظ، و200 إن كانت الوصفة نفسها محفوظة من قبل (idempotent)."""
    if payload.paper.kind != payload.recipe.kind:
        raise HttpError(422, KIND_MISMATCH)
    try:
        row, created = services.save_paper(
            request.user, payload.title.strip(), payload.paper.dict(), _recipe_dict(payload.recipe)
        )
    except services.SavedLimitError as error:
        raise HttpError(409, SAVED_LIMIT) from error
    except services.SavedCourseError as error:
        raise HttpError(422, SAVED_COURSE) from error
    return Status(201 if created else 200, row)


@router.get("/saved/{int:pk}", response=SavedPaperOut)
def saved_detail(request: HttpRequest, pk: int):
    row = paper_selectors.saved_paper(request.user, pk)
    if row is None:
        raise HttpError(404, "الورقة غير موجودة")
    return row


@router.patch("/saved/{int:pk}", response=SavedPaperOut)
def saved_update(request: HttpRequest, pk: int, payload: SavedPatchIn):
    if (payload.paper is None) != (payload.recipe is None):
        raise HttpError(422, "اللقطة والوصفة تُحدَّثان معًا.")
    if payload.paper is not None and payload.recipe is not None and payload.paper.kind != payload.recipe.kind:
        raise HttpError(422, KIND_MISMATCH)
    try:
        row = services.update_saved_paper(
            request.user,
            pk,
            title=payload.title,
            snapshot=payload.paper.dict() if payload.paper is not None else None,
            recipe=_recipe_dict(payload.recipe) if payload.recipe is not None else None,
        )
    except services.SavedConflictError as error:
        raise HttpError(409, SAVED_CONFLICT) from error
    except services.SavedCourseError as error:
        raise HttpError(422, SAVED_COURSE) from error
    if row is None:
        raise HttpError(404, "الورقة غير موجودة")
    return row


@router.delete("/saved/{int:pk}", response={204: None})
def saved_delete(request: HttpRequest, pk: int):
    services.delete_saved_paper(request.user, pk)
    return Status(204, None)


def _profile_out(user, profile: dict) -> dict:
    return {**profile, "school_locked": paper_selectors.school_locked(user)}


@router.get("/print-profile", response=PrintProfileOut)
def get_print_profile(request: HttpRequest):
    return _profile_out(request.user, paper_selectors.print_profile(request.user))


@router.put("/print-profile", response=PrintProfileOut)
def put_print_profile(request: HttpRequest, payload: PrintProfileIn):
    cleaned = {
        key: value.strip() if isinstance(value, str) else value for key, value in payload.dict().items()
    }
    return _profile_out(request.user, services.save_print_profile(request.user, cleaned))


# ---------- PDF وWord خادميان ----------

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


MAX_FORMS = 2  # النموذج أ، وب إن طُلب
MAX_BUNDLE_PAPERS = 40  # حزمة كل أوراق العمل: ورقة لكل درس
# حقول الحمولة التي يقرؤها `answer_sheets.plan`؛ `keys` في `PrintPayload` وحده
SHEET_FIELDS = {"papers", "keys", "bubble", "bundle", "template", "key_only", "show_key"}


class BundleIn(Schema):
    """فهرس الحزمة ورقمها كما وُلّدا؛ وجوده يجعل الملف حزمة بغلاف وفهرس لا نماذج ورقة واحدة."""

    plan: list[BundleEntryOut] = Field(min_length=1, max_length=MAX_BUNDLE_PAPERS)
    seed: Seed


class PdfIn(Schema):
    """ما يُطبع كما هو على الشاشة: النماذج (أ، وب إن وُجد) أو أوراق الحزمة، وترويسة المعلم وحقول هذه الطباعة."""

    papers: list[PaperOut] = Field(min_length=1, max_length=MAX_BUNDLE_PAPERS)
    profile: PrintProfileIn
    date: str = Field("", max_length=20)
    section: str = Field("", max_length=40)
    show_key: bool = False
    bubble: bool = False
    bundle: BundleIn | None = None
    # قالب Word: «awraq» إخراج الهوية، و«school» قالب المدرسة للاختبار وورقة العمل والحزمة؛ لا أثر له في PDF
    template: Literal["awraq", "school"] = "awraq"
    # مفتاح الحل وحده في ملف Word مستقل بترويسة قالب المدرسة؛ ملف الأسئلة بقالب المدرسة لا يحمل المفتاح
    key_only: bool = False

    @model_validator(mode="after")
    def forms_or_bundle(self):
        if len(self.papers) > self.max_papers():
            raise ValueError("أكثر من نموذجين دون حزمة")
        if self.key_only and self.template != "school":
            raise ValueError("المفتاح المستقل لقالب المدرسة وحده")
        if self.bubble:
            # شبكة التظليل ثابتة المواضع بسعتها (M7.2 ب): الزائد والرقم أو الخيار خارج حدودها رفض صريح هنا (422) لا قصّ
            # ولا خطأ عند الرسم، لكل ورقة يرسم لها الملف إطارًا بقرار `answer_sheets.plan` الذي يتبعه باني Word
            for paper in answer_sheets.sheet_papers(self.model_dump(include=SHEET_FIELDS)):
                rows = answer_sheets.rows(paper)
                answer_grid.check_rows([n for n, _ in rows], [a for _, a in rows])
        return self

    def max_papers(self) -> int:
        return MAX_FORMS if self.bundle is None else MAX_BUNDLE_PAPERS


class PackageEntryOut(Schema):
    source: Literal["book", "generated", "item"]
    example: int | None = None
    number: int | None = None
    page: int | None = None
    dok: int | None = None
    stem: str = ""
    graph: GraphOut | None = None
    answer_graph: GraphOut | None = None  # للمفتاح وحده؛ اللقطات المحفوظة قبله بلا رسم
    options: list[str] = []
    option_graphs: list[GraphOut] = []  # «اختر الرسم الصحيح»؛ اللقطات المحفوظة قبله بلا رسوم
    answer: str = ""
    answer_index: int = -1
    steps: list[str] = []


QrRow = Annotated[str, Field(pattern=r"^[01]{21,177}$")]


class SheetCodeOut(Schema):
    """رمز ورقة طالب الموقَّع (M7.1) ومصفوفة QR من الخادم (segno)، صف لكل سطر وحدات و«1» للداكنة. لا يرسله العميل:
    يبنيه الخادم في حمولة الطباعة وحدها."""

    code: str = Field(pattern=f"^{sheet_code.CODE_PATTERN.pattern}$")
    qr: list[QrRow] = Field(max_length=177)


class SheetCardOut(SheetCodeOut):
    """بطاقة طالب (بطاقات الخروج بالأسماء): اسمه ورمز ورقته."""

    student: str = Field(max_length=120)


class PackageSheetOut(Schema):
    kind: str
    title: str
    per_page: int
    objectives: list[tuple[int, str]]
    example_pages: dict[int, int] = {}
    entries: list[PackageEntryOut]
    # بطاقة لكل طالب في شعبة المعلم (بطاقات الخروج بالأسماء)؛ الفارغة نسخ بلا أسماء كما كانت
    cards: list[SheetCardOut] = Field([], max_length=MAX_BUNDLE_PAPERS)


class PackagePrintOut(Schema):
    lesson: str
    lesson_title: str
    grade: str
    k: int
    sheets: list[PackageSheetOut]
    part: Literal["all", "sheets", "key"] = "all"  # أوراق بلا مفتاح، أو المفتاح وحده


class GuardianLessonOut(Schema):
    code: str = Field(max_length=20)
    title: str = Field("", max_length=200)
    level: Literal["mastered", "developing", "not_yet", "unmeasured"]  # unmeasured: دون MIN_ANSWERS إجابات
    label: str = Field(max_length=40)
    error: str = Field("", max_length=200)  # عبارة الخطأ الأشيع، فارغة بلا خطأ


class GuardianPrintReport(Schema):
    student: str = Field(max_length=120)
    enrollment_no: str = Field(max_length=40)
    lessons: list[GuardianLessonOut]
    paper: PaperOut | None = None  # ورقة التدريب الخمسية بمفتاحها، أو لا ورقة
    blank_after: bool = False  # صفحة فارغة عمدًا بعده فيبدأ التالي ورقة جديدة على الوجهين


class GuardianPrintOut(Schema):
    """ملف تقارير الأسبوع لأولياء الأمور (`planning.weekly_report.payload`): بلا أوراق `papers`."""

    grade: str = Field("", max_length=60)
    week_start: date
    week_end: date
    section: str = Field("", max_length=40)
    reports: list[GuardianPrintReport] = Field(min_length=1, max_length=MAX_BUNDLE_PAPERS)


class PrintPayload(PdfIn):
    """ما تقرؤه صفحة الطباعة: `PdfIn` ومعه أسماء حزمة الشعبة العلاجية التي يبنيها الخادم وحده. مسارا `/pdf` و`/docx`
    يقبلان `PdfIn`، فلا يرسل العميل أسماء ولا يتجاوز بها حد النماذج."""

    # اسم صاحب كل ورقة بترتيب `papers` (في ترويسة ورقته ومفتاحها)؛ فارغة لغير الحزمة العلاجية
    students: list[Annotated[str, Field(max_length=120)]] = Field([], max_length=MAX_BUNDLE_PAPERS)
    # رمز ورقة كل طالب بترتيب `papers` (M7.1 ب، على ورقته لا مفتاحها)؛ فارغة لما لا رمز له
    codes: list[SheetCodeOut] = Field([], max_length=MAX_BUNDLE_PAPERS)
    # مفتاح كل نموذج استُعمل مرة بعد نسخ الطلاب من ورقة محفوظة (M7.1 ب2) بلا اسم؛ فارغة لغيرها
    keys: list[PaperOut] = Field([], max_length=MAX_FORMS)
    # نسخ الطلاب من ورقة محفوظة (`planning.student_copies`): نموذج كل نسخة في ترويستها مع الاسم، وكل نسخة تبدأ ورقة
    # جديدة على الوجهين (صفحة فارغة عمدًا بعد كل نسخة يطلبها `blank_after` بترتيب `papers`، و`ODD_PAGE` في Word)
    copies: bool = False
    blank_after: list[bool] = Field([], max_length=MAX_BUNDLE_PAPERS)
    # باقة الحصة (يبنيها الخادم من لقطاتها المحفوظة): بلا أوراق `papers`
    papers: list[PaperOut] = Field([], max_length=MAX_BUNDLE_PAPERS)
    package: PackagePrintOut | None = None
    # تقارير الأسبوع لأولياء الأمور (يبنيها الخادم لشعبة المعلم): بلا أوراق `papers`
    guardian: GuardianPrintOut | None = None

    def max_papers(self) -> int:
        if self.codes and len(self.codes) != len(self.students):
            raise ValueError("الرموز لأوراق الطلاب بأسمائهم وحدها")
        if (self.keys or self.copies) and not self.students:
            raise ValueError("مفاتيح النماذج لنسخ الطلاب وحدها")
        if self.blank_after and (not self.copies or len(self.blank_after) != len(self.papers)):
            raise ValueError("صفحات الفراغ لنسخ الطلاب وحدها بعدد أوراقها")
        if not self.students:
            return super().max_papers()
        if len(self.students) != len(self.papers):
            raise ValueError("عدد الأسماء لا يطابق عدد الأوراق")
        return MAX_BUNDLE_PAPERS


class PdfJobOut(Schema):
    id: str
    status: Literal["queued", "running", "done", "error"]
    error: str = ""
    filename: str = ""
    pages: int = 0  # صفحات PDF الجاهز لتقليب المعاينة؛ 0 غير معروف أو ملف Word


JobId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


@router.post("/pdf", response={202: PdfJobOut})
def pdf_create(request: HttpRequest, payload: PdfIn):
    return _create_document(request, payload, "pdf")


@router.post("/docx", response={202: PdfJobOut})
def docx_create(request: HttpRequest, payload: PdfIn):
    """Word بتخطيط الورقة نفسها؛ الحالة والملف عبر مسارات /pdf/{id} ذاتها."""
    return _create_document(request, payload, "docx")


def _create_document(request: HttpRequest, payload: PdfIn, fmt: str):
    try:
        title = services.BUNDLE_TITLE if payload.bundle else payload.papers[0].title
        if payload.key_only:
            title = f"مفتاح الحل – {title}"
        data = payload.dict()
        if payload.bundle:
            # عنوان الغلاف من الخادم لا من العميل: صفحة الطباعة وWord يقرآنه من أوراق الحمولة
            stamped = services.bundle_title_of(payload.papers[0].blueprint)
            for paper in data["papers"]:
                paper["bundle_title"] = stamped
        data["profile"] = paper_selectors.with_school(request.user, data["profile"])
        meta = pdf.create_job(request.user.pk, data, title, fmt)
    except pdf.UnavailableError as error:
        raise HttpError(503, str(error)) from error
    except pdf.BusyError as error:
        raise HttpError(429, str(error)) from error
    record_audit(
        action=f"{fmt}.create", actor=request.user, target=meta["id"], request_id=request_id_of(request)
    )
    return Status(202, meta)


@router.get("/pdf/print/{token}", response=PrintPayload, auth=None)
def pdf_print_payload(request: HttpRequest, token: str):
    """حمولة صفحة الطباعة للمتصفح الخادمي: الرمز الموقّع قصير العمر هو الإذن، بلا جلسة."""
    data = pdf.payload_for_token(token)
    if data is None:
        raise HttpError(404, "صفحة الطباعة غير متاحة")
    return data


@router.get("/pdf/{job_id}", response=PdfJobOut)
def pdf_status(request: HttpRequest, job_id: JobId):
    meta = pdf.job_status(request.user.pk, job_id)
    if meta is None:
        raise HttpError(404, "المهمة غير موجودة أو انتهت مهلتها")
    return meta


# ملف PDF المعروض داخل تبويب «صفحات PDF»: يُضمَّن من الأصل نفسه وحده. الوسيطان (XFrameOptions وSecurityHeaders)
# لا يستبدلان ترويسة وضعها العرض، فكل ما عدا هذا الرد يبقى DENY و‎frame-ancestors 'none'‎.
INLINE_PDF_CSP = "frame-ancestors 'self'"


@router.get("/pdf/{job_id}/file")
def pdf_file(request: HttpRequest, job_id: JobId, inline: bool = False):
    """inline: عرض ملف PDF في عارض المتصفح داخل الصفحة بدل تنزيله. Word يُنزَّل دائمًا."""
    found = pdf.job_file(request.user.pk, job_id)
    if found is None:
        raise HttpError(404, "الملف غير جاهز أو انتهت مهلته")
    data, filename = found
    if filename.endswith(".docx"):
        return FileResponse(io.BytesIO(data), as_attachment=True, filename=filename, content_type=DOCX_TYPE)
    response = FileResponse(
        io.BytesIO(data), as_attachment=not inline, filename=filename, content_type="application/pdf"
    )
    if inline:
        response["X-Frame-Options"] = "SAMEORIGIN"
        response["Content-Security-Policy"] = INLINE_PDF_CSP
    return response
