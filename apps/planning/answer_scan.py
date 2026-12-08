"""تصحيح ورقة تظليل التجريبي من صورتها لمعلمها (M7.2 ج، قرارات المالك 2026-12-06 و2026-12-08).

الترتيب: الصورة إلى الورقة المصحَّحة ورمزها (`sheet_reader.locate`)، ثم الرمز إلى وصفته ونسخته المطبوعة
(`selectors.read_sheet` نفسه الذي يتحقق من البصمة)، ثم عدد الأسئلة الموضوعية ومفتاحها من تلك النسخة كما تبنيها
الطباعة (`PaperOut` ثم `answer_sheets.rows`، مصدر خانات ورقة التظليل نفسه)، ثم قراءة دوائر أول خاناتها والتصحيح.

لا يكتب شيئًا: لا نتيجة ولا سجل تدقيق ولا ملف (الكتابة في `ItemResult` وصفحة التصوير لـ M7.3، والمهمة الخلفية بعد
هذا). الصورة تُقرأ في الذاكرة ولا تُحفظ ولا تدخل النتيجة. كل فشل إحالة بسببها: الرمز المرفوض لأي سبب
`code_rejected` واحد، فلا يكشف طالبًا لمعلم آخر ولا ورقة حُذفت.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.contrib.auth.models import AbstractBaseUser

from apps.papers import sheet_code
from apps.papers.api import PaperOut
from apps.papers.domain import answer_grid, answer_sheets
from apps.papers.domain.sheet_reader import MESSAGES, Mark, MarkState, Reason, Referral, locate, read_marks
from apps.papers.sheet_code import InvalidSheetCodeError, SavedCopy

from . import selectors


@dataclass(frozen=True)
class QuestionScan:
    number: int  # رقم السؤال المطبوع
    state: MarkState
    chosen: int | None  # الخيار المقروء (0 = A) للمجاب وحده
    answer: int  # الخيار الصحيح من مفتاح النسخة (-1 بلا خيار)
    correct: bool
    scores: tuple[float, ...]  # درجة كل دائرة، للمراجعة والمعايرة


@dataclass(frozen=True)
class SheetScan:
    """نتيجة الورقة: مصحَّحة (`referral` فارغ) أو محالة بسببها؛ والمحالة بالالتباس تحمل قراءة أسئلتها كلها."""

    referral: Reason | None
    student: int | None = None  # رقم صف `SectionStudent` الداخلي
    paper: int | None = None  # رقم `SavedPaper`
    form: str | None = None
    questions: tuple[QuestionScan, ...] = ()

    @property
    def message(self) -> str:
        return MESSAGES[self.referral] if self.referral else ""

    @property
    def score(self) -> int:
        return sum(q.correct for q in self.questions)

    @property
    def total(self) -> int:
        return len(self.questions)

    @property
    def ambiguous(self) -> tuple[int, ...]:
        return tuple(q.number for q in self.questions if q.state is MarkState.AMBIGUOUS)


def _question(number: int, answer: int, mark: Mark) -> QuestionScan:
    correct = mark.state is MarkState.ANSWERED and mark.option == answer
    return QuestionScan(number, mark.state, mark.option, answer, correct, mark.scores)


def scan_sheet(owner: AbstractBaseUser, image: bytes) -> SheetScan:
    """ورقة تظليل التجريبي المصوَّرة مصحَّحة بمفتاح نسختها المطبوعة، أو محالة بسببها."""
    page = locate(image)
    if isinstance(page, Referral):
        return SheetScan(page.reason)
    try:
        recipe, printed = selectors.read_sheet(owner, page.code)
    except InvalidSheetCodeError:
        return SheetScan(Reason.CODE_REJECTED)
    if not isinstance(recipe, SavedCopy) or recipe.kind != sheet_code.EXAM or printed is None:
        return SheetScan(Reason.NOT_ANSWER_SHEET)
    rows = answer_sheets.rows(PaperOut.model_validate(printed).dict())
    if not rows or len(rows) > answer_grid.CAPACITY:
        return SheetScan(Reason.NOT_ANSWER_SHEET)
    marks = read_marks(page, len(rows))
    questions = tuple(
        _question(number, answer, mark) for (number, answer), mark in zip(rows, marks, strict=True)
    )
    referral = Reason.AMBIGUOUS if any(q.state is MarkState.AMBIGUOUS for q in questions) else None
    return SheetScan(referral, recipe.student, recipe.paper, recipe.form, questions)
