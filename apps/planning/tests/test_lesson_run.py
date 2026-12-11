"""وضع الحصة بمحاكاة بزمن مُمرَّر فوق مراحل التحضير: التسجيل والتخطي واقتراح دقائق الباقي ضمن الحدود أو الإبلاغ بالعجز
والفائض، ثم كل حصة في كل مقرر مخطط تُشغَّل بمراحل تحضيرها."""

from dataclasses import dataclass

import pytest

from apps.planning.domain.lesson_run import (
    RunError,
    RunPlan,
    RunStage,
    adopt,
    advance,
    overrun,
    phase_remaining,
    plan_of,
    replan,
    report,
    skip,
    start,
    time_left,
)
from apps.planning.domain.prep import STAGE_BOUNDS, STAGES
from apps.planning.domain.prep_sheet import STAGE_LABELS, StageRow

T0 = 10_000.0


def _at(minutes: float) -> float:
    return T0 + minutes * 60


@dataclass(frozen=True)
class _Sheet:
    """ما يقرؤه `plan_of` من `PrepSheet` وحده: المراحل وزمن الحصة."""

    stages: tuple[StageRow, ...]
    minutes: int


LESSON = _Sheet(tuple(StageRow(name, STAGE_LABELS[name], m, "") for name, m, *_ in STAGES), 45)
PLAN = plan_of(LESSON, STAGE_BOUNDS)
NAMES = [s.name for s in PLAN.stages]


def _run_to(index: int, clock: float = 0.0):
    """حصة أُغلقت مراحلها قبل `index` في وقتها؛ تعيد الحالة والساعة بالدقائق."""
    run = start(PLAN, T0)
    for stage in PLAN.stages[:index]:
        clock += stage.minutes
        run = advance(run, _at(clock))
    return run, clock


def test_plan_takes_the_prep_stages_in_order_with_their_minutes():
    assert NAMES == [name for name, *_ in STAGES]
    assert [s.label for s in PLAN.stages] == [STAGE_LABELS[n] for n in NAMES]
    assert sum(s.minutes for s in PLAN.stages) == PLAN.period_minutes == 45
    assert PLAN.stages[1].bounds == (2, 2)  # الأهداف دقيقتان ثابتتان


def test_on_time_run_records_exactly_the_plan():
    run, clock = _run_to(len(PLAN.stages))
    rep = report(run)
    assert rep.finished and clock == 45 and rep.actual_minutes == pytest.approx(45)
    assert [(c.phase, c.planned, c.actual) for c in rep.phases] == [
        (s.name, s.minutes, s.minutes) for s in PLAN.stages
    ]
    assert not rep.skipped


def test_replan_on_schedule_returns_the_plan_unchanged():
    for i in range(len(PLAN.stages)):
        run, clock = _run_to(i)
        suggestion = replan(run, _at(clock))
        assert suggestion.minutes == {s.name: s.minutes for s in PLAN.stages[i:]}
        assert suggestion.left == 45 - clock and not suggestion.shortfall and not suggestion.surplus


def test_overrun_turns_red_and_suggests_the_rest_within_bounds():
    run, clock = _run_to(2)  # التهيئة والأهداف في وقتهما
    direct = PLAN.stages[2]
    assert not overrun(run, _at(clock + direct.minutes))
    clock += direct.minutes + 4  # التعليم المباشر تجاوز أربع دقائق
    assert overrun(run, _at(clock)) and phase_remaining(run, _at(clock)) == pytest.approx(-4)
    run = advance(run, _at(clock))
    suggestion = replan(run, _at(clock))
    rest = PLAN.stages[3:]
    assert sum(suggestion.minutes.values()) == suggestion.left == 45 - clock
    assert sum(suggestion.minutes.values()) == sum(s.minutes for s in rest) - 4
    for s in rest:
        assert s.bounds[0] <= suggestion.minutes[s.name] <= s.minutes
    # المعلم يعتمد الاقتراح: مؤقت المرحلة الجارية على دقائقه الجديدة، والمخطط في التقرير دقائق التحضير
    run = adopt(run, suggestion.minutes, _at(clock))
    guided = suggestion.minutes["guided"]
    assert phase_remaining(run, _at(clock)) == pytest.approx(guided)
    assert overrun(run, _at(clock + guided + 0.5)) and not overrun(run, _at(clock + guided))
    run = advance(run, _at(clock + guided))
    assert report(run).phases[-1].planned == PLAN.stages[3].minutes
    assert replan(run, _at(clock + guided)).minutes == {s.name: suggestion.minutes[s.name] for s in rest[1:]}


def test_hopeless_overrun_reports_the_shortfall_instead_of_trimming():
    run = advance(start(PLAN, T0), _at(40))  # التهيئة استغرقت 40 دقيقة
    suggestion = replan(run, _at(40))
    need = sum(s.bounds[0] for s in PLAN.stages[1:])
    assert suggestion.minutes is None and suggestion.left == 5 and suggestion.shortfall == need - 5


def test_time_past_the_period_is_all_shortfall():
    run = start(PLAN, T0)
    suggestion = replan(run, _at(50))
    assert time_left(run, _at(50)) == pytest.approx(-5)
    assert suggestion.left == 0 and suggestion.minutes is None
    # ما مضى من التهيئة لا يعود: أدناها صفر
    assert suggestion.shortfall == sum(s.bounds[0] for s in PLAN.stages[1:])


def test_overrun_inside_the_fixed_objectives_stage_gives_it_nothing_more():
    run, clock = _run_to(1)
    suggestion = replan(run, _at(clock + 4))  # الأهداف أربع دقائق بدل دقيقتين
    assert suggestion.minutes["objectives"] == 0
    assert sum(suggestion.minutes.values()) == 45 - (clock + 4)


def test_surplus_is_reported_when_the_remaining_stages_cannot_absorb_the_time():
    run = start(PLAN, T0)
    for _ in PLAN.stages[:-1]:  # كل المراحل قبل الغلق أُغلقت فورًا
        run = advance(run, T0)
    suggestion = replan(run, T0)
    assert suggestion.minutes is None and suggestion.surplus == 45 - PLAN.stages[-1].bounds[1]


def test_skip_marks_the_stage_and_keeps_the_time_it_took():
    run = skip(start(PLAN, T0), _at(1))
    assert report(run).skipped == ("warmup",)
    assert report(run).phases[0].actual == pytest.approx(1)
    assert run.stage.name == "objectives"
    assert sum(replan(run, _at(1)).minutes.values()) == 44


def test_replan_floors_the_fractional_time_left_and_state_is_immutable():
    run = start(PLAN, T0)
    assert replan(run, _at(0.5)).left == 44  # 44.5 دقيقة باقية: لا تُعدّ دقيقة لم تكتمل
    advance(run, _at(5))
    assert run.current == 0 and run.closed == ()


def test_invalid_transitions_raise():
    run = start(PLAN, T0)
    with pytest.raises(RunError):
        advance(run, T0 - 60)  # زمن أسبق من بداية المرحلة
    with pytest.raises(RunError):
        adopt(run, {"warmup": 5}, T0)  # لا يغطي المراحل الباقية
    with pytest.raises(RunError):
        adopt(run, {s.name: s.minutes + 1 for s in PLAN.stages}, T0)  # يتجاوز زمن الحصة
    run, _ = _run_to(len(PLAN.stages))
    for transition in (advance, skip, replan):
        with pytest.raises(RunError):
            transition(run, _at(50))
    with pytest.raises(RunError):
        run.stage


def test_bounds_always_contain_the_planned_minutes_and_default_to_the_whole_period():
    # حصة غير الدرس: غلق عشر دقائق فوق حدّ الغلق في الدرس، ومرحلة نشاط بلا حدّين معروفين
    sheet = _Sheet(
        (
            StageRow("warmup", "التهيئة", 5, ""),
            StageRow("activity", "النشاط", 30, ""),
            StageRow("closing", "الغلق", 10, ""),
        ),
        45,
    )
    plan = plan_of(sheet, STAGE_BOUNDS)
    assert [s.bounds for s in plan.stages] == [(3, 7), (1, 45), (3, 10)]
    assert [s.bounds for s in plan_of(sheet).stages] == [(1, 45), (1, 45), (1, 45)]
    assert replan(start(plan, T0), T0).minutes == {"warmup": 5, "activity": 30, "closing": 10}
    with pytest.raises(RunError, match="زمن الحصة"):
        plan_of(_Sheet(sheet.stages, 40))
    with pytest.raises(RunError):
        plan_of(_Sheet((), 45))


def test_run_plan_is_plain_data():
    assert RunPlan(45, (RunStage("warmup", "التهيئة", 45, (1, 45)),)).stages[0].name == "warmup"


@pytest.mark.django_db
@pytest.mark.usefixtures("loaded_courses")
def test_every_period_of_every_planned_course_runs_on_its_prep_stages():
    from apps.planning.tests.test_cover_pack import _course_sheets

    seen = set()
    for course, lesson, k, sheet in _course_sheets():
        where = (course, lesson, k)
        seen.add(course)
        plan = plan_of(sheet, STAGE_BOUNDS)
        assert [s.name for s in plan.stages] == [s.name for s in sheet.stages], where
        assert sum(s.minutes for s in plan.stages) == plan.period_minutes == sheet.minutes, where
        run, clock = start(plan, T0), 0
        for i, stage in enumerate(plan.stages):
            assert replan(run, _at(clock)).minutes == {s.name: s.minutes for s in plan.stages[i:]}, where
            clock += stage.minutes
            run = advance(run, _at(clock))
        assert report(run).finished and report(run).actual_minutes == pytest.approx(sheet.minutes), where
    assert len(seen) >= 2
