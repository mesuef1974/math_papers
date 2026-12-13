"""عرض الحصة من تحضيرها (المرحلة 4، الجزء أ، من docs/lesson_prep_plan.md): النموذج ومعاييره S1 إلى S6 وS9 إلى S11 وS13.

حصص العاشر الـ48 تُبنى عروضها بمقاطع PNG وهمية وتجتاز المعايير كلها، وعدد شرائح الأمثلة يساوي أمثلة التحضير وتتماتها،
ولكل معيار حالة فاشلة.
"""

import re
from collections import Counter
from dataclasses import replace

import pytest

from apps.curriculum.courses import GRADE10_SLUG
from apps.papers.domain.bidi import LRM
from apps.papers.domain.graphs import Graph, NumberLine, Rectangle, Triangle, Window
from apps.papers.domain.item_bank import Item, Option
from apps.planning.domain import deck as deck_module
from apps.planning.domain.check_items import fits_slide, period_items
from apps.planning.domain.deck import (
    CUT_RULE,
    LEGACY_CUT_RULE,
    DeckError,
    ExampleClip,
    PeriodSlide,
    build_period_deck,
    item_slide,
    period_deck_key,
)
from apps.planning.domain.deck_checks import (
    check_deck,
    s1_input,
    s2_examples,
    s3_order,
    s3b_phases,
    s4_objectives,
    s5_pace,
    s6_density,
    s9_direction,
    s10_accessibility,
    s11_notes,
    s13_no_guide_text,
    s16_item_graph,
)
from apps.planning.domain.prep import prep_digest
from apps.planning.domain.prep_checks import FAIL, PASS, CheckResult
from apps.planning.domain.slide_math import display
from apps.planning.selectors import lesson_preps

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16

GRAPHS = {
    "plane": Graph(Window(-5, 5, -5, 5)).add_curve(lambda x: x, -4, 4).as_dict(),
    "number_line": NumberLine(-7, 7).add_interval(-2, 3).as_dict(),
    "triangle": Triangle(("A", 0, 0), ("B", 4, 0), ("C", 0, 3)).as_dict(),
    "rectangle": Rectangle(6, 4, "ABCD").as_dict(),
}
ALTS = {
    "plane": "مستوى إحداثي",
    "number_line": "خط أعداد",
    "triangle": "شكل هندسي",
    "rectangle": "شكل هندسي",
}


def graph_item(graph) -> Item:
    options = tuple(Option(str(i), i == 0, None if i == 0 else "sign") for i in range(4))
    return Item("g10-s1", "1.1", "v", 1, "K", "5", options, (), "f", graph=graph)


def with_graph_slide(deck, graph):
    """العرض نفسه وشريحة خروجه (أو تذكّره) مبنية من بند برسم، بدقائقها وملاحظتي طورها."""
    i = next(i for i, s in enumerate(deck.slides) if s.kind in ("exit", "recall"))
    old = deck.slides[i]
    new = item_slide(old.kind, graph_item(graph), refs=old.refs)
    slides = list(deck.slides)
    slides[i] = replace(new, minutes=old.minutes, notes=(*old.notes[:2], *new.notes))
    return replace(deck, slides=tuple(slides))


def fake_clips(prep, png: bytes = PNG) -> tuple[ExampleClip, ...]:
    """مقطع لكل مثال وتتماته بعدد مقاطعه المعروف (وواحد إن لم تُنشر الأصول)."""
    return tuple(
        ExampleClip(n=e.n, png=png, width_px=1600, height_px=900, part=part)
        for e in prep.examples
        for part in range(1, (e.continuations or 1) + 1)
    )


@pytest.fixture
def preps(loaded_courses):
    return lesson_preps(GRADE10_SLUG)


@pytest.fixture
def built(preps):
    """(التحضير، معاييره، المقاطع، العرض) لكل حصة."""
    out = []
    for row in preps:
        clips = fake_clips(row.prep)
        out.append((row.prep, row.checks, clips, build_period_deck(row.prep, clips)))
    return out


def _middle(built):
    """حصة أمثلة فيها تدريب صفي وتمايز وبطاقة خروج ورقم تمرين متتالٍ (للمدى)."""
    return next(b for b in built if b[0].examples and b[0].classwork and b[0].exit_ticket and b[0].basic)


def _fails(result: CheckResult) -> bool:
    return result.status == FAIL


# ---- الحصص الـ48 ----


TIGHT = re.compile(r"^(?P<stage>.+): الحد الأدنى لشرائحها (?P<least>\d+) دقيقة وزمنها (?P<minutes>\d+)$")


def _tight_stages(result: CheckResult) -> list[str] | None:
    """تنبيه S5 الوحيد المقبول: مراحل لا تسع الحد الأدنى لشرائحها (قرار المالك 2026-12-11: تنبيه باسم المرحلة بلا استعارة).
    أسماؤها، أو None لتنبيه غيره."""
    matches = [TIGHT.match(line) for line in result.details]
    if result.code != "S5" or not matches or not all(matches):
        return None
    assert all(int(m["least"]) > int(m["minutes"]) for m in matches), result.details
    return [m["stage"] for m in matches]


@pytest.mark.django_db
def test_forty_eight_decks_pass_every_check(built):
    assert len(built) == 48
    tight: Counter = Counter()
    for prep, prep_results, clips, deck in built:
        results = check_deck(deck, prep, clips, prep_results)
        failed = []
        for r in results:
            if r.status == PASS:
                continue
            stages = _tight_stages(r)
            if stages is None:
                failed.append((r.code, r.details))
            else:
                tight.update(stages)
        assert not failed, (prep.lesson, prep.k, failed)
    # التهيئة بأربع دقائق لعنوان وسؤالي تذكّر (المحور 3)، واختبار الدرس في المستقلة في كل حصة أخيرة (قرار المالك 2026-12-12:
    # خرجت ثلاث حصص من ضيق الغلق وزاد ضيق المستقلة اثنتين، فنقص المجموع من 18 إلى 17)، وغلق الحصة الأخيرة «خلاصة بجملة»
    # بأربع دقائق على الأكثر (قرار المالك 2026-12-13) فذهبت دقيقته إلى تهيئة ثلاث حصص فخرجت من ضيقها: لا تزيد
    assert tight == {"التهيئة والمراجعة": 2, "الممارسة المستقلة المتمايزة": 12}


@pytest.mark.django_db
def test_example_slides_equal_examples_and_continuations(built):
    for prep, _, clips, deck in built:
        examples = [s for s in deck.slides if s.kind == "example"]
        assert len(examples) == sum(e.continuations or 1 for e in prep.examples) == len(clips)
        assert not any("حل المثال" in s.title for s in deck.slides)
        assert prep.lesson_title and deck.slides[0].bullets[0] == prep.lesson_title


@pytest.mark.django_db
def test_example_titles_and_title_slide_carry_book_pages(built):
    """رقم صفحة المثال في كتاب الطالب ظاهر على شريحته وتتمته، وصفحات أمثلة الحصة على شريحة العنوان."""
    paged = 0
    for prep, _, _, deck in built:
        pages = {e.n: e.page for e in prep.examples}
        for s in deck.slides:
            if s.kind == "example" and pages[s.refs[0]]:
                paged += 1
                assert f"ص {pages[s.refs[0]]}" in s.title, s.title
        known = sorted({p for p in pages.values() if p})
        if known:
            assert any(b.startswith("كتاب الطالب: ص ") for b in deck.slides[0].bullets)
            assert str(known[0]) in " ".join(deck.slides[0].bullets)
    assert paged  # صفحات العاشر معروفة في فهرسه المشتق


@pytest.mark.django_db
def test_last_period_shows_only_its_own_example_and_carries_quiz(built):
    for prep, _, _, deck in built:
        kinds = [s.kind for s in deck.slides]
        if prep.is_last:
            assert ("example" in kinds) == ("objectives" in kinds) == bool(prep.examples)
            assert len(prep.examples) <= 1
            assert ("quiz" in kinds) == bool(prep.quiz)
        else:
            assert kinds[:4] == ["title", "recall", "recall", "objectives"]


@pytest.mark.django_db
def test_deck_is_deterministic_and_key_tracks_inputs(built):
    prep, _, clips, deck = _middle(built)
    assert build_period_deck(prep, clips) == deck
    assert deck.key.startswith(f"decks/{prep.course}/{prep.lesson}-k{prep.k}of{prep.n}-p45-")
    changed = replace(prep, homework=prep.homework[:-1])
    assert prep_digest(changed) != prep_digest(prep)
    assert period_deck_key(changed, clips) != deck.key
    other_png = fake_clips(prep, PNG + b"\x01")
    assert period_deck_key(prep, other_png) != deck.key


@pytest.mark.django_db
def test_build_rejects_bad_clips(built):
    prep, _, clips, _ = _middle(built)
    with pytest.raises(DeckError, match="خارج الحصة"):
        build_period_deck(prep, (*clips, ExampleClip(99, PNG, 10, 10)))
    with pytest.raises(DeckError, match="لا مقطع"):
        build_period_deck(prep, clips[1:])
    with pytest.raises(DeckError, match="مكرر"):
        build_period_deck(prep, (*clips, clips[0]))
    first = prep.examples[0].n
    with pytest.raises(DeckError, match="غير متصلة"):
        build_period_deck(prep, (*clips, ExampleClip(first, PNG, 10, 10, part=5)))


# ---- حالة فاشلة لكل معيار ----


def _replace_slide(deck, target, **fields):
    slides = list(deck.slides)
    i = next(i for i, s in enumerate(slides) if s.kind == target)
    slides[i] = replace(slides[i], **fields)
    return replace(deck, slides=tuple(slides))


def _drop(deck, kind):
    return replace(deck, slides=tuple(s for s in deck.slides if s.kind != kind))


@pytest.mark.django_db
def test_s1_input_fails(built):
    prep, results, clips, deck = _middle(built)
    assert s1_input(deck, prep, clips, results).status == PASS
    failed = (*results, CheckResult("T4", FAIL, ("x",)))
    assert _fails(s1_input(deck, prep, clips, failed))
    unapproved = tuple(CheckResult("T2c", FAIL) if r.code == "T2c" else r for r in results)
    assert _fails(s1_input(deck, prep, clips, unapproved))
    assert _fails(s1_input(replace(deck, key="decks/x.pptx"), prep, clips, results))
    assert _fails(s1_input(deck, prep, fake_clips(prep, PNG + b"\x02"), results))
    assert _fails(s1_input(replace(deck, k=deck.k + 1), prep, clips, results))


@pytest.mark.django_db
def test_s2_examples_fails(built):
    prep, _, clips, deck = _middle(built)
    first = prep.examples[0]
    assert _fails(s2_examples(_drop(deck, "example"), prep))
    stranger = replace(clips[0], n=99)
    assert _fails(s2_examples(_replace_slide(deck, "example", clip=stranger), prep))
    assert _fails(
        s2_examples(deck, replace(prep, examples=(replace(first, continuations=3), *prep.examples[1:])))
    )


@pytest.mark.django_db
def test_s3b_phases_fails(built):
    prep, _, _, deck = _middle(built)
    assert _fails(s3b_phases(_replace_slide(deck, "classwork", phase="direct"), prep))
    assert _fails(s3b_phases(_replace_slide(deck, "check", phase="lecture"), prep))
    assert _fails(s3b_phases(_drop(deck, "differentiation"), prep))


@pytest.mark.django_db
def test_s3_order_fails(built):
    prep, _, _, deck = _middle(built)
    slides = list(deck.slides)
    slides[0], slides[1] = slides[1], slides[0]
    assert _fails(s3_order(replace(deck, slides=tuple(slides)), prep))
    assert _fails(s3_order(_replace_slide(deck, "classwork", refs=(99,)), prep))
    assert _fails(s3_order(_replace_slide(deck, "check", kind="poll"), prep))
    assert _fails(s3_order(_drop(deck, "classwork"), prep))


@pytest.mark.django_db
def test_s4_objectives_fails(built):
    prep, _, _, deck = _middle(built)
    slide = next(s for s in deck.slides if s.kind == "objectives")
    assert _fails(s4_objectives(_replace_slide(deck, "objectives", refs=(*slide.refs, 99)), prep))
    assert _fails(s4_objectives(_replace_slide(deck, "objectives", bullets=("هدف الدرس كله",)), prep))
    assert _fails(s4_objectives(_drop(deck, "objectives"), prep))


@pytest.mark.django_db
def test_s5_pace_warns(built):
    prep, _, _, deck = _middle(built)
    extra = tuple(replace(deck.slides[-1]) for _ in range(30))
    assert _fails(s5_pace(replace(deck, slides=deck.slides + extra), prep))
    assert _fails(s5_pace(_replace_slide(deck, "recall", minutes=0), prep))
    assert not s5_pace(deck, prep).blocking


def _with_steps(deck, rule: int, steps: int = 30):
    """العرض وبعد أول شريحة مثال `steps` شريحة خطوة تالية من مقطعه نفسه بالقاعدة `rule`."""
    i = next(i for i, s in enumerate(deck.slides) if s.kind == "example" and s.clip is not None)
    first = replace(deck.slides[i], clip=replace(deck.slides[i].clip, rule=rule))
    tail = tuple(
        replace(first, clip=replace(first.clip, part=first.clip.part + j)) for j in range(1, steps + 1)
    )
    return replace(deck, slides=(*deck.slides[:i], first, *tail, *deck.slides[i + 1 :]))


@pytest.mark.django_db
def test_s5_counts_the_steps_of_one_example_as_one_slide(built):
    prep, _, _, deck = _middle(built)

    def over(d) -> bool:
        return any("شريحة والحد" in line for line in s5_pace(d, prep).details)

    assert not over(_with_steps(deck, CUT_RULE))  # خطوات مقطع واحد: نقرات في شريحة المثال
    assert over(_with_steps(deck, LEGACY_CUT_RULE))  # تتمات القاعدة الأولى شرائح تُعدّ


@pytest.mark.django_db
def test_s6_density_fails(built):
    _, _, _, deck = _middle(built)
    assert _fails(s6_density(_replace_slide(deck, "title", bullets=("نقطة",) * 7)))
    assert _fails(s6_density(_replace_slide(deck, "recall", bullets=("كلمة " * 40,))))
    assert _fails(s6_density(_replace_slide(deck, "recall", body_pt=20)))
    assert _fails(s6_density(_replace_slide(deck, "recall", title_pt=28)))


@pytest.mark.django_db
def test_s9_direction_fails(built):
    prep, _, _, deck = _middle(built)
    assert _fails(s9_direction(_replace_slide(deck, "recall", rtl=False)))
    assert _fails(s9_direction(_replace_slide(deck, "homework", bullets=("حلّ تمارين الكتاب: 16-19",))))
    ranged = [b for s in deck.slides for b in s.bullets if LRM in b]
    assert ranged or not any(len(c.exercises) >= 3 for c in prep.classwork)


@pytest.mark.django_db
def test_s10_accessibility_fails(built):
    prep, _, clips, deck = _middle(built)
    assert _fails(s10_accessibility(_replace_slide(deck, "recall", title=" "), prep))
    assert _fails(s10_accessibility(_replace_slide(deck, "example", alt=""), prep))
    assert _fails(s10_accessibility(_replace_slide(deck, "recall", clip=clips[0]), prep))


@pytest.mark.django_db
def test_s11_notes_warns(built):
    _, _, _, deck = _middle(built)
    assert _fails(s11_notes(_replace_slide(deck, "recall", notes=())))
    assert _fails(s11_notes(_replace_slide(deck, "classwork", bullets=("التمرين 9: DOK 2",))))
    classwork = next(s for s in deck.slides if s.kind == "classwork")
    assert _fails(s11_notes(_replace_slide(deck, "classwork", notes=classwork.notes[:2])))
    assert not s11_notes(deck).blocking


@pytest.mark.django_db
def test_s13_no_guide_text_fails(built):
    prep, _, clips, deck = _middle(built)
    assert _fails(
        s13_no_guide_text(_replace_slide(deck, "recall", bullets=("اقرأ فقرة الدليل للمعلم",)), prep)
    )
    stranger = replace(clips[0], n=99)
    assert _fails(s13_no_guide_text(_replace_slide(deck, "example", clip=stranger), prep))
    assert isinstance(deck.slides[0], PeriodSlide)


# ---- رسم البند ----


@pytest.mark.parametrize("name", sorted(GRAPHS))
def test_item_slide_carries_graph_and_alt_by_shape(name):
    slide = item_slide("exit", graph_item(GRAPHS[name]))
    assert slide.graph == GRAPHS[name] and slide.clip is None
    assert slide.alt == ALTS[name]
    assert fits_slide(graph_item(GRAPHS[name]))
    # السؤال فوق الرسم بعرض الشريحة (60): 73 حرفًا تتسع، وبقياس الخروج القديم (بجانب الرسم، 36) لا تتسع
    long = replace(graph_item(GRAPHS[name]), stem="س" * 73)
    assert (
        fits_slide(long) and not fits_slide(long, stem_above=False) and fits_slide(replace(long, graph=None))
    )
    assert not fits_slide(replace(long, stem="س" * 121))
    bare = item_slide("exit", graph_item(None))
    assert bare.graph is None and bare.alt == ""


@pytest.mark.django_db
def test_recall_check_and_exit_slides_take_the_item_graph(built, monkeypatch):
    prep, _, clips, _ = _with_items(built)
    items = period_items(prep)
    graph = GRAPHS["plane"]
    drawn = replace(
        items,
        warmup=tuple(replace(item, graph=graph) for item in items.warmup),
        formative={n: replace(item, graph=graph) for n, item in items.formative.items()},
        exit=replace(items.exit, graph=graph),
    )
    monkeypatch.setattr(deck_module, "period_items", lambda _: drawn)
    deck = build_period_deck(prep, clips)
    with_graph = [s for s in deck.slides if s.graph is not None]
    assert {s.kind for s in with_graph} == {"recall", "check", "exit"}
    assert all(s.graph == graph and s.alt for s in with_graph)
    assert s16_item_graph(deck).status == PASS


@pytest.mark.django_db
def test_s16_item_graph_fails(built):
    prep, _, clips, deck = _middle(built)
    deck = with_graph_slide(deck, GRAPHS["triangle"])
    kind = next(s.kind for s in deck.slides if s.graph is not None)
    assert s16_item_graph(deck).status == PASS
    for broken, message in (
        (_replace_slide(deck, kind, clip=clips[0]), "رسم ومقطع"),
        (_replace_slide(deck, "classwork", graph=GRAPHS["plane"], alt="خط أعداد"), "غير شريحة بند"),
        (_replace_slide(deck, kind, alt=" "), "بلا نص بديل"),
    ):
        result = s16_item_graph(broken)
        assert _fails(result) and result.blocking
        assert any(message in d for d in result.details), result.details


@pytest.mark.django_db
def test_graph_slide_keeps_s10_and_s13(built):
    prep, _, clips, deck = _middle(built)
    ticket = period_items(prep).exit or period_items(prep).warmup[0]
    for graph in GRAPHS.values():
        slide = item_slide("exit", replace(ticket, graph=graph))
        only = replace(deck, slides=(slide,))
        assert s13_no_guide_text(only, prep).status == PASS
        assert s10_accessibility(only, prep).status == PASS
    clipped = _replace_slide(deck, "recall", clip=clips[0])
    assert _fails(s10_accessibility(clipped, prep)) and _fails(s13_no_guide_text(clipped, prep))


@pytest.mark.django_db
def test_s6_uses_the_narrow_width_on_graph_slides(built):
    _, _, _, deck = _middle(built)
    long = ("س" * 80,)  # سطران بالعرض الكامل وثلاثة بجانب الرسم
    assert s6_density(_replace_slide(deck, "recall", bullets=long)).status == PASS
    assert _fails(s6_density(_replace_slide(deck, "recall", bullets=long, graph=GRAPHS["plane"])))


# ---- بنود بنك الأسئلة في شريحتي التحقق والخروج ----


def _item_slides(deck):
    return [s for s in deck.slides if s.kind in ("check", "exit") and len(s.bullets) == 5]


def _with_items(built):
    return next(b for b in built if any(s.kind == "exit" and len(s.bullets) == 5 for s in b[3].slides))


def test_check_and_exit_show_bank_items(built):
    prep, _, _, deck = _with_items(built)
    exit_slide = next(s for s in deck.slides if s.kind == "exit")
    assert [b[:2] for b in exit_slide.bullets[1:]] == ["أ)", "ب)", "ج)", "د)"]
    assert any(s.kind == "check" and len(s.bullets) == 5 for s in deck.slides)
    assert prep.exit_ticket is not None
    assert sum(len(_item_slides(b[3])) for b in built) > len(built)  # أغلب الحصص ببنود لا نصوص احتياطية


def test_answer_key_and_error_kind_in_notes_only(built):
    from apps.papers.domain.generators import ERROR_KINDS

    _, _, _, deck = _with_items(built)
    for s in _item_slides(deck):
        notes = " ".join(s.notes)
        assert "الإجابة الصحيحة" in notes and "اختر ثم برّر" in notes
        assert sum("الخيار" in n for n in s.notes) == 3
        assert not any(m in " ".join(s.bullets) for m in ("الإجابة الصحيحة", *ERROR_KINDS.values()))


def test_items_are_deterministic_by_seed(built):
    prep, _, clips, deck = _with_items(built)
    assert build_period_deck(prep, clips).slides == deck.slides
    assert deck.key == period_deck_key(prep, clips)


def test_every_deck_with_items_passes_density_and_words(built):
    for prep, _, _, deck in built:
        for check in (s6_density, s9_direction, s13_no_guide_text):
            result = check(deck) if check is not s13_no_guide_text else check(deck, prep)
            assert not _fails(result), (prep.lesson, prep.k, result)


# ---- سؤالا التهيئة: لا حصة بتهيئة بلا سؤال محدد (المقرران) ----


@pytest.fixture(params=["g10-s1", "g12-sci-s1"])
def course_built(request, loaded_courses):
    """(التحضير، العرض) لكل حصة دروس في المقرر."""
    rows = lesson_preps(request.param)
    return [(r.prep, build_period_deck(r.prep, fake_clips(r.prep))) for r in rows]


def test_every_period_opens_with_two_concrete_questions_and_answers(course_built):
    from apps.planning.domain.check_items import period_items

    assert course_built
    for prep, deck in course_built:
        where = (prep.course, prep.lesson, prep.k)
        items = period_items(prep).warmup
        assert len(items) == 2 and items[0].stem != items[1].stem, where
        assert items == period_items(prep).warmup, where
        warmup = next(s for s in prep.stages if s.name == "warmup")
        assert warmup.strategy == "opening-warmup-question", where
        slides = [s for s in deck.slides if s.kind == "recall"]
        assert len(slides) == 2, where
        for slide in slides:
            # خيارات الرسم الصحيح صور في شبكة الشريحة لا نقاط نصية
            expected = [] if slide.option_graphs else ["أ)", "ب)", "ج)", "د)"]
            assert [b[:2] for b in slide.bullets[1:]] == expected, where
            assert "الإجابة الصحيحة" in " ".join(slide.notes), where


def test_warmup_questions_come_from_earlier_content(course_built):
    from apps.papers.domain.prerequisites import LESSON
    from apps.planning.domain.check_items import period_items

    for prep, _ in course_built:
        first, second = period_items(prep).warmup
        where = (prep.course, prep.lesson, prep.k)
        allowed = {*prep.earlier_lessons, LESSON}
        assert first.lesson in allowed | ({prep.lesson} if prep.k > 1 else set()), where
        assert second.lesson in allowed, where
        if first.lesson == prep.lesson:
            assert first.example in prep.previous_examples, where


# ---- صيغ LaTeX رموز مقروءة على شرائح البنود ----


def test_no_raw_latex_on_any_item_slide(built):
    import re

    raw = re.compile(r"\$|\\|\[a-zA-Z]|\{|\}")
    for prep, _, _, deck in built:
        for s in deck.slides:
            if s.kind in ("check", "exit", "recall"):
                for text in (*s.bullets, *s.notes):
                    assert not raw.search(display(text)), (prep.lesson, prep.k, s.kind, text)
