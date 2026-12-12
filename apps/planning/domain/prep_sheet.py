"""ورقة تحضير الحصة: نصوص العرض والتصدير المشتقة من `PeriodPrep`، واحدة للصفحة وملف Word بنموذج الوزارة.

كل نص هنا من رموز التحضير وأرقامه ومن عناوين مكتبة الاستراتيجيات، بلا نص دليل. الهدف الذي لم يُعتمد ملف وحدته يظهر
وصفًا مختصرًا بعلامة «معلَّق» (رقم المثال وصفحته وعمقه وفعله) ليكمله المعلم، حتى تصل نصوصه المعتمدة (قرار المالك
2026-11-19). خانة «اليوم والتاريخ» رقم الأسبوع بمدى تواريخه من الخطة الفصلية ورقم الحصة، والمعلم يضيف يوم شعبته.
دقيقتا مناقشة الأهداف تدخلان خانة التهيئة وزمنها، وسؤال الخروج وبطاقته في الغلق الختامي وحده (قرار المالك 2026-11-29).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from apps.papers.domain.bidi import isolate_number_ranges
from apps.papers.domain.book_source import book_ref, numbers_with_pages
from apps.papers.domain.generators import Problem
from apps.papers.domain.item_bank import Item

from .check_items import (
    OPTION_LETTERS,
    OpenQuestion,
    PeriodItems,
    book_exercise,
    item_stem,
    option_label,
    option_text,
    period_items,
    split_check_questions,
)
from .lesson_package import ADVANCED, BASIC, HOMEWORK
from .non_lesson import NonLessonPrep, PaperLink
from .prep import PeriodPrep, PrepExample, Recall, generated_text
from .prep_checks import BLOCKING, NON_LESSON_BLOCKING, WARNING, CheckResult
from .strategies import Strategy, with_roles

STAGE_LABELS = {
    "warmup": "التهيئة والمراجعة",
    "objectives": "الأهداف والمفردات",
    "direct": "التعليم المباشر",
    "guided": "الممارسة الموجهة",
    "independent": "الممارسة المستقلة المتمايزة",
    "closing": "التقويم الختامي والغلق",
}
SEMESTERS = {1: "الأول", 2: "الثاني", 3: "الثالث"}
PENDING_MARK = "معلَّق"
SUPPORT_SOURCES = "العرض التقديمي للحصة، وورقة عمل مولَّدة من «أوراق»"
CHECK_TITLES = {
    "T1": "التغطية",
    "T2": "صياغة الأهداف",
    "T2b": "اكتمال سلسلة الهدف",
    "T2c": "اعتماد نصوص الوحدة",
    "T3": "المعايير",
    "T4": "التدريب الصفي",
    "T5": "التدرج في العمق",
    "T6": "الزمن والمراحل",
    "T7": "التقييم البنائي",
    "T8": "التمايز",
    "T9": "الواجب",
    "T10": "الربط بما قبلها",
    "T11": "حمل الحصص",
    "T12": "الحصة الأخيرة",
    "T13": "الحقول المغلقة",
    "N1": "الزمن",
    "N2": "نطاق الدروس",
    "N3": "الورقة المولَّدة",
}


Graphs = tuple[dict, ...]  # رسوم أسئلة حقل نصي (`Item.graph`) بترتيب أسئلته؛ فارغة لسؤال بلا رسم
Asked = tuple[str, Graphs]  # نص الحقل ورسوم أسئلته من دالة واحدة


@dataclass(frozen=True)
class ObjectiveRow:
    """صفّا الهدف في نموذج الوزارة: صف التعليم (المثال و«جرّب») وصف التحقق (التدريب والتقويم)."""

    example: int | None
    text: str
    pending: bool
    teach_activity: str
    teach_assessment: str
    teach_minutes: int
    check_activity: str
    check_assessment: str
    check_minutes: int
    teach_assessment_graphs: Graphs = field(default=(), hash=False)
    check_assessment_graphs: Graphs = field(default=(), hash=False)


@dataclass(frozen=True)
class StageRow:
    name: str
    label: str
    minutes: int
    strategy: str


@dataclass(frozen=True)
class CheckRow:
    code: str
    title: str
    status: str
    kind: str  # blocking | warning
    details: tuple[str, ...]


@dataclass(frozen=True)
class PrepSheet:
    course: str
    lesson: str
    lesson_title: str
    unit: int
    k: int
    n: int
    week: int
    number: int
    minutes: int
    year: str
    semester: str
    grade: str
    unit_label: str
    day_date: str
    outcomes: str
    main_sources: str
    support_sources: str
    warmup: str
    warmup_minutes: int
    objectives: tuple[ObjectiveRow, ...]
    closing: str
    closing_minutes: int
    homework: str
    basic: str
    advanced: str
    quiz: str
    stages: tuple[StageRow, ...]
    checks: tuple[CheckRow, ...]
    terms: tuple[tuple[str, str], ...] = ()  # مصطلحات الدرس (العربية، الإنجليزية)
    kind: str = "lesson"  # أو نوع حصة غير الدرس (`non_lesson.KINDS`)
    papers: tuple[PaperLink, ...] = ()  # أوراق «أوراق» المرتبطة بحصة غير الدرس
    scope: tuple[str, ...] = ()  # دروس نطاق حصة غير الدرس
    # أوراق الباقة التي يذكرها نص التحضير باسمها («ورقة المسار» و«ورقة الواجب» للمسائل المولّدة): تدخل حزمة البديل
    named_sheets: tuple[str, ...] = ()
    competencies: tuple[str, ...] = ()  # خيارات القالب المؤشَّرة (مفاتيح من صف الدرس في الخطة)
    core_values: tuple[str, ...] = ()
    warmup_graphs: Graphs = field(default=(), hash=False)
    closing_graphs: Graphs = field(default=(), hash=False)

    @property
    def pending(self) -> bool:
        return any(row.pending for row in self.objectives)


def split_minutes(total: int, parts: int) -> list[int]:
    """يقسم الدقائق على الأهداف أعدادًا صحيحة مجموعها `total`، والزيادة للأهداف الأولى."""
    if parts <= 0:
        return []
    base, extra = divmod(total, parts)
    return [base + (1 if i < extra else 0) for i in range(parts)]


def _example_ref(example: PrepExample) -> str:
    return book_ref("مثال", example.n, example.page)


def _the_ref(example: PrepExample) -> str:
    return book_ref("المثال", example.n, example.page)


def recall_label(recall: Recall) -> str:
    if recall.kind == "previous_lesson":
        return f"استدعاء الدرس {recall.lesson}"
    if recall.kind == "previous_period":
        return f"استدعاء أمثلة الحصة {recall.k}"
    if recall.kind == "exit_review":
        return f"مراجعة بطاقة خروج الحصة {recall.k}"
    return "استدعاء المعرفة السابقة"


def _objective_text(prep: PeriodPrep, objective, example: PrepExample) -> tuple[str, bool]:
    if prep.unit_status == "approved" and all(objective.parts):
        return " ".join(p for p in (objective.behavior, objective.condition, objective.criterion) if p), False
    return (
        f"{book_ref('مثال', example.n, example.page)} — عمق {objective.dok}، الفعل: {objective.verb} — "
        f"نص الهدف {PENDING_MARK} حتى اعتماد الوحدة",
        True,
    )


def _outcomes(codes: Sequence[str], texts: Mapping[str, str]) -> str:
    """نتاجات التعلم: رمز كل معيار ووصفه القصير المعتمد بصياغتنا (`standards.json`)، والرمز وحده قبل اعتماد وحدته."""
    return "؛ ".join(f"{code}: {texts[code].rstrip('.')}" if code in texts else code for code in codes)


def _graphs(*sources: Item | Problem) -> Graphs:
    """رسم السؤال المعطى."""
    return tuple(s.graph for s in sources if s.graph is not None)


def _item_graphs(*items: Item) -> Graphs:
    """رسم كل سؤال ثم رسوم خياراته، و`option` حرف الخيار على رسمه."""
    return tuple(
        graph
        for item in items
        for graph in (
            *_graphs(item),
            *({**g, "option": OPTION_LETTERS[i]} for i, g in enumerate(item.option_graphs)),
        )
    )


def answer_source(item: Item) -> str:
    """إجابة البند بصيغتها `$...$`: نص خيارها الصحيح، أو حرفه حين تكون الخيارات رسومًا. لوضع الحصة الذي يرسم المعادلات."""
    if item.option_graphs:
        return f"الخيار ({OPTION_LETTERS[item.answer_index]})"
    return item.options[item.answer_index].text


def answer_text(item: Item) -> str:
    """إجابة البند نصًّا مقروءًا (`option_text`) للتحضير والشرائح."""
    return option_text(answer_source(item))


def _item_question(item: Item) -> Asked:
    if item.option_graphs:
        options = "الخيارات رسوم بحروفها: " + "، ".join(OPTION_LETTERS)
    else:
        options = "، ".join(option_label(i, o.text) for i, o in enumerate(item.options))
    text = f"{item_stem(item)} [{options}] (الإجابة: {answer_text(item)})"
    return text, _item_graphs(item)


def _open_question(question: OpenQuestion) -> Asked:
    text = f"{item_stem(question.problem)} (الإجابة: {option_text(question.problem.answer)})"
    # «مثّل بيانيًا»: ورقة المعلم تحمل رسم الإجابة مع الإجابة لا الشبكة الفارغة
    drawn = question.problem.answer_graph
    return text, (drawn,) if drawn else _graphs(question.problem)


def _book_question(prep: PeriodPrep, n: int, *, exit: bool = False) -> str:
    number = book_exercise(prep, n, exit=exit)
    if number is None:
        return ""
    solved = not exit and any(number in c.exercises for c in prep.classwork)
    prefix = "متابعة حل " if solved else ""
    return f"{prefix}{book_ref('التمرين', number, prep.exercise_pages.get(number))} من كتاب الطالب"


def _formative_question(prep: PeriodPrep, items: PeriodItems, n: int) -> Asked:
    """سؤال المثال كما على شريحته: بنده الموضوعي إن كانت له شريحة، وإلا سؤاله المقالي؛ الفارغ لمقرر بلا صيغة."""
    with_item, _ = split_check_questions(prep, items)
    if n in with_item:
        return _item_question(items.formative[n])
    return _open_question(items.open[n]) if n in items.open else (_book_question(prep, n), ())


def _assessment(prep: PeriodPrep, example: PrepExample) -> Asked:
    if example.conceptual:
        return "أسئلة شفهية عن الاشتقاق (مثال مفاهيمي)", ()
    if not example.has_generator:
        return f"التقييم البنائي {PENDING_MARK}: لا صيغة لمهارة {_the_ref(example)} بعد", ()
    items = period_items(prep)
    asked = _formative_question(prep, items, example.n) if example.n in prep.formative else ("", ())
    question, graphs = asked
    if question:
        return f"تقييم بنائي على {_the_ref(example)}: {question}", graphs
    return f"تقييم بنائي: سؤال مولَّد من مهارة {_the_ref(example)}", ()


def _with_generated(book: str, prep: PeriodPrep, *, homework: bool = False) -> str:
    """نص مسار أو واجب: أرقام الكتاب ثم السطر المحيل إلى مسائل الأمثلة المعلنة المولّدة في الباقة (`generated_text`)."""
    return "؛ ".join(filter(None, (book, generated_text(prep, homework=homework))))


def _track(prep: PeriodPrep, numbers: Sequence[int]) -> str:
    return _with_generated(numbers_with_pages(list(numbers), prep.exercise_pages), prep)


def _activity(head: str, strategy: Strategy | None) -> str:
    """نشاط تعليم وتعلم بدور المعلم ودور الطالب من استراتيجية مرحلته؛ المرحلة بلا استراتيجية نشاطها وصفه وحده."""
    return with_roles(head, strategy.teacher_role, strategy.student_role) if strategy else head


def _objective_rows(prep: PeriodPrep, library: Mapping[str, Strategy]) -> tuple[ObjectiveRow, ...]:
    stages = {s.name: s for s in prep.stages}
    chosen = {name: library.get(stages[name].strategy or "") for name in ("direct", "guided", "independent")}
    direct, guided, independent = (s.title if s else "" for s in chosen.values())
    teach_total = stages["direct"].minutes + stages["guided"].minutes
    check_total = stages["independent"].minutes
    # الحصة الأخيرة: صف للتمايز والتقويم واختبار الدرس على أمثلة الدرس كلها، بعد صف هدفها الجديد إن حملت مثالًا
    count = len(prep.objectives) + (1 if prep.is_last else 0)
    teach = split_minutes(teach_total, count)
    check = split_minutes(check_total, count)
    examples = {e.n: e for e in prep.examples}
    classwork = {c.example: c for c in prep.classwork}
    rows = []
    for i, objective in enumerate(prep.objectives):
        example = examples[objective.example]
        text, pending = _objective_text(prep, objective, example)
        work = classwork.get(example.n)
        assessment, graphs = _assessment(prep, example)
        practice = (
            f"تدريب صفي {numbers_with_pages(list(work.exercises), prep.exercise_pages)}: {independent}"
            if work
            else "مناقشة الاشتقاق وتطبيقه"
        )
        if example.n in prep.generated_practice and not prep.is_last:  # الأخيرة تذكرها في صف المراجعة
            practice = f"{practice}. {generated_text(prep)}"
        rows.append(
            ObjectiveRow(
                example=example.n,
                text=text,
                pending=pending,
                teach_activity=_activity(f"{_example_ref(example)}: {direct}", chosen["direct"]),
                teach_assessment=_activity(f"«جرّب» على {_the_ref(example)}: {guided}", chosen["guided"]),
                teach_minutes=teach[i],
                check_activity=_activity(practice, chosen["independent"]),
                check_assessment=assessment,
                check_assessment_graphs=graphs,
                check_minutes=check[i],
            )
        )
    if prep.is_last:
        rows.append(
            ObjectiveRow(
                example=None,
                text="مراجعة أمثلة الدرس وحل تدريباتها بمستويين، ثم اختبار الدرس",
                pending=False,
                teach_activity=_activity(
                    f"مراجعة متمايزة ({direct}): أساسي {_track(prep, prep.basic)}",
                    chosen["direct"],
                ),
                teach_assessment=_activity(
                    f"ممارسة موجهة ({guided}) ومتابعة الأداء في المجموعات", chosen["guided"]
                ),
                teach_minutes=teach[-1],
                check_activity=_activity(
                    f"متقدم {_track(prep, prep.advanced)} ({independent})",
                    chosen["independent"],
                ),
                check_assessment="اختبار الدرس بأعماق " + "، ".join(map(str, prep.quiz))
                if prep.quiz
                else "اختبار الدرس",
                check_minutes=check[-1],
            )
        )
    return tuple(rows)


def _warmup_questions(prep: PeriodPrep, warmup: Sequence[Item] | None = None) -> Asked:
    """سؤالا التهيئة بإجابتيهما (بندا شريحتي التذكّر نفسهما)؛ `warmup` حين يخالف `period_items` (تهيئة شعبة معتمدة)."""
    items = period_items(prep).warmup if warmup is None else warmup
    text = "".join(
        f" — السؤال {i}: {item_stem(item)} (الإجابة: {answer_text(item)})" for i, item in enumerate(items, 1)
    )
    return text, _item_graphs(*items)


def closing_head(prep: PeriodPrep, title: str) -> str:
    """سطر الغلق بلا سؤاله: المصدر الواحد لخانة التحضير (`_closing` يلحق به سؤال الخروج بإجابته) ولسطر وضع الحصة
    الظاهر الذي يُعرض السؤال فيه منفصلًا بكشف إجابته. والحصة الأخيرة تلخّص الدرس، واختبارها في الممارسة المستقلة
    (`QUIZ_STAGE`، قرار المالك 2026-12-12) بتقويم صف المراجعة لا في الغلق."""
    if prep.is_last:
        return f"{title}: تلخيص أفكار الدرس"
    if prep.exit_ticket:
        n = prep.exit_ticket.example
        return f"{title}: بطاقة خروج من مهارة {book_ref('المثال', n, prep.pages.get(n))}"
    return f"{title}: تلخيص أفكار الحصة"


def _closing(prep: PeriodPrep, strategy: Strategy | None) -> Asked:
    head = closing_head(prep, strategy.title if strategy else "")
    graphs: Graphs = ()
    if prep.exit_ticket:  # الحصة الأخيرة بلا بطاقة خروج (`prep.exit_ticket`)
        n = prep.exit_ticket.example
        items = period_items(prep)
        if items.exit is not None:  # سؤال شريحة الخروج نفسه بإجابته
            question, graphs = _item_question(items.exit)
            head += f" — {question}"
        elif items.exit_open is not None:
            question, graphs = _open_question(items.exit_open)
            head += f" — {question}"
        elif book := _book_question(prep, n, exit=True):
            head += f" — {book}"
    return _activity(head, strategy), graphs


def warmup_line(prep: PeriodPrep, title: str, questions: str = "") -> str:
    """سطر التهيئة: الاستدعاء ثم سؤالاه بإجابتيهما (`questions` من `_warmup_questions`) ثم مناقشة الأهداف. بلا
    `questions` سطر وضع الحصة الظاهر الذي يُعرض السؤالان فيه منفصلين بكشف إجابتيهما."""
    objectives = next((s.minutes for s in prep.stages if s.name == "objectives"), 0)
    return f"{title}: {recall_label(prep.recall)}{questions} — مناقشة أهداف التعلم ({objectives} د)"


def _day_date(week: int, dates: tuple[date, date], k: int, n: int) -> str:
    """«الأسبوع N (بداية – نهاية)، الحصة k من n»: تاريخا أسبوع الخطة بصيغة يوم/شهر، والمدى معزول الاتجاه."""
    span = isolate_number_ranges(" – ".join(f"{d.day}/{d.month}" for d in dates))
    return f"الأسبوع {week} ({span})، الحصة {k} من {n}"


def _checks(results: Sequence[CheckResult]) -> tuple[CheckRow, ...]:
    return tuple(
        CheckRow(
            code=r.code,
            title=CHECK_TITLES.get(r.code, r.code),
            status=r.status,
            kind="blocking"
            if r.code in BLOCKING | NON_LESSON_BLOCKING
            else "warning"
            if r.code in WARNING
            else "manual",
            details=r.details,
        )
        for r in results
    )


def prep_sheet(
    prep: PeriodPrep,
    checks: Sequence[CheckResult],
    library: Mapping[str, Strategy],
    *,
    lesson_title: str,
    week: int,
    week_dates: tuple[date, date],
    number: int,
    year: str,
    semester: int,
    grade: str,
    standard_texts: Mapping[str, str] | None = None,
    competencies: tuple[str, ...] = (),
    core_values: tuple[str, ...] = (),
    warmup: Sequence[Item] | None = None,
) -> PrepSheet:
    titles = {slug: s.title for slug, s in library.items()}
    stages = {s.name: s for s in prep.stages}
    examples = prep.practice_examples
    pages = [_example_ref(e) for e in examples]
    warmup_text, warmup_graphs = _warmup_questions(prep, warmup)
    closing, closing_graphs = _closing(prep, library.get(stages["closing"].strategy or ""))
    return PrepSheet(
        course=prep.course,
        lesson=prep.lesson,
        lesson_title=lesson_title,
        terms=prep.terms,
        competencies=competencies,
        core_values=core_values,
        unit=prep.unit,
        k=prep.k,
        n=prep.n,
        week=week,
        number=number,
        minutes=prep.minutes,
        year=year,
        semester=SEMESTERS.get(semester, str(semester)),
        grade=grade,
        unit_label=f"الوحدة {prep.unit}",
        day_date=_day_date(week, week_dates, prep.k, prep.n),
        outcomes=_outcomes(prep.standards, standard_texts or {}),
        main_sources="كتاب الطالب: " + "، ".join(pages) if pages else "كتاب الطالب",
        support_sources=SUPPORT_SOURCES,
        warmup=_activity(
            warmup_line(prep, titles.get(stages["warmup"].strategy or "", ""), warmup_text),
            library.get(stages["warmup"].strategy or ""),
        ),
        warmup_minutes=stages["warmup"].minutes + stages["objectives"].minutes,
        warmup_graphs=warmup_graphs,
        objectives=_objective_rows(prep, library),
        closing=closing,
        closing_graphs=closing_graphs,
        closing_minutes=stages["closing"].minutes,
        homework=_with_generated(
            f"تمارين الكتاب {numbers_with_pages(list(prep.homework), prep.exercise_pages)}"
            if prep.homework
            else "",
            prep,
            homework=True,
        ),
        basic=_track(prep, prep.basic),
        advanced=_track(prep, prep.advanced),
        named_sheets=((BASIC, ADVANCED) if prep.generated_practice else ())
        + ((HOMEWORK,) if prep.homework_generated else ()),
        quiz="، ".join(map(str, prep.quiz)),
        stages=tuple(
            StageRow(s.name, STAGE_LABELS[s.name], s.minutes, titles.get(s.strategy or "", ""))
            for s in prep.stages
        ),
        checks=_checks(checks),
    )


def non_lesson_sheet(
    prep: NonLessonPrep,
    checks: Sequence[CheckResult],
    *,
    week: int,
    week_dates: tuple[date, date],
    number: int,
    year: str,
    semester: int,
    grade: str,
) -> PrepSheet:
    """ورقة حصة غير درس بالقالب نفسه: صفوف النشاط مكان صفوف الأهداف، والمراحل التهيئة والنشاط والغلق."""
    body = sum(r.teach_minutes + r.check_minutes for r in prep.rows)
    return PrepSheet(
        course=prep.course,
        lesson=prep.slug,
        lesson_title=prep.title,
        unit=prep.unit,
        k=prep.k,
        n=prep.n,
        week=week,
        number=number,
        minutes=prep.minutes,
        year=year,
        semester=SEMESTERS.get(semester, str(semester)),
        grade=grade,
        unit_label=f"الوحدة {prep.unit}" if prep.unit else "",
        day_date=_day_date(week, week_dates, prep.k, prep.n),
        outcomes="",
        main_sources="كتاب الطالب: الدروس " + "، ".join(prep.scope) if prep.scope else "كتاب الطالب",
        support_sources="، ".join(p.label for p in prep.papers) or "يكملها المعلم",
        warmup=prep.warmup,
        warmup_minutes=prep.warmup_minutes,
        objectives=tuple(
            ObjectiveRow(
                example=None,
                text=r.text,
                pending=False,
                teach_activity=r.teach_activity,
                teach_assessment=r.teach_assessment,
                teach_minutes=r.teach_minutes,
                check_activity=r.check_activity,
                check_assessment=r.check_assessment,
                check_minutes=r.check_minutes,
            )
            for r in prep.rows
        ),
        closing=prep.closing,
        closing_minutes=prep.closing_minutes,
        homework=prep.homework,
        basic="",
        advanced="",
        quiz="",
        stages=(
            StageRow("warmup", "التهيئة", prep.warmup_minutes, ""),
            StageRow("activity", "النشاط", body, ""),
            StageRow("closing", "الغلق", prep.closing_minutes, ""),
        ),
        checks=_checks(checks),
        kind=prep.kind,
        papers=prep.papers,
        scope=prep.scope,
    )
