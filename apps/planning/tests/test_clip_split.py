"""قسمة مثال الكتاب خطوات بعرض الشريحة (قرار المالك 2026-12-11): مواضع القص عند الفراغات البيضاء، والكتلة بلا فراغ، والقص
نفسه، وضمّ الأجزاء المتتالية، وأجزاؤه في العرض بعدد التحضير نفسه."""

import hashlib

import pytest

from apps.assets.models import Asset
from apps.assets.storage import get_storage
from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import Lesson
from apps.planning import example_clips, selectors, services
from apps.planning.domain.deck import CUT_RULE, LEGACY_CUT_RULE, DeckError, ExampleClip, content_digest
from apps.planning.example_clips import (
    Piece,
    blocks,
    find_cuts,
    merge_groups,
    merge_short_continuations,
    piece_sizes,
    stack_gap,
)
from apps.planning.png_stack import _encode, blank_rows, frame_columns, rgb_rows, slice_png
from apps.planning.pptx_checks import _pictures
from apps.planning.pptx_export import (
    CLIP_PREFIX,
    EMU_PER_INCH,
    MIN_CLIP_DPI,
    STEP_BOX,
    STEP_MIN_PX,
    STEP_PREFIX,
    fills_width,
    fit,
    step_height,
)
from apps.planning.tests.test_clip_merge import _deck_text_and_clips

WIDTH = 200
STEP = step_height(WIDTH)  # أطول خطوة تُعرض بعرض منطقتها لمقطع بهذا العرض
INK, BLANK = b"\x00" + b"\x00" * (3 * WIDTH), b"\x00" + b"\xff" * (3 * WIDTH)


def png(*blocks: tuple[int, bool]) -> bytes:
    return _encode(WIDTH, [line for height, ink in blocks for line in [INK if ink else BLANK] * height])


TALL = png((150, True), (10, False), (150, True))
LINES = png(*[(30, True), (10, False)] * 5, (30, True))  # ستة أسطر بينها فراغات: 230 صفًّا


def test_step_geometry_is_the_fit_in_the_step_box():
    _, _, cx, cy = STEP_BOX
    assert STEP == 98
    for size in ((WIDTH, STEP), (WIDTH, STEP + 1), (1600, 900), (4000, 300), (4484, 2134), (900, 1600)):
        assert fills_width(*size) == (fit(*size, cx, cy)[0] == cx), size
    assert fills_width(WIDTH, STEP) and not fills_width(WIDTH, STEP + 1)


def test_short_clip_is_not_cut():
    assert find_cuts(png((STEP, True))) == ()


def test_lines_become_steps_that_each_fill_the_width():
    cuts = find_cuts(LINES)
    assert cuts == (75, 155)  # ثلاث خطوات أقل ما يسعه عرض المنطقة
    assert all(fills_width(w, h) for w, h, _ in piece_sizes(WIDTH, 230, cuts))
    pieces = slice_png(LINES, cuts)
    assert [(w, h) for _, w, h in pieces] == [(w, h) for w, h, _ in piece_sizes(WIDTH, 230, cuts)]
    assert [row for data, _, _ in pieces for row in rgb_rows(data)[1]] == rgb_rows(LINES)[1]
    assert blocks(WIDTH, 230, cuts) == 0


def test_cut_falls_in_the_widest_gap_not_between_two_lines_of_a_paragraph():
    # عنوان ثم فراغ فقرة (20) ثم فقرة من سطرين بينهما فراغ سطر (6): خطوتان في الحالين، والقص في فراغ الفقرة
    clip = png((20, True), (20, False), (30, True), (6, False), (30, True))
    assert find_cuts(clip) == (30,)
    # وأقل عدد من الخطوات قبل سعة الفراغ: لا يُقص في فراغ أوسع إن زاد الخطوات
    assert len(find_cuts(LINES)) == 2


def test_block_without_a_gap_stays_one_step_and_is_counted():
    clip = png((40, True), (10, False), (150, True))
    assert find_cuts(clip) == (45,)
    assert blocks(WIDTH, 200, (45,)) == 1
    clip = png((150, True), (10, False), (40, True))  # الكتلة أولًا: تمتد إلى أول فراغ بعدها
    assert find_cuts(clip) == (155,)
    assert blocks(WIDTH, 200, (155,)) == 1
    assert find_cuts(png((310, True))) == ()  # لا يُقص عبر الحبر
    assert blocks(WIDTH, 310, ()) == 1


def test_bad_cuts_are_rejected():
    with pytest.raises(DeckError):
        slice_png(TALL, (400,))


def text_line(i: int) -> bytes:
    """صف حبر كسطر نص: البكسل حبر إن كان (العمود + i) زوجيًا، فلا عمود محتوى حبره في أكثر من نصف الصفوف."""
    return b"\x00" + b"".join(b"\x00" * 3 if (x + i) % 2 == 0 else b"\xff" * 3 for x in range(WIDTH))


def framed(frame: int, layout: tuple[int, int, int] = (145, 20, 145), header: int = 0) -> bytes:
    """ترويسة `header` صفًّا بيضاء بلا إطار، ثم كتلتا حبر نصي بينهما فراغ أبيض (`layout`: الأولى والفراغ والثانية)،
    وإطار داكن عرضه `frame` عمودًا عند الحافة اليمنى في كل صف بعد الترويسة."""
    top, gap, bottom = layout
    kinds = [False] * header + [True] * top + [False] * gap + [True] * bottom
    edge = b"\x00" * (3 * frame)
    lines = [text_line(i) if ink else BLANK for i, ink in enumerate(kinds)]
    return _encode(WIDTH, [line if i < header else line[: -len(edge)] + edge for i, line in enumerate(lines)])


def test_framed_clip_is_cut_after_skipping_the_frame_columns():
    clip = framed(4)
    assert frame_columns(clip) == (196, 197, 198, 199)
    assert not any(blank_rows(clip))
    assert blank_rows(clip, skip=frame_columns(clip)) == [False] * 145 + [True] * 20 + [False] * 145
    assert find_cuts(clip) == (155,)  # كتلتان أقصر من كتلة واحدة


def test_continuation_with_an_unframed_header_is_cut_after_skipping_the_frame():
    clip = framed(4, (130, 20, 135), header=25)  # الإطار في 285 من 310 صفوف = 0.919
    assert frame_columns(clip, share=0.95) == ()
    assert frame_columns(clip) == (196, 197, 198, 199)
    assert find_cuts(clip) == (165,)


def test_frame_in_too_few_rows_or_too_wide_is_not_a_frame():
    for clip in (framed(4, (130, 20, 110), header=50), framed(8)):  # 0.839 من الصفوف، وفوق 3% من العرض
        assert frame_columns(clip) == ()
        assert find_cuts(clip) == ()


def test_clip_without_a_block_never_looks_for_a_frame(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("frame_columns استُدعيت")

    monkeypatch.setattr(example_clips, "frame_columns", fail)
    assert find_cuts(LINES) == (75, 155)


@pytest.mark.parametrize("clip", [TALL, framed(4), framed(8)], ids=["tall", "frame4", "frame8"])
def test_blank_rows_without_skip_keeps_its_definition(clip):
    width, rows = rgb_rows(clip)
    reference = [sum(v < 235 for v in row) <= int(3 * width * 0.005) for row in rows]
    assert blank_rows(clip) == reference


# ---- الضمّ والعرض ----


def test_consecutive_pieces_join_while_the_stack_fills_the_width():
    gap = stack_gap(WIDTH)
    assert 40 + gap + 40 <= STEP < 60 + gap + 60
    assert merge_groups([Piece(WIDTH, 40), Piece(WIDTH, 40), Piece(WIDTH, 60)]) == [[0, 1], [2]]
    assert merge_groups([Piece(WIDTH, 60), Piece(WIDTH, 60)]) == [[0], [1]]
    # لا تُضمّ أجزاء قاعدتين، وبالقاعدة الأولى تلحق التتمة القصيرة وحدها ولو طالت المجموعة
    assert merge_groups([Piece(WIDTH, 40, LEGACY_CUT_RULE), Piece(WIDTH, 40)]) == [[0], [1]]
    legacy = [Piece(1600, 900, LEGACY_CUT_RULE), Piece(1600, 350, LEGACY_CUT_RULE)]
    assert merge_groups(legacy) == [[0, 1]]


def test_deck_clips_are_split_and_renumbered_with_the_same_count_as_the_prep():
    source = (ExampleClip(n=2, png=LINES, width_px=WIDTH, height_px=230, cuts=(75, 155)),)
    shown = merge_short_continuations(source)
    assert [(c.part, c.height_px, c.rule) for c in shown] == [
        (1, 75, CUT_RULE),
        (2, 80, CUT_RULE),
        (3, 75, CUT_RULE),
    ]
    assert len(shown) == len(merge_groups(piece_sizes(WIDTH, 230, (75, 155))))


def test_short_continuation_joins_the_last_step_of_its_example():
    first = ExampleClip(n=1, png=png((40, True)), width_px=WIDTH, height_px=40)
    cont = ExampleClip(n=1, png=png((40, True)), width_px=WIDTH, height_px=40, part=2)
    (merged,) = merge_short_continuations((first, cont))
    assert (merged.part, merged.height_px, merged.rule) == (1, 40 + stack_gap(WIDTH) + 40, CUT_RULE)
    assert fills_width(merged.width_px, merged.height_px)


def test_cuts_and_rule_change_the_deck_digest():
    assert content_digest("a", ()) == content_digest("a", None) == "a"  # القاعدة الأولى بتجزئتها القديمة
    assert content_digest("a", (155,)) != "a"
    assert len({content_digest("a", (), CUT_RULE), content_digest("a", (155,), CUT_RULE), "a"}) == 3
    assert content_digest("a", (155,), CUT_RULE) != content_digest("a", (155,), LEGACY_CUT_RULE)


# ---- ملف العرض بخطوات القاعدة الجديدة ----


STEP_WIDTH = 2000  # بعرض منطقة الخطوة كله دقته فوق حد S7 (150 بكسل لكل بوصة)


def wide_png(*rows: tuple[int, bool], shade: int = 0) -> bytes:
    ink, blank = b"\x00" + bytes([shade]) * (3 * STEP_WIDTH), b"\x00" + b"\xff" * (3 * STEP_WIDTH)
    return _encode(STEP_WIDTH, [line for height, dark in rows for line in [ink if dark else blank] * height])


def _step_asset(lesson, n: int, data: bytes) -> list[int]:
    sha = hashlib.sha256(data).hexdigest()
    key = f"assets/{GRADE10_SLUG}/{lesson.code}/example{n}-0-{sha[:16]}.png"
    get_storage().put(key, data, "image/png")
    width, height = example_clips.png_size(data)
    cuts = list(find_cuts(data))
    Asset.objects.create(
        course=lesson.course,
        lesson=lesson,
        kind=Asset.Kind.EXAMPLE,
        number=n,
        part=0,
        key=key,
        sha256=sha,
        size=len(data),
        width=width,
        height=height,
        cuts=cuts,
        cut_rule=CUT_RULE,
    )
    return cuts


@pytest.mark.django_db
def test_deck_file_shows_each_step_at_the_full_width_of_its_box(loaded_courses):
    """المسار كله بالقاعدة الجديدة: أصل قُص عند النشر → `continuations` التحضير من الفهرس = شرائح خطوات المثال في الملف، كل
    خطوة بعرض منطقتها تحت الشريط الأرق، والعرض يجتاز معاييره الحاجبة (S7 منها)."""
    first = next(p for p in selectors.lesson_preps(GRADE10_SLUG) if p.prep.examples).prep
    lesson = Lesson.objects.get(course__slug=GRADE10_SLUG, code=first.lesson)
    target = first.examples[0].n
    numbers = {
        e.n
        for p in selectors.lesson_preps(GRADE10_SLUG)
        if p.prep.lesson == first.lesson
        for e in p.prep.examples
    }
    lines = wide_png(*[(200, True), (40, False)] * 5, (200, True))  # ستة أسطر: أطول من خطوة واحدة بعرضه
    for n in sorted(numbers):
        cuts = _step_asset(lesson, n, lines if n == target else wide_png((900, True), shade=n))
        if n == target:
            steps = piece_sizes(STEP_WIDTH, 1400, cuts)
            assert len(steps) > 1 and all(fills_width(w, h) for w, h, _ in steps)
    shown = len(merge_groups(steps))

    prep = next(
        p.prep
        for p in selectors.lesson_preps(GRADE10_SLUG)
        if p.prep.lesson == first.lesson and target in {e.n for e in p.prep.examples}
    )
    example = next(e for e in prep.examples if e.n == target)
    assert example.continuations == shown
    assert example.weight == sum(
        d for d, _ in example.rows
    )  # الوزن من مقاطع الكتاب: مقطع واحد مهما كانت خطواته

    key = services.build_period_deck_file(
        GRADE10_SLUG, prep.lesson, prep.k
    )  # يرفع DeckError إن فشل معيار حاجب
    assert services.deck_state(key) == ("ready", "")
    assert key == services.prepare_deck(GRADE10_SLUG, prep.lesson, prep.k)
    data = get_storage().get(key)
    pictures = list(_pictures(data, CLIP_PREFIX))
    assert pictures and all(shape.startswith(STEP_PREFIX) for _, shape, *_ in pictures)
    assert all(cx == STEP_BOX[2] for _, _, cx, *_ in pictures)  # كل خطوة بعرض منطقتها
    text, _ = _deck_text_and_clips(data)
    assert text.count(f"تابع المثال {target}") == shown - 1


def test_a_step_too_narrow_for_its_box_is_shown_at_the_scale_of_its_example():
    """سطر تتمة ضيق لا يبلغ بعرض منطقته دقة S7: يُوسَّع ببياض يساره إلى عرض مثاله، فيُعرض بمقياس خطوات مثاله."""
    narrow_width = 1000
    narrow = _encode(narrow_width, [b"\x00" + b"\x00" * (3 * narrow_width)] * 118)
    assert (
        narrow_width * EMU_PER_INCH / STEP_BOX[2] < MIN_CLIP_DPI and narrow_width < STEP_MIN_PX <= STEP_WIDTH
    )
    first = ExampleClip(n=1, png=wide_png((900, True)), width_px=STEP_WIDTH, height_px=900)
    cont = ExampleClip(n=1, png=narrow, width_px=narrow_width, height_px=118, part=2)
    shown = merge_short_continuations((first, cont))
    assert [(c.part, c.width_px, c.height_px) for c in shown] == [(1, STEP_WIDTH, 900), (2, STEP_WIDTH, 118)]
    assert shown[0] is first  # لا يُضمّان: مضمومين أطول من خطوة بعرضه
    assert len(shown) == len(merge_groups([Piece(STEP_WIDTH, 900), Piece(narrow_width, 118)]))
    width, rows = rgb_rows(shown[1].png)
    pad = 3 * (STEP_WIDTH - narrow_width)
    assert width == STEP_WIDTH and all(
        r[:pad] == b"\xff" * pad and r[pad:] == b"\x00" * (3 * narrow_width) for r in rows
    )
    # المثال الضيق كله (دقة منخفضة) لا يُوسَّع: يرفضه S7
    low = ExampleClip(n=2, png=narrow, width_px=narrow_width, height_px=118)
    assert merge_short_continuations((low,)) == (low,)
