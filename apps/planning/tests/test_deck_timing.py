"""دقائق شرائح عرض الحصة (المحور 3 من تجويد العروض، قرار المالك 2026-12-11): حد أدنى لكل نوع شريحة، وخطوات المثال الواحد
وشرائح المصطلحات المتتالية وحدة زمن واحدة، والتحقّق في الممارسة المستقلة، والحصة بلا مثال كصفها في ورقة التحضير، والمرحلة
الضيقة تنبيه S5 باسمها ومجموع كل مرحلة دقائقها في التحضير.
"""

from dataclasses import replace

import pytest

from apps.curriculum.courses import GRADE10_SLUG
from apps.knowledge.domain.contract import COURSES_DIR, TERM_PLAN
from apps.planning.domain.check_items import MAX_BULLETS, open_bullets, period_items
from apps.planning.domain.deck import (
    CLIP_KINDS,
    PERIOD_TEXT,
    ExampleClip,
    _stage_split,
    build_period_deck,
    minutes_badge,
    time_units,
    unit_floor,
)
from apps.planning.domain.deck_checks import s3_order, s3b_phases, s5_pace, s6_density, s13_no_guide_text
from apps.planning.domain.deck_phases import ELASTIC_KINDS, MIN_MINUTES, REVIEW_PHASE, check_room
from apps.planning.domain.prep import QUIZ_STAGE
from apps.planning.domain.prep_checks import PASS
from apps.planning.domain.prep_sheet import STAGE_LABELS
from apps.planning.selectors import lesson_preps

from .test_period_deck import fake_clips

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def _clips(prep, steps: int = 1) -> tuple[ExampleClip, ...]:
    """مقطع لكل مثال بتتماته، وللمثال الأول `steps` خطوة بالقاعدة الجارية."""
    out = []
    for i, e in enumerate(prep.examples):
        parts = steps if i == 0 else (e.continuations or 1)
        out += [
            ExampleClip(n=e.n, png=PNG, width_px=1600, height_px=900, part=p) for p in range(1, parts + 1)
        ]
    return tuple(out)


@pytest.fixture
def preps(loaded_courses):
    return [row.prep for row in lesson_preps(GRADE10_SLUG)]


def _units_by_stage(prep, deck):
    units = time_units(deck.slides)
    return {st.name: [u for u in units if u[0].phase == st.name] for st in prep.stages}


# ---- التوزيع داخل المرحلة ----


def test_stage_split_gives_floors_then_the_rest_to_the_activity():
    assert _stage_split(11, [3, 2, 2], [True, False, False]) == [7, 2, 2]
    assert _stage_split(12, [3, 4], [True, True]) == [6, 6]  # المثال بخطواته الأربع حده 4
    assert _stage_split(5, [3, 1, 1], [False, False, False]) == [3, 1, 1]
    assert _stage_split(5, [1, 2], [False, False]) == [2, 3]  # بلا نشاط: الفاضل على الوحدات كلها


def test_stage_split_when_the_stage_is_tight():
    assert _stage_split(4, [1, 2, 2], [False, False, False]) == [1, 2, 1]
    assert _stage_split(8, [3, 2, 2, 2], [True, False, False, False]) == [2, 2, 2, 2]
    assert _stage_split(2, [1, 1, 1], [False, False, False]) == [1, 1, 0]  # أقل من وحداتها: S5 «بلا دقائق»


def test_stage_split_always_sums_to_the_stage_and_never_drops_a_unit_below_one():
    for total in range(0, 16):
        for floors in ([1], [3, 2], [2, 2, 2], [1, 2, 2], [3, 2, 2, 2], [10, 1], [5, 3, 1, 1]):
            for elastic in (
                [True] * len(floors),
                [False] * len(floors),
                [i == 0 for i in range(len(floors))],
            ):
                split = _stage_split(total, floors, elastic)
                assert sum(split) == total
                if total >= len(floors):
                    assert min(split) >= 1
                if total >= sum(floors):
                    assert all(m >= f for m, f in zip(split, floors, strict=True))
                else:
                    assert all(m <= f for m, f in zip(split, floors, strict=True))


# ---- حصص العاشر ----


@pytest.mark.django_db
def test_every_stage_with_slides_spends_its_prep_minutes(preps):
    for prep in preps:
        deck = build_period_deck(prep, _clips(prep))
        for stage in prep.stages:
            units = _units_by_stage(prep, deck)[stage.name]
            if not units:
                continue
            assert sum(u[0].minutes for u in units) == stage.minutes, (prep.lesson, prep.k, stage.name)
            if sum(unit_floor(prep, u) for u in units) <= stage.minutes:
                assert all(u[0].minutes >= unit_floor(prep, u) for u in units), (prep.lesson, prep.k)


@pytest.mark.django_db
def test_exit_card_has_three_minutes_and_check_is_out_of_closing(preps):
    exits = 0
    for prep in preps:
        deck = build_period_deck(prep, _clips(prep))
        assert not any(s.kind == "check" and s.phase == "closing" for s in deck.slides)
        if prep.examples:
            assert all(s.phase == "independent" for s in deck.slides if s.kind == "check")
        for s in deck.slides:
            if s.kind == "exit":
                exits += 1
                assert s.minutes == MIN_MINUTES["exit"] == 3
    assert exits == 33


@pytest.mark.django_db
def test_surplus_goes_to_the_activity_not_the_checks(preps):
    """في المستقلة يأخذ التمايز ما فضل بعد التحقّق بحدّه، فلا يطول سؤال التحقّق على حساب الممارسة."""
    seen = 0
    for prep in preps:
        if not prep.examples:
            continue
        deck = build_period_deck(prep, _clips(prep))
        units = _units_by_stage(prep, deck)["independent"]
        if not any(u[0].kind in ELASTIC_KINDS for u in units):
            continue
        stage = next(st.minutes for st in prep.stages if st.name == "independent")
        if sum(unit_floor(prep, u) for u in units) <= stage:
            seen += 1
            assert all(u[0].minutes == MIN_MINUTES["check"] for u in units if u[0].kind == "check")
    assert seen > 30


@pytest.mark.django_db
def test_steps_of_one_example_share_its_minutes(preps):
    prep = next(
        p for p in preps if len(p.examples) == 2 and all((e.continuations or 1) == 1 for e in p.examples)
    )
    deck = build_period_deck(prep, _clips(prep, steps=4))
    steps = [s for s in deck.slides if s.kind == "example" and s.refs == (prep.examples[0].n,)]
    assert len(steps) == 4 and len({s.minutes for s in steps}) == 1
    assert steps[0].minutes >= 4  # خطوة لكل دقيقة حدًّا أدنى
    direct = next(st.minutes for st in prep.stages if st.name == "direct")
    other = next(s for s in deck.slides if s.kind == "example" and s.refs == (prep.examples[1].n,))
    assert steps[0].minutes + other.minutes == direct
    assert s5_pace(deck, prep).status == PASS


@pytest.mark.django_db
def test_unit_minutes_show_once_with_each_slide_position(preps):
    """شارة كل خطوة وملاحظتها مجموع دقائق المثال وموضعها فيه، لا دقائقه مكررة على كل خطوة فتبدو أضعافها (قرار المالك
    2026-12-12)؛ والشريحة المفردة بدقائقها وحدها."""
    prep = next(
        p for p in preps if len(p.examples) == 2 and all((e.continuations or 1) == 1 for e in p.examples)
    )
    deck = build_period_deck(prep, _clips(prep, steps=3))
    steps = [s for s in deck.slides if s.kind == "example" and s.refs == (prep.examples[0].n,)]
    m = steps[0].minutes
    assert [(s.step, s.steps) for s in steps] == [(1, 3), (2, 3), (3, 3)]
    assert [minutes_badge(s) for s in steps] == [f"{m} د • {j} من 3" for j in (1, 2, 3)]
    assert [s.notes[1] for s in steps] == [f"الدقائق: {m} للمثال، الخطوة {j} من 3" for j in (1, 2, 3)]
    for s in deck.slides:
        if s not in steps:
            assert (s.step, s.steps) == (0, 0), s.kind
            assert minutes_badge(s) == f"{s.minutes} د" and s.notes[1] == f"الدقائق: {s.minutes}", s.kind


@pytest.mark.django_db
def test_try_steps_show_their_minutes_once_with_each_position(preps):
    """مقطع «حاول أن تحل» بثلاثة أجزاء وحدة زمن واحدة بقاعدة خطوات المثال نفسها، وكلمات ملاحظتها من القوالب (S13)."""
    prep = next(p for p in preps if p.examples and all((e.continuations or 1) == 1 for e in p.examples))
    e = prep.examples[0]
    practice = tuple(
        ExampleClip(n=e.n, png=PNG, width_px=1600, height_px=900, part=p, kind="practice") for p in (1, 2, 3)
    )
    deck = build_period_deck(prep, _clips(prep) + practice)
    tries = [s for s in deck.slides if s.kind == "try"]
    m = tries[0].minutes
    assert [(s.step, s.steps) for s in tries] == [(1, 3), (2, 3), (3, 3)]
    assert [minutes_badge(s) for s in tries] == [f"{m} د • {j} من 3" for j in (1, 2, 3)]
    assert [s.notes[1] for s in tries] == [
        f"الدقائق: {m} لـ«حاول أن تحل»، الخطوة {j} من 3" for j in (1, 2, 3)
    ]
    assert s5_pace(deck, prep).status == PASS
    assert s13_no_guide_text(deck, prep).status == PASS


def test_every_kind_that_chains_into_a_unit_has_its_minutes_note():
    """`continues` يضمّ خطوات المقاطع وشرائح المصطلحات المتتالية وحدها، ولكل نوع منها قالب ملاحظة بموضع الشريحة."""
    for kind in (*CLIP_KINDS, "terms"):
        assert {"minutes", "step", "steps"} <= set(
            PERIOD_TEXT[f"minutes_{kind}_note"].replace("}", "{").split("{")
        )


@pytest.mark.django_db
def test_consecutive_terms_slides_are_one_unit(preps):
    """لا حصة في العاشر بأكثر من ست مصطلحات بعد، فتُعطى حصة ذات أهداف ثماني مصطلحات تملأ شريحتين."""
    prep = next(p for p in preps if p.objectives and p.examples)
    prep = replace(prep, terms=tuple((f"مصطلح {i}", f"term {i}") for i in range(1, 9)))
    deck = build_period_deck(prep, _clips(prep))
    terms = [s for s in deck.slides if s.kind == "terms"]
    objectives = next(s for s in deck.slides if s.kind == "objectives")
    assert len(terms) == 2 and {s.minutes for s in terms} == {1}
    assert [s.notes[1] for s in terms] == [f"الدقائق: 1 للمصطلحات، الشريحة {j} من 2" for j in (1, 2)]
    assert [minutes_badge(s) for s in terms] == [f"1 د • {j} من 2" for j in (1, 2)]
    assert objectives.minutes + terms[0].minutes == 2  # دقيقتا الأهداف الثابتتان


@pytest.mark.django_db
def test_period_without_examples_is_timed_like_its_prep_sheet(preps):
    """الحصة الأخيرة بلا مثال: المراجعة بالمسارين في زمن المباشر، والتحقّق في الموجّه، واختبار الدرس في المستقلة."""
    reviews = [p for p in preps if not p.examples and p.quiz]
    assert reviews
    for prep in reviews:
        deck = build_period_deck(prep, _clips(prep))
        stages = {st.name: st.minutes for st in prep.stages}
        for s in deck.slides:
            if s.kind in REVIEW_PHASE:
                assert s.phase == REVIEW_PHASE[s.kind], (prep.lesson, s.kind)
        assert s3b_phases(deck, prep).status == PASS
        quiz = next(s for s in deck.slides if s.kind == "quiz")
        assert quiz.minutes == stages["independent"]
        differentiation = next(s for s in deck.slides if s.kind == "differentiation")
        assert differentiation.minutes == stages["direct"]


@pytest.mark.django_db
def test_lesson_quiz_is_in_independent_practice_in_every_last_period(preps):
    """اختبار الدرس في الممارسة المستقلة بعد التحقّق وقبل الغلق، في الحصة الأخيرة بمثال وبلا مثال (قرار المالك 2026-12-12)."""
    lasts = [p for p in preps if p.quiz]
    assert any(p.examples for p in lasts) and any(not p.examples for p in lasts)
    for prep in lasts:
        deck = build_period_deck(prep, _clips(prep))
        assert [s.phase for s in deck.slides if s.kind == "quiz"] == [QUIZ_STAGE], prep.lesson
        assert s3_order(deck, prep).status == PASS, prep.lesson
        assert s3b_phases(deck, prep).status == PASS, prep.lesson
        kinds = [s.kind for s in deck.slides]
        assert all(
            kinds.index("quiz") < kinds.index(kind)
            for kind in ("exit", "selfcheck", "homework")
            if kind in kinds
        )


# كل مقرر له خطة فصلية، مشتق من المجلدات لا قائمة حرفية
TERM_PLAN_COURSES = sorted(p.name for p in COURSES_DIR.iterdir() if (p / TERM_PLAN).is_file())


@pytest.mark.django_db
@pytest.mark.parametrize("course", TERM_PLAN_COURSES)
def test_check_room_subtracts_what_shares_its_stage_in_the_built_deck(course, loaded_courses):
    """شرائح التحقّق بقدر دقائق مرحلته بعد حدود ما يشاركه فيها (`check_room`، قرار المالك 2026-12-12): المطروح حدود وحدات غير
    التحقّق في مرحلته من العرض المبني نفسه في كل حصة، فلا يفترقان إن انتقل نوع إلى مرحلته أو منها. وشرائح التحقّق تملأ سعتها ما
    وُجدت بنود، والمرحلة التي لا تتسع لشريحة تحقّق فيها شريحة مقالية واحدة؛ ولا تزيد على ذلك إلا بالكثافة (قرار المالك
    2026-12-12): الشريحة المقالية في حد `MAX_BULLETS` ما بقي فيها مثال ذو بند، وكل بند زائد لازم لذلك."""
    seen = 0
    for row in lesson_preps(course):
        prep = row.prep
        if not prep.formative:
            continue
        room = check_room(prep)
        deck = build_period_deck(prep, fake_clips(prep))
        units = [u for u in time_units(deck.slides) if u[0].phase == room.stage]
        where = (prep.lesson, prep.k)
        assert room.minutes == next(st.minutes for st in prep.stages if st.name == room.stage), where
        assert sum(unit_floor(prep, u) for u in units if u[0].kind != "check") == room.shared, where
        checks = [u[0] for u in units if u[0].kind == "check"]
        essay = [s for s in checks if not s.options and not s.option_graphs]
        asked = [s.refs[0] for s in checks if s not in essay]
        items = period_items(prep)
        wanted = sum(n in items.formative for n in prep.formative) + any(
            n not in items.formative for n in prep.formative
        )
        fit = min(wanted, max(room.slots, 1))
        assert len(checks) >= fit and len(essay) <= 1, where
        bullets = len(essay[0].bullets) if essay else 0
        assert bullets <= MAX_BULLETS or not any(n in items.formative for n in essay[0].refs), where
        if len(checks) > fit:  # بلا آخر بند زائد تزيد المقالية على حدها
            assert bullets + open_bullets(items, asked[-1]) > MAX_BULLETS, where
        seen += 1
    assert seen


@pytest.mark.django_db
def test_essay_slide_density_comes_before_the_stage_minutes(preps):
    """المرحلة التي لا تتسع لشريحة تحقّق ومقاليتها فوق حد النقاط (قرار المالك 2026-12-12): يأخذ أول أمثلتها ذات البنود شريحة
    بنده حتى تتسع، فيُبنى العرض ويجتاز S6، والمرحلة الضيقة تنبيه S5 باسمها لا حاجب."""
    dense = []
    for prep in preps:
        if not prep.formative or check_room(prep).slots:
            continue
        items = period_items(prep)
        if sum(open_bullets(items, n) for n in prep.formative) > MAX_BULLETS:
            dense.append(prep)
    assert dense
    for prep in dense:
        deck = build_period_deck(prep, _clips(prep))
        checks = [s for s in deck.slides if s.kind == "check"]
        assert len(checks) > 1 and any(s.options or s.option_graphs for s in checks), prep.lesson
        assert s6_density(deck).status == PASS, prep.lesson
        pace = s5_pace(deck, prep)
        assert not pace.blocking
        assert any(line.startswith(f"{STAGE_LABELS[check_room(prep).stage]}:") for line in pace.details), (
            prep.lesson
        )


@pytest.mark.django_db
def test_s5_names_a_tight_stage_without_blocking(preps):
    prep = next(p for p in preps if p.examples and p.exit_ticket)
    tight = replace(
        prep, stages=tuple(replace(st, minutes=3) if st.name == "warmup" else st for st in prep.stages)
    )
    deck = build_period_deck(tight, _clips(tight))
    result = s5_pace(deck, tight)
    least = sum(unit_floor(tight, u) for u in time_units(deck.slides) if u[0].phase == "warmup")
    assert f"{STAGE_LABELS['warmup']}: الحد الأدنى لشرائحها {least} دقيقة وزمنها 3" in result.details
    assert not result.blocking
    assert all(s.minutes >= 1 for s in deck.slides)


@pytest.mark.django_db
def test_s5_catches_minutes_that_drift_from_the_units_or_the_prep(preps):
    prep = next(
        p for p in preps if len(p.examples) == 2 and all((e.continuations or 1) == 1 for e in p.examples)
    )
    deck = build_period_deck(prep, _clips(prep, steps=3))
    i = next(i for i, s in enumerate(deck.slides) if s.kind == "example")
    slides = list(deck.slides)
    slides[i + 1] = replace(slides[i + 1], minutes=slides[i + 1].minutes + 1)
    details = s5_pace(replace(deck, slides=tuple(slides)), prep).details
    assert "شرائح example المتتالية بدقائق مختلفة" in details
    slides = list(deck.slides)
    slides[i + 1] = replace(slides[i + 1], step=0, steps=0)
    details = s5_pace(replace(deck, slides=tuple(slides)), prep).details
    assert "شرائح example المتتالية بلا موضع كل منها في وحدتها" in details
    j = next(i for i, s in enumerate(deck.slides) if s.kind == "exit")
    slides = list(deck.slides)
    slides[j] = replace(slides[j], minutes=slides[j].minutes + 1)
    details = s5_pace(replace(deck, slides=tuple(slides)), prep).details
    assert any(line.startswith(f"{STAGE_LABELS['closing']}: مجموع دقائق شرائحها") for line in details)
