"""وضع الحصة (قرار المالك 2026-12-11): حالة حصة جارية فوق مراحل التحضير بدقائقها. حتمي، بلا ساعة ولا Django.

المراحل من `PrepSheet.stages` نفسها بترتيبها (ست لحصة الدرس، وثلاث لحصة غير الدرس) فلا مصدر ثانٍ لزمن الحصة، ونص كل
مرحلة (ما يُفعل وما يوزَّع وأسئلتها برسومها) يُقرأ من `run_sheet` بالترتيب نفسه ولا يدخل الحالة ولا التقرير.

الزمن يُمرَّر دائمًا (ثوانٍ، `now`) فلا قراءة لساعة النظام وتُختبر الحصة بمحاكاة. الحالة غير قابلة للتغيير: كل انتقال
يعيد حالة جديدة. ما أُنجز فعلًا يُسجَّل بإغلاق المرحلة (`advance`) أو تخطّيها (`skip`)، و`replan` يقترح دقائق الباقي من
الحصة ضمن حدّي كل مرحلة دون أن يغيّر الحالة، فإن استحال أبلغ بالعجز أو الفائض بقدره ولم يقصّ مرحلة ولم يخمّن، و`adopt`
يعتمد الاقتراح أهدافًا للمراحل الباقية (المخطط في التقرير يبقى دقائق التحضير).

حدّا المرحلة: ما يمرّره المستدعي (`PeriodPrep.stages[].bounds`، تقاطع حدّي المرحلة واستراتيجيتها)، وبلا حدّين من دقيقة
إلى زمن الحصة فلا تُقصّ مرحلة إلى صفر. ويُوسَّعان دائمًا ليحتويا دقائق المرحلة المخططة، فالحصة في وقتها تعيد خطتها كما هي.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from .calendar_engine import PlanningError
from .prep_sheet import PrepSheet
from .strategies import distribute

EPS = 1e-9


class RunError(PlanningError):
    """انتقال غير صالح في الحصة أو زمن ممرَّر أسبق مما سُجّل."""


@dataclass(frozen=True)
class RunStage:
    name: str
    label: str
    minutes: int
    bounds: tuple[int, int]


@dataclass(frozen=True)
class RunPlan:
    period_minutes: int
    stages: tuple[RunStage, ...]


@dataclass(frozen=True)
class ClosedPhase:
    phase: str  # اسم المرحلة (`StageRow.name`)
    planned: int
    actual: float  # دقائق
    skipped: bool


@dataclass(frozen=True)
class LessonRun:
    plan: RunPlan
    started_at: float
    phase_started_at: float
    current: int = 0
    closed: tuple[ClosedPhase, ...] = ()
    targets: tuple[tuple[str, int], ...] = ()  # دقائق معتمدة بـ `adopt` لمراحل باقية

    @property
    def finished(self) -> bool:
        return self.current >= len(self.plan.stages)

    @property
    def stage(self) -> RunStage:
        if self.finished:
            raise RunError("الحصة انتهت: لا مرحلة جارية")
        return self.plan.stages[self.current]

    @property
    def remaining(self) -> tuple[RunStage, ...]:
        return self.plan.stages[self.current :]

    def target(self, stage: RunStage) -> int:
        """دقائق المرحلة المعمول بها: المعتمدة بعد إعادة التوزيع، وإلا المخططة."""
        return dict(self.targets).get(stage.name, stage.minutes)


@dataclass(frozen=True)
class Replan:
    """اقتراح دقائق المراحل الباقية من الآن، أو قدر العجز أو الفائض حين لا توزيع ضمن الحدود."""

    minutes: Mapping[str, int] | None
    left: int  # دقائق الحصة الباقية مقرَّبة إلى الأدنى (لا تقل عن صفر)
    shortfall: int = 0
    surplus: int = 0


@dataclass(frozen=True)
class RunReport:
    finished: bool
    planned_minutes: int
    actual_minutes: float
    phases: tuple[ClosedPhase, ...]

    @property
    def skipped(self) -> tuple[str, ...]:
        return tuple(c.phase for c in self.phases if c.skipped)


def _widen(bounds: tuple[int, int], minutes: int) -> tuple[int, int]:
    lo, hi = bounds
    return min(lo, minutes), max(hi, minutes)


def plan_of(sheet: PrepSheet, bounds: Mapping[str, tuple[int, int]] | None = None) -> RunPlan:
    """مراحل الحصة من ورقة تحضيرها بترتيبها ودقائقها؛ مجموعها زمن الحصة وإلا فالتحضير غير صالح للتشغيل."""
    if not sheet.stages:
        raise RunError("لا مراحل في تحضير الحصة")
    if sum(s.minutes for s in sheet.stages) != sheet.minutes:
        raise RunError(f"مجموع دقائق المراحل لا يساوي زمن الحصة ({sheet.minutes} دقيقة)")
    known = bounds or {}
    stages = tuple(
        RunStage(s.name, s.label, s.minutes, _widen(known.get(s.name, (1, sheet.minutes)), s.minutes))
        for s in sheet.stages
    )
    return RunPlan(sheet.minutes, stages)


def start(plan: RunPlan, now: float) -> LessonRun:
    return LessonRun(plan=plan, started_at=now, phase_started_at=now)


def _since(since: float, now: float) -> float:
    if now < since - EPS:
        raise RunError("الزمن الممرَّر أسبق من بداية المرحلة")
    return max(now - since, 0.0) / 60


def phase_elapsed(run: LessonRun, now: float) -> float:
    return _since(run.phase_started_at, now)


def phase_remaining(run: LessonRun, now: float) -> float:
    """دقائق المرحلة الباقية من دقائقها المعمول بها؛ السالب تجاوز."""
    return run.target(run.stage) - phase_elapsed(run, now)


def overrun(run: LessonRun, now: float) -> bool:
    """المرحلة الجارية تجاوزت دقائقها (المؤقت أحمر)."""
    return not run.finished and phase_remaining(run, now) < -EPS


def time_left(run: LessonRun, now: float) -> float:
    """دقائق الحصة الباقية من بدايتها حتى زمنها الكامل؛ السالب تجاوز لزمن الحصة."""
    return run.plan.period_minutes - _since(run.started_at, now)


def _close(run: LessonRun, now: float, skipped: bool) -> LessonRun:
    stage = run.stage
    closed = ClosedPhase(stage.name, stage.minutes, phase_elapsed(run, now), skipped)
    return replace(run, current=run.current + 1, phase_started_at=now, closed=(*run.closed, closed))


def advance(run: LessonRun, now: float) -> LessonRun:
    """يغلق المرحلة الجارية بما استغرقته فعلًا ويبدأ التالية."""
    return _close(run, now, skipped=False)


def skip(run: LessonRun, now: float) -> LessonRun:
    """يتخطى المرحلة الجارية (تُسجَّل متخطّاة بما استغرقته إن بدأت) ويبدأ التالية."""
    return _close(run, now, skipped=True)


def replan(run: LessonRun, now: float) -> Replan:
    """دقائق المرحلة الجارية (ما بقي منها) فالباقيات، مجموعها ما بقي من زمن الحصة مقرَّبًا إلى الأدنى.

    المثالي دقائق كل مرحلة المعمول بها بنسبة الباقي إلى مجموعها، ثم `distribute` ضمن حدّي كل مرحلة. وما مضى من المرحلة
    الجارية لا يعود: حدّاها يُنقصان بقدره (ولا يقل الأدنى عن صفر).
    """
    if run.finished:
        raise RunError("الحصة انتهت: لا مراحل باقية")
    left = max(math.floor(time_left(run, now) + EPS), 0)
    elapsed = phase_elapsed(run, now)
    bounds: dict[str, tuple[int, int]] = {}
    ideal: dict[str, float] = {}
    for i, s in enumerate(run.remaining):
        lo, hi = s.bounds
        planned = float(run.target(s))
        if i == 0:
            lo = max(0, math.ceil(lo - elapsed - EPS))
            hi = max(lo, math.floor(hi - elapsed + EPS))
            planned = max(planned - elapsed, 0.0)
        bounds[s.name] = (lo, hi)
        ideal[s.name] = planned
    need_min = sum(lo for lo, _ in bounds.values())
    need_max = sum(hi for _, hi in bounds.values())
    if left < need_min:
        return Replan(None, left, shortfall=need_min - left)
    if left > need_max:
        return Replan(None, left, surplus=left - need_max)
    total = sum(ideal.values())
    scale = left / total if total else 0.0
    minutes = distribute({p: v * scale for p, v in ideal.items()}, bounds, left)
    if minutes is None:  # لا يقع: المجموع بين الحدّين فالتوزيع ممكن دائمًا
        raise RunError("تعذّر توزيع الباقي ضمن الحدود")
    return Replan(minutes, left)


def adopt(run: LessonRun, minutes: Mapping[str, int], now: float) -> LessonRun:
    """يعتمد دقائق المراحل الباقية (اقتراح `replan` أو ما يقرّره المعلم): للجارية ما بقي منها من الآن، ولكل باقية
    دقائقها. المفاتيح المراحل الباقية كلها، والمجموع لا يتجاوز ما بقي من الحصة."""
    names = [s.name for s in run.remaining]
    if run.finished or sorted(minutes) != sorted(names):
        raise RunError("الدقائق المعتمدة يجب أن تغطي المراحل الباقية وحدها")
    if any(m < 0 for m in minutes.values()):
        raise RunError("دقائق سالبة")
    if sum(minutes.values()) > max(math.floor(time_left(run, now) + EPS), 0):
        raise RunError("الدقائق المعتمدة تتجاوز ما بقي من الحصة")
    current = names[0]
    elapsed = phase_elapsed(run, now)
    targets = {**dict(run.targets), **minutes}
    targets[current] = math.ceil(minutes[current] + elapsed - EPS)
    return replace(run, targets=tuple(targets.items()))


def replay(
    plan: RunPlan,
    closed: Sequence[tuple[str, float, bool]],
    elapsed: float = 0.0,
    targets: Mapping[str, int] | None = None,
) -> tuple[LessonRun, float]:
    """يعيد بناء حصة جرت من سجل عميلها بلا حالة على الخادم: (اسم المرحلة، ثوانيها، تخطّاها؟) بترتيب الخطة، ثم ثواني
    المرحلة الجارية، ودقائق معتمدة لمراحل باقية. يعيد الحالة و`now` بساعة تبدأ من صفر. الانتقالات من `advance` و`skip`
    نفسيهما، فالاسم الذي لا يطابق مرحلته أو الثواني السالبة أو ما بعد نهاية الحصة `RunError`."""
    run, now = start(plan, 0.0), 0.0
    for name, seconds, skipped in closed:
        if run.finished or name != run.stage.name:
            raise RunError("المراحل المغلقة يجب أن تتبع ترتيب خطة الحصة")
        if seconds < 0:
            raise RunError("زمن مرحلة سالب")
        now += seconds
        run = (skip if skipped else advance)(run, now)
    if elapsed < 0 or (run.finished and elapsed):
        raise RunError("زمن المرحلة الجارية غير صالح")
    now += elapsed
    if targets:
        names = {s.name for s in run.remaining}
        if not set(targets) <= names or any(m < 0 for m in targets.values()):
            raise RunError("الدقائق المعتمدة لمراحل باقية وحدها وغير سالبة")
        run = replace(
            run, targets=tuple((s.name, targets[s.name]) for s in run.remaining if s.name in targets)
        )
    return run, now


def report(run: LessonRun) -> RunReport:
    return RunReport(
        finished=run.finished,
        planned_minutes=run.plan.period_minutes,
        actual_minutes=sum(c.actual for c in run.closed),
        phases=run.closed,
    )
