"""صفحة سير الحصة للمعلم البديل (M6.1، قرار المالك 2026-12-05): صفحة واحدة لغير المتخصص من ورقة تحضير الحصة.

الهدفان، والمراحل بدقائقها وما يُفعل في كل منها (الأمثلة بأرقامها وصفحاتها كما في التحضير)، وما يوزَّع ومتى. نقي حتمي
بلا قاعدة: المصدر الوحيد `PrepSheet` الذي يبني منه تحضير Word، فلا يُكتب نص الحصة مرتين. أول سطر من كل حقل هو
النشاط، وما بعده أدوار المعلم والطالب التي لا تتسع لها الصفحة. وكل سؤال يظهر نصه يحمل رسمه من خانته في التحضير
(`stage_graphs`، يحرسه `test_graph_gate.py`). وكل ورقة يذكرها سير الحصة باسمها تدخل الحزمة وتوزَّع في مرحلتها (قرار
المالك 2026-12-06)، واختبار الدرس في الممارسة المستقلة (`QUIZ_STAGE`، قرار المالك 2026-12-12)، وما لم تبنِه الباقة منها
سطر «ليس في الحزمة».
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .lesson_package import ADVANCED, BASIC, CLASSWORK, EXIT, HOMEWORK, QUIZ, TITLES
from .prep import QUIZ_STAGE
from .prep_sheet import Graphs, PrepSheet

HAND_OUT_STAGE = {
    CLASSWORK: "independent",
    EXIT: "closing",
    QUIZ: QUIZ_STAGE,
    BASIC: "independent",
    ADVANCED: "independent",
    HOMEWORK: "closing",
}
OTHER_STAGE = "activity"  # أوراق حصة غير الدرس تُوزَّع في نشاطها
KEY_NOTE = "مفتاح الإجابة للمعلم وحده ولا يوزَّع."
TITLE = "سير الحصة للمعلم البديل"


@dataclass(frozen=True)
class RunRow:
    stage: str
    minutes: int
    tasks: tuple[str, ...]
    hand_outs: tuple[str, ...] = ()
    graphs: Graphs = field(default=(), hash=False)  # رسوم الأسئلة التي في `tasks` بترتيبها


@dataclass(frozen=True)
class RunSheet:
    lesson: str
    lesson_title: str
    grade: str
    k: int
    n: int
    minutes: int
    objectives: tuple[str, ...]
    rows: tuple[RunRow, ...]
    homework: str
    notes: tuple[str, ...]

    @property
    def heading(self) -> str:
        return f"{self.lesson_title} ({self.lesson})"

    @property
    def period(self) -> str:
        return f"{self.grade} · الحصة {self.k} من {self.n} · {self.minutes} دقيقة"


def objectives_label(count: int) -> str:
    """«الهدفان» لحصة الهدفين (قاعدة هدفين على الأكثر)، و«هدف الحصة» لهدف واحد."""
    return "الهدفين" if count == 2 else "هدف الحصة" if count == 1 else "أهداف الحصة"


def _head(text: str) -> str:
    return text.split("\n", 1)[0].strip()


def _heads(texts: Sequence[str]) -> tuple[str, ...]:
    return tuple(head for head in (_head(text) for text in texts) if head)


def _tasks(sheet: PrepSheet, name: str, strategy: str) -> tuple[str, ...]:
    objectives = sheet.objectives
    if name == "warmup":
        return _heads([sheet.warmup])
    if name == "objectives":
        terms = "، ".join(ar for ar, _ in sheet.terms)
        read = f"يقرأ {objectives_label(len(objectives))} على الطلاب"
        return (read,) + ((f"المصطلحات: {terms}",) if terms else ())
    if name == "direct":
        return _heads([o.teach_activity for o in objectives])
    if name == OTHER_STAGE:  # نشاط حصة غير الدرس: عمل كل صف ثم تقييمه (تعليمات الاختبار ثم الاختبار)
        return _heads([text for o in objectives for text in (o.teach_activity, o.check_activity)])
    if name == "guided":
        return _heads([o.teach_assessment for o in objectives])
    if name == "independent":  # والحصة الأخيرة تقويم صف مراجعتها بعد نشاطها: اختبار الدرس (`QUIZ_STAGE`)
        quiz = [o.check_assessment for o in objectives if o.example is None] if sheet.quiz else []
        return _heads([o.check_activity for o in objectives] + quiz)
    if name == "closing":
        return _heads([sheet.closing])
    return (strategy,) if strategy else ()


def stage_graphs(sheet: PrepSheet, name: str) -> Graphs:
    """رسوم أسئلة المرحلة من خانتها في التحضير: التهيئة والخروج وتقييم التعليم، وغيرها بلا سؤال يُعرض نصه."""
    if name == "warmup":
        return sheet.warmup_graphs
    if name == "guided":
        return tuple(graph for o in sheet.objectives for graph in o.teach_assessment_graphs)
    if name == "closing":
        return sheet.closing_graphs
    return ()


def mentioned_kinds(sheet: PrepSheet) -> tuple[str, ...]:
    """أنواع الأوراق التي يذكرها سير الحصة باسمها فتدخل حزمة البديل: اختبار الدرس في الممارسة المستقلة للحصة الأخيرة
    (`PrepSheet.quiz`)، وورقتا المسارين حين تحملان مسائل مثال معلن مولّدة، وورقة الواجب حين تحمل مسألة مولّدة لمثال معلن أو
    لمثال بلا تمرين واجب (`PrepSheet.named_sheets`). وتمارين التمايز والواجب من الكتاب تُذكر بأرقامها وصفحاتها فلا
    تحتاج ورقة."""
    return ((QUIZ,) if sheet.quiz else ()) + sheet.named_sheets


def left_out_note(sheet: PrepSheet, hand_outs: Sequence[tuple[str, str]]) -> str:
    """سطر ما يذكره سير الحصة من الأوراق ولم يدخل الحزمة، أو "" حين يدخلها كل ما يذكره."""
    handed = {kind for kind, _ in hand_outs}
    titles = [TITLES[kind] for kind in mentioned_kinds(sheet) if kind not in handed]
    return f"ليس في الحزمة: {'، '.join(titles)}." if titles else ""


def _hand_out_stage(sheet: PrepSheet, kind: str) -> str:
    """مرحلة توزيع الورقة: مرحلتها المعروفة إن كانت في الحصة، وإلا أطول مراحلها."""
    names = [stage.name for stage in sheet.stages]
    wanted = HAND_OUT_STAGE.get(kind, OTHER_STAGE)
    if wanted in names or not names:
        return wanted
    return max(sheet.stages, key=lambda stage: stage.minutes).name


def run_sheet(sheet: PrepSheet, hand_outs: Sequence[tuple[str, str]]) -> RunSheet:
    """`hand_outs`: (نوع الورقة، عنوانها) لما في الحزمة بترتيبه؛ النوع غير المعروف ورقة حصة غير الدرس."""
    placed: dict[str, list[str]] = {}
    for kind, title in hand_outs:
        placed.setdefault(_hand_out_stage(sheet, kind), []).append(title)
    rows = tuple(
        RunRow(
            stage.label,
            stage.minutes,
            _tasks(sheet, stage.name, stage.strategy),
            tuple(placed.get(stage.name, ())),
            stage_graphs(sheet, stage.name),
        )
        for stage in sheet.stages
    )
    left_out = left_out_note(sheet, hand_outs)
    return RunSheet(
        lesson=sheet.lesson,
        lesson_title=sheet.lesson_title,
        grade=sheet.grade,
        k=sheet.k,
        n=sheet.n,
        minutes=sheet.minutes,
        objectives=tuple(o.text for o in sheet.objectives if o.text),
        rows=rows,
        homework=sheet.homework,
        notes=((KEY_NOTE,) if hand_outs and sheet.kind == "lesson" else ())
        + ((left_out,) if left_out else ()),
    )
