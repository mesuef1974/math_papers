"""وضع الحصة لشعبة المعلم (قرار المالك 2026-12-11): خطة الحصة بمراحل تحضيره ونصها وأسئلتها، واقتراح دقائق الباقي،
وحفظ تقريرها. لا حالة على الخادم: المؤقت في الواجهة، وكل طلب يعيد بناء الحصة من سجلها بـ `lesson_run.replay`، فالانتقالات
والتحقق من المجال نفسه.

الشعبة تُفحص قبل أي قراءة أخرى (`SectionNotOwnedError`)، والحصة بلا شعبة (قرار المالك 2026-12-13: الزر للمعلم دائمًا ولو
لم يُدخل طلابًا) تعمل بتحضيره كما هو بلا تهيئة شعبة ولا يُحفظ لها تقرير. حصة الدرس مراحلها وحدّاها من تحضير المعلم نفسه (`owner_preps`
بتعديله)، ونصها من ورقته للشعبة بتهيئتها المعتمدة. وحصة غير الدرس (قرار المالك 2026-12-12) مراحلها الثلاث من ورقتها المشتركة
(التهيئة والنشاط والغلق) بلا أسئلة كشف، وتقريرها بمقررها ومفتاح بندها. والأوراق من باقة الحصة كحزمة البديل
(`cover_pack.hand_outs_of`) في النوعين.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from django.contrib.auth.models import AbstractBaseUser

from . import cover_pack, package_build, selectors, services
from .domain.adaptive_prep import effective_warmup
from .domain.check_items import period_items
from .domain.lesson_run import LessonRun, Replan, RunPlan, RunReport, overrun, plan_of, replan, replay, report
from .domain.prep import PeriodPrep
from .domain.prep_sheet import PrepSheet
from .domain.run_content import RunStageContent, run_content, sheet_content
from .domain.run_sheet import run_sheet
from .models import LessonRunRecord

Closed = Sequence[tuple[str, float, bool]]


@dataclass(frozen=True)
class _Period:
    section: str
    prep: PeriodPrep | None  # None لحصة غير الدرس
    sheet: PrepSheet
    preps: tuple[selectors.PreparedPeriod, ...] | None

    @property
    def plan(self) -> RunPlan:
        bounds = {s.name: s.bounds for s in self.prep.stages} if self.prep is not None else None
        return plan_of(self.sheet, bounds)


@dataclass(frozen=True)
class RunView:
    section: str
    plan: RunPlan
    stages: tuple[RunStageContent, ...]
    notes: tuple[str, ...]
    title: str
    kind: str


def _period(owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str) -> _Period:
    section = section.strip()
    if section:
        section, _ = selectors.owned_roster(owner, section)
    other = selectors.non_lesson_sheet_of(course, lesson, k)
    if other is not None:
        return _Period(section, None, other, None)
    preps = selectors.owner_preps(course, owner)
    item = selectors.period_item(course, lesson, k, owner, preps=preps)
    sheet = selectors.teacher_sheet(course, lesson, k, owner, section, preps=preps).sheet
    return _Period(section, item.prep, sheet, preps)


def view(owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str) -> RunView:
    period = _period(owner, course, lesson, k, section)
    package = package_build.view(owner, course, lesson, k, preps=period.preps)
    hand_outs, notes = cover_pack.hand_outs_of(period.sheet, package)
    if period.prep is None:
        stages = sheet_content(run_sheet(period.sheet, hand_outs), period.sheet)
        return RunView(
            period.section, period.plan, stages, notes, period.sheet.lesson_title, period.sheet.kind
        )
    pins = selectors.section_pins(owner, course, lesson, k, period.section) if period.section else ()
    warmup = effective_warmup(period.prep, pins) if pins else None
    stages = run_content(
        period.sheet, run_sheet(period.sheet, hand_outs), period.prep, period_items(period.prep), warmup
    )
    return RunView(period.section, period.plan, stages, notes, period.sheet.lesson_title, period.sheet.kind)


def suggest(
    owner: AbstractBaseUser,
    course: str,
    lesson: str,
    k: int,
    section: str,
    closed: Closed,
    elapsed: float,
    targets: Mapping[str, int] | None = None,
) -> tuple[LessonRun, Replan, bool]:
    """الحصة كما سجّلها العميل، واقتراح دقائق الباقي (أو العجز والفائض)، وتجاوز المرحلة الجارية."""
    plan = _period(owner, course, lesson, k, section).plan
    run, now = replay(plan, closed, elapsed, targets)
    return run, replan(run, now), overrun(run, now)


def save(
    owner: AbstractBaseUser,
    course: str,
    lesson: str,
    k: int,
    section: str,
    started_at: datetime,
    closed: Closed,
) -> tuple[LessonRunRecord | None, bool, RunReport, RunPlan]:
    """يحفظ تقرير الحصة (idempotent ببدايتها): المراحل ومخططها من خطة الخادم، والانتهاء مشتق من عدد المغلقة. وبلا شعبة
    يُعاد الملخص وحده بلا سجل (None)."""
    period = _period(owner, course, lesson, k, section)
    run, _ = replay(period.plan, closed)
    if not period.section:
        return None, False, report(run), period.plan
    record, created = services.save_run_report(
        owner,
        period.section,
        lesson,
        run,
        started_at,
        course=course,
        period=k,
        non_lesson=period.prep is None,
    )
    return record, created, report(run), period.plan
