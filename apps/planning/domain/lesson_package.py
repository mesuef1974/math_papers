"""باقة الحصة (المرحلة 1 من docs/lesson_package_plan.md): أوراق الحصة وفهرسها مشتقة من تحضيرها. نقي حتمي بلا قاعدة.

التحضير هو المصدر الوحيد: تمارين الكتاب بأرقامها وصفحاتها كما وزّعها، وبطاقتا الفحص والخروج بنداهما المعروضان
(`check_items.period_items`)، والمولَّد من صيغ مثال التمرين ببذرة من هوية الحصة. التمرين المحجوب ربطه (آلي لم يُعتمد)
لا يدخل ورقة طالب، ويحل المولَّد محله. التحضير (Word) والعرض خارج هذا الوصف: ملفاهما قائمان.
"""

from __future__ import annotations

import random
from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace

from apps.papers.domain.book_source import book_ref
from apps.papers.domain.generators import REGISTRY, Problem, skill_example, variant_profile
from apps.papers.domain.item_bank import Item

from .check_items import OpenQuestion, PeriodItems, book_exercise, items_seed, split_check_questions
from .prep import DIFFERENTIATION_SIZE, PeriodPrep, PrepExample

CLASSWORK, BASIC, ADVANCED, HOMEWORK = "classwork", "basic", "advanced", "homework"
FORMATIVE, EXIT, QUIZ = "formative", "exit", "quiz"
TITLES = {
    CLASSWORK: "ورقة التدريب الصفي",
    BASIC: "ورقة التمايز: أساسي",
    ADVANCED: "ورقة التمايز: متقدم",
    HOMEWORK: "ورقة الواجب",
    FORMATIVE: "بطاقة التقييم البنائي",
    EXIT: "بطاقة الخروج",
    QUIZ: "اختبار الدرس",
}
CARDS_PER_PAGE = {EXIT: 4}
DRAWN_CARDS_PER_PAGE = {
    EXIT: 2
}  # البطاقة برسم: ما يتسع منها في ارتفاع A4، مشتق من مقاسات الطباعة في `test_lesson_package`
LOW_LEVELS, HIGH_LEVELS = ("K", "A", "R"), ("R", "A", "K")
DEPTH_LEVELS = {1: LOW_LEVELS, 2: ("A", "K", "R")}  # وما فوق: HIGH_LEVELS
SEED_TRIES = 8


@dataclass(frozen=True)
class BookEntry:
    """تمرين من كتاب الطالب برقمه وصفحته وحدهما."""

    example: int
    dok: int
    number: int
    page: int | None


@dataclass(frozen=True)
class GeneratedEntry:
    example: int
    variant: str
    seed: str
    problem: Problem


@dataclass(frozen=True)
class ItemEntry:
    """بند موضوعي من التحضير نفسه (فحص أو خروج)."""

    item: Item

    @property
    def example(self) -> int | None:
        return self.item.example


Entry = BookEntry | GeneratedEntry | ItemEntry


@dataclass(frozen=True)
class Sheet:
    kind: str
    title: str
    entries: tuple[Entry, ...]
    objectives: tuple[tuple[int, str], ...]  # (المثال، نص هدفه) لأمثلة بنود الورقة
    per_page: int = 1
    example_pages: tuple[tuple[int, int], ...] = ()  # (المثال، صفحته) المعروفة


@dataclass(frozen=True)
class Note:
    """سطر في فهرس الباقة يشرح ما غاب أو استُبدل."""

    code: str  # empty | blocked | no_form | text_question
    message: str


@dataclass(frozen=True)
class LessonPackage:
    course: str
    lesson: str
    k: int
    sheets: tuple[Sheet, ...]
    notes: tuple[Note, ...]

    def sheet(self, kind: str) -> Sheet | None:
        return next((s for s in self.sheets if s.kind == kind), None)


def sheet_sizes(package: LessonPackage) -> tuple[tuple[str, int], ...]:
    """عدد بنود كل ورقة في الباقة بترتيبها: ما تقارن به اللقطةُ المحفوظة التأليفَ الحالي."""
    return tuple((sheet.kind, len(sheet.entries)) for sheet in package.sheets)


def fills_gaps(saved: Mapping[str, int], package: LessonPackage) -> bool:
    """قرار المالك 2026-12-09: لقطة الباقة تبقى كما سُلّمت إلا أن يملأ التأليف الحالي نقصها، أي ورقة غابت عنها أو ورقة
    فيها أكثر من بنود لقطتها (مثال صارت له صيغة، أو تمرين اعتُمد ربطه). تساوي الأعداد (تغيّر الصياغة) ونقصها لا يملآن.
    `saved`: عدد بنود كل ورقة في اللقطة بنوعها."""
    return any(size > saved.get(kind, 0) for kind, size in sheet_sizes(package))


def book_numbers(package: LessonPackage) -> dict[str, set[int]]:
    """أرقام تمارين الكتاب في كل ورقة بنوعها."""
    return {s.kind: {e.number for e in s.entries if isinstance(e, BookEntry)} for s in package.sheets}


def repeats_classwork(numbers: Mapping[str, Collection[int]]) -> bool:
    """بطاقة الفحص أو الخروج تعيد تمرينًا من التدريب الصفي؛ `numbers` أرقام تمارين الكتاب في كل ورقة بنوعها."""
    asked = {*numbers.get(FORMATIVE, ()), *numbers.get(EXIT, ())}
    return not asked.isdisjoint(numbers.get(CLASSWORK, ()))


class _Composer:
    def __init__(self, prep: PeriodPrep, items: PeriodItems, blocked: Collection[int]):
        self.prep, self.items, self.blocked = prep, items, frozenset(blocked)
        self.notes: list[Note] = []
        self.by_n = {e.n: e for e in prep.practice_examples}
        shown = [*items.formative.values(), *items.warmup, *([items.exit] if items.exit else [])]
        _, as_open = split_check_questions(prep, items)
        opened = [q for n, q in items.open.items() if n in as_open]
        opened += [items.exit_open] if items.exit_open else []
        self.used = {
            x.fingerprint for x in (*shown, *(q.problem for q in opened))
        }  # لا تكرر ورقةٌ بندًا معروضًا ولا مسألة ورقة أخرى
        self.seed = items_seed(prep)

    def note(self, code: str, message: str) -> None:
        note = Note(code, message)
        if note not in self.notes:
            self.notes.append(note)

    def book(self, kind: str, numbers: Collection[int]) -> list[BookEntry]:
        out = []
        for number in numbers:
            if number in self.blocked:
                self.note(
                    "blocked",
                    f"{TITLES[kind]}: {book_ref('التمرين', number, self.prep.exercise_pages.get(number))} ربطه لم يُعتمد",
                )
                continue
            for example in self.prep.practice_examples:
                dok = example.dok_of(number)
                if dok is not None:
                    out.append(BookEntry(example.n, dok, number, self.prep.exercise_pages.get(number)))
                    break
        return out

    def generated(self, kind: str, example: PrepExample, levels: tuple[str, ...]) -> GeneratedEntry | None:
        """مسألة من صيغ المثال بأقرب مستوى مطلوب لا تطابق ما سبقها؛ None إن لم تكن له صيغة أو نفدت."""
        pool = [
            fn
            for fn in REGISTRY.get((self.prep.course, self.prep.lesson), [])
            if skill_example(self.prep.course, self.prep.lesson, fn.__name__) == example.n
            and variant_profile(fn)[2]
        ]
        best: tuple[int, GeneratedEntry] | None = None
        for fn in pool:
            for attempt in range(SEED_TRIES):
                seed = f"{self.seed}|{kind}|{example.n}|{fn.__name__}|{attempt}"
                problem = replace(fn(random.Random(seed)), variant=fn.__name__)  # noqa: S311 — بذرة ثابتة
                if problem.fingerprint in self.used:
                    continue
                rank = levels.index(problem.level)
                if best is None or rank < best[0]:
                    best = rank, GeneratedEntry(example.n, fn.__name__, seed, problem)
        if best is None:
            if not example.conceptual:
                self.note(
                    "no_form",
                    f"{book_ref('المثال', example.n, example.page)}: لا صيغة تعطي مسألة لـ{TITLES[kind]}",
                )
            return None
        self.used.add(best[1].problem.fingerprint)
        return best[1]

    def classwork(self) -> list[Entry]:
        out: list[Entry] = []
        for c in self.prep.classwork:
            book = self.book(CLASSWORK, c.exercises)
            if book:
                out += book
            elif found := self.generated(CLASSWORK, self.by_n[c.example], LOW_LEVELS):
                out.append(found)
        return out

    def declared(self, kind: str, levels: tuple[str, ...], count: int) -> list[Entry]:
        """`count` مسائل مولَّدة بأقرب مستوى من `levels` لكل مثال معلن في الحصة (`generated_practice`، قرار المالك
        2026-12-07): مساره وواجبه في الكتاب فارغان، فلا تُنقص منه مسألة."""
        out = []
        for n in self.prep.generated_practice:
            for _ in range(count):
                if found := self.generated(kind, self.by_n[n], levels):
                    out.append(found)
        return out

    def tier(self, kind: str, numbers: Collection[int], levels: tuple[str, ...]) -> list[Entry]:
        """مسار تمايز: تمارين الكتاب ومعها مسألة مولَّدة لكل مثال فيها، ثم مسائل الأمثلة المعلنة."""
        extra: list[GeneratedEntry | None] = []
        book: list[BookEntry] = []
        if numbers:
            book = self.book(kind, numbers)
            others = [e.n for e in self.prep.practice_examples if e.n not in self.prep.generated_practice]
            examples = sorted({e.example for e in book}) or others
            extra = [self.generated(kind, self.by_n[n], levels) for n in examples]
        return [*book, *(e for e in extra if e), *self.declared(kind, levels, DIFFERENTIATION_SIZE)]

    def homework(self) -> list[Entry]:
        """تمارين الكتاب، ثم مسألة مولَّدة بالأدنى لكل مثال بقي بلا تمرين واجب (`generated_homework`، قرار المالك
        2026-12-08)، ثم مسألة لكل مثال معلن."""
        book = self.book(HOMEWORK, self.prep.homework)
        found: list[GeneratedEntry | None] = []
        if self.prep.homework and not book:  # تمارينه كلها محجوبة: مسألة مولَّدة لكل مثال بدلها
            others = [e for e in self.prep.practice_examples if e.n not in self.prep.homework_generated]
            found = [self.generated(HOMEWORK, e, LOW_LEVELS) for e in others]
        own = [self.generated(HOMEWORK, self.by_n[n], LOW_LEVELS) for n in self.prep.generated_homework]
        return [*book, *(e for e in (*found, *own) if e), *self.declared(HOMEWORK, LOW_LEVELS, 1)]

    def quiz(self) -> list[Entry]:
        measurable = [e for e in self.prep.practice_examples if e.has_generator and not e.conceptual]
        out: list[Entry] = []
        for i, depth in enumerate(self.prep.quiz):
            if not measurable:
                break
            example = measurable[i % len(measurable)]
            if found := self.generated(QUIZ, example, DEPTH_LEVELS.get(depth, HIGH_LEVELS)):
                out.append(found)
        return out

    def _card(
        self, item: Item | None, question: OpenQuestion | None, n: int, *, exit: bool = False
    ) -> Entry | None:
        if item is not None:
            return ItemEntry(item)
        if question is not None:
            return GeneratedEntry(n, question.problem.variant, question.seed, question.problem)
        number = book_exercise(self.prep, n, exit=exit)
        if number is not None and number not in self.blocked:
            dok = self.by_n[n].dok_of(number)
            return BookEntry(n, dok, number, self.prep.exercise_pages.get(number))
        self.note(
            "no_form",
            f"{book_ref('المثال', n, self.prep.pages.get(n))}: لا صيغة تعطي سؤالًا لبطاقته",
        )
        return None

    def cards(self) -> tuple[list[Entry], list[Entry]]:
        """بطاقتا التقييم البنائي والخروج: بند التحضير، وإلا سؤاله المقالي نفسه الذي على الشريحة."""
        formative = [
            card
            for n in sorted(self.prep.formative)
            if (card := self._card(self.items.formative.get(n), self.items.open.get(n), n))
        ]
        ticket = None
        if self.prep.exit_ticket:
            ticket = self._card(
                self.items.exit, self.items.exit_open, self.prep.exit_ticket.example, exit=True
            )
        return formative, [ticket] if ticket else []


def entry_graph(entry: Entry) -> dict | None:
    """رسم سؤال البند كما يُطبع في ورقته؛ تمرين الكتاب رسمه في الكتاب."""
    if isinstance(entry, ItemEntry):
        return entry.item.graph
    return entry.problem.graph if isinstance(entry, GeneratedEntry) else None


def entry_option_graphs(entry: Entry) -> tuple[dict, ...]:
    """رسوم خيارات البند؛ بند التحضير وحده موضوعي في الباقة."""
    return entry.item.option_graphs if isinstance(entry, ItemEntry) else ()


def cards_per_page(kind: str, entries: Collection[Entry]) -> int:
    """نسخ الورقة في الصفحة: المصدر الوحيد، ويقل العدد حين تحمل البطاقة رسمًا، وصفّا رسوم الخيارات يملآن صفحة."""
    if any(entry_option_graphs(entry) for entry in entries):
        return 1
    drawn = any(entry_graph(entry) is not None for entry in entries)
    return (DRAWN_CARDS_PER_PAGE if drawn else CARDS_PER_PAGE).get(kind, 1)


def compose_package(
    prep: PeriodPrep,
    items: PeriodItems,
    *,
    objectives: Mapping[int, str],
    blocked: Collection[int] = (),
) -> LessonPackage:
    """`objectives` نصوص أهداف أمثلة الدرس كلها (الحصة الأخيرة تراجعها)، و`blocked` أرقام تمارين لم يُعتمد ربطها."""
    composer = _Composer(prep, items, blocked)
    formative, ticket = composer.cards()
    parts: dict[str, list[Entry]] = {
        CLASSWORK: composer.classwork(),
        BASIC: composer.tier(BASIC, prep.basic, LOW_LEVELS),
        ADVANCED: composer.tier(ADVANCED, prep.advanced, HIGH_LEVELS),
        HOMEWORK: composer.homework(),
        FORMATIVE: formative,
        EXIT: ticket,
        QUIZ: composer.quiz(),
    }
    sheets = []
    for kind, entries in parts.items():
        if not entries:
            composer.note("empty", f"{TITLES[kind]}: لا بنود لها في تحضير هذه الحصة")
            continue
        numbers = sorted({e.example for e in entries if e.example is not None})
        sheets.append(
            Sheet(
                kind,
                TITLES[kind],
                tuple(entries),
                tuple((n, objectives[n]) for n in numbers if n in objectives),
                cards_per_page(kind, entries),
                tuple((n, page) for n in numbers if (page := prep.pages.get(n))),
            )
        )
    return LessonPackage(prep.course, prep.lesson, prep.k, tuple(sheets), tuple(composer.notes))


def package_problems(
    prep: PeriodPrep, items: PeriodItems, package: LessonPackage, blocked: Collection[int] = ()
) -> dict[str, list[str]]:
    """معايير الباقة الحاجبة B1 إلى B6: رمز المعيار → مخالفاته (الفارغ ناجح)."""
    from .package_print import entry_snapshot  # محليًّا: package_print يستورد أنواع هذه الوحدة

    found: dict[str, list[str]] = {code: [] for code in ("B1", "B2", "B3", "B4", "B5", "B6")}
    generated = prep.generated_practice  # مساراه وواجبه مسائل مولّدة: ورقة بلا مسائل تفشل B1
    expected = {
        CLASSWORK: prep.classwork,
        BASIC: prep.basic or generated,
        ADVANCED: prep.advanced or generated,
        HOMEWORK: prep.homework or prep.homework_generated,
        FORMATIVE: items.formative,
        EXIT: items.exit,
        QUIZ: prep.quiz,
    }
    found["B1"] = [TITLES[kind] for kind, source in expected.items() if source and not package.sheet(kind)]
    shown = {
        FORMATIVE: {item.fingerprint for item in items.formative.values()},
        EXIT: {items.exit.fingerprint} if items.exit else set(),
    }
    for kind, wanted in shown.items():
        sheet = package.sheet(kind)
        printed = {e.item.fingerprint for e in sheet.entries if isinstance(e, ItemEntry)} if sheet else set()
        if printed != wanted:
            found["B3"].append(f"{TITLES[kind]}: بنودها غير بنود التحضير")
    for sheet in package.sheets:
        described = {n for n, text in sheet.objectives if text}
        for entry in sheet.entries:
            if isinstance(entry, GeneratedEntry) and not entry.problem.answer:
                found["B2"].append(f"{sheet.title}: {entry.variant} بلا إجابة")
            if isinstance(entry, GeneratedEntry) and entry.problem.answer_graph:
                if entry_snapshot(entry).get("answer_graph") != entry.problem.answer_graph:
                    found["B6"].append(f"{sheet.title}: {entry.variant} بلا رسم الإجابة")
            if (graph := entry_graph(entry)) is not None and entry_snapshot(entry).get("graph") != graph:
                found["B6"].append(f"{sheet.title}: بند المثال {entry.example} بلا رسم سؤاله")
            if options := entry_option_graphs(entry):
                if entry_snapshot(entry).get("option_graphs") != list(options):
                    found["B6"].append(f"{sheet.title}: بند المثال {entry.example} بلا رسوم خياراته")
            if isinstance(entry, BookEntry) and entry.number in blocked:
                found["B4"].append(f"{sheet.title}: {book_ref('التمرين', entry.number, entry.page)}")
            if entry.example not in described:
                found["B5"].append(f"{sheet.title}: بند المثال {entry.example} بلا هدف")
    return found
