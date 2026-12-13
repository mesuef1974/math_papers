"""تحضير حصة الدرس: اشتقاق حتمي من الفهرس المشتق والخطة الفصلية ومكتبة الاستراتيجيات، بلا Django ولا نص دليل.

`allocate` يوزّع أمثلة الدرس الأساسية على حصصه، و`build_prep` يبني تحضير حصة واحدة (`PeriodPrep`): أمثلتها وأهدافها
وتدريباتها وتقويمها وربطها بما قبلها ومراحلها الست بأزمنتها. كل حقل نصي فيه رمز أو فئة مغلقة أو معرّف من مكتبتنا؛ نصوص
الأهداف من ملف الوحدة المؤلَّف (`prep/unit-<n>.json`، `knowledge.domain.unit_prep`) بمصدر «مؤلَّف»، وغيابها حالة «معلَّق»
لا فشل (`prep_checks`). التصميم والمعايير: `docs/lesson_prep_plan.md`.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import MISSING, Field, dataclass, field, fields, is_dataclass

from apps.knowledge.domain.course_index import LessonIndex
from apps.knowledge.domain.exercise_pages import page_map
from apps.knowledge.domain.unit_prep import AuthoredObjective
from apps.papers.domain.book_source import book_ref

from .calendar_engine import PlanningError
from .strategies import LessonProfile, Strategy, distribute, score

# ---- الإعداد: أرقام التصميم في مكان واحد (تُراجع بعد أول تجربة في الصف؛ الزمن والمراحل والسقف قرار المالك) ----
PERIOD_MINUTES = 45
MAX_OBJECTIVES = 2  # هدفان للحصة على الأكثر (قرار المالك 2026-11-30)
# الحصة الأخيرة تحمل هدفًا واحدًا مع تدريبات الدرس كله حين تمتلئ حصص الشرح قبلها (درس بخمسة أمثلة في ثلاث حصص: 2 و2 و1)
LAST_PERIOD_OBJECTIVES = 1
CLASSWORK_PER_EXAMPLE = 2
DIFFERENTIATION_SIZE = 3
BASIC_MAX_DOK = 2  # بلا دليل مهام: مسار الأساسي من أمثلة بهذا العمق فأقل (`derived_paths`)

# المراحل الست للإفلات التدريجي: (المرحلة، الزمن الافتراضي، الحد الأدنى، الحد الأعلى، أطوار المكتبة التي تُختار منها)
STAGES: tuple[tuple[str, int, int, int, tuple[str, ...]], ...] = (
    ("warmup", 5, 3, 7, ("opening",)),
    ("objectives", 2, 2, 2, ()),  # دقيقتان ثابتتان (قرار المالك 2026-11-29)
    ("direct", 12, 8, 16, ("explain",)),
    ("guided", 10, 6, 14, ("explore",)),
    ("independent", 11, 5, 15, ("practice",)),
    ("closing", 5, 3, 7, ("close",)),
)
STAGE_NAMES = tuple(s[0] for s in STAGES)
STAGE_BOUNDS = {s[0]: (s[2], s[3]) for s in STAGES}
# مرحلة اختبار الدرس في الحصة الأخيرة (قرار المالك 2026-12-12): الممارسة المستقلة لا الغلق، فزمنه دقيقتان لكل سؤال (6 إلى 12
# دقيقة في المقررات المخططة) لا يسعه غلق بخمس دقائق معه التقييم الذاتي والواجب. المصدر الواحد للعرض وسير الحصة والحزمة
QUIZ_STAGE = "independent"
# عمق أعلى: تعليم مباشر وممارسة موجهة أطول على حساب المستقلة، والمجموع ثابت
DEPTH_SHIFT = {1: 0, 2: 0, 3: 1, 4: 2}

# استراتيجية التهيئة واحدة: سؤالا بداية محددان بإجابتيهما (قرار المالك 2026-11-28)
WARMUP_STRATEGY = "opening-warmup-question"
# غلق الحصة: «بطاقة الخروج» للحصة التي لها بطاقة خروج وحدها، وغيرها لا يختارها الاشتقاق (قرار المالك 2026-12-13)
EXIT_STRATEGY = "close-exit-ticket"
# «ابحث عن الخطأ» لا يختارها الاشتقاق في الحصة الأولى من الدرس ولا في مقرر بلا صيغة «اكتشف الخطأ» (قرار المالك 2026-12-13)
FIND_ERROR_STRATEGY = "practice-find-the-error"

# أفعال الأهداف بعمق DOK (بصياغتنا)، والمرفوضة لأنها لا تُقاس
VERBS_BY_DOK: dict[int, tuple[str, ...]] = {
    1: ("يحسب", "يحدد", "يسمّي", "يقرأ", "يكتب"),
    2: ("يحل", "يمثّل", "يقارن", "يصنّف", "يفسّر"),
    3: ("يحلل", "يبرر", "يستنتج", "ينمذج", "يقيّم"),
    4: ("يصمّم", "يبرهن", "ينشئ", "يقيّم"),
}
REJECTED_VERBS = frozenset({"يفهم", "يعرف", "يدرك", "يتعرّف", "يتعرف"})

# مصادر الحقول المشتقة
SOURCES = frozenset({"plan", "index", "library", "generator", "authored", "teacher"})

# أمثلة مفاهيمية (اشتقاق قانون): لها هدف ومقطع، ولا تدريب لها ولا سؤال خروج (قرار المالك 2026-11-19)
CONCEPTUAL_EXAMPLES: dict[str, dict[str, frozenset[int]]] = {"g10-s1": {"2.6": frozenset({1})}}

# أمثلة خلا قسم «تمارين» الكتاب من تمارينها (أعاد الوكلاء النظر فيها): تمايزها وواجبها مسائل مولّدة من صيغها في باقة
# الحصة (قرار المالك 2026-12-07). ثابت معلن لا يُستنتج من غياب صفوف practice (رفض المالك الاشتقاق 2026-12-06)
GENERATED_PRACTICE: dict[str, dict[str, frozenset[int]]] = {
    "g12-sci-s2": {"4.3": frozenset({5}), "5.5": frozenset({5}), "7.2": frozenset({3})}
}
# السطر الواحد الذي يحيل إليها في الشريحة والتحضير وسير الحصة (`generated_text`)
GENERATED_TIERS_TEXT = "مسائل مولّدة على {refs}: ورقة المسار في باقة الحصة"
GENERATED_HOMEWORK_TEXT = "مسألة مولّدة على {refs}: ورقة الواجب في باقة الحصة"

RECALL_KINDS = frozenset({"previous_lesson", "previous_period", "exit_review", "prior_knowledge"})

# حقل أُضيف إلى التحضير بعد أن حُفظت بصمات (`prep_digest`): يُعلَّم بهذا فيخرج من البصمة ما دام بقيمته الافتراضية
DIGEST_OMITS_DEFAULT: Mapping[str, bool] = {"digest_omits_default": True}


class PrepError(PlanningError):
    """لا تحضير ممكن بهذه المدخلات."""


@dataclass(frozen=True)
class TeacherEdit:
    """تعديل المعلم لحصة واحدة كما يدخل الاشتقاق: `allocation` صادقة حين يخالف توزيعه توزيع `allocate` (للمصدر وحده؛
    التوزيع نفسه في `groups`)، و`strategies` المرحلة → معرّف استراتيجية، و`removed` تمارين لا تدخل أي تدريب في الحصة."""

    allocation: bool = False
    strategies: Mapping[str, str] = field(default_factory=dict)
    removed: frozenset[int] = frozenset()


@dataclass(frozen=True)
class PrepExample:
    n: int
    page: int | None
    representations: tuple[str, ...]
    rows: tuple[tuple[int, tuple[int, ...]], ...]  # صفوف التحليل: (العمق، التمارين)
    weight: int
    conceptual: bool = False
    extension: bool = False  # مثال إثرائي أُدرج امتدادًا معلَّمًا
    # عدد شرائح مقاطع المثال: الأصل وتتماته، والتتمة القصيرة المضمومة إلى ما قبلها لا تُعدّ؛ None: لم تُعرف الأصول بعد
    continuations: int | None = None
    has_generator: bool = False
    # صفوف تمارين قسم «تمارين» للمثال (`kind: practice`): للتمايز والواجب في درس بلا دليل مهام، لا للتدريب الصفي ولا للوزن
    practice: tuple[tuple[int, tuple[int, ...]], ...] = field(default=(), metadata=DIGEST_OMITS_DEFAULT)

    @property
    def all_rows(self) -> tuple[tuple[int, tuple[int, ...]], ...]:
        """صفوف المثال كلها: `rows` (try) ثم `practice`. التدريب الصفي وبطاقة الخروج من `rows` وحدها."""
        return (*self.rows, *self.practice)

    @property
    def max_dok(self) -> int:
        return max((d for d, _ in self.all_rows), default=0)

    def dok_of(self, exercise: int) -> int | None:
        return next((d for d, ex in self.all_rows if exercise in ex), None)


@dataclass(frozen=True)
class Objective:
    """هدف إجرائي لمثال بصيغة ABCD. الأجزاء الأربعة None حتى يصل ملف الوحدة المعتمد (معلَّق)."""

    example: int
    dok: int
    verb: str
    audience: str | None = None
    behavior: str | None = None
    condition: str | None = None
    criterion: str | None = None
    source: str = "index"

    @property
    def parts(self) -> tuple[str | None, ...]:
        return (self.audience, self.behavior, self.condition, self.criterion)


@dataclass(frozen=True)
class Classwork:
    example: int
    dok: int
    exercises: tuple[int, ...]


@dataclass(frozen=True)
class ExitTicket:
    example: int
    dok: int


@dataclass(frozen=True)
class Recall:
    kind: str
    lesson: str | None = None
    k: int | None = None


@dataclass(frozen=True)
class Stage:
    name: str
    minutes: int
    strategy: str | None  # معرّف من المكتبة
    bounds: tuple[int, int]  # تقاطع حدّي المرحلة وحدّي استراتيجيتها


@dataclass(frozen=True)
class PeriodPrep:
    course: str
    lesson: str
    unit: int
    k: int
    n: int
    minutes: int
    kind: str
    examples: tuple[
        PrepExample, ...
    ]  # أمثلة الحصة الجديدة (في الأخيرة: فارغة، أو مثال واحد حين تمتلئ ما قبلها)
    review: tuple[PrepExample, ...]  # أمثلة الدرس كلها للحصة الأخيرة: التمايز والتقويم عليها
    objectives: tuple[Objective, ...]
    standards: tuple[str, ...]
    practices: tuple[str, ...]
    classwork: tuple[Classwork, ...]
    basic: tuple[int, ...]
    advanced: tuple[int, ...]
    homework: tuple[int, ...]
    formative: tuple[int, ...]  # أمثلة يقيس التقييم البنائي مهاراتها (لها مولّد)
    exit_ticket: ExitTicket | None
    quiz: tuple[int, ...]  # أعماق اختبار الدرس في الحصة الأخيرة
    recall: Recall
    stages: tuple[Stage, ...]
    task_guide: tuple[frozenset[int], frozenset[int]] = (frozenset(), frozenset())
    unit_status: str | None = None  # حالة ملف الوحدة: None (لم يُولَّد) أو draft أو approved
    sources: Mapping[str, str] = field(default_factory=dict)
    # صفحة كل تمرين في الحصة (الصفي والمساران والواجب) في كتاب الطالب حين تُعرف؛ الفارغ خارج التجزئة
    exercise_pages: Mapping[int, int] = field(default_factory=dict, metadata=DIGEST_OMITS_DEFAULT)
    # دروس المقرر قبل هذا الدرس بترتيبها، مصدر سؤالي التهيئة؛ الفارغ خارج التجزئة
    earlier_lessons: tuple[str, ...] = field(default=(), metadata=DIGEST_OMITS_DEFAULT)
    # أمثلة الحصة السابقة المقيسة في هذا الدرس: مصدر سؤال التهيئة الأول؛ الفارغ خارج التجزئة
    previous_examples: tuple[int, ...] = field(default=(), metadata=DIGEST_OMITS_DEFAULT)
    # مصطلحات الدرس (العربية، الإنجليزية) للتحضير والعرض؛ الفارغ خارج التجزئة
    terms: tuple[tuple[str, str], ...] = field(default=(), metadata=DIGEST_OMITS_DEFAULT)
    # اسم الدرس من مقرره لغلاف العرض؛ الفارغ خارج التجزئة
    lesson_title: str = field(default="", metadata=DIGEST_OMITS_DEFAULT)
    # أمثلة الحصة المعلنة في `GENERATED_PRACTICE` (ولها صيغة): مسارا تمايزها وواجبها مسائل مولّدة في الباقة بجانب
    # `basic`/`advanced`/`homework` التي تبقى أرقام الكتاب؛ الفارغ خارج التجزئة
    generated_practice: tuple[int, ...] = field(default=(), metadata=DIGEST_OMITS_DEFAULT)
    # أمثلة الحصة التي بقيت بلا تمرين واجب من الكتاب (`homework_gaps`) ولها صيغة، غير المعلنة (قرار المالك 2026-12-08):
    # واجبها مسألة مولّدة بأدنى مستوى في ورقة الواجب بالباقة، وتمارينها للتمايز كما هي؛ الفارغ خارج التجزئة
    generated_homework: tuple[int, ...] = field(default=(), metadata=DIGEST_OMITS_DEFAULT)

    @property
    def pages(self) -> dict[int, int | None]:
        """رقم المثال → صفحته المطبوعة، لأمثلة الحصة (وأمثلة الدرس كلها في الأخيرة)."""
        return {e.n: e.page for e in (*self.examples, *self.review)}

    @property
    def practice_examples(self) -> tuple[PrepExample, ...]:
        """الأمثلة التي تُستمد منها تدريبات الحصة: أمثلتها، وفي الأخيرة أمثلة الدرس كلها (ومنها مثالها الجديد إن وُجد)."""
        return self.review or self.examples

    @property
    def is_last(self) -> bool:
        return self.k == self.n

    @property
    def has_homework(self) -> bool:
        """للحصة واجب: تمارين الكتاب أو مسألة مولّدة لمثال معلن أو لمثال بقي بلا تمرين واجب."""
        return bool(self.homework or self.generated_practice or self.generated_homework)

    @property
    def homework_generated(self) -> tuple[int, ...]:
        """أمثلة الحصة التي واجبها مسألة مولّدة في الباقة: المعلنة والتي بقيت بلا تمرين واجب، بترتيبها."""
        return tuple(sorted({*self.generated_practice, *self.generated_homework}))


def homework_gaps(examples: Sequence[PrepExample], homework: Collection[int]) -> tuple[int, ...]:
    """أمثلة لا تمرين واجب لها من صفوفها (T9 «بلا واجب»): المصدر الواحد للاشتقاق والمعيار."""
    given = set(homework)
    return tuple(e.n for e in examples if not given & {x for _, exercises in e.all_rows for x in exercises})


def generated_text(prep: PeriodPrep, *, homework: bool = False) -> str:
    """السطر الذي يحيل إلى المسائل المولّدة في الباقة (`GENERATED_TIERS_TEXT` لأمثلة الحصة المعلنة، أو
    `GENERATED_HOMEWORK_TEXT` لأمثلة واجبها مولّد)؛ "" بلا مثال منها في الحصة."""
    numbers = prep.homework_generated if homework else prep.generated_practice
    if not numbers:
        return ""
    refs = "، ".join(book_ref("المثال", n, prep.pages.get(n)) for n in numbers)
    return (GENERATED_HOMEWORK_TEXT if homework else GENERATED_TIERS_TEXT).format(refs=refs)


def prep_digest(prep: PeriodPrep) -> str:
    """تجزئة ثابتة لكل حقول التحضير (المجموعات مرتبة): تغيّر أي حقل يغيّرها فيُعلَّم عرضه قديمًا.

    الحقل المعلَّم بـ `DIGEST_OMITS_DEFAULT` خارج التجزئة ما دام بقيمته الافتراضية (في أي صنف من أصناف التحضير): دخول حقل
    جديد لا يغيّر البصمات المحفوظة قبله، فلا يُعلَّم عرض قديمًا بلا تغيّر في تحضيره."""

    def plain(value: object) -> object:
        if isinstance(value, (set, frozenset)):
            return sorted(value)
        raise TypeError(type(value).__name__)

    payload = _digest_payload(prep)
    data = json.dumps(payload, default=plain, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _digest_payload(value: object) -> object:
    """كـ `dataclasses.asdict` بلا الحقول المعلَّمة بـ `DIGEST_OMITS_DEFAULT` التي تساوي قيمتها الافتراضية."""
    if is_dataclass(value) and not isinstance(value, type):
        return {
            f.name: _digest_payload(getattr(value, f.name))
            for f in fields(value)
            if not (f.metadata.get("digest_omits_default") and getattr(value, f.name) == _default(f))
        }
    if isinstance(value, (list, tuple)):
        return [_digest_payload(v) for v in value]
    if isinstance(value, dict):
        return {k: _digest_payload(v) for k, v in value.items()}
    return value


def _default(spec: Field) -> object:
    return spec.default_factory() if spec.default_factory is not MISSING else spec.default


def parse_ranges(text: str) -> frozenset[int]:
    """«10-21, 23, 25–31» (شرطة أو شرطة طويلة، ومسافات حرة) → مجموعة الأرقام."""
    numbers: set[int] = set()
    for part in re.split(r"\s*[,،]\s*", text.strip()):
        if not part:
            continue
        bounds = re.split(r"\s*[-–]\s*", part)
        lo, hi = int(bounds[0]), int(bounds[-1])
        numbers.update(range(lo, hi + 1))
    return frozenset(numbers)


def example_weight(rows: Iterable[tuple[int, Sequence[int]]], continuations: int | None) -> int:
    """وزن المثال: مجموع أعماق صفوف تحليله وعدد تتماته (المقطع الأول ليس تتمة)."""
    return sum(d for d, _ in rows) + max((continuations or 0) - 1, 0)


def split_loads(weights: Sequence[int], slots: int) -> list[tuple[tuple[int, ...], list[int]]]:
    """كل تقسيم لأوزان الأمثلة بترتيبها على `slots` حصص شرح (من مثال إلى `MAX_OBJECTIVES` لكل حصة): (الأحجام، أحمال الحصص).
    مصدر واحد لبدائل التوزيع: يختار منها `allocate` ويقيس بها T11 أفضل موازنة ممكنة."""
    out = []
    for sizes in itertools.product(range(1, MAX_OBJECTIVES + 1), repeat=slots):
        if sum(sizes) != len(weights):
            continue
        loads, start = [], 0
        for size in sizes:
            loads.append(sum(weights[start : start + size]))
            start += size
        out.append((sizes, loads))
    return out


def allocate(weights: Sequence[tuple[int, int]], n: int) -> tuple[tuple[int, ...], ...]:
    """يوزّع الأمثلة (رقمها ووزنها، بترتيبها) على `n` حصص: كل حصة قبل الأخيرة من مثال إلى `MAX_OBJECTIVES` متتالية،
    والأخيرة بلا مثال؛ فإن زادت الأمثلة على سعة حصص الشرح بـ `LAST_PERIOD_OBJECTIVES` فأقل امتلأت حصص الشرح وحملت
    الأخيرة الزائد مع تدريبات الدرس كله (قرار المالك 2026-11-30).

    الاختيار: أصغر أثقل حصة، ثم أصغر فرق بين الأثقل والأخف، ثم أكبر الحصص أولًا؛ فالنتيجة حتمية.
    """
    slots = n - 1
    count = len(weights)
    if slots < 1:
        raise PrepError(f"درس بحصة واحدة لا يتسع لأمثلة وتقويم: {n}")
    capacity = MAX_OBJECTIVES * slots
    if not slots <= count <= capacity + LAST_PERIOD_OBJECTIVES:
        raise PrepError(
            f"{count} أمثلة لا تتوزع على {n} حصص: من مثال إلى {MAX_OBJECTIVES} لكل حصة شرح"
            f" و{LAST_PERIOD_OBJECTIVES} على الأكثر في الأخيرة"
        )
    if count > capacity:
        numbers = [x for x, _ in weights]
        full = tuple(tuple(numbers[i : i + MAX_OBJECTIVES]) for i in range(0, capacity, MAX_OBJECTIVES))
        return (*full, tuple(numbers[capacity:]))
    best: tuple[tuple[int, int, tuple[int, ...]], tuple[int, ...]] | None = None
    for sizes, loads in split_loads([w for _, w in weights], slots):
        key = (max(loads), max(loads) - min(loads), tuple(-s for s in sizes))
        if best is None or key < best[0]:
            best = (key, sizes)
    assert best is not None
    groups, start = [], 0
    for size in best[1]:
        groups.append(tuple(n for n, _ in weights[start : start + size]))
        start += size
    return (*groups, ())


def lesson_examples(
    lesson: LessonIndex,
    course: str,
    enrichment: Iterable[int] = (),
    generators: Iterable[int] = (),
    clips: Mapping[int, int] | None = None,
    slides: Mapping[int, int] | None = None,
) -> tuple[PrepExample, ...]:
    """أمثلة الدرس الأساسية (بلا الإثرائي) بصفوف تحليلها وأوزانها.

    `clips` عدد مقاطع كل مثال في الكتاب (الأصل وتتماته) ومنه الوزن، و`slides` عدد شرائحها بعد ضمّ التتمات القصيرة (بلا
    `slides` لكل مقطع شريحة): الضمّ يغيّر العرض لا حجم المثال، فلا يغيّر توزيع الأمثلة على الحصص."""
    skip, gens = set(enrichment), set(generators)
    conceptual = CONCEPTUAL_EXAMPLES.get(course, {}).get(lesson.lesson, frozenset())
    rows: dict[int, list[tuple[int, tuple[int, ...]]]] = {}
    extra: dict[int, list[tuple[int, tuple[int, ...]]]] = {}
    for row in lesson.analysis:
        target = extra if row.kind == "practice" else rows
        target.setdefault(row.example, []).append((row.dok, tuple(row.exercises)))
    out = []
    for e in lesson.examples:
        if e.n in skip:
            continue
        own = tuple(sorted(rows.get(e.n, ())))
        parts = None if clips is None else clips.get(e.n, 0)
        continuations = parts if parts is None or slides is None else slides.get(e.n, 0)
        out.append(
            PrepExample(
                n=e.n,
                page=e.page,
                representations=tuple(e.representations),
                rows=own,
                weight=example_weight(own, parts),
                conceptual=e.n in conceptual,
                continuations=continuations,
                has_generator=e.n in gens,
                practice=tuple(sorted(extra.get(e.n, ()))),
            )
        )
    return tuple(out)


def _classwork(
    examples: Sequence[PrepExample], removed: frozenset[int] = frozenset()
) -> tuple[Classwork, ...]:
    """تدريب صفي لكل مثال (غير مفاهيمي) من صف تحليله الأقل عمقًا بلا ما حذفه المعلم ولا ما أخذه مثال قبله، مرتبًا بالعمق فرقم المثال: التدرج من
    الأسهل. المثال الذي حُذفت تمارين صفه كلها بلا تدريب صفي، فيفشل T4 ولا يُحفظ التعديل."""
    out = []
    taken: set[int] = set()
    for e in examples:
        if e.conceptual or not e.rows:
            continue
        rows = [(d, [x for x in ex if x not in removed]) for d, ex in sorted(e.rows)]
        # أول صف فيه تمرين لم يأخذه مثال قبله؛ وإلا (كل تمارينه مأخوذة) صفه الأقل عمقًا كما هو
        fresh = next(((d, kept) for d, ex in rows if (kept := [x for x in ex if x not in taken])), None)
        dok, kept = fresh or rows[0]
        if kept:
            out.append(Classwork(e.n, dok, tuple(kept[:CLASSWORK_PER_EXAMPLE])))
            taken.update(kept[:CLASSWORK_PER_EXAMPLE])
    return tuple(sorted(out, key=lambda c: (c.dok, c.example)))


def _exercises_by_depth(
    examples: Sequence[PrepExample], practice_only: bool = False
) -> list[tuple[int, int]]:
    """(العمق، التمرين) لكل تمرين في صفوف أمثلة الحصة (أو صفوف `practice` وحدها)، مرتبة بالعمق فالرقم."""
    return sorted(
        {(d, x) for e in examples for d, ex in (e.practice if practice_only else e.all_rows) for x in ex}
    )


def derived_paths(
    lesson: Sequence[PrepExample], period: Sequence[PrepExample]
) -> tuple[frozenset[int], frozenset[int]]:
    """مسارا الأساسي والمتقدم في حصة درس بلا دليل مهام، من أعماق الأمثلة (قرار المالك 2026-11-20): الأساسي تمارين
    `practice` لأمثلة الحصة التي عمقها 1 أو 2، والمتقدم تمارين `practice` لأمثلتها التي بأعلى عمق في الدرس (بين أمثلته
    التي لها صفوف `practice`). الحصة التي لا مثال فيها بالشرط تأخذ أقرب أمثلتها إليه: الأدنى عمقًا للأساسي والأعلى للمتقدم،
    فلا تفرغ قائمة وللحصة تمارين."""
    own = [e for e in period if e.practice]
    top = max((e.max_dok for e in lesson if e.practice), default=0)
    lowest = min((e.max_dok for e in own), default=0)
    highest = max((e.max_dok for e in own), default=0)

    def numbers(chosen: Sequence[PrepExample], fallback: int) -> frozenset[int]:
        chosen = chosen or [e for e in own if e.max_dok == fallback]
        return frozenset(x for e in chosen for _, ex in e.practice for x in ex)

    return (
        numbers([e for e in own if e.max_dok <= BASIC_MAX_DOK], lowest),
        numbers([e for e in own if e.max_dok == top], highest),
    )


@dataclass(frozen=True)
class PracticeRules:
    """قواعد التمايز والواجب لحصة: مسارا الأساسي والمتقدم، ومن أي صفوف تُؤخذ التمارين."""

    paths: tuple[frozenset[int], frozenset[int]]
    practice_only: bool  # التمارين من صفوف `practice` وحدها


def practice_rules(
    lesson: LessonIndex, examples: Sequence[PrepExample], period: Sequence[PrepExample]
) -> PracticeRules:
    """مع دليل المهام: المساران منه، والتمارين من صفوف الأمثلة كلها. وبلا دليل: المساران مشتقان من أعماق أمثلة الدرس
    (`derived_paths`)، والتمارين من صفوف `practice` وحدها."""
    guide = lesson.task_guide
    if guide:
        basic_path = parse_ranges(guide.basic)
        return PracticeRules(paths=(basic_path, parse_ranges(guide.advanced)), practice_only=False)
    return PracticeRules(paths=derived_paths(examples, period), practice_only=True)


def _differentiation(
    pool: Sequence[tuple[int, int]], rules: PracticeRules
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """مسارا الأساسي والمتقدم من `pool` ((العمق، التمرين) بعد التدريب الصفي والواجب). المجمع الصغير يقصّرهما، ولا يتكرر
    تمرين بينهما إلا حين لا يبقى لمسارٍ غيرُ ما أخذه الآخر (فلا يفرغ)."""
    size = min(DIFFERENTIATION_SIZE, max(1, (len({x for _, x in pool}) + 2) // 3))
    basic_path, advanced_path = rules.paths
    basic = tuple(x for _, x in pool if x in basic_path)[:size]
    hardest = [x for _, x in sorted(pool, key=lambda p: (-p[0], p[1])) if x in advanced_path]
    advanced = tuple([x for x in hardest if x not in basic] or hardest)[:size]
    return basic, advanced


def _homework(
    examples: Sequence[PrepExample], pool: Sequence[tuple[int, int]], rules: PracticeRules
) -> tuple[int, ...]:
    """تمرين واحد لكل مثال (هدف) من تمارينه الباقية في `pool` (قرار المالك 2026-11-28)، يُحجز قبل التمايز: من مسار
    الأساسي أولًا ثم الأقل عمقًا، ولا يُؤخذ تمرين يُفرغ مسار الأساسي أو المتقدم. المثال الذي لا يبقى له تمرين بلا واجب (T9)."""
    left = list(dict.fromkeys(x for _, x in pool))
    chosen: list[int] = []
    for e in examples:
        rows = e.practice if rules.practice_only else e.all_rows
        own = {x for _, exercises in rows for x in exercises}
        for x in sorted((x for x in left if x in own), key=lambda x: x not in rules.paths[0]):
            rest = set(left) - {x}
            if all(rest & path for path in rules.paths if set(left) & path):
                chosen.append(x)
                left.remove(x)
                break
    return tuple(sorted(chosen))


def stage_options(library: Iterable[Strategy], name: str) -> tuple[Strategy, ...]:
    """الاستراتيجيات الصالحة لمرحلة: من أطوارها، بلا موارد، وحدّاها يتقاطعان مع حدّي المرحلة. مصدر واحد للاشتقاق وتعديل المعلم."""
    _, _, lo, hi, phases = next(s for s in STAGES if s[0] == name)
    return tuple(
        s
        for s in library
        if s.phase in phases
        and not s.needs
        and max(s.min, lo) <= min(s.max, hi)
        and (name != "warmup" or s.slug == WARMUP_STRATEGY)
    )


def lesson_blooms(lesson: LessonIndex) -> frozenset[str]:
    """مستويات بلوم لأهداف الدرس من الفهرس؛ غير المصنَّف لا يُحسب، فدرس بلا تصنيف بلا بلوم ولا تخمين."""
    return frozenset(b for b in lesson.objectives_bloom if b != "unclassified")


def _derivable(strategy: Strategy, k: int, exit_card: bool, error_spotting: bool) -> bool:
    """هل يختار الاشتقاق الاستراتيجية للحصة `k` (قرار المالك 2026-12-13)؟ «بطاقة الخروج» للحصة التي لها بطاقة خروج وحدها،
    و«ابحث عن الخطأ» لا في الحصة الأولى ولا في مقرر بلا صيغة «اكتشف الخطأ». اختيار المعلم لا يتقيد بهذا."""
    if strategy.phase == "close" and (strategy.slug == EXIT_STRATEGY) != exit_card:
        return False
    return strategy.slug != FIND_ERROR_STRATEGY or (k > 1 and error_spotting)


def _derived_strategy(
    fits: Sequence[Strategy],
    profile: LessonProfile,
    ideal: float,
    k: int,
    exit_card: bool,
    error_spotting: bool,
) -> Strategy:
    """أنسب استراتيجية للمرحلة بـ `strategies.score`، والمتعادلة في الدرجة تتناوب بين حصص الدرس بترتيب `k` (قرار المالك
    2026-12-13) لا حسمًا أبجديًا واحدًا لكل الحصص. «ابحث عن الخطأ» آخر المتعادلات، فالحصة الأولى التي لا تأخذها تبدأ الدورة
    بغيرها والثانية تبلغها. ما لا يجيزه `_derivable` لا يُختار إلا إن لم يبق غيره."""
    pool = [s for s in fits if _derivable(s, k, exit_card, error_spotting)] or list(fits)
    best = max(score(s, profile, ideal) for s in pool)
    ties = sorted(
        (s for s in pool if score(s, profile, ideal) == best),
        key=lambda s: (s.slug == FIND_ERROR_STRATEGY, s.slug),
    )
    return ties[(k - 1) % len(ties)]


def _stages(
    library: Sequence[Strategy],
    profile: LessonProfile,
    max_dok: int,
    minutes: int = PERIOD_MINUTES,
    chosen_by_teacher: Mapping[str, str] | None = None,
    *,
    k: int = 1,
    exit_card: bool = True,
    error_spotting: bool = False,
) -> tuple[Stage, ...]:
    """المراحل الست: لكل مرحلة أنسب استراتيجية بلا موارد لبلوم أهداف الدرس وعمق الحصة (`_derived_strategy`، أو ما اختاره
    المعلم منها)، ثم الدقائق ضمن حدّي المرحلة واستراتيجيتها ومجموعها الزمن. `k` ترتيب الحصة في الدرس، و`exit_card` أن لها
    بطاقة خروج، و`error_spotting` أن للمقرر صيغة «اكتشف الخطأ»."""
    forced = chosen_by_teacher or {}
    shift = DEPTH_SHIFT.get(max_dok, 0)
    ideal: dict[str, float] = {}
    bounds: dict[str, tuple[int, int]] = {}
    chosen: dict[str, str | None] = {}
    for name, default, lo, hi, phases in STAGES:
        ideal[name] = default + {"direct": shift, "guided": shift, "independent": -2 * shift}.get(name, 0)
        strategy = None
        if phases:
            fits = stage_options(library, name)
            if not fits:
                raise PrepError(f"لا استراتيجية للمرحلة {name}")
            if name in forced:
                strategy = next((s for s in fits if s.slug == forced[name]), None)
                if strategy is None:
                    raise PrepError(f"الاستراتيجية {forced[name]} لا تصلح للمرحلة {name}")
            else:
                strategy = _derived_strategy(fits, profile, ideal[name], k, exit_card, error_spotting)
            lo, hi = max(strategy.min, lo), min(strategy.max, hi)
        chosen[name] = strategy.slug if strategy else None
        bounds[name] = (lo, hi)
    split = distribute(ideal, bounds, minutes)
    if split is None:
        raise PrepError(f"لا توزيع لدقائق المراحل يساوي {minutes}")
    return tuple(Stage(name, split[name], chosen[name], bounds[name]) for name in STAGE_NAMES)


def lesson_quiz_depths(lesson: LessonIndex, examples: Sequence[PrepExample]) -> tuple[int, ...]:
    """أعماق اختبار الدرس: من دليله إن ذكرها، وإلا مشتقة من أمثلته (قرار المالك 2026-11-20 لكتاب بلا أعماق اختبار
    كالثاني عشر): سؤال لكل مثال غير إثرائي له صفوف تحليل، بأعلى عمق في صفوفه، بترتيب الأمثلة."""
    if lesson.quiz_depths:
        return tuple(lesson.quiz_depths)
    return tuple(e.max_dok for e in sorted(examples, key=lambda e: e.n) if e.rows and not e.extension)


def build_prep(
    *,
    course: str,
    lesson: LessonIndex,
    examples: Sequence[PrepExample],
    groups: Sequence[Sequence[int]],
    k: int,
    recall: Recall,
    library: Sequence[Strategy],
    unit_status: str | None = None,
    authored: Mapping[int, AuthoredObjective] | None = None,
    audience: str | None = None,
    teacher: TeacherEdit | None = None,
    error_spotting: bool = False,
) -> PeriodPrep:
    """تحضير الحصة `k` من حصص الدرس (`groups` من `allocate` أو توزيع المعلم): مشتق كله من مدخلاته، فالمدخل نفسه يعطي
    التحضير نفسه. `teacher` تعديل المعلم لهذه الحصة: استراتيجيات اختارها لمراحل وتمارين حذفها من كل تدريبات الحصة.
    `error_spotting` أن للمقرر صيغة «اكتشف الخطأ» (`papers.services.lessons_offering_error_spotting`)، فتصلح «ابحث عن الخطأ»."""
    edit = teacher or TeacherEdit()
    n = len(groups)
    if not 1 <= k <= n:
        raise PrepError(f"الحصة {k} خارج حصص الدرس {n}")
    by_n = {e.n: e for e in examples}
    own = tuple(by_n[x] for x in groups[k - 1])
    last = k == n
    review = tuple(examples) if last else ()
    practice = review or own
    rules = practice_rules(lesson, examples, practice)
    basic_path, advanced_path = rules.paths

    classwork = _classwork(own, edit.removed) if own else ()
    taken = {x for c in classwork for x in c.exercises}
    pool = [
        (d, x)
        for d, x in _exercises_by_depth(practice, practice_only=rules.practice_only)
        if x not in taken and x not in edit.removed
    ]
    homework = _homework(practice, pool, rules)
    basic, advanced = _differentiation([p for p in pool if p[1] not in homework], rules)

    measurable = tuple(e.n for e in practice if e.has_generator and not e.conceptual)
    declared = GENERATED_PRACTICE.get(course, {}).get(lesson.lesson, frozenset())
    generated = tuple(n for n in measurable if n in declared)
    no_homework = set(homework_gaps(practice, homework))
    exit_ticket = None
    if not last:
        for c in reversed(classwork):
            if by_n[c.example].has_generator:
                exit_ticket = ExitTicket(c.example, c.dok)
                break

    written = authored or {}
    objectives = tuple(_objective(e, written.get(e.n), audience) for e in own)
    depths = frozenset(d for e in practice for d, _ in e.all_rows)
    return PeriodPrep(
        course=course,
        lesson=lesson.lesson,
        unit=lesson.unit,
        k=k,
        n=n,
        minutes=PERIOD_MINUTES,
        kind="lesson",
        examples=own,
        review=review,
        objectives=objectives,
        standards=tuple(lesson.standards),
        practices=tuple(lesson.practices),
        classwork=classwork,
        basic=basic,
        advanced=advanced,
        homework=homework,
        formative=measurable,
        previous_examples=tuple(
            i for i in (groups[k - 2] if k > 1 else ()) if by_n[i].has_generator and not by_n[i].conceptual
        ),
        exit_ticket=exit_ticket,
        quiz=lesson_quiz_depths(lesson, examples) if last else (),
        recall=recall,
        stages=_stages(
            library,
            LessonProfile(bloom=lesson_blooms(lesson), dok=depths),
            max(depths, default=1),
            chosen_by_teacher=edit.strategies,
            k=k,
            exit_card=exit_ticket is not None,
            error_spotting=error_spotting,
        ),
        task_guide=(basic_path, advanced_path),
        unit_status=unit_status,
        sources={
            "examples": "index",
            "allocation": "teacher" if edit.allocation else "plan",
            "objectives": "authored" if written else "index",
            "practice": "teacher" if edit.removed else "index",
            "assessment": "generator",
            "stages": "teacher" if edit.strategies else "library",
        },
        exercise_pages=_period_pages(
            lesson, (*(x for c in classwork for x in c.exercises), *basic, *advanced, *homework)
        ),
        generated_practice=generated,
        generated_homework=tuple(n for n in measurable if n in no_homework and n not in generated),
    )


def _period_pages(lesson: LessonIndex, exercises: Iterable[int]) -> dict[int, int]:
    pages = page_map(lesson.exercise_pages)
    return {x: pages[x] for x in sorted(set(exercises)) if x in pages}


def _objective(example: PrepExample, authored: AuthoredObjective | None, audience: str | None) -> Objective:
    """هدف المثال: من ملف الوحدة إن كُتب (بفعله وعمقه كما كُتبا، فيفحصهما T2)، وإلا عمق المثال وأول أفعاله بلا نص."""
    dok = max(example.max_dok, 1)
    if authored is None:
        return Objective(example=example.n, dok=dok, verb=VERBS_BY_DOK[dok][0])
    return Objective(
        example=example.n,
        dok=authored.dok,
        verb=authored.verb,
        audience=audience,
        behavior=authored.behavior,
        condition=authored.condition,
        criterion=authored.criterion,
        source="authored",
    )


def recall_for(k: int, previous_lesson: str | None, after_break: bool) -> Recall:
    """الربط بما قبلها: الأولى بالدرس السابق (أو المعرفة السابقة لأول درس)، وما بعدها بالحصة السابقة، وبعد انقطاع ببطاقة خروجها."""
    if k == 1:
        return Recall("previous_lesson", previous_lesson) if previous_lesson else Recall("prior_knowledge")
    return Recall("exit_review" if after_break else "previous_period", k=k - 1)
