"""تقرير الطالب الأسبوعي لولي الأمر (M9.2، قرار المالك 2026-12-05). نقي بلا Django ولا قاعدة.

الأسبوع دراسي من الأحد إلى الخميس، ونافذته من الأحد 00:00 إلى الأحد التالي 00:00 بتاريخ إدخال النتيجة الأول (لا تاريخ
للحصة في صف النتيجة)، فإدخال الجمعة والسبت في أسبوعه. لكل درس في الأسبوع مستوى الطالب بعتبات الإتقان نفسها
(`feedback.mastery_level`) والخطأ الأشيع بعبارته، بلا أعداد صحيح وخطأ؛ ولا مستوى قبل `MIN_ANSWERS` إجابات في الدرس
(قرار المالك 2026-12-13): دونها «لم يكتمل القياس» بعدد إجاباته. والورقة خمس مسائل: علاج أكثر أمثلة الأسبوع خطأً
عنده، ثم مراجعة من أمثلة دروس الأسبوع حتى تكتمل.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from apps.papers.domain.generators import ERROR_KINDS
from apps.papers.domain.remedial import (
    RemedialRecipe,
    StudentError,
    Target,
    remedial_recipe,
    review_fill,
)

from .feedback import mastery_level

REPORT_PARTS = 5  # مسائل ورقة الأسبوع (قرار المالك)
SCHOOL_DAYS = 5  # الأحد إلى الخميس
MIN_ANSWERS = 3  # لا حكم بمستوى الدرس لولي الأمر قبلها (قرار المالك 2026-12-13)؛ الحزمة العلاجية لا تتقيد به
UNMEASURED = "unmeasured"
LEVEL_LABELS = {
    "mastered": "أتقنه",
    "developing": "يتقدّم",
    "not_yet": "يحتاج تدريبًا",
    UNMEASURED: "لم يكتمل القياس",
}
_KIND_ORDER = {kind: index for index, kind in enumerate(ERROR_KINDS)}


class WeekError(ValueError):
    """أسبوع التقرير ليس أحدًا أو بعد اليوم."""


def week_of(day: date) -> date:
    """أحد الأسبوع الدراسي الذي فيه اليوم (`weekday`: الاثنين 0 والأحد 6)."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


def check_week(sunday: date, today: date) -> date:
    """أحد الأسبوع كما طلبه المعلم: `WeekError` لغير الأحد أو لأسبوع يبدأ بعد اليوم."""
    if sunday.weekday() != 6:
        raise WeekError("أسبوع التقرير يبدأ يوم الأحد")
    if sunday > today:
        raise WeekError("لا تقرير لأسبوع لم يبدأ بعد")
    return sunday


def week_end(sunday: date) -> date:
    """خميس الأسبوع: آخر أيامه الدراسية، للعرض وحده (النافذة إلى الأحد التالي)."""
    return sunday + timedelta(days=SCHOOL_DAYS - 1)


@dataclass(frozen=True)
class Answer:
    """صف نتيجة للطالب في الأسبوع: الدرس ومثاله وبذرة بنده وصيغته، وهل أصاب ونوع خطئه."""

    lesson: str
    example: int
    seed: int
    variant: str | None
    correct: bool
    error_kind: str = ""

    @property
    def item(self) -> StudentError:
        return StudentError(self.lesson, self.example, self.error_kind, self.seed, self.variant)


@dataclass(frozen=True)
class LessonLine:
    lesson: str
    title: str
    level: str  # mastered | developing | not_yet | unmeasured
    error: str = ""  # عبارة الخطأ الأشيع، فارغة بلا خطأ
    answers: int = 0  # إجاباته في الدرس هذا الأسبوع

    @property
    def label(self) -> str:
        if self.level == UNMEASURED:
            return f"{LEVEL_LABELS[UNMEASURED]} ({answers_phrase(self.answers)})"
        return LEVEL_LABELS[self.level]


def answers_phrase(count: int) -> str:
    """عدد الإجابات بعبارته: «إجابة واحدة» و«إجابتان» وما فوقهما بالعدد."""
    if count == 1:
        return "إجابة واحدة"
    if count == 2:
        return "إجابتان"
    return f"{count} إجابات" if 3 <= count <= 10 else f"{count} إجابة"


def lesson_level(correct: int, answers: int) -> str:
    """مستوى الدرس بعتبتي الإتقان، و`UNMEASURED` قبل `MIN_ANSWERS` إجابات."""
    if answers < MIN_ANSWERS:
        return UNMEASURED
    return mastery_level(correct / answers)


def lesson_order(code: str) -> tuple[tuple[int, int | str], ...]:
    """ترتيب رموز الدروس عدديًا: «1.10» بعد «1.9»."""
    return tuple((0, int(piece)) if piece.isdigit() else (1, piece) for piece in code.split("."))


def common_error(kinds: Iterable[str]) -> str:
    """عبارة الخطأ الأشيع؛ التعادل بترتيب `ERROR_KINDS` فلا يتبدل بين بناءين، والمجهول آخرًا."""
    counted = Counter(kind for kind in kinds if kind)
    if not counted:
        return ""
    kind = min(counted, key=lambda k: (-counted[k], _KIND_ORDER.get(k, len(_KIND_ORDER)), k))
    return ERROR_KINDS.get(kind, "")


def lesson_lines(answers: Iterable[Answer], titles: dict[str, str]) -> list[LessonLine]:
    """سطر لكل درس أجاب فيه الطالب في الأسبوع بترتيب الدرس: مستواه من صحيحه/محاولاته (`lesson_level`) والخطأ الأشيع."""
    by_lesson: dict[str, list[Answer]] = {}
    for answer in answers:
        by_lesson.setdefault(answer.lesson, []).append(answer)
    return [
        LessonLine(
            lesson=code,
            title=titles.get(code, ""),
            level=lesson_level(sum(a.correct for a in rows), len(rows)),
            error=common_error(a.error_kind for a in rows if not a.correct),
            answers=len(rows),
        )
        for code, rows in sorted(by_lesson.items(), key=lambda item: lesson_order(item[0]))
    ]


def week_recipe(course: str, answers: Iterable[Answer], seed: int) -> RemedialRecipe:
    """مسائل ورقة الأسبوع: علاج أخطائه (`remedial_recipe` كما هو) ثم مراجعة حتى `REPORT_PARTS`، أمثلة أصابها أولًا بترتيب
    الدرس ثم التي أخطأ فيها، ببصمات غير بنوده كلها. مثال بلا صيغة ينقص العدد ولا يُسقط التقرير."""
    answers = list(answers)
    errors = [a.item for a in answers if not a.correct]
    recipe = remedial_recipe(course, errors, seed, max_parts=REPORT_PARTS)

    def order(target: Target) -> tuple[tuple[tuple[int, int | str], ...], int]:
        return lesson_order(target[0]), target[1]

    right = sorted({(a.lesson, a.example) for a in answers if a.correct}, key=order)
    wrong = sorted({(a.lesson, a.example) for a in answers if not a.correct}, key=order)
    return review_fill(course, recipe, [a.item for a in answers], [*right, *wrong], REPORT_PARTS)
