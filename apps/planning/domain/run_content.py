"""ما يعرضه وضع الحصة في كل مرحلة (قرار المالك 2026-12-11): ما يُفعل وما يوزَّع من `run_sheet`، وأسئلة المرحلة منفصلة
بإجاباتها ليكشفها المعلم بزر. نقي حتمي بلا قاعدة.

الأسئلة بنود العرض نفسها، كلٌّ في مرحلة شريحته (`deck_phases.slide_phase`، قرار المالك 2026-12-12) فلا يفترق العرض ووضع الحصة:
التذكّر في التهيئة (تهيئة الشعبة المعتمدة إن مُرِّرت، كعرضها)، والتحقّق بترتيب شرائحه في الممارسة المستقلة وفي الموجّهة
للحصة بلا مثال (`split_check_questions`: بند لكل مثال تتسع له دقائق مرحلته، والباقي مقاليًا)، وبطاقة الخروج في الغلق. ولأن خانتي
التهيئة والغلق في التحضير تحملان السؤال بإجابته، يُكتب سطرهما الظاهر من مصدرهما بلا أسئلة (`warmup_line` و`closing_head`)
فلا تظهر إجابة قبل كشفها، ورسوم الأسئلة مع أسئلتها لا مع المرحلة.

ونص السؤال وخياراته وإجابته بصيغته `$...$` كما في البند (ملاحظة تجربة 2026-12-12: المعادلات كانت نصًّا خطيًّا)، فالصفحة
ترسمها بـ KaTeX كالورقة؛ والنص الخطي (`plain_math`) للشرائح وإدخال النتائج وحدهما. ومرحلة الأهداف تحمل نص الهدفين
(`objectives`) ليقرأهما المعلم على الطلاب من الشاشة.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from apps.papers.domain.item_bank import Item

from .check_items import OpenQuestion, PeriodItems, split_check_questions
from .deck import book_question
from .deck_phases import slide_phase
from .prep import PeriodPrep
from .prep_sheet import Graphs, PrepSheet, answer_source, closing_head, warmup_line
from .run_sheet import RunSheet


@dataclass(frozen=True)
class RunQuestion:
    kind: str  # recall | check | exit
    example: int | None
    stem: str
    options: tuple[str, ...]  # فارغة للسؤال المقالي
    answer: str
    answer_index: int | None  # موضع الخيار الصحيح؛ None للمقالي
    graph: dict | None = field(default=None, hash=False)  # رسم السؤال المعطى (الشبكة الفارغة لـ «مثّل بيانيًا»)
    option_graphs: Graphs = field(default=(), hash=False)
    answer_graph: dict | None = field(default=None, hash=False)  # رسم الإجابة يظهر بكشفها


@dataclass(frozen=True)
class RunStageContent:
    name: str
    label: str
    minutes: int
    tasks: tuple[str, ...]
    hand_outs: tuple[str, ...]
    graphs: Graphs = field(default=(), hash=False)  # رسوم المرحلة التي ليست لسؤال من أسئلتها
    questions: tuple[RunQuestion, ...] = ()
    objectives: tuple[str, ...] = ()  # نص الهدفين في مرحلة الأهداف وحدها


def _item(kind: str, item: Item) -> RunQuestion:
    graphs = item.option_graphs
    return RunQuestion(
        kind,
        item.example,
        item.stem,
        () if graphs else tuple(o.text for o in item.options),
        answer_source(item),
        item.answer_index,
        item.graph,
        graphs,
    )


def _open(kind: str, question: OpenQuestion) -> RunQuestion:
    problem = question.problem
    return RunQuestion(
        kind,
        question.example,
        problem.stem,
        (),
        problem.answer,
        None,
        problem.graph,
        (),
        problem.answer_graph,
    )


def _book(prep: PeriodPrep, kind: str, n: int) -> tuple[RunQuestion, ...]:
    """سؤال تمرين الكتاب كشريحته حين لا صيغة تولّد سؤال المثال، وكشفه مرجع إجابته في الدليل؛ لا شيء لمثال بلا تمرين."""
    book = book_question(prep, n, exit=kind == "exit")
    if book is None:
        return ()
    question, note = book
    return (RunQuestion(kind, n, question, (), note, None),)


def stage_questions(
    prep: PeriodPrep, items: PeriodItems, warmup: Sequence[Item] | None = None
) -> dict[str, tuple[RunQuestion, ...]]:
    """أسئلة كل مرحلة بترتيب شرائحها في العرض (`deck.period_slides`)، وكل نوع في مرحلة شريحته (`slide_phase`)."""
    recall = [_item("recall", item) for item in (items.warmup if warmup is None else warmup)]
    with_item, as_open = split_check_questions(prep, items)
    check = [_item("check", items.formative[n]) for n in with_item]
    for n in as_open:
        check.extend((_open("check", items.open[n]),) if n in items.open else _book(prep, "check", n))
    exit_card: list[RunQuestion] = []
    if prep.exit_ticket:
        if items.exit is not None:
            exit_card.append(_item("exit", items.exit))
        elif items.exit_open is not None:
            exit_card.append(_open("exit", items.exit_open))
        else:
            exit_card.extend(_book(prep, "exit", prep.exit_ticket.example))
    stages: dict[str, list[RunQuestion]] = {}
    for kind, questions in (("recall", recall), ("check", check), ("exit", exit_card)):
        if questions:
            stages.setdefault(slide_phase(prep, kind), []).extend(questions)
    return {name: tuple(questions) for name, questions in stages.items()}


def sheet_content(run: RunSheet, sheet: PrepSheet) -> tuple[RunStageContent, ...]:
    """مراحل حصة غير الدرس (قرار المالك 2026-12-12) من سير الحصة وحده: مهامها وأوراقها المولّدة بلا أسئلة كشف، فلا
    أمثلة لها."""
    return tuple(
        RunStageContent(stage.name, stage.label, stage.minutes, row.tasks, row.hand_outs, row.graphs)
        for stage, row in zip(sheet.stages, run.rows, strict=True)
    )


def run_content(
    sheet: PrepSheet,
    run: RunSheet,
    prep: PeriodPrep,
    items: PeriodItems,
    warmup: Sequence[Item] | None = None,
) -> tuple[RunStageContent, ...]:
    """مراحل الحصة بنصها الظاهر وأوراقها وأسئلتها؛ `run` سير الحصة من `sheet` نفسها (صف لكل مرحلة بترتيبها)."""
    questions = stage_questions(prep, items, warmup)
    titles = {stage.name: stage.strategy for stage in sheet.stages}
    visible = {
        "warmup": (warmup_line(prep, titles.get("warmup", "")),),
        "closing": (closing_head(prep, titles.get("closing", "")),),
    }
    return tuple(
        RunStageContent(
            stage.name,
            stage.label,
            stage.minutes,
            visible.get(stage.name, row.tasks),
            row.hand_outs,
            () if stage.name in visible else row.graphs,
            questions.get(stage.name, ()),
            run.objectives if stage.name == "objectives" else (),
        )
        for stage, row in zip(sheet.stages, run.rows, strict=True)
    )
