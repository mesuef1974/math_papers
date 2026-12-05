"""خطة المراجعة (M4.2، قرار المالك 2026-12-05): وقت المراجعة قبل الاختبار يوزَّع على دروس جدول المواصفات بوزن ضعف الشعبة.

نقي بلا Django ولا قاعدة ولا `date.today()`: اليوم يُمرَّر. الحصص المتاحة آخر N أيام تدريس قبل الاختبار من التقويم (حصة
لكل يوم، بلا إغلاق ولا يوم فاقد)، وما مضى منها قبل اليوم يسقط ولا يُعوَّض؛ N افتراضيًا حصص مراجعة نطاق الاختبار في الخطة
الفصلية. وزن الخانة درجتها × ضعفها (1 − نسبة الصحيح)، والخانة التي لم تُقَس تأخذ متوسط ضعف خانات الشعبة المقيسة (وضعفًا
كاملًا إن لم تُقَس أي خانة، فتصير الخطة بوزن الدرجات وحده). وقت الحصص كله بوحدات `UNIT_MINUTES` يوزَّع على الدروس بوزن
مجموع خاناتها بأكبر الباقي، فيساوي المجموع الوقت تمامًا، والتعادل بترتيب الخانة في الجدول. ثم تُرصّ الدروس بالأضعف أولًا في
الحصص بترتيب تواريخها (الدرس قد يمتد إلى الحصة التالية)، والدرس الذي لا ينال وحدة يبقى في القائمة بلا وقت.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction

from .calendar_engine import Closure, Term, teaching_days
from .readiness import Cell, Reading
from .strategies import DEFAULT_PERIOD_MINUTES

UNIT_MINUTES = 5  # أصغر وقت يُعطى لدرس في المراجعة
MIDTERM = "midterm"  # اختبار منتصف الفصل داخل الفصل؛ النهائي وملحقه بعد آخر يوم تدريس

NO_PERIODS = "لا حصص مراجعة مطلوبة لهذا الاختبار"
NO_DAYS = "لا يوم تدريس باقٍ قبل الاختبار"
NO_EXAM_DATE = "لا موعد لاختبار منتصف الفصل في التقويم"
ALL_MASTERED = "خانات الجدول كلها متقنة في الشعبة"


@dataclass(frozen=True)
class CellWeight:
    cell: Cell
    reading: Reading
    weakness: Fraction  # 1 − نسبة الصحيح، أو متوسط ضعف الشعبة حين لم تُقَس

    @property
    def measured(self) -> bool:
        return self.reading.total > 0

    @property
    def weight(self) -> Fraction:
        return self.cell.marks * self.weakness


@dataclass(frozen=True)
class LessonShare:
    lesson: str
    cells: tuple[CellWeight, ...]
    minutes: int

    @property
    def weight(self) -> Fraction:
        return sum((c.weight for c in self.cells), Fraction(0))

    @property
    def measured(self) -> bool:
        """قِيست خانة واحدة منه على الأقل؛ وإلا فوزنه كله من متوسط الشعبة."""
        return any(c.measured for c in self.cells)


@dataclass(frozen=True)
class Block:
    lesson: str
    minutes: int


@dataclass(frozen=True)
class ReviewPeriod:
    day: date
    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class ReviewPlan:
    requested: int  # الحصص المطلوبة (N)
    days: tuple[date, ...]  # أيام التدريس المتاحة منها بعد إسقاط ما مضى
    lessons: tuple[LessonShare, ...]  # دروس الجدول كلها، الأضعف أولًا؛ الدقائق صفر لما لم ينل وحدة
    periods: tuple[ReviewPeriod, ...]  # فارغة حين لا وقت يوزَّع، ومعها السبب
    reason: str = ""

    @property
    def shortfall(self) -> int:
        """حصص مطلوبة مضى يومها فلا تُعوَّض."""
        return self.requested - len(self.days)


def exam_boundary(term: Term, assessment: str) -> date | None:
    """أول يوم لا تُعدّ منه حصة مراجعة: بداية أول إغلاق اختبارات في الفصل لمنتصفه (`None` حين لا إغلاق)، واليوم التالي
    لآخر يوم تدريس في الفصل للنهائي وملحقه (اختباراتهما بعد نهاية الفصل). `term` الفصل كما في التقويم قبل `term_for_plan`."""
    if assessment == MIDTERM:
        starts = sorted(c.start for c in term.closures if c.kind == "exam")
        return starts[0] if starts else None
    return term.end + timedelta(days=1)


def review_days(
    term: Term, before: date, count: int, today: date, extra_closures: Iterable[Closure] = ()
) -> tuple[date, ...]:
    """آخر `count` أيام تدريس قبل `before` (بلا إغلاق الفصل ولا `extra_closures`)، وما كان منها قبل `today` يسقط."""
    if count <= 0:
        return ()
    days = [d for d in teaching_days(term, extra_closures) if d < before]
    return tuple(d for d in days[-count:] if d >= today)


def weigh(readings: Sequence[tuple[Cell, Reading]]) -> list[CellWeight]:
    """ضعف كل خانة: 1 − نسبة الصحيح، والتي لم تُقَس متوسط ضعف المقيسة (1 حين لا مقيسة)."""
    measured = [1 - Fraction(r.correct, r.total) for _, r in readings if r.total]
    prior = sum(measured, Fraction(0)) / len(measured) if measured else Fraction(1)
    return [
        CellWeight(cell, r, 1 - Fraction(r.correct, r.total) if r.total else prior) for cell, r in readings
    ]


def apportion(weights: Sequence[Fraction], units: int) -> list[int]:
    """أكبر الباقي: أعداد صحيحة مجموعها `units` بالضبط بنسبة الأوزان، والتعادل في الباقي بالترتيب. الوزن الصفري لا ينال
    شيئًا، والأوزان كلها صفر أصفار."""
    total = sum(weights, Fraction(0))
    if total <= 0 or units <= 0:
        return [0] * len(weights)
    quotas = [w * units / total for w in weights]
    shares = [math.floor(q) for q in quotas]
    order = sorted(range(len(weights)), key=lambda i: (shares[i] - quotas[i], i))
    for i in order[: units - sum(shares)]:
        shares[i] += 1
    return shares


def _pack(ranked: Sequence[LessonShare], days: Sequence[date], per_period: int) -> tuple[ReviewPeriod, ...]:
    periods: list[ReviewPeriod] = []
    blocks: list[Block] = []
    room = per_period
    for share in ranked:
        units = share.minutes // UNIT_MINUTES
        while units:
            take = min(units, room)
            blocks.append(Block(share.lesson, take * UNIT_MINUTES))
            units, room = units - take, room - take
            if not room:
                periods.append(ReviewPeriod(days[len(periods)], tuple(blocks)))
                blocks, room = [], per_period
    return tuple(periods)


def review_plan(
    readings: Sequence[tuple[Cell, Reading]],
    days: Sequence[date],
    requested: int,
    period_minutes: int = DEFAULT_PERIOD_MINUTES,
    reason: str = "",
) -> ReviewPlan:
    """خطة مراجعة شعبة: `readings` خانات الجدول بترتيبها وقياسها في الشعبة، و`days` أيام الحصص المتاحة مرتبة (حصة لكل
    يوم). `reason` سبب مسبق لخطة فارغة (لا موعد للاختبار)."""
    if period_minutes < UNIT_MINUTES:
        raise ValueError(f"زمن الحصة أقل من {UNIT_MINUTES} دقائق")
    by_lesson: dict[str, list[CellWeight]] = {}
    for weight in weigh(readings):
        by_lesson.setdefault(weight.cell.lesson, []).append(weight)
    days = tuple(sorted(days))
    per_period = period_minutes // UNIT_MINUTES
    weights = [sum((c.weight for c in cells), Fraction(0)) for cells in by_lesson.values()]
    units = apportion(weights, per_period * len(days))
    shares = [
        LessonShare(lesson, tuple(cells), n * UNIT_MINUTES)
        for (lesson, cells), n in zip(by_lesson.items(), units, strict=True)
    ]
    ranked = tuple(sorted(shares, key=lambda s: -s.weight))  # مستقر: التعادل بترتيب الجدول
    if not reason:
        if requested <= 0:
            reason = NO_PERIODS
        elif not days:
            reason = NO_DAYS
        elif not any(units):
            reason = ALL_MASTERED
    periods = () if reason else _pack(ranked, days, per_period)
    return ReviewPlan(requested, days, ranked, periods, reason)
