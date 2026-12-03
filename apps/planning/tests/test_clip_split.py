"""قسمة المقطع الطويل عند فراغ أبيض: مواضع القص، والقص نفسه، وأجزاؤه في العرض."""

import pytest

from apps.planning import example_clips
from apps.planning.domain.deck import DeckError, ExampleClip, content_digest
from apps.planning.example_clips import (
    MAX_ASPECT,
    find_cuts,
    merge_groups,
    merge_short_continuations,
    piece_sizes,
)
from apps.planning.png_stack import _encode, blank_rows, frame_columns, rgb_rows, slice_png

WIDTH = 200
INK, BLANK = b"\x00" + b"\x00" * (3 * WIDTH), b"\x00" + b"\xff" * (3 * WIDTH)


def png(*blocks: tuple[int, bool]) -> bytes:
    return _encode(WIDTH, [line for height, ink in blocks for line in [INK if ink else BLANK] * height])


TALL = png((150, True), (10, False), (150, True))  # 310 على 200: أطول من الحد


def test_short_clip_is_not_cut():
    assert find_cuts(png((200, True))) == ()


def test_tall_clip_is_cut_in_the_white_gap_and_pieces_fit():
    cuts = find_cuts(TALL)
    assert cuts == (155,)
    assert all(h <= MAX_ASPECT * w for w, h in piece_sizes(WIDTH, 310, cuts))
    pieces = slice_png(TALL, cuts)
    assert [(w, h) for _, w, h in pieces] == piece_sizes(WIDTH, 310, cuts)
    assert [row for data, _, _ in pieces for row in rgb_rows(data)[1]] == rgb_rows(TALL)[1]


def test_tall_clip_without_a_gap_is_reported_not_cut_through_ink():
    assert find_cuts(png((310, True))) is None


def test_bad_cuts_are_rejected():
    with pytest.raises(DeckError):
        slice_png(TALL, (400,))


def test_deck_clips_are_split_and_renumbered_with_the_same_count_as_the_prep():
    source = (ExampleClip(n=2, png=TALL, width_px=WIDTH, height_px=310, cuts=(155,)),)
    shown = merge_short_continuations(source)
    assert [(c.part, c.height_px) for c in shown] == [(1, 155), (2, 155)]
    assert len(shown) == len(merge_groups(piece_sizes(WIDTH, 310, (155,))))


def test_cuts_change_the_deck_digest():
    assert content_digest("a", ()) == content_digest("a", None) == "a"
    assert content_digest("a", (155,)) != "a"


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


def test_tall_framed_clip_is_cut_after_skipping_the_frame_columns():
    clip = framed(4)
    assert frame_columns(clip) == (196, 197, 198, 199)
    assert not any(blank_rows(clip))
    assert blank_rows(clip, skip=frame_columns(clip)) == [False] * 145 + [True] * 20 + [False] * 145
    cuts = find_cuts(clip)
    assert cuts == (155,)
    assert all(h <= MAX_ASPECT * w for w, h in piece_sizes(WIDTH, 310, cuts))


def test_continuation_with_an_unframed_header_is_cut_after_skipping_the_frame():
    clip = framed(4, (130, 20, 135), header=25)  # الإطار في 285 من 310 صفوف = 0.919
    assert frame_columns(clip, share=0.95) == ()
    assert frame_columns(clip) == (196, 197, 198, 199)
    cuts = find_cuts(clip)
    assert cuts == (165,)
    assert all(h <= MAX_ASPECT * w for w, h in piece_sizes(WIDTH, 310, cuts))


def test_frame_in_too_few_rows_is_not_a_frame():
    clip = framed(4, (130, 20, 110), header=50)  # الإطار في 260 من 310 صفوف = 0.839
    assert frame_columns(clip) == ()
    assert find_cuts(clip) is None


def test_wide_dark_band_is_not_a_frame():
    clip = framed(8)  # فوق 3% من العرض
    assert frame_columns(clip) == ()
    assert find_cuts(clip) is None


def test_strictly_cuttable_clip_never_looks_for_a_frame(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("frame_columns استُدعيت")

    monkeypatch.setattr(example_clips, "frame_columns", fail)
    assert find_cuts(TALL) == (155,)


@pytest.mark.parametrize("clip", [TALL, framed(4), framed(8)], ids=["tall", "frame4", "frame8"])
def test_blank_rows_without_skip_keeps_its_definition(clip):
    width, rows = rgb_rows(clip)
    reference = [sum(v < 235 for v in row) <= int(3 * width * 0.005) for row in rows]
    assert blank_rows(clip) == reference
