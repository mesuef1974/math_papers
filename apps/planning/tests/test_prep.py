"""تحضير حصص العاشر الـ48 (المرحلة 2 من docs/lesson_prep_plan.md): التوزيع والاشتقاق والمعايير T1 إلى T13.

حصص العاشر تجتاز المعايير الحاجبة كلها، وكل مثال أساسي في حصة واحدة، وكل معيار حاجب يُشغَّل على حالة فاشلة. النصوص والاعتماد والمقاطع معلَّقة لا فاشلة حتى يُعتمد ملف الوحدة.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field, fields, replace

import pytest

from apps.curriculum.courses import GRADE10_SLUG, GRADE12_S2_SLUG, GRADE12_SLUG
from apps.knowledge.domain.book_numbers import annotate
from apps.knowledge.domain.course_index import (
    AnalysisRow,
    ExampleIndex,
    LessonIndex,
    TaskGuide,
    VocabularyCount,
)
from apps.knowledge.domain.unit_prep import AuthoredObjective, LessonObjectives, UnitPrep, unit_problems
from apps.papers.services import lessons_offering_error_spotting
from apps.planning.domain.deck import _period_example_notes
from apps.planning.domain.prep import (
    DIFFERENTIATION_SIZE,
    DIGEST_OMITS_DEFAULT,
    EXIT_STRATEGY,
    FIND_ERROR_STRATEGY,
    GENERATED_PRACTICE,
    PERIOD_MINUTES,
    STAGE_NAMES,
    Classwork,
    ExitTicket,
    PeriodPrep,
    PrepError,
    PrepExample,
    Recall,
    TeacherEdit,
    _digest_payload,
    _stages,
    allocate,
    build_prep,
    derived_paths,
    lesson_blooms,
    lesson_examples,
    parse_ranges,
    prep_digest,
    recall_for,
)
from apps.planning.domain.prep_checks import (
    BLOCKING,
    FAIL,
    PASS,
    PENDING,
    blocking_failures,
    check_prep,
    t1_coverage,
    t2_objectives,
    t2b_chain,
    t2c_approval,
    t3_standards,
    t4_classwork,
    t5_progression,
    t6_time,
    t7_assessment,
    t8_differentiation,
    t9_homework,
    t10_recall,
    t11_load,
    t12_last_period,
    t13_closed_fields,
)
from apps.planning.domain.strategies import LessonProfile, load_library
from apps.planning.selectors import lesson_preps

LIBRARY = {s.slug: s for s in load_library()}
APPROVED_UNITS = {1, 2, 3}  # وحدات العاشر التي اعتمد المالك نصوصها (prep/unit-<n>.json)
DRAFT_UNITS: set[int] = set()  # وحدات كُتبت نصوصها ولم تُعتمد بعد: T2c يحجبها وحده


@pytest.fixture
def preps(loaded_courses):
    return lesson_preps(GRADE10_SLUG)


def _prep(preps, lesson, k):
    return next(p.prep for p in preps if p.prep.lesson == lesson and p.prep.k == k)


# ---- الحصص الـ48 ----


def test_48_lesson_periods_pass_every_blocking_criterion(preps):
    assert len(preps) == 48
    failures = {}
    for row in preps:
        for result in blocking_failures(row.checks):
            if result.code == "T2c" and row.prep.unit in DRAFT_UNITS:
                continue  # المسودة لا يرفع حجبها إلا اعتماد المالك
            failures.setdefault((row.prep.lesson, row.prep.k), []).append(result)
    assert failures == {}


def test_every_core_example_sits_in_exactly_one_period(preps):
    placed: dict[str, list[int]] = {}
    for row in preps:
        placed.setdefault(row.prep.lesson, []).extend(e.n for e in row.prep.examples)
    for lesson, numbers in placed.items():
        assert len(numbers) == len(set(numbers)), lesson
        core = {e.n for e in _prep(preps, lesson, 1).examples} | set(numbers)
        assert sorted(numbers) == sorted(core), lesson
    assert placed["1.1"] == [1, 2, 3, 4, 5]
    assert placed["2.5"] == [1, 2, 3, 4]  # المثال 5 إثرائي
    assert placed["3.3"] == [3, 4, 5]  # المثالان 1 و2 إثرائيان


def test_every_criterion_is_reported_and_texts_are_pending_not_failing(preps):
    for row in preps:
        codes = [r.code for r in row.checks]
        assert set(codes) == BLOCKING | {"T9"} and len(codes) == len(set(codes))
        by = {r.code: r for r in row.checks}
        unit = row.prep.unit
        written = unit in APPROVED_UNITS | DRAFT_UNITS
        assert by["T2c"].status == (
            PASS if unit in APPROVED_UNITS else FAIL if unit in DRAFT_UNITS else PENDING
        )
        assert by["T2"].status == (PASS if row.prep.is_last or written else PENDING)
        if not row.prep.is_last:
            assert by["T2b"].status in (PENDING, FAIL)


def test_last_period_carries_the_quiz_and_at_most_one_new_example(preps):
    """هدفان للحصة على الأكثر؛ والأخيرة باختبار الدرس وتدريبات الدرس كله، وبهدف واحد حين تمتلئ ما قبلها (قرار المالك 2026-11-30)."""
    for row in preps:
        p = row.prep
        if p.is_last:
            assert len(p.examples) == len(p.objectives) <= 1 and p.quiz and p.exit_ticket is None
            assert p.practice_examples == p.review and set(p.examples) <= set(p.review)
        else:
            assert 1 <= len(p.objectives) <= 2 and not p.quiz and p.exit_ticket is not None


def test_five_example_lessons_split_two_two_one(preps):
    sizes: dict[str, list[int]] = {}
    for row in preps:
        sizes.setdefault(row.prep.lesson, []).append(len(row.prep.examples))
    assert {lesson for lesson, s in sizes.items() if s[-1]} == {"1.1", "1.2", "3.4"}
    for lesson in ("1.1", "1.2", "3.4"):
        assert sizes[lesson] == [2, 2, 1]
        last = _prep(preps, lesson, 3)
        assert [c.example for c in last.classwork] == [5] and last.objectives[0].example == 5


def test_stages_follow_gradual_release_and_sum_to_45(preps):
    for row in preps:
        stages = row.prep.stages
        assert tuple(s.name for s in stages) == STAGE_NAMES
        assert sum(s.minutes for s in stages) == PERIOD_MINUTES


def _stage_strategy(
    profile: LessonProfile,
    stage: str,
    k: int = 2,
    *,
    exit_card: bool = True,
    error_spotting: bool = True,
    forced: dict[str, str] | None = None,
) -> str | None:
    stages = _stages(
        tuple(LIBRARY.values()),
        profile,
        max(profile.dok),
        chosen_by_teacher=forced,
        k=k,
        exit_card=exit_card,
        error_spotting=error_spotting,
    )
    return next(s.strategy for s in stages if s.name == stage)


EVALUATING = LessonProfile(bloom=frozenset({"تحليل", "تقويم"}), dok=frozenset({1, 2, 3}))


def test_stage_strategies_follow_objective_bloom_with_dok():
    """بلوم أهداف الدرس يدخل اختيار استراتيجية المرحلة مع DOK بالدرجة نفسها التي يرتّب بها المنتقي (`strategies.score`)."""
    depths = frozenset({1, 2, 3})
    applying = LessonProfile(bloom=frozenset({"تطبيق"}), dok=depths)
    assert {_stage_strategy(applying, "independent", k) for k in (1, 2, 3)} == {
        "practice-graded-independent",
        "practice-partner-roles",
    }
    assert [_stage_strategy(EVALUATING, "independent", k) for k in (2, 3, 4)] == [FIND_ERROR_STRATEGY] * 3


def test_tied_strategies_rotate_between_the_lesson_periods():
    """قرار المالك 2026-12-13: المتعادلة في الدرجة تتناوب بترتيب الحصة لا حسمًا أبجديًا واحدًا، و«ابحث عن الخطأ» آخرها."""
    plain = LessonProfile(dok=frozenset({1, 2, 3}))
    picks = [_stage_strategy(plain, "independent", k) for k in (1, 2, 3, 4)]
    assert picks == [
        "practice-graded-independent",
        "practice-partner-roles",
        FIND_ERROR_STRATEGY,
        "practice-graded-independent",
    ]
    assert [_stage_strategy(plain, "independent", k) for k in (1, 2, 3, 4)] == picks  # حتمي


def test_find_the_error_waits_for_a_later_period_of_a_spotting_course():
    """قرار المالك 2026-12-13: لا «ابحث عن الخطأ» في الحصة الأولى ولا في مقرر بلا صيغة «اكتشف الخطأ» ولو كانت الأنسب."""
    assert _stage_strategy(EVALUATING, "independent", 1) != FIND_ERROR_STRATEGY
    assert _stage_strategy(EVALUATING, "independent", 2, error_spotting=False) != FIND_ERROR_STRATEGY
    assert _stage_strategy(EVALUATING, "independent", 2) == FIND_ERROR_STRATEGY


def test_closing_strategy_follows_the_exit_card():
    """«بطاقة الخروج» للحصة التي لها بطاقة خروج وحدها ولو فاقتها غيرها درجة، والأخيرة بلا بطاقة لا تأخذها (قرار المالك
    2026-12-13: غلق الحصة الأخيرة لا يقول «يطرح سؤال الخروج ويفرز البطاقات»)."""
    for k in (1, 2, 3):
        assert _stage_strategy(EVALUATING, "closing", k) == EXIT_STRATEGY
        assert _stage_strategy(EVALUATING, "closing", k, exit_card=False) != EXIT_STRATEGY


def test_teacher_choice_is_not_limited_by_the_derivation_rules():
    """قيود الاشتقاق لا تمس اختيار المعلم المحفوظ، فلا يصير تعديله `invalid`."""
    forced = {"independent": FIND_ERROR_STRATEGY, "closing": EXIT_STRATEGY}
    for stage, slug in forced.items():
        assert (
            _stage_strategy(EVALUATING, stage, 1, exit_card=False, error_spotting=False, forced=forced)
            == slug
        )


@pytest.mark.parametrize("course", [GRADE10_SLUG, GRADE12_SLUG, GRADE12_S2_SLUG])
def test_derivation_rules_hold_in_every_planned_period(loaded_courses, course):
    """كل حصة دروس مخططة تُبنى، وغلقها «بطاقة الخروج» إن كانت لها بطاقة وإلا غيرها، و«ابحث عن الخطأ» لا في الحصة الأولى
    ولا في مقرر بلا صيغة «اكتشف الخطأ»؛ والمتعادلة لا تملأ مرحلة في كل حصص المقرر بحسم أبجدي."""
    spotting = bool(lessons_offering_error_spotting(course))
    rows = lesson_preps(course)
    assert rows
    picked: dict[str, set[str]] = {}
    for row in rows:
        p = row.prep
        stages = {s.name: s.strategy for s in p.stages}
        where = (course, p.lesson, p.k)
        assert (stages["closing"] == EXIT_STRATEGY) == (p.exit_ticket is not None), where
        if p.k == 1 or not spotting:
            assert stages["independent"] != FIND_ERROR_STRATEGY, where
        for name in (
            "independent",
            "closing",
        ):  # تتعادل فيهما استراتيجيات في كل مقرر مخطط؛ الشرح بلا تعادل في العاشر
            picked.setdefault(name, set()).add(stages[name] or "")
    assert all(len(slugs) > 1 for slugs in picked.values()), picked


def test_lesson_blooms_skip_unclassified_objectives(preps):
    from apps.knowledge.selectors import course_index

    lesson = next(x for x in course_index(GRADE10_SLUG).lessons if x.lesson == "1.4")
    assert lesson_blooms(lesson) == {"تطبيق", "فهم"}
    assert lesson_blooms(lesson.model_copy(update={"objectives_bloom": ["unclassified"]})) == frozenset()


def test_recall_links_each_period_to_what_came_before(preps):
    assert _prep(preps, "1.1", 1).recall == Recall("prior_knowledge")
    assert _prep(preps, "1.2", 1).recall == Recall("previous_lesson", "1.1")
    assert _prep(preps, "1.3", 2).recall == Recall("previous_period", k=1)
    # 1.3: حصتان في الأسبوع 2 ثم الثالثة في الأسبوع 3 بعد انقطاع
    assert _prep(preps, "1.3", 3).recall == Recall("exit_review", k=2)


def test_derivation_is_deterministic(preps):
    from apps.planning.selectors import lesson_preps as again

    assert [r.prep for r in preps] == [r.prep for r in again(GRADE10_SLUG)]


# ---- التوزيع ----


def test_allocate_keeps_order_caps_two_and_fills_the_last_period_only_on_overflow():
    assert allocate([(1, 1), (2, 4), (3, 4), (4, 1), (5, 9)], 3) == ((1, 2), (3, 4), (5,))
    assert allocate([(1, 1), (2, 4), (3, 4), (4, 1)], 3) == ((1, 2), (3, 4), ())
    assert allocate([(1, 2), (2, 2), (3, 2), (4, 2)], 4) == ((1, 2), (3,), (4,), ())


@pytest.mark.parametrize(("count", "n"), [(6, 3), (1, 3), (2, 1)])
def test_allocate_refuses_impossible_splits(count, n):
    with pytest.raises(PrepError):
        allocate([(i, 1) for i in range(1, count + 1)], n)


def test_parse_ranges_reads_task_guide_spans():
    assert parse_ranges("10-12, 15 , 20–21، 23") == {10, 11, 12, 15, 20, 21, 23}


# ---- كل معيار حاجب على حالة فاشلة ----


@pytest.fixture
def middle(preps):
    return _prep(preps, "2.3", 1)


@pytest.fixture
def last(preps):
    return _prep(preps, "2.3", 4)


def _fails(result):
    assert result.status == FAIL, result
    return result


def test_t1_fails_on_a_missing_or_doubled_example(preps):
    lesson = [r.prep for r in preps if r.prep.lesson == "2.3"]
    core = [e.n for p in lesson for e in p.examples]
    assert t1_coverage(lesson, core).status == PASS
    _fails(t1_coverage(lesson[1:], core))
    _fails(t1_coverage([lesson[0], *lesson], core))
    rich = replace(lesson[0], examples=(*lesson[0].examples, replace(lesson[0].examples[0], n=9)))
    assert "إثرائي" in _fails(t1_coverage([rich, *lesson[1:]], core, enrichment=[9])).details[0]
    flagged = replace(
        rich, examples=(*lesson[0].examples, replace(lesson[0].examples[0], n=9, extension=True))
    )
    assert t1_coverage([flagged, *lesson[1:]], core, enrichment=[9]).status == PASS


def test_t2_fails_on_bad_verb_empty_part_or_missing_objective(middle):
    o = middle.objectives[0]
    _fails(t2_objectives(replace(middle, objectives=(replace(o, verb="يفهم"), *middle.objectives[1:]))))
    _fails(t2_objectives(replace(middle, objectives=middle.objectives[1:])))
    texts = {
        "audience": "الطالب",
        "behavior": "يحسب",
        "condition": "",
        "criterion": "بلا خطأ",
        "source": "authored",
    }
    _fails(t2_objectives(replace(middle, objectives=(replace(o, **texts), *middle.objectives[1:]))))
    full = tuple(
        replace(
            x,
            audience="الطالب",
            behavior=f"{x.verb} القيمة",
            condition="من معادلة",
            criterion="صحيحًا",
            source="authored",
        )
        for x in middle.objectives
    )
    assert t2_objectives(replace(middle, objectives=full)).status == PASS


def test_t2b_fails_without_training_generator_or_clip(middle):
    e = middle.examples[0]
    no_gen = replace(middle, examples=(replace(e, has_generator=False), *middle.examples[1:]))
    _fails(t2b_chain(no_gen))
    no_work = replace(middle, classwork=tuple(c for c in middle.classwork if c.example != e.n))
    _fails(t2b_chain(no_work))
    no_clip = replace(middle, examples=tuple(replace(x, continuations=0) for x in middle.examples))
    _fails(t2b_chain(no_clip))
    clips = replace(middle, examples=tuple(replace(x, continuations=1) for x in middle.examples))
    assert t2b_chain(clips).status == PENDING  # «جرّب» وحده معلَّق
    assert t2b_chain(middle).status == PENDING


def test_t2c_fails_on_a_draft_unit(middle):
    assert t2c_approval(replace(middle, unit_status=None)).status == PENDING
    _fails(t2c_approval(replace(middle, unit_status="draft")))
    assert t2c_approval(replace(middle, unit_status="approved")).status == PASS


def test_t3_fails_when_a_standard_is_lost(preps):
    lesson = [r.prep for r in preps if r.prep.lesson == "1.3"]
    standards = lesson[0].standards
    assert t3_standards(lesson, standards).status == PASS
    _fails(t3_standards([replace(p, standards=standards[:1]) for p in lesson], standards))


def test_t4_fails_on_missing_or_foreign_classwork(middle):
    e = middle.examples[0]
    _fails(t4_classwork(replace(middle, classwork=tuple(c for c in middle.classwork if c.example != e.n))))
    _fails(t4_classwork(replace(middle, classwork=(*middle.classwork, Classwork(99, 1, (1,))))))
    _fails(t4_classwork(replace(middle, homework=(*middle.homework, 99))))


def test_t5_fails_on_falling_depth(middle):
    falling = (Classwork(1, 2, (1,)), Classwork(2, 1, (2,)))
    _fails(t5_progression(replace(middle, classwork=falling)))


def test_t6_fails_on_wrong_total_order_or_bounds(middle):
    s = middle.stages
    _fails(t6_time(replace(middle, stages=(replace(s[0], minutes=s[0].minutes + 1), *s[1:])), LIBRARY))
    _fails(t6_time(replace(middle, stages=(s[1], s[0], *s[2:])), LIBRARY))
    moved = (replace(s[0], minutes=s[0].minutes + 6), replace(s[1], minutes=s[1].minutes), *s[2:4],
             replace(s[4], minutes=s[4].minutes - 6), s[5])  # fmt: skip
    _fails(t6_time(replace(middle, stages=moved), LIBRARY))
    _fails(
        t6_time(
            replace(middle, stages=(*s[:2], replace(s[2], strategy="close-exit-ticket"), *s[3:])), LIBRARY
        )
    )


def test_t7_fails_without_formative_check_or_valid_exit(middle):
    _fails(t7_assessment(replace(middle, formative=())))
    _fails(t7_assessment(replace(middle, exit_ticket=None)))
    _fails(t7_assessment(replace(middle, exit_ticket=ExitTicket(99, 1))))
    _fails(t7_assessment(replace(middle, exit_ticket=replace(middle.exit_ticket, dok=4))))


def test_t8_fails_on_empty_or_off_guide_lists(middle):
    """والرسالة باسم القائمة كما يقرؤه المعلم (`LIST_LABELS`) لا باسمها في الشيفرة."""
    assert _fails(t8_differentiation(replace(middle, basic=()))).details == ("المسار الأساسي: فارغ",)
    off = _fails(t8_differentiation(replace(middle, advanced=(*middle.advanced, 99)))).details
    assert off == ("المسار المتقدم: خارج دليل المهام أو أمثلة الحصة [99]",)


def test_t9_wants_one_exercise_per_objective(middle):
    assert t9_homework(middle).status == PASS
    assert len(middle.homework) == len(middle.practice_examples)
    for homework in ((), (*middle.homework, *middle.basic)):
        result = t9_homework(replace(middle, homework=homework))
        assert result.status == FAIL and not result.blocking


def test_t10_fails_on_wrong_recall(middle, preps):
    _fails(t10_recall(replace(middle, recall=Recall("prior_knowledge")), "2.2", False))
    later = _prep(preps, "2.3", 2)
    after_break = later.recall.kind == "exit_review"
    assert t10_recall(later, "2.2", after_break).status == PASS
    _fails(t10_recall(later, "2.2", not after_break))


def test_t11_fails_on_three_objectives_or_unbalanced_load(preps):
    lesson = [r.prep for r in preps if r.prep.lesson == "1.1"]
    assert t11_load(lesson).status == PASS  # ممتلئ (2 و2 و1): توزيعه وحيد فلا يُحاسب على موازنته
    crowded = replace(lesson[0], objectives=(*lesson[0].objectives, lesson[1].objectives[0]))
    _fails(t11_load([crowded, *lesson[1:]]))
    # مثال في الأخيرة وحصة قبلها لم تمتلئ
    _fails(t11_load([replace(lesson[0], examples=lesson[0].examples[:1]), *lesson[1:]]))
    # 2.5 (1 و1 و2): حمل الحصة الثالثة يتجاوز أثقل مثال وأفضل بديل يتيحه السقف (2 و1 و1)
    free = [r.prep for r in preps if r.prep.lesson == "2.5"]
    assert [len(p.examples) for p in free] == [1, 1, 2, 0] and t11_load(free).status == PASS
    light = [replace(p, examples=tuple(replace(e, weight=1) for e in p.examples)) for p in free[:2]]
    heavy = replace(free[2], examples=tuple(replace(e, weight=40) for e in free[2].examples))
    _fails(t11_load([*light, heavy, free[3]]))


def test_t12_fails_on_new_example_or_missing_quiz(last, middle):
    depths = last.quiz
    assert t12_last_period(last, depths).status == PASS
    assert t12_last_period(replace(last, examples=middle.examples[:1]), depths).status == PASS
    _fails(t12_last_period(replace(last, examples=middle.examples[:2]), depths))
    _fails(t12_last_period(replace(last, quiz=()), depths))
    _fails(t12_last_period(replace(middle, quiz=depths), depths))


def test_t13_fails_on_free_text(middle):
    o = middle.objectives[0]
    guide_text = replace(o, audience="x", behavior="y", condition="z", criterion="w", source="index")
    _fails(t13_closed_fields(replace(middle, objectives=(guide_text, *middle.objectives[1:])), LIBRARY))
    _fails(t13_closed_fields(replace(middle, standards=("نص معيار من الدليل",)), LIBRARY))
    _fails(
        t13_closed_fields(
            replace(middle, stages=(replace(middle.stages[0], strategy="free"), *middle.stages[1:])), LIBRARY
        )
    )
    _fails(t13_closed_fields(replace(middle, sources={"objectives": "guide"}), LIBRARY))


# ---- درس بلا دليل مهام (الثاني عشر): الصفي من صفوف try، والتمايز والواجب من صفوف practice ----

TRY = {1: (1, [1]), 2: (2, [2]), 3: (3, [3])}  # مثال → (عمقه، تمرين «حاول أن تحل»)
PRACTICE = {1: [10, 11, 12, 13], 2: [14, 15, 16, 17, 18], 3: [20, 21, 22, 23, 24, 25, 26]}


def _unguided(practice=True, guide=None):
    rows = [AnalysisRow(example=n, dok=d, exercises=ex) for n, (d, ex) in TRY.items()]
    if practice:
        rows += [
            AnalysisRow(example=n, dok=TRY[n][0], exercises=ex, kind="practice") for n, ex in PRACTICE.items()
        ]
    lesson = LessonIndex(
        lesson="1.1",
        unit=1,
        examples=[ExampleIndex(n=n) for n in TRY],
        analysis=rows,
        exercises_total=26,
        task_guide=guide,
        quiz_depths=[1, 2],
        vocabulary=VocabularyCount(new=0, review=0),
    )
    examples = lesson_examples(lesson, "g12-like", generators=TRY)
    groups = allocate([(e.n, e.weight) for e in examples], 3)
    preps = [
        build_prep(
            course="g12-like",
            lesson=lesson,
            examples=examples,
            groups=groups,
            k=k,
            recall=recall_for(k, None, False),
            library=list(LIBRARY.values()),
        )
        for k in (1, 2, 3)
    ]
    return lesson, examples, preps


def _checks(lesson, prep):
    return check_prep(prep, LIBRARY, previous_lesson=None, after_break=False, quiz_depths=lesson.quiz_depths)


def test_unguided_lesson_trains_from_try_rows_and_differentiates_from_practice_rows():
    lesson, examples, preps = _unguided()
    # الوزن والتوزيع من صفوف try وحدها، وعمق المثال لا يتغير بصف practice
    assert [(e.weight, e.max_dok) for e in examples] == [(1, 1), (2, 2), (3, 3)]
    assert [tuple(e.n for e in p.examples) for p in preps] == [(1, 2), (3,), ()]
    tried = {x for _, ex in TRY.values() for x in ex}
    for prep in preps:
        assert {x for c in prep.classwork for x in c.exercises} <= tried
        assert bool(prep.classwork) == bool(prep.examples)
        own = {x for e in prep.practice_examples for x in PRACTICE[e.n]}
        for numbers in (prep.basic, prep.advanced, prep.homework):
            assert numbers and set(numbers) <= own, (prep.k, numbers)
        assert not set(prep.homework) & {*prep.basic, *prep.advanced}
        assert blocking_failures(_checks(lesson, prep)) == ()
    first, second, last = preps
    # الواجب تمرين لكل مثال يُحجز قبل المسارين؛ الأساسي من أمثلة عمقها 1-2، والمتقدم من أعلى عمق في الدرس
    assert (first.homework, second.homework, last.homework) == ((10, 14), (20,), (10, 14, 20))
    assert (last.basic, last.advanced) == ((11, 12, 13), (21, 22, 23))
    assert last.task_guide == (frozenset(range(10, 19)), frozenset(range(20, 27)))
    assert (first.basic, first.advanced) == ((11, 12, 13), (15, 16, 17))
    # حصة كل أمثلتها فوق العمق 2: الأساسي من أدناها، والمتقدم يقدّم ما لم يأخذه الأساسي
    assert (second.basic, second.advanced) == ((21, 22), (23, 24))
    assert {r.code: r.status for r in _checks(lesson, first)}["T9"] == PASS


def test_unguided_lesson_without_practice_rows_still_fails_t8():
    lesson, _, preps = _unguided(practice=False)
    for prep in preps:
        assert not prep.basic and not prep.advanced and not prep.homework
        assert "T8" in {r.code for r in blocking_failures(_checks(lesson, prep))}


def test_declared_example_passes_t8_and_t9_by_generated_problems(monkeypatch):
    """مثال معلن في `GENERATED_PRACTICE` (قرار المالك 2026-12-07): في حصته وفي الأخيرة التي تراجعه، وأرقام الكتاب تبقى
    فارغة. لا يحجب T8 حصته ولا ينبّه T9 له، والمثال غير المعلن في الدرس نفسه يبقى حاجبًا؛ ومثال معلن ليس في الحصة يفشل T8."""
    monkeypatch.setitem(GENERATED_PRACTICE, "g12-like", {"1.1": frozenset({3})})
    lesson, _, preps = _unguided(practice=False)
    first, second, last = preps
    assert (first.generated_practice, second.generated_practice, last.generated_practice) == ((), (3,), (3,))
    assert not second.basic and not second.advanced and not second.homework and second.has_homework
    by = {r.code: r for r in _checks(lesson, second)}
    assert by["T8"].status == PASS and by["T9"].status == PASS
    assert "T8" in {r.code for r in blocking_failures(_checks(lesson, first))}
    # المثالان غير المعلنين بلا صف practice واجبهما مسألة مولّدة (قرار المالك 2026-12-08) فلا ينبّه T9، والمعلن لا يتكرر
    assert last.generated_homework == (1, 2) and last.homework_generated == (1, 2, 3)
    assert set(first.generated_homework) == {e.n for e in first.examples} - {3}
    assert {r.code: r for r in _checks(lesson, last)}["T9"].status == PASS
    _fails(t8_differentiation(replace(second, generated_practice=(1,))))
    # الحقل خارج البصمة ما دام فارغًا: الحصة بلا مثال معلن كما كانت، وحصته تتغير به وحده
    monkeypatch.setitem(GENERATED_PRACTICE, "g12-like", {})
    plain = _unguided(practice=False)[2]
    assert prep_digest(first) == prep_digest(plain[0])
    assert prep_digest(second) != prep_digest(plain[1])
    # وبلا إعلان يبقى المثال بلا تمرين واجب فواجبه وحده مولّد
    assert plain[1].generated_homework == (3,)
    assert prep_digest(replace(second, generated_practice=(), generated_homework=(3,))) == prep_digest(
        plain[1]
    )


def test_teacher_removed_practice_exercise_leaves_every_list():
    lesson, examples, preps = _unguided()
    groups = [tuple(e.n for e in p.examples) for p in preps]
    edited = build_prep(
        course="g12-like",
        lesson=lesson,
        examples=examples,
        groups=groups,
        k=3,
        recall=recall_for(3, None, False),
        library=list(LIBRARY.values()),
        teacher=TeacherEdit(removed=frozenset({10, 20})),
    )
    assert (edited.basic, edited.advanced, edited.homework) == ((12, 13, 15), (22, 23, 24), (11, 14, 21))
    assert not {10, 20} & set(edited.homework)


def test_task_guide_wins_over_practice_rows():
    """مع دليل المهام المساران منه كما كانا، وصفوف practice تمارين كغيرها."""
    _, _, preps = _unguided(guide=TaskGuide(basic="1-12", advanced="13-26"))
    last = preps[-1]
    assert last.task_guide == (frozenset(range(1, 13)), frozenset(range(13, 27)))
    assert (last.basic, last.advanced) == ((10, 11, 12), (20, 21, 22))
    assert last.homework == (1, 2, 3)


def test_derived_paths_are_empty_without_practice_rows():
    _, examples, _ = _unguided(practice=False)
    assert derived_paths(examples, examples) == (frozenset(), frozenset())


def test_grade10_preps_are_untouched_by_the_practice_field(preps):
    """العاشر بدليل مهام وبلا صفوف practice: الحقل فارغ وتجزئة التحضير كما كانت قبله (لا عرض يُعلَّم قديمًا)."""
    for row in preps:
        prep = row.prep
        assert all(not e.practice for e in (*prep.examples, *prep.review))
        prep = replace(prep, exercise_pages={})  # صفحات التمارين تدخل التجزئة حين تُعرف
        assert prep.task_guide[0] and prep.task_guide[1]
        prep = replace(prep, previous_examples=(), terms=())  # حقلا التهيئة لاحقان: خارج التجزئة حين يفرغان
        old = asdict(replace(prep, earlier_lessons=()))
        for example in (*old["examples"], *old["review"]):
            del example["practice"]
        del old["exercise_pages"]
        del old["earlier_lessons"]
        del old["previous_examples"]
        del old["terms"]
        del old["generated_practice"]
        if not old["generated_homework"]:  # الواجب المولّد (2026-12-08) يغيّر حصصه وحدها
            del old["generated_homework"]
        text = json.dumps(
            old,
            default=sorted,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        assert (
            prep_digest(replace(prep, earlier_lessons=())) == hashlib.sha256(text.encode("utf-8")).hexdigest()
        )
        if prep.earlier_lessons:  # الدروس السابقة تغيّر بند الاسترجاع فتغيّر البصمة
            assert prep_digest(prep) != prep_digest(replace(prep, earlier_lessons=()))
    _, _, unguided = _unguided()
    assert prep_digest(unguided[0]) != prep_digest(replace(unguided[0], examples=()))


def _digest_before_145(prep):
    """بصمة التحضير كما كانت تُحسب قبل دخول حقلي `practice` (#145) و`exercise_pages` (#148): كل الحقول الأخرى، ومنها
    ما يساوي قيمته الافتراضية."""
    old = asdict(replace(prep, previous_examples=(), terms=()))
    for example in (*old["examples"], *old["review"]):
        del example["practice"]
    assert not old.pop("exercise_pages")
    assert not old.pop("earlier_lessons")
    assert not old.pop("previous_examples")
    assert not old.pop("terms")
    assert not old.pop("lesson_title")
    assert not old.pop("generated_practice")
    text = json.dumps(old, default=sorted, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_digest_without_practice_rows_equals_the_digest_before_the_field():
    _, _, plain = _unguided(practice=False)
    _, _, with_rows = _unguided()
    for prep, other in zip(plain, with_rows, strict=True):
        assert prep_digest(replace(prep, previous_examples=(), terms=())) == _digest_before_145(prep)
        assert prep_digest(other) != prep_digest(prep)  # صف practice يغيّر البصمة


def test_digest_drops_marked_fields_at_their_default_by_one_rule():
    """القاعدة عامة لا خاصة بـ `practice`: أي حقل معلَّم في أي صنف يخرج بقيمته الافتراضية، وغير المعلَّم يبقى."""

    @dataclass(frozen=True)
    class Inner:
        n: int
        flag: bool = False  # غير معلَّم: في البصمات المحفوظة، فيبقى
        late: tuple[int, ...] = field(default=(), metadata=DIGEST_OMITS_DEFAULT)
        tags: frozenset[int] = field(default_factory=frozenset, metadata=DIGEST_OMITS_DEFAULT)

    @dataclass(frozen=True)
    class Outer:
        items: tuple[Inner, ...]
        extra: dict[str, Inner] = field(default_factory=dict)
        note: str | None = field(default=None, metadata=DIGEST_OMITS_DEFAULT)

    assert _digest_payload(Outer((Inner(1), Inner(2, late=(3,))), {"a": Inner(4, tags=frozenset({5}))})) == {
        "items": [{"n": 1, "flag": False}, {"n": 2, "flag": False, "late": [3]}],
        "extra": {"a": {"n": 4, "flag": False, "tags": frozenset({5})}},
    }
    assert _digest_payload(Outer((), note="x")) == {"items": [], "extra": {}, "note": "x"}
    marked = {f.name for f in fields(PrepExample) if f.metadata.get("digest_omits_default")}
    assert marked == {"practice"}
    assert {f.name for f in fields(PeriodPrep) if f.metadata.get("digest_omits_default")} == {
        "exercise_pages",
        "earlier_lessons",
        "previous_examples",
        "lesson_title",
        "terms",
        "generated_practice",
        "generated_homework",
    }


# ---- تصحيحات بعد #145: عمق المثال بلا «حاول أن تحل»، وصفوف try وحدها للتدريب الصفي ----


def _untried():
    """درس مثاله الثاني بلا صف try (كـ2.6/1 و2.9/5)، وتمارينه في القوالب بعمق 3: صفوفه كما يكتبها `annotate`."""
    source = {
        "lesson": "1.1",
        "templates": [{"label": "1-2", "level": "K"}, {"label": "5-7", "level": "R"}],
        "examples": [{"number": 1}, {"number": 2}],
    }
    written = annotate(
        source, {}, [{"example": 1, "exercises": [1]}], None, [{"example": 2, "exercises": [5, 6, 7]}]
    )

    def index(groups):
        return LessonIndex(
            lesson="1.1",
            unit=1,
            examples=[ExampleIndex(n=1), ExampleIndex(n=2)],
            analysis=[AnalysisRow(**row) for row in groups],
            exercises_total=7,
            quiz_depths=[1, 2],
            vocabulary=VocabularyCount(new=0, review=0),
        )

    groups = written["exercise_groups"]
    return index([row for row in groups if "kind" not in row]), index(groups)


def test_practice_row_leaves_the_depth_of_an_example_without_a_try_row():
    before, after = _untried()
    assert [row.kind for row in after.analysis] == ["try", "practice"]
    objective = AuthoredObjective(
        example=2, dok=1, verb="يحسب", behavior="يحسب قيمة", condition="من جدول", criterion="بلا خطأ"
    )
    unit = UnitPrep(
        course="g12-like",
        unit=1,
        status="draft",
        audience="الطالب",
        lessons=[
            LessonObjectives(
                lesson="1.1", objectives=[objective.model_copy(update={"example": 1}), objective]
            )
        ],
    )
    for lesson in (before, after):
        examples = lesson_examples(lesson, "g12-like", generators=(1, 2))
        assert [max(e.max_dok, 1) for e in examples] == [1, 1]
        assert [e.weight for e in examples] == [1, 0]
        assert unit_problems(unit, [lesson], [], {}, None) == []  # unit_prep: عمق الهدف يطابق الفهرس
        prep = build_prep(
            course="g12-like",
            lesson=lesson,
            examples=examples,
            groups=((1,), (2,), ()),
            k=2,
            recall=recall_for(2, None, False),
            library=list(LIBRARY.values()),
            authored={2: objective},
            audience="الطالب",
        )
        assert [(o.example, o.dok) for o in prep.objectives] == [(2, 1)]
        assert t2_objectives(prep).status == PASS
        assert t5_progression(prep).status == PASS
    # ملاحظة العمق في العرض من المصدر نفسه (max_dok): عمق الهدف لا عمق تمارين الصف في القوالب
    example = lesson_examples(after, "g12-like")[1]
    assert (example.max_dok, example.practice) == (1, ((1, (5, 6, 7)),))
    assert _period_example_notes(example) == ("عمق التمارين: DOK 1",)


def test_classwork_from_a_practice_row_fails_t4_and_exit_depth_reads_try_rows():
    lesson, _, preps = _unguided()
    first = preps[0]
    assert t4_classwork(first).status == PASS and t7_assessment(first).status == PASS
    example = first.examples[0]
    stray = example.practice[0][1][0]
    assert example.dok_of(stray) is not None and stray in {x for _, ex in example.all_rows for x in ex}
    work = (Classwork(example.n, example.practice[0][0], (stray,)), *first.classwork[1:])
    failed = t4_classwork(replace(first, classwork=work))
    assert failed.status == FAIL and f"تدريب ليس من صفوفه [{stray}]" in failed.details[0]
    # عمق بطاقة الخروج من صفوف try والتدريب الصفي وحدها: عمق لا يحمله إلا صف practice ليس منها
    deep = replace(example, practice=((3, example.practice[0][1]),))
    period = replace(first, examples=(deep, *first.examples[1:]), exit_ticket=ExitTicket(example.n, 3))
    assert 3 not in {d for e in period.examples for d, _ in e.rows}
    assert t7_assessment(period).status == FAIL


@pytest.mark.django_db
def test_no_exercise_repeats_within_a_period(loaded_courses):
    """لا يتكرر تمرين بين التدريبات الصفية والمسارين والواجب (عيب عرض 1.1 في الإنتاج: 14 و16 و13).

    الاستثناء الوحيد: مجمع لا يكفي مسارين (تمرين واحد للمتقدم أخذه الأساسي)، فيشتركان ولا يفرغ أحدهما."""
    for row in lesson_preps(GRADE10_SLUG):
        prep = row.prep
        paths = {*prep.basic, *prep.advanced}
        if set(prep.advanced) <= set(prep.basic):
            assert len(paths) <= DIFFERENTIATION_SIZE
        else:
            assert not set(prep.basic) & set(prep.advanced), (prep.lesson, prep.k)
        classwork = [x for c in prep.classwork for x in c.exercises]
        numbers = [*classwork, *paths, *prep.homework]
        assert len(numbers) == len(set(numbers)), (prep.lesson, prep.k, numbers)
