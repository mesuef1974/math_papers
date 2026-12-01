"""مستخرج الشرائح النصية: قواميس مختلقة للمحلّل، وPDF يولّده الاختبار للقارئ والأمر. لا نص من مصدر حقيقي."""

import json
from pathlib import Path

import pytest

from tools.extraction import slides
from tools.extraction.slides import main, parse

W, H = 960, 540
MARK = "Zyqmark"


def ln(text, x, y, size=20, width=300, text_x=None):
    line = {"text": text, "bbox": [x, y, x + width, y + size * 1.2], "size": size, "bold": False}
    if text_x is not None:
        line["text_x"] = [text_x, text_x + 8]
    return line


def img(*box):
    area = (box[2] - box[0]) * (box[3] - box[1])
    return {"box": list(box), "cover": round(area / (W * H), 4)}


FULL = img(0, 0, W, H)


def page(*lines, images=(), chars=None):
    total = sum(len("".join(line["text"].split())) for line in lines)
    return {
        "width": W,
        "height": H,
        "lines": list(lines),
        "images": list(images),
        "chars": total if chars is None else chars,
    }


def one(*lines, options=None, **kw):
    return parse([page(*lines, **kw)], options)["slides"][0]


# ── المحلّل ──


def test_title_is_largest_font_wherever_it_is():
    slide = one(
        ln("small header", 40, 10, 14), ln("the body text here", 40, 60), ln("Big Title", 40, 300, 60)
    )
    assert slide["title"] == "Big Title"
    assert [item["text"] for item in slide["items"]] == ["small header", "the body text here"]


def test_wrapped_title_is_joined():
    body = ln("a body line long enough to carry most characters", 40, 250)
    slide = one(ln("A rather long", 40, 40, 40), ln("title here", 40, 90, 40), body)
    assert slide["title"] == "A rather long title here"
    assert len(slide["items"]) == 1


def test_scattered_lines_of_one_size_give_null_title():
    slide = one(ln("first", 40, 100), ln("second", 40, 400))
    assert slide["title"] is None and slide["kind"] == "content"


def test_more_than_title_lines_of_one_size_give_null_title():
    lines = [ln("line", 40, 100 + 24 * i) for i in range(5)]
    assert one(*lines)["title"] is None
    assert one(*lines, options={"title_lines": 5})["title"] == "line line line line line"


def test_body_sized_title_does_not_swallow_numbered_item():
    slide = one(ln("Heading", 40, 100), ln("1. first point", 40, 124))
    assert slide["title"] is None
    assert [item["marker"] for item in slide["items"]] == ["none", "number"]
    bigger = one(
        ln("Heading", 40, 100, 30), ln("1. first point of the list", 40, 136, 30), ln("body " * 9, 40, 300)
    )
    assert bigger["title"] == "Heading" and bigger["items"][0]["marker"] == "number"


def test_wrapped_line_joins_its_item_and_bullet_starts_another():
    slide = one(
        ln("• first item that", 60, 250, text_x=80),
        ln("wraps around", 80, 275),
        ln("• second", 60, 300, text_x=80),
        ln("plain far below", 80, 400),
    )
    assert [item["text"] for item in slide["items"]] == [
        "first item that wraps around",
        "second",
        "plain far below",
    ]


@pytest.mark.parametrize("direction", ["ltr", "rtl"])
def test_three_offsets_give_three_levels(direction):
    offsets = [60, 100, 140]
    lines = [
        ln(f"• level {i}", x if direction == "ltr" else W - x - 300, 200 + 60 * i)
        for i, x in enumerate(offsets)
    ]
    slide = one(*lines, options={"direction": direction})
    assert [item["level"] for item in slide["items"]] == [1, 2, 3]


def test_direction_is_inferred_and_reading_starts_from_its_side():
    parsed = parse([page(ln("يمين", 600, 300), ln("يسار", 40, 300))])
    assert parsed["direction"] == "rtl"
    assert [item["text"] for item in parsed["slides"][0]["items"]] == ["يمين", "يسار"]
    assert parse([page(ln("left", 40, 300))])["direction"] == "ltr"


@pytest.mark.parametrize(
    ("raw", "marker", "text"),
    [
        ("• alpha", "bullet", "alpha"),
        ("▪alpha", "bullet", "alpha"),
        ("◦ alpha", "bullet", "alpha"),
        ("– alpha", "bullet", "alpha"),
        ("§ alpha", "bullet", "alpha"),
        (" alpha", "bullet", "alpha"),
        ("1. alpha", "number", "alpha"),
        ("a) alpha", "number", "alpha"),
        ("(2) alpha", "number", "alpha"),
        ("1.5 alpha", "none", "1.5 alpha"),
        ("-5 alpha", "none", "-5 alpha"),
    ],
)
def test_markers_are_stripped(raw, marker, text):
    slide = one(ln(raw, 60, 300), ln("zz", 60, 450))
    chars = len("".join(raw.split())) - len("".join(text.split()))
    assert slide["items"][0] == {"level": 1, "marker": marker, "marker_chars": chars, "text": text}
    assert slide["coverage"] == 1.0


def test_lone_bullet_line_joins_its_row():
    slide = one(ln("•", 60, 300, width=8), ln("after the glyph", 80, 300), ln("wrapped", 80, 325))
    assert slide["items"] == [
        {"level": 1, "marker": "bullet", "marker_chars": 1, "text": "after the glyph wrapped"}
    ]
    assert slide["coverage"] == 1.0


def test_repeated_header_footer_and_printed_number():
    pages = [
        page(
            ln("Course header", 40, 5, 12),
            ln(f"Topic {word}", 40, 60, 36),
            ln(f"body text about the colour {word}", 60, 250),
            ln(f"Lecture 7 page {n}", 40, 510, 10),
            ln(str(n), 900, 510, 10, width=20),
        )
        for n, word in enumerate(["red", "green", "blue"], start=1)
    ]
    result = parse(pages)["slides"]
    for n, slide in enumerate(result, start=1):
        assert (slide["furniture"], slide["printed"], len(slide["items"])) == (3, n, 1)
        assert slide["coverage"] == 1.0 and slide["status"] == "ok"


def test_single_page_has_no_repeated_furniture():
    assert one(ln("alone", 40, 300))["furniture"] == 0


def test_kinds():
    assert one(ln("Only a title", 40, 60, 40))["kind"] == "title"
    assert one(ln("Title", 40, 60, 40), images=[img(0, 0, 480, 540)])["kind"] == "figure"
    assert (
        one(ln("Title", 40, 60, 40), ln("body " * 4, 40, 300), images=[img(0, 0, 96, 540)])["kind"]
        == "content"
    )


def test_low_coverage_is_review():
    slide = one(ln("abcd", 40, 300), chars=8)
    assert (slide["coverage"], slide["status"]) == (0.5, "review")


def test_ok_slide_accounts_for_every_char():
    lines = [ln("Title", 40, 60, 40), ln("1. one", 60, 300), ln("9", 900, 510, 10)]
    slide = one(*lines)
    assert slide["status"] == "ok" and slide["chars"] == len("Title1.one9")
    assert slide["coverage"] == 1.0


@pytest.mark.parametrize("times", [0, 2])
def test_dropped_or_repeated_line_is_review(monkeypatch, times):
    lines = [ln("Title", 40, 60, 40), ln("a body line that stays", 60, 250), ln("the last line", 60, 400)]
    assert one(*lines)["status"] == "ok"
    original = slides._items
    monkeypatch.setattr(slides, "_items", lambda rest, *args: original(rest[:-1] + rest[-1:] * times, *args))
    slide = one(*lines)
    assert slide["status"] == "review"
    assert (slide["coverage"] < 1) == (times == 0)


def test_output_accounts_for_every_char():
    pages = [
        page(ln("Course header", 40, 5, 12), ln(f"• point {word}", 60, 250), ln("1. next", 60, 300))
        for word in ("red", "green")
    ]
    for slide in parse(pages)["slides"]:
        accounted = len("".join((slide["title"] or "").split())) + slide["furniture_chars"]
        accounted += sum(len("".join(i["text"].split())) + i["marker_chars"] for i in slide["items"])
        assert (accounted, slide["status"]) == (slide["chars"], "ok") and slide["furniture_chars"]


# ── القالب المقيس: نص مختلق بالمواضع والأحجام ──


def text_of(length):
    return ("lorem" * 20)[:length]


def sized(x, y, size, chars):
    return ln(text_of(chars), x, y, size, width=chars * size / 2)


def boxed(x0, y0, x1, y1, size, chars):
    return {"text": text_of(chars), "bbox": [x0, y0, x1, y1], "size": size, "bold": False}


def slide_a():
    title = [boxed(56.11, 182.45, 278.49, 222.41, 40, 13), boxed(111.07, 225.63, 214.55, 265.62, 40, 7)]
    tops = [159.44, 189.68, 219.89, 250.18, 280.42, 310.66]
    widths = [400, 484, 420, 470, 455, 410]
    body = [boxed(386.14, y, 386.14 + w, y + 34.13, 28, w // 14) for y, w in zip(tops, widths, strict=True)]
    return page(*title, *body)


def slide_b():
    title = [sized(90, 165, 36, 10), sized(75, 203, 36, 15), sized(71, 242, 36, 14)]
    body = [sized(399, y, 28, 30) for y in (100, 207, 301, 335, 408, 443)]
    return page(*title, *body)


def slide_c():
    lines = [
        ln(f"• {text_of(20)}", 23, y, 36, width=400, text_x=41)
        if y in (154, 281, 408)
        else ln(text_of(20), 41, y, 36, width=360)
        for y in (154, 194, 233, 281, 320, 359, 408, 447)
    ]
    return page(*lines)


def slide_d():
    return page(sized(325, 178, 38, 18), sized(305, 219, 38, 20), sized(414, 260, 38, 7), images=[FULL])


def slide_e():
    tops = [130.84, 155.18, 217.46, 241.84, 304.05, 328.46, 390.71, 415.07]
    body = [boxed(76.56, y, 476.56, y + 20.04, 20, 40) for y in tops]
    return page(boxed(73.32, 60.02, 231.64, 104.09, 44, 8), *body, images=[FULL, FULL, FULL])


@pytest.mark.parametrize(
    ("build", "indices", "title_chars", "items", "kind", "background"),
    [
        (slide_a, [0, 1], 20, 1, "content", False),
        (slide_b, [0, 1, 2], 39, 4, "content", False),
        (slide_c, [], 0, 3, "content", False),
        (slide_d, [0, 1, 2], 45, 0, "title", True),
        (slide_e, [0], 8, 4, "content", True),
    ],
    ids=["a", "b", "c", "d", "e"],
)
def test_measured_template(build, indices, title_chars, items, kind, background):
    sheet = build()
    assert slides._title(sheet["lines"], slides.DEFAULTS) == indices
    slide = parse([sheet])["slides"][0]
    assert slide["title"] == (" ".join(sheet["lines"][i]["text"] for i in indices) or None)
    assert len("".join((slide["title"] or "").split())) == title_chars
    assert (len(slide["items"]), slide["kind"], slide["background"]) == (items, kind, background)
    assert (slide["coverage"], slide["status"]) == (1.0, "ok")


# ── القالب الثاني: عنوان أعلى الشريحة (نص مختلق بالمواضع والأحجام المقيسة) ──


def row(x0, y0, x1, y1, size, chars, fill="l", mark="", text_x=None):
    line = {"text": mark + fill * chars, "bbox": [x0, y0, x1, y1], "size": size, "bold": False}
    if text_x is not None:
        line["text_x"] = [text_x, text_x + 9]
    return line


def stack(x0, size, height, tops, counts, **kw):
    return [row(x0, y, x0 + 600, y + height, size, c, **kw) for y, c in zip(tops, counts, strict=True)]


def deck_a():
    return page(
        row(163.2, 162.6, 835.7, 235.8, 44.04, 30),
        row(386.7, 215.3, 598.3, 288.6, 44.04, 10),
        row(428.0, 324.9, 557.3, 378.1, 32.04, 8),
    )


def deck_b():
    tops = [107.4, 151.1, 194.7, 228.3, 271.9, 305.5, 349.1, 392.8, 436.3]
    body = stack(60.7, 27.96, 31.2, tops, [27, 35, 54, 10, 52, 8, 37, 46, 50])
    return page(row(388.7, 29.9, 559.7, 62.3, 29.04, 10), *body)


def deck_c():
    bullets = stack(60.7, 24.0, 28.8, [120, 220], [30, 40], mark="▪", text_x=87.6)
    return page(row(60.7, 36.6, 164.6, 63.4, 24.0, 8), *bullets)


def titled(x1, y0, y1, size, fill):
    """شريحة أخرى من الملف عنوانها بالقاعدة الأولى."""
    return page(
        row(60.67, y0, x1, y1, size, 30, fill=fill), row(60.7, 200, 800, 228.8, 24.0, 90, fill=fill.upper())
    )


def deck_d():
    tops = [99.5, 125.9, 152.3, 225.2, 261.6, 297.9, 334.4, 370.8, 407.2, 443.6, 470.0]
    body = stack(53.5, 21.96, 25.1, tops, [67, 65, 67, 22, 32, 51, 47, 22, 43, 64, 6])
    return page(row(60.7, 34.6, 871.1, 62.4, 24.96, 59), *body)


def deck_e():
    tops = [103.1, 166.1, 228.8, 291.6, 354.5, 443.7]
    bullets = stack(60.5, 21.96, 24.5, tops, [40] * 6, mark="▪", text_x=87.6)
    wrapped = [129.6, 192.5, 255.2, 318.0, 380.9, 407.3, 470.0]
    wraps = stack(87.5, 21.96, 24.5, wrapped, [40] * 7)
    return page(row(60.7, 30.4, 730.9, 58.3, 24.96, 46), *bullets, *wraps)


def deck_f():
    bullets = stack(23.0, 36.02, 39.9, [154.3, 280.9, 407.5], [30] * 3, mark="▪", text_x=41.0)
    wraps = stack(41.0, 36.0, 39.9, [193.7, 232.6, 320.3, 359.2, 447.0], [30] * 5)
    return page(*bullets, *wraps)


def deck_g():
    tops = [203.4, 224.6, 245.7, 266.8, 329.1, 350.2, 371.3, 392.4]
    return page(
        row(60.7, 53.5, 569.6, 85.9, 29.04, 34),
        *stack(60.7, 21.96, 24.5, tops, [40] * 8),
        row(834.3, 207.3, 840.2, 227.0, 17.64, 1, fill="▪"),
        row(825.8, 333.0, 831.6, 352.7, 17.64, 1, fill="▪"),
        row(80.3, 426.8, 87.7, 449.8, 20.06, 1, fill="▪"),
    )


OTHERS = (titled(463.5, 28.5, 60.9, 29.04, "q"), titled(501.0, 27.9, 63.6, 32.04, "z"))
PLAIN, BULLET = (1, "none"), (1, "bullet")


@pytest.mark.parametrize(
    ("pages", "indices", "title_chars", "items", "kind"),
    [
        ([deck_a()], [0, 1], 40, [PLAIN], "title"),
        ([deck_b()], [0], 10, [PLAIN] * 7, "content"),
        ([deck_c(), *OTHERS], [0], 8, [BULLET] * 2, "content"),
        ([deck_c()], [], 0, [PLAIN, BULLET, BULLET], "content"),
        ([deck_c(), OTHERS[0]], [], 0, [PLAIN, BULLET, BULLET], "content"),
        ([deck_d()], [0], 59, [PLAIN] * 8, "content"),
        ([deck_e()], [0], 46, [BULLET] * 6, "content"),
        ([deck_f()], [], 0, [BULLET] * 3, "content"),
        ([deck_g()], [0], 34, [PLAIN] * 5, "content"),
    ],
    ids=["a", "b", "c-in-file", "c-alone", "c-one-other", "d", "e", "f", "g"],
)
def test_second_template(pages, indices, title_chars, items, kind):
    slide = parse(pages)["slides"][0]
    lines = pages[0]["lines"]
    assert slide["title"] == (" ".join(lines[i]["text"] for i in indices) or None)
    assert len("".join((slide["title"] or "").split())) == title_chars
    assert [(item["level"], item["marker"]) for item in slide["items"]] == items
    assert all(item["text"] for item in slide["items"])
    assert (slide["kind"], slide["coverage"], slide["status"]) == (kind, 1.0, "ok")


def test_lone_glyph_is_its_own_item_and_keeps_paragraphs_whole():
    items = parse([deck_g()])["slides"][0]["items"]
    assert [(i["marker"], i["marker_chars"]) for i in items] == [("none", 0)] * 5
    assert [len(i["text"].replace(" ", "")) for i in items] == [160, 1, 160, 1, 1]
    assert [i["text"] for i in items if len(i["text"]) == 1] == ["▪"] * 3


def test_lone_glyph_never_owns_a_wrapped_line_nor_shifts_levels():
    slide = one(
        ln("• outer", 60, 100, text_x=80),
        ln("▪", 100, 200, width=8),
        ln("after the glyph", 100, 225),
        ln("• inner", 140, 300, text_x=160),
    )
    assert [(i["level"], i["text"]) for i in slide["items"]] == [
        (1, "outer"),
        (2, "▪"),
        (2, "after the glyph"),
        (3, "inner"),
    ]


def test_title_seed_may_be_numbered_but_not_bulleted():
    body = ln("a body line long enough to carry most of the characters", 40, 250, 18)
    assert one(ln("2. Heading", 40, 40, 21.96), body)["title"] == "2. Heading"
    assert one(ln("• Heading", 40, 40, 40), body)["title"] is None
    assert one(body, ln("• Heading", 40, 400, 40))["title"] is None


@pytest.mark.parametrize(
    "lines",
    [
        [ln("Heading", 40, 40, 21), ln("touching " * 6, 40, 66)],
        [ln("• Heading", 40, 40, 21), ln("far below " * 6, 40, 300)],
        [ln("1. Heading", 40, 40, 21), ln("far below " * 6, 40, 300)],
        [*(ln("block", 40, 40 + 25 * i, 21) for i in range(5)), ln("far below " * 9, 40, 400)],
        [ln("Heading", 40, 40, 21), ln("side", 600, 40), ln("far below " * 6, 40, 300)],
    ],
    ids=["adjacent", "bullet", "number", "long-block", "same-row"],
)
def test_top_block_that_is_not_a_title(lines):
    assert one(*lines)["title"] is None


@pytest.mark.parametrize("mark", ["• ", "▪"])
def test_text_x_joins_wrapped_line_with_or_without_space(mark):
    slide = one(ln(f"{mark}first", 60, 300, text_x=87), ln("wrapped", 87, 325))
    assert [(i["level"], i["text"]) for i in slide["items"]] == [(1, "first wrapped")]


def test_wrap_gap():
    def items(share, **options):
        lines = (ln("• first", 40, 300, text_x=60), ln("second", 60, 324 + 24 * share))
        return len(one(*lines, options=options)["items"])

    assert (items(0.25), items(0.40), items(0.40, wrap_gap=0.5)) == (1, 2, 1)


def test_wrap_gap_from_yaml(tmp_path, capsys):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")
    out = tmp_path / "out"
    pages = [page(ln("• first", 40, 300, text_x=60), ln("second", 60, 333.6))]

    def items():
        assert main([str(pdf), "--out", str(out)], read=lambda _: pages) == 0
        capsys.readouterr()
        return len(json.loads((out / "a.slides.json").read_text(encoding="utf-8"))["slides"][0]["items"])

    assert items() == 2
    (out / "slides.yaml").write_text("wrap_gap: 0.5\n", encoding="utf-8")
    assert items() == 1


def test_reader_text_x_with_or_without_space(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    document = pymupdf.open()
    sheet = document.new_page(width=W, height=H)
    writer = pymupdf.TextWriter(sheet.rect)  # يحفظ رمز النقطة بـ Unicode
    font = pymupdf.Font("helv")
    for y, text in ((100, "•alpha"), (200, "•  alpha"), (300, "plain"), (400, "•")):
        writer.append((60, y), text, font=font, fontsize=20)
    writer.write_text(sheet)
    document.save(tmp_path / "a.pdf")
    document.close()
    glued, spaced, plain, lone = slides.read_pdf(tmp_path / "a.pdf")[0]["lines"]
    assert 60 < glued["text_x"][0] < spaced["text_x"][0]
    assert plain["text_x"] is None and lone["text_x"] is None


# ── القالب الثالث: الرمز اللاحق ومحاذاة النهاية وعنوان الغلاف والعنوان القريب من المتن ──


def lines_at(x0, size, height, tops, ends, counts):
    return [row(x0, y, x1, y + height, size, c) for y, x1, c in zip(tops, ends, counts, strict=True)]


def deck_h():
    tops = [92.8, 156.0, 219.2, 240.8, 304.1, 325.7, 388.8, 452.1, 473.7, 495.3]
    ends = [430.6, 148.9, 799.4, 329.8, 810.6, 240.0, 149.4, 784.2, 770.0, 690.3]
    body = lines_at(60.7, 18.0, 20.6, tops, ends, [39, 11, 78, 29, 78, 19, 12, 70, 72, 66])
    marks = [(452.4, 96.2), (170.6, 159.3), (821.1, 222.6), (832.5, 307.5), (171.1, 392.2), (806.2, 455.5)]
    glyphs = [row(x, y, x + 5.3, y + 16.5, 14.4, 1, fill="▪") for x, y in marks]
    return page(row(61.8, 25.6, 868.8, 62.3, 32.06, 50), *body, *glyphs)


def deck_i():
    title = lines_at(
        18.7, 44.04, 49.1, [153.8, 206.6, 259.4, 312.2], [204.7, 292.7, 207.1, 295.1], [7, 10, 7, 13]
    )
    small = lines_at(
        385.8,
        12.0,
        13.7,
        [21.7, 35.6, 49.5, 63.5, 77.4, 91.4],
        [906.5, 904.4, 910.0, 904.3, 923.9, 612.3],
        [82, 76, 83, 75, 82, 34],
    )
    middle = lines_at(
        386.9, 15.96, 18.3, [128.5, 147.1, 165.7, 184.3], [838.5, 896.6, 897.4, 664.0], [54, 58, 60, 29]
    )
    ragged = [
        row(386.9, 231.6, 930.5, 252.2, 18.0, 56),
        row(623.5, 252.4, 925.2, 273.0, 18.0, 27),
        row(460.2, 337.8, 930.0, 356.1, 15.96, 51),
        row(654.4, 356.4, 925.1, 374.7, 15.96, 34),
        row(421.7, 441.2, 930.1, 459.5, 15.96, 63),
        row(401.7, 459.8, 925.0, 478.1, 15.96, 61),
    ]
    return page(*title, *small, *middle, *ragged)


def deck_j(images=(img(336, 0, 960, 540),)):
    spans = [(133.7, 128.9, 291.1, 7), (86.9, 180.5, 337.6, 10), (65.6, 232.1, 347.5, 14)]
    spans.append((101.3, 417.0, 311.5, 9))
    return page(*(row(x0, y, x1, y + 47.9, 42.96, c) for x0, y, x1, c in spans), images=images)


def deck_k():
    first = lines_at(
        383.6, 18.0, 20.6, [86.9, 107.8, 128.6, 149.5], [892.6, 906.1, 906.0, 765.4], [51, 53, 50, 38]
    )
    tops = [226.4, 245.0, 263.6, 344.1, 362.7, 381.3, 399.9]
    return page(*first, *stack(383.6, 15.96, 18.3, tops, [57, 58, 62, 59, 61, 54, 40]))


def deck_z():
    """المثال (ز) بنهايات أسطره الأولى المقيسة."""
    tops = [203.4, 224.6, 245.7, 266.8, 329.1, 350.2, 371.3, 392.4]
    ends = [812.7, 700.0, 710.0, 500.0, 803.9, 690.0, 720.0, 480.0]
    body = lines_at(60.7, 21.96, 24.5, tops, ends, [60, 60, 60, 38, 60, 60, 50, 40])
    return page(
        row(60.7, 53.5, 569.6, 85.9, 29.04, 34),
        *body,
        row(834.3, 207.3, 840.2, 227.0, 17.64, 1, fill="▪"),
        row(825.8, 333.0, 831.6, 352.7, 17.64, 1, fill="▪"),
        row(80.3, 426.8, 87.7, 449.8, 20.06, 1, fill="▪"),
    )


# عناوين الملف بالقاعدة الأولى في مواضع غير موضع كتلة (ك)
TITLES_K = (
    page(row(61.8, 25.6, 868.8, 62.3, 32.06, 50), *stack(60.7, 18.0, 20.6, [100], [90])),
    page(
        *stack(18.7, 44.04, 49.1, [153.8, 206.6, 259.4, 312.3], [7, 10, 7, 13]),
        row(386.9, 21.7, 900, 40.0, 15.96, 90, fill="m"),
    ),
)


@pytest.mark.parametrize(
    ("pages", "indices", "title_chars", "items", "kind"),
    [
        ([deck_h()], [0], 50, [(1, "bullet", 1, n) for n in (39, 11, 107, 97, 12, 208)], "content"),
        ([deck_i()], [0, 1, 2, 3], 37, [(1, "none", 0, n) for n in (432, 201, 83, 85, 124)], "content"),
        ([deck_j()], [0, 1, 2], 31, [(1, "none", 0, 9)], "figure"),
        ([deck_j(images=())], [0, 1, 2], 31, [(1, "none", 0, 9)], "title"),
        ([deck_k(), *TITLES_K], [], 0, [(1, "none", 0, n) for n in (192, 177, 214)], "content"),
        ([deck_z()], [0], 34, [(1, "bullet", 1, 218), (1, "bullet", 1, 210), (1, "none", 0, 1)], "content"),
    ],
    ids=["h", "i", "j", "j-no-image", "k", "z"],
)
def test_third_template(pages, indices, title_chars, items, kind):
    slide = parse(pages)["slides"][0]
    # أسطر العنوان بفهارسها في الصفحة المبنية
    expected = [pages[0]["lines"][i]["text"] for i in indices]
    assert slide["title"] == (" ".join(expected) or None)
    assert len("".join((slide["title"] or "").split())) == title_chars
    got = [
        (i["level"], i["marker"], i["marker_chars"], len("".join(i["text"].split()))) for i in slide["items"]
    ]
    assert got == items
    assert (slide["kind"], slide["coverage"], slide["status"]) == (kind, 1.0, "ok")


def mirrored(sheet):
    def flip(span):
        return [W - span[1], W - span[0]]

    lines = []
    for line in sheet["lines"]:
        x0, y0, x1, y1 = line["bbox"]
        left, right = flip([x0, x1])
        spans = {key: flip(line[key]) for key in ("ink", "text_x") if line.get(key)}
        lines.append({**line, **spans, "bbox": [left, y0, right, y1]})
    return {**sheet, "lines": lines}


@pytest.mark.parametrize("build", [deck_h, deck_i])
def test_trailing_glyph_and_end_alignment_mirror_in_rtl(build):
    ltr = parse([build()], {"direction": "ltr"})["slides"][0]
    rtl = parse([mirrored(build())], {"direction": "rtl"})["slides"][0]
    assert (rtl["title"], rtl["items"]) == (ltr["title"], ltr["items"])


@pytest.mark.parametrize(("gap", "joined"), [(0, True), (48, True), (49, False), (-1, False)])
def test_trailing_glyph_gap(gap, joined):
    glyph = ln("▪", 360 + gap, 300, width=8)  # ارتفاع السطر 24 ونهايته 360
    items = one(ln("text", 60, 300), glyph)["items"]
    expected = [("bullet", "text")] if joined else [("none", "text"), ("none", "▪")]
    assert [(i["marker"], i["text"]) for i in items] == expected


def test_line_takes_one_trailing_glyph():
    items = one(ln("text", 60, 300), ln("▪", 370, 300, width=8), ln("▪", 390, 300, width=8))["items"]
    assert [(i["marker"], i["text"]) for i in items] == [("bullet", "text"), ("none", "▪")]


@pytest.mark.parametrize(("size", "count"), [(20, 1), (21, 2)])
def test_end_aligned_line_needs_the_same_size(size, count):
    first, tail = ln("a long first line", 60, 300, width=400), ln("tail", 360, 324, size, width=100)
    # أكثر من `title_lines` أسطر كي لا تكون الشريحة شريحة عنوان
    slide = one(first, tail, *(ln("far below", 60, y) for y in (390, 440, 490)))
    assert slide["title"] is None and len(slide["items"]) == count + 3


def test_end_alignment_does_not_join_a_marked_item():
    slide = one(ln("• first line", 60, 300, width=400, text_x=80), ln("tail", 360, 324, width=100))
    assert len(slide["items"]) == 2


def test_one_size_slide_with_two_tall_blocks_has_no_title():
    slide = one(*(ln("block", 40, y) for y in (100, 124, 300, 324)))
    assert slide["title"] is None and slide["kind"] == "content"


def near_body(count, **options):
    block = stack(60, 18.0, 20.6, [40 + 21 * i for i in range(count)], [20] * count)
    return one(*block, *stack(60, 15.96, 18.3, [300, 319, 338, 357], [60] * 4), options=options)["title"]


def test_near_body_top_block_is_a_title_up_to_two_lines():
    assert near_body(2) is not None
    assert near_body(3) is None
    assert near_body(3, near_title_lines=3) is not None


def test_near_title_lines_from_yaml(tmp_path, capsys):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")
    out = tmp_path / "out"
    args = [str(pdf), "--out", str(out)]

    def title():
        assert main(args, read=lambda _: [deck_k()]) == 0
        capsys.readouterr()
        return json.loads((out / "a.slides.json").read_text(encoding="utf-8"))["slides"][0]["title"]

    assert title() is None
    (out / "slides.yaml").write_text("near_title_lines: 4\n", encoding="utf-8")
    assert len("".join(title().split())) == 192
    (out / "slides.yaml").write_text("near_titel_lines: 4\n", encoding="utf-8")
    assert main(args, read=lambda _: [deck_k()]) == 2
    assert "near_titel_lines" in capsys.readouterr().err


# ── الصور ──


def test_decor_background_and_content_images(tmp_path, capsys):
    panel = img(0, 0, 318, 540)
    # نص مختلف في كل شريحة كي لا يُعدّ أثاثًا
    texts = [ln(f"text {word}", 400, 300) for word in ("red", "green", "blue", "black", "white", "grey")]
    pages = [page(text, images=[panel]) for text in texts[:4]]
    pages += [
        page(texts[4], images=[img(100, 0, 484, 540)]),
        page(texts[5], images=[FULL]),
        page(images=[FULL]),
    ]
    out = tmp_path / "out"
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")

    def extract():
        assert main([str(pdf), "--out", str(out)], read=lambda _: pages) == 0
        capsys.readouterr()
        result = json.loads((out / "a.slides.json").read_text(encoding="utf-8"))["slides"]
        return [(s["kind"] == "figure", s["images"], s["decor"], s["background"]) for s in result]

    ornament = (False, 0, 1, False)
    rest = [(True, 1, 0, False), (False, 0, 0, True), (True, 1, 0, False)]
    assert extract() == [ornament] * 4 + rest
    (out / "slides.yaml").write_text("decor_pages: 5\n", encoding="utf-8")
    assert extract() == [(True, 1, 0, False)] * 4 + rest


def test_reader_returns_clipped_integer_boxes(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    document = pymupdf.open()
    sheet = document.new_page(width=W, height=H)
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 4, 4))
    pixmap.clear_with(128)
    sheet.insert_image(pymupdf.Rect(-100, 0, 318.2, 540), pixmap=pixmap, keep_proportion=False)
    document.save(tmp_path / "a.pdf")
    document.close()
    assert slides.read_pdf(tmp_path / "a.pdf")[0]["images"] == [{"box": [0, 0, 318, 540], "cover": 0.3315}]


# ── الأمر (لا يلزمه pymupdf) ──


def test_out_inside_repo_and_path_without_pdf(tmp_path, capsys):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")
    inside = Path(slides.__file__).parent / "_slides_out"
    assert main([str(pdf), "--out", str(inside)]) == 2
    assert not inside.exists()
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main([str(empty), "--out", str(tmp_path / "out")]) == 2
    assert "تعذّر" in capsys.readouterr().err


def test_unknown_option_key_is_an_error(tmp_path, capsys):
    out = tmp_path / "out"
    out.mkdir()
    (out / "slides.yaml").write_text("titel_ratio: 1.2\n", encoding="utf-8")
    (tmp_path / "a.pdf").write_bytes(b"x")
    assert main([str(tmp_path / "a.pdf"), "--out", str(out)]) == 2
    assert "titel_ratio" in capsys.readouterr().err
    (out / "slides.yaml").write_text("title_band: 0.35\n", encoding="utf-8")
    assert main([str(tmp_path / "a.pdf"), "--out", str(out)]) == 2
    assert "title_band" in capsys.readouterr().err


def test_unexpected_error_names_slide_and_type_only(tmp_path, capsys):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")
    flat = {**page(ln(MARK, 40, 300)), "width": 0}
    broken = {**page(ln(MARK, 40, 300)), "height": None}

    def raises(_):
        raise RuntimeError(MARK)

    for read, expected in (
        (lambda _: [page(ln("fine", 40, 300)), flat], ("a.pdf", "الشريحة 2", "ZeroDivisionError")),
        (lambda _: [broken], ("a.pdf", "الشريحة 1", "TypeError")),
        (raises, ("a.pdf", "RuntimeError")),
    ):
        assert main([str(pdf), "--out", str(tmp_path / "out")], read=read) == 2
        err = capsys.readouterr().err
        assert all(part in err for part in expected)
        assert MARK not in err and "Traceback" not in err
    assert not (tmp_path / "out").exists()


def test_direction_error_names_slide(tmp_path, capsys):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")
    broken = page(ln(MARK, 40, 300))
    broken["lines"][0]["text"] = None
    pages = [page(ln("fine", 40, 300)), broken]
    assert main([str(pdf), "--out", str(tmp_path / "out")], read=lambda _: pages) == 2
    err = capsys.readouterr().err
    assert "الشريحة 2" in err and "TypeError" in err
    assert MARK not in err and "Traceback" not in err


def test_partial_failure_over_good_output_leaks_nothing(tmp_path, capsys):
    folder = tmp_path / "src"
    folder.mkdir()
    for name in ("a.pdf", "b.pdf"):
        (folder / name).write_bytes(name.encode())
    out = tmp_path / "out"
    args = [str(folder), "--out", str(out)]

    def good(path):
        return [page(ln(MARK if path.name == "a.pdf" else "plain", 40, 300))]

    def failing(path):
        if path.name == "b.pdf":
            raise RuntimeError(MARK)
        return good(path)

    assert main(args, read=good) == 0
    capsys.readouterr()
    before = outputs(out)
    assert sorted(before) == ["a.slides.json", "b.slides.json", "slides_index.json"]
    assert main([*args, "--force"], read=failing) == 2
    captured = capsys.readouterr()
    assert "b.pdf" in captured.err and MARK not in captured.out + captured.err
    after = outputs(out)
    assert after == before
    assert [name for name, data in after.items() if MARK.encode() in data] == ["a.slides.json"]


# ── القارئ والأمر بملف مولَّد ──


def make_pdf(path: Path, titles=("Alpha", "Bravo", "Charlie"), mark=MARK):
    pymupdf = pytest.importorskip("pymupdf")
    document = pymupdf.open()
    for n, title in enumerate(titles, start=1):
        sheet = document.new_page(width=W, height=H)
        sheet.insert_text((60, 80), f"{title} {mark}", fontsize=36)
        sheet.insert_text((60, 220), f"- point {title} {mark}", fontsize=20)
        sheet.insert_text((100, 270), f"1. nested {title}", fontsize=18)
        sheet.insert_text((900, 520), str(n), fontsize=10)
    document.save(path)
    document.close()
    return path


def run(capsys, *args):
    code = main([str(a) for a in args])
    captured = capsys.readouterr()
    assert MARK not in captured.out + captured.err
    return code, captured.out, captured.err


def outputs(out: Path):
    return {p.name: p.read_bytes() for p in sorted(out.iterdir())}


def test_extraction_schema_and_coverage(tmp_path, capsys):
    pymupdf = pytest.importorskip("pymupdf")
    pdf = make_pdf(tmp_path / "Chapter 5 Notes.pdf")
    out = tmp_path / "out"
    code, stdout, _ = run(capsys, pdf, "--out", out)
    assert code == 0 and stdout.count("\n") == 1
    summary = json.loads(stdout)
    with pymupdf.open(pdf) as document:
        expected = [len("".join(sheet.get_text().split())) for sheet in document]
    assert summary["per_file"] == [{"file": pdf.name, "chars": expected}]
    assert {k: v for k, v in summary.items() if k != "per_file"} == {
        "files": 1,
        "written": 1,
        "skipped": 0,
        "pages": 3,
        "slides": 3,
        "titled": 3,
        "untitled": 0,
        "items": 6,
        "chars": sum(expected),
        "review": 0,
    }
    data = json.loads((out / "chapter_5_notes.slides.json").read_text(encoding="utf-8"))
    assert list(data) == ["schema_version", "source", "chapter", "direction", "options", "slides"]
    assert list(data["source"]) == ["file", "sha256", "pages"]
    assert (data["chapter"], data["direction"], data["options"]) == (5, "ltr", slides.DEFAULTS)
    for n, slide in enumerate(data["slides"], start=1):
        assert list(slide) == [
            "n",
            "printed",
            "kind",
            "title",
            "items",
            "furniture",
            "furniture_chars",
            "chars",
            "images",
            "decor",
            "background",
            "cover",
            "coverage",
            "status",
        ]
        assert (slide["n"], slide["printed"], slide["coverage"], slide["status"]) == (n, n, 1.0, "ok")
        assert [(i["level"], i["marker"]) for i in slide["items"]] == [(1, "bullet"), (2, "number")]
    index_text = (out / "slides_index.json").read_text(encoding="utf-8")
    assert MARK not in index_text
    assert list(json.loads(index_text)["files"][0]) == [
        "file",
        "sha256",
        "chapter",
        "pages",
        "slides",
        "titled",
        "items",
        "chars",
        "review",
    ]


def test_idempotence_force_and_changes(tmp_path, capsys):
    pdf = make_pdf(tmp_path / "a.pdf")
    out = tmp_path / "out"

    def counts(*extra):
        code, stdout, _ = run(capsys, pdf, "--out", out, *extra)
        assert code == 0
        summary = json.loads(stdout)
        return summary["written"], summary["skipped"]

    assert counts() == (1, 0)
    first = outputs(out)
    assert counts() == (0, 1) and outputs(out) == first
    assert counts("--force") == (1, 0) and outputs(out) == first
    make_pdf(pdf, titles=("Delta", "Echo"))
    assert counts() == (1, 0) and outputs(out) != first
    (out / "slides.yaml").write_text("title_ratio: 1.2\n", encoding="utf-8")
    assert counts() == (1, 0)
    assert counts() == (0, 1)


@pytest.mark.parametrize("old", [1, 2, 3, 4])
def test_old_schema_output_is_rebuilt(tmp_path, capsys, old):
    pdf = make_pdf(tmp_path / "a.pdf")
    out = tmp_path / "out"
    assert run(capsys, pdf, "--out", out)[0] == 0
    target = out / "a.slides.json"
    data = json.loads(target.read_text(encoding="utf-8"))
    target.write_text(json.dumps({**data, "schema_version": old}), encoding="utf-8")
    code, stdout, _ = run(capsys, pdf, "--out", out, "--check")
    assert code == 1 and "مخطط قديم" in stdout
    assert json.loads(run(capsys, pdf, "--out", out)[1])["written"] == 1
    assert json.loads(target.read_text(encoding="utf-8"))["schema_version"] == 5


def test_check_reports_without_writing(tmp_path, capsys):
    folder = tmp_path / "src"
    folder.mkdir()
    make_pdf(folder / "one 1.pdf")
    make_pdf(folder / "two 2.pdf", titles=("Delta", "Echo"))
    out = tmp_path / "out"
    assert run(capsys, folder, "--out", out, "--check")[0] == 1 and not out.exists()
    code, stdout, _ = run(capsys, folder, "--out", out)
    assert code == 0 and json.loads(stdout)["written"] == 2
    assert sorted(outputs(out)) == ["one_1.slides.json", "slides_index.json", "two_2.slides.json"]
    assert len(json.loads((out / "slides_index.json").read_text(encoding="utf-8"))["files"]) == 2
    assert run(capsys, folder, "--out", out, "--check")[:2] == (0, "مطابق\n")
    (out / "two_2.slides.json").unlink()
    before = outputs(out)
    code, stdout, _ = run(capsys, folder, "--out", out, "--check")
    assert code == 1 and stdout.startswith("فروق: 1 ") and "ناتج غائب" in stdout
    assert outputs(out) == before
    make_pdf(folder / "one 1.pdf", titles=("Golf",))
    assert "تجزئة مختلفة" in run(capsys, folder, "--out", out, "--check")[1]


def test_failures_leak_no_text(tmp_path, capsys):
    pymupdf = pytest.importorskip("pymupdf")
    folder = tmp_path / "src"
    folder.mkdir()
    make_pdf(folder / "a.pdf")
    blank = pymupdf.open()
    blank.new_page(width=W, height=H)
    blank.save(folder / "b.pdf")
    blank.close()
    out = tmp_path / "out"
    code, _, stderr = run(capsys, folder, "--out", out)
    assert code == 2 and "b.pdf" in stderr and not out.exists()
    (folder / "b.pdf").write_bytes(MARK.encode())
    assert run(capsys, folder, "--out", out)[0] == 2
    # فشل جزئي فوق ناتج سابق: يبقى كما هو والفهرس بلا نص
    assert run(capsys, folder / "a.pdf", "--out", out)[0] == 0
    before = outputs(out)
    make_pdf(folder / "a.pdf", titles=("Delta",))
    assert run(capsys, folder, "--out", out)[0] == 2
    assert outputs(out) == before
    assert MARK not in (out / "slides_index.json").read_text(encoding="utf-8")


# ── القالب الرابع: تباعد أسطر واسع، والتفاف عند بدء الرمز (نص مختلق بالمواضع والعروض المقيسة) ──


def para(x0, size, height, tops, ends, counts, words, marks=None, text_x=None, wrapped=()):
    """أسطر مقيسة: `marks` = {فهرس: رمز}، و`text_x` بطول الرمز، و`wrapped` ما يضم صندوقه فراغ آخره."""
    lines = []
    for i, (y, end, count, word) in enumerate(zip(tops, ends, counts, words, strict=True)):
        mark = (marks or {}).get(i)
        left = x0[i] if isinstance(x0, list) else x0
        line = {
            "text": f"{mark} {'l' * (count - len(mark))}" if mark else "l" * count,
            "bbox": [left, y, end + (5.0 if i in wrapped else 0), y + height],
            "size": size,
            "bold": False,
            "ink": [left, end],
            "first_word": word,
        }
        if mark:
            line["text_x"] = [text_x[len(mark)], text_x[len(mark)] + 9]
        lines.append(line)
    return lines


def deck_l(words=None):
    tops = [130.6, 163.1, 195.5, 260.3, 292.7, 325.1, 357.5, 389.9, 454.7, 487.1]
    ends = [898.7, 923.4, 468.5, 891.3, 867.3, 918.8, 875.2, 517.1, 872.0, 770.8]
    counts = [93, 85, 42, 84, 84, 93, 82, 48, 85, 74]
    words = words or [15.0, 91.0, 70.5, 49.0, 74.1, 64.1, 67.1, 48.1, 87.9, 72.3]
    body = para(25.1, 18.0, 20.1, tops, ends, counts, words, wrapped=(0, 1, 3, 4, 5, 6, 8))
    return page(row(73.2, 21.9, 242.7, 54.3, 29.04, 12), *body)


def deck_m():
    tops = [137.7, 186.1, 244.4, 302.8, 361.2, 419.5, 467.9, 526.2]
    ends = [826.2, 351.4, 707.2, 525.0, 179.3, 728.7, 179.2, 830.3]
    counts = [46, 18, 39, 29, 8, 40, 8, 47]
    words = [223.6, 55.1, 142.8, 161.8, 36.2, 128.9, 130.8, 105.0]
    body = para(48.4, 30.96, 34.5, tops, ends, counts, words, wrapped=(0, 5))
    return page(row(73.2, 35.8, 222.8, 71.5, 32.04, 10), *body)


def deck_n():
    tops = [130.6, 163.0, 195.4, 227.9, 260.3, 292.7, 325.1, 357.5]
    ends = [647.0, 816.6, 840.9, 542.8, 822.9, 825.0, 817.6, 344.2]
    counts = [47, 70, 69, 35, 62, 63, 62, 16]
    words = [52.9, 81.1, 86.9, 57.0, 60.9, 22.5, 35.9, 45.1]
    starts = [181.1, 181.1, 181.1, 208.1, 181.1, 181.1, 208.1, 208.1]
    marks = dict.fromkeys((0, 1, 2, 4, 5), "1.")
    body = para(starts, 18.0, 20.1, tops, ends, counts, words, marks, {2: 208.1}, (2, 5, 6))
    title = [row(181.0, 44.3, 570.2, 80.1, 32.06, 20), row(181.0, 78.9, 430.0, 114.7, 32.06, 15)]
    return page(*title, *body)


def deck_s():
    tops = [130.6, 163.0, 195.4, 227.8, 260.2, 292.6, 325.0, 357.4, 389.9, 422.3, 454.7, 487.1, 519.5]
    ends = [894.4, 905.3, 924.5, 912.4, 905.6, 509.8, 914.0, 871.7, 922.3, 881.3, 595.5, 898.8, 95.0]
    counts = [89, 83, 88, 88, 84, 49, 88, 82, 88, 83, 61, 84, 6]
    words = [93.1, 51.3, 80.0, 17.0, 61.0, 63.6, 60.0, 93.5, 94.1, 59.9, 74.1, 90.1, 50.4]
    marks = dict.fromkeys((0, 6, 11), "1.")
    wrapped = (0, 1, 2, 3, 4, 6, 7, 8, 9, 11)
    body = para(44.6, 18.0, 20.1, tops, ends, counts, words, marks, {2: 64.6}, wrapped)
    title = [row(44.5, 44.8, 662.8, 80.5, 32.06, 39), row(44.5, 79.4, 470.4, 115.1, 32.06, 26)]
    return page(*title, *body)


def deck_o():
    tops = [110.2, 178.3, 246.2, 314.2, 382.3, 450.2]
    ends = [478.4, 465.9, 301.1, 450.4, 622.9, 641.1]
    words = [50.1, 74.2, 57.7, 69.7, 52.2, 54.5]
    body = para([71.6] + [60.5] * 5, 20.04, 22.9, tops, ends, [39, 38, 24, 37, 53, 54], words)
    return page(row(334.4, 24.6, 623.1, 65.8, 36.02, 16), *body)


def deck_p():
    tops = [154.8, 180.8, 252.6, 288.6, 324.4, 350.3, 386.3, 412.2, 448.2, 474.1]
    ends = [883.3, 347.4, 678.8, 760.3, 765.3, 716.3, 886.8, 142.0, 865.0, 226.4]
    counts = [70, 25, 55, 63, 61, 63, 71, 7, 71, 14]
    words = [64.7, 61.0, 57.6, 86.2, 63.2, 119.5, 100.3, 68.7, 63.2, 69.5]
    marks = {0: "1.", 2: "1.", 3: "•", 4: "•", 6: "•", 8: "•"}
    body = para(73.3, 24.0, 24.0, tops, ends, counts, words, marks, {2: 96.9, 1: 102.3}, (0, 4, 6, 8))
    return page(row(73.3, 60.0, 480.2, 104.1, 44.06, 21), *body)


def plain_items(*counts):
    return [(1, "none", 0, n) for n in counts]


def numbered(*counts):
    return [(1, "number", 2, n) for n in counts]


def shape(slide):
    return [
        (i["level"], i["marker"], i["marker_chars"], len("".join(i["text"].split()))) for i in slide["items"]
    ]


@pytest.mark.parametrize(
    ("build", "title_chars", "items"),
    [
        (deck_l, 12, plain_items(220, 391, 159)),
        (deck_m, 10, plain_items(64, 39, 29, 8, 48, 47)),
        (deck_n, 35, numbered(45, 68, 102, 60, 139)),
        (deck_s, 65, numbered(479, 400, 88)),
        (deck_o, 16, [(2, "none", 0, 39), *plain_items(38, 24, 37, 53, 54)]),
        (deck_p, 21, [*numbered(93, 53), *((1, "bullet", 1, n) for n in (62, 123, 77, 84))]),
    ],
    ids=["l", "m", "n", "s", "o", "p"],
)
def test_fourth_template(build, title_chars, items):
    slide = parse([build()])["slides"][0]
    assert len("".join(slide["title"].split())) == title_chars
    assert shape(slide) == items
    assert (slide["coverage"], slide["status"]) == (1.0, "ok")


def test_borderline_word_decides_the_join():
    """السابع إلى الثامن في (ل): الباقي 48.2 ويحسمه عرض الفراغ (4.5)."""
    words = [15.0, 91.0, 70.5, 49.0, 74.1, 64.1, 67.1, 43.0, 87.9, 72.3]
    assert shape(parse([deck_l(words)])["slides"][0]) == plain_items(220, 343, 48, 159)


def test_uniform_gap_with_one_full_line_joins_nothing():
    tops = [100 + 32 * i for i in range(5)]  # فجوة 0.6 من ارتفاع 20
    lines = para(40, 18.0, 20, tops, [880, 300, 300, 300, 300], [10] * 5, [40.0] * 5)
    assert shape(one(*lines)) == plain_items(*[10] * 5)


def test_short_bullet_does_not_take_a_line_at_its_glyph():
    lines = para(40, 18.0, 20, [100, 123], [200, 300], [10, 12], [40.0] * 2, {0: "•"}, {1: 60})
    wide = para(40, 18.0, 20, [300], [880], [60], [40.0])
    assert shape(one(*lines, *wide)) == [(1, "bullet", 1, 9), *plain_items(12, 60)]


def test_join_at_glyph_keeps_level_and_is_not_ragged():
    outer = para(40, 18.0, 20, [100], [880], [10], [40.0], {0: "•"}, {1: 60})
    inner = para(100, 18.0, 20, [200, 223], [880, 300], [10, 12], [40.0] * 2, {0: "•"}, {1: 120})
    assert shape(one(*outer, *inner)) == [(1, "bullet", 1, 9), (2, "bullet", 1, 21)]


def test_hanging_wrap_mirrors_in_rtl():
    ltr = parse([deck_s()], {"direction": "ltr"})["slides"][0]
    rtl = parse([mirrored(deck_s())], {"direction": "rtl"})["slides"][0]
    assert shape(rtl) == numbered(479, 400, 88)
    assert (rtl["title"], rtl["items"]) == (ltr["title"], ltr["items"])


def test_wrap_slack_from_yaml(tmp_path, capsys):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")
    out = tmp_path / "out"
    args = [str(pdf), "--out", str(out)]
    # فجوتان 0.40 و0.44 من الارتفاع، وكلا السطرين ممتلئ
    pages = [page(*para(40, 18.0, 20, [100, 128, 156.8], [880, 880, 300], [10] * 3, [40.0] * 3))]

    def items():
        assert main(args, read=lambda _: pages) == 0
        capsys.readouterr()
        return len(json.loads((out / "a.slides.json").read_text(encoding="utf-8"))["slides"][0]["items"])

    assert items() == 1
    (out / "slides.yaml").write_text("wrap_slack: 0\n", encoding="utf-8")
    assert items() == 2
    (out / "slides.yaml").write_text("wrap_slak: 0\n", encoding="utf-8")
    assert main(args, read=lambda _: pages) == 2
    assert "wrap_slak" in capsys.readouterr().err


def test_reader_ink_and_first_word(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    document = pymupdf.open()
    sheet = document.new_page(width=W, height=H)
    writer = pymupdf.TextWriter(sheet.rect)
    font = pymupdf.Font("helv")
    for y, text in ((100, "•  alpha beta   "), (200, "gamma delta"), (300, "•")):
        writer.append((60, y), text, font=font, fontsize=20)
    writer.write_text(sheet)
    document.save(tmp_path / "a.pdf")
    document.close()
    marked, plain, lone = slides.read_pdf(tmp_path / "a.pdf")[0]["lines"]
    assert marked["ink"][1] == pytest.approx(60 + font.text_length("•  alpha beta", 20), abs=0.1)
    assert marked["ink"][1] < marked["bbox"][2] - 5
    for line, word in ((marked, "alpha"), (plain, "gamma"), (lone, "•")):
        assert line["first_word"] == pytest.approx(font.text_length(word, 20), abs=0.1)
