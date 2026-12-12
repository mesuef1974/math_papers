"""شرائح البنود والغلق (المحور 2 من تجويد العروض، قرار المالك 2026-12-11).

البدائل في خانات: شبكة 2×2 بخط أكبر أو صفوف (`check_items.option_layout`، والسطر الذي فيه رمز طويل أطول بقياس PowerPoint)
بلا تغيير في بنود الحصص القائمة، وصندوق السؤال أطول للسؤال ذي السطرين برمز طويل (`pptx_export.stem_height`)؛ وفي التذكّر والتحقّق
وحدهما سطر «اختر ثم برّر» وإطار حول البديل الصحيح يظهر بالنقر؛ وشريحة تقييم ذاتي بأهداف الحصة وثلاثة أصابع بعد بطاقة
الخروج، في العرض وحده. الحالات الفاشلة لـ S4 وS6 وS17 في النموذج والملف.
"""

import re
from dataclasses import replace

import pytest
from lxml import etree

from apps.curriculum.courses import GRADE10_SLUG
from apps.papers.domain.item_bank import Item, Option
from apps.planning.domain.check_items import (
    GIVEN_OPTION_LAYOUTS,
    GRAPH_LINE_CHARS,
    ITEM_LINE_CHARS,
    OPTION_LAYOUTS,
    OPTION_LETTERS,
    TALL_OPTION_LAYOUTS,
    _fits,
    fits_slide,
    option_chars,
    option_fits,
    option_layout,
    options_fit,
    text_lines,
)
from apps.planning.domain.deck import (
    PERIOD_TEXT,
    PROMPT_KINDS,
    REVEAL_KINDS,
    SELF_LEVELS,
    build_period_deck,
    objective_bullet,
)
from apps.planning.domain.deck_checks import KIND_CODE, s4_objectives, s6_density, s17_item_interaction
from apps.planning.domain.prep_checks import DECK_BLOCKING, FAIL, PASS
from apps.planning.pptx_checks import s17_answer_reveal
from apps.planning.pptx_export import (
    ANSWER_PREFIX,
    CONTENT_BOX,
    OPTION_PREFIX,
    OPTIONS_STEM_H,
    TALL_STEM_H,
    build_period_pptx,
    option_cells,
    stem_height,
)
from apps.planning.selectors import lesson_preps
from apps.planning.tests.test_period_pptx import _parts, _slides, _zip, clips_for

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


@pytest.fixture
def built(loaded_courses):
    """(التحضير، العرض) لكل حصة من العاشر."""
    return [
        (row.prep, build_period_deck(row.prep, clips_for(row.prep))) for row in lesson_preps(GRADE10_SLUG)
    ]


def _answer_letter(slide) -> str:
    """حرف الإجابة الصحيحة من ملاحظات المتحدث (المصدر الذي يقرؤه المعلم)."""
    for letter in OPTION_LETTERS:
        if PERIOD_TEXT["answer_note"].format(letter=letter) in slide.notes:
            return letter
    raise AssertionError("لا مفتاح في الملاحظات")


def _keyed(slide) -> bool:
    return any(PERIOD_TEXT["answer_note"].format(letter=letter) in slide.notes for letter in OPTION_LETTERS)


# ---- تخطيط البدائل ----


def test_short_options_take_the_large_grid_and_long_prose_takes_rows():
    short = ("أ) $4$", "ب) $-4$", "ج) $\\frac{1}{4}$", "د) $16$")
    assert option_layout(short, given=False) == (2, 36)
    prose = tuple(
        f"{letter}) " + "المقطع هو نقطة على المحور الصادي بعيدة عن الأصل" for letter in OPTION_LETTERS
    )
    assert option_layout(prose, given=False)[0] == 1
    # بجانب الرسم المعطى صفوف دائمًا، والسطر الذي فيه كسر لا يسعه صف الخط 32 (قياس PowerPoint)
    assert option_layout(("أ) $4$", "ب) $-4$", "ج) $8$", "د) $16$"), given=True) == (1, 32)
    assert option_layout(short, given=True) == (1, 28)


def test_an_equation_option_is_not_broken_across_lines_when_a_smaller_layout_holds_it():
    """المعادلة التي تنكسر في خانة الشبكة بخط 36 تترك حدًّا وحده في سطر: يُؤخذ أول تخطيط تبقى فيه كل معادلة سطرًا."""
    eq = tuple(
        f"{letter}) $F(x)=3x^3-2x^2+5x-{n}$" for letter, n in zip(OPTION_LETTERS, (36, 8, 1, 15), strict=True)
    )
    assert option_fits(eq, (2, 36), given=False)  # تسعها خانتها بسطرين
    assert option_layout(eq, given=False) == (2, 32)


def test_tall_math_counts_more_than_a_line():
    """السطر الذي فيه كسر أو تكامل بسطر ونصف، والكسر بين قوسين متداخلين بسطرين: بها يُختار التخطيط ويطول صندوق السؤال."""
    assert text_lines("$x^2+1$", 60) == 1
    assert text_lines("$\\frac{1}{2}x$", 60) == text_lines("$\\int_0^1 x\\,dx$", 60) == 1.5
    polar = (
        "$20\\left(\\cos\\left(-\\frac{7\\pi}{12}\\right)+i\\,\\sin\\left(-\\frac{7\\pi}{12}\\right)\\right)$"
    )
    assert text_lines(polar, 60) == 2
    polar_options = tuple(f"{letter}) {polar}" for letter in OPTION_LETTERS)
    assert option_layout(polar_options, given=False) == (1, 24)


def test_options_no_layout_holds_keep_the_item_off_the_slide():
    """بند بدائله سطران فيهما كسر لا يسعه تخطيط: لا تأخذه الحصة (`fits_slide`)، فلا يقع على آخر القائمة فيفشل S6."""
    long = "$\\frac{1}{2}x^2$" + " وحدات إلى الأعلى ثم إلى اليمين" * 2
    options = tuple(
        Option(text=long + f" {i}", correct=i == 0, kind=None if i == 0 else "sign") for i in range(4)
    )
    item = Item(
        course="c",
        lesson="1.1",
        variant="v",
        example=1,
        level="K",
        stem="س؟",
        options=options,
        steps=(),
        fingerprint="f",
    )
    texts = tuple(f"{OPTION_LETTERS[i]}) {o.text}" for i, o in enumerate(options))
    assert _fits(texts, ITEM_LINE_CHARS) and not options_fit(texts, given=False)
    assert not fits_slide(item)
    plain = replace(item, options=tuple(replace(o, text="نص قصير") for o in options))
    assert fits_slide(plain)


def test_a_fraction_in_an_exponent_keeps_the_options_in_a_grid():
    """كسر داخل أس أطول من سطر صفّ (تداخلت الصفوف بخط 28 في معاينة PowerPoint): بدائله شبكة بأسطر أكثر."""
    tall = tuple(
        f"{letter}) $\\frac{{4(x-1)^{{\\frac{{5}}{{2}}}}}}{{5}}-\\frac{{4(x-1)^{{\\frac{{3}}{{2}}}}}}{{3}}+C$"
        for letter in OPTION_LETTERS
    )
    cols, pt = option_layout(tall, given=False)
    assert cols == 2 and (cols, pt, 2) not in OPTION_LAYOUTS[2:]
    assert (cols, pt) in {(c, p) for c, p, _ in TALL_OPTION_LAYOUTS}


@pytest.mark.parametrize("given", [False, True])
def test_the_last_layout_holds_whatever_fits_slide_accepts(given):
    """كل بديل نصي في سطرين بعرض البند (ما كان `fits_slide` يقبله) يسعه آخر تخطيط في كل قائمة، فلا يخرج بند بلا رمز طويل."""
    width = GRAPH_LINE_CHARS if given else ITEM_LINE_CHARS
    longest = "أ) " + "س" * (2 * width - 3)
    assert _fits((longest,), width)
    lists = (GIVEN_OPTION_LAYOUTS,) if given else (OPTION_LAYOUTS, TALL_OPTION_LAYOUTS)
    for layouts in lists:
        cols, pt, lines = layouts[-1]
        assert option_chars(cols, pt, given=given) * lines >= 2 * width


@pytest.mark.django_db
def test_s6_fails_for_options_that_overflow_their_layout(built):
    _, deck = next((p, d) for p, d in built if any(s.option_cols == 2 for s in d.slides))
    i = next(i for i, s in enumerate(deck.slides) if s.option_cols == 2)
    slide = deck.slides[i]
    long = (slide.bullets[0], *(f"{o} {'س' * 80}" for o in slide.options))
    broken = replace(deck, slides=(*deck.slides[:i], replace(slide, bullets=long), *deck.slides[i + 1 :]))
    result = s6_density(broken)
    assert result.status == FAIL and any("لا تسعه خانته" in d for d in result.details)
    small = replace(deck, slides=(*deck.slides[:i], replace(slide, option_pt=20), *deck.slides[i + 1 :]))
    assert s6_density(small).status == FAIL


# ---- النموذج ----


@pytest.mark.django_db
def test_recall_and_check_items_prompt_and_reveal_and_exit_does_not(built):
    seen = {"recall": 0, "check": 0, "exit": 0}
    for _, deck in built:
        for s in deck.slides:
            if not _keyed(s):
                assert s.answer is None and s.prompt in ("", PERIOD_TEXT["selfcheck_prompt"])
                continue
            seen[s.kind] += 1
            assert s.option_cols or s.option_graphs  # كل بند موضوعي بدائله في خانات
            if s.kind in REVEAL_KINDS:
                assert OPTION_LETTERS[s.answer] == _answer_letter(s)
                assert PERIOD_TEXT["reveal_note"] in s.notes
            else:
                assert s.answer is None and PERIOD_TEXT["reveal_note"] not in s.notes
            assert s.prompt == (PERIOD_TEXT["justify_prompt"] if s.kind in PROMPT_KINDS else "")
    assert all(seen.values()), seen


@pytest.mark.django_db
def test_selfcheck_follows_the_exit_ticket_with_the_period_objectives(built):
    for prep, deck in built:
        kinds = [s.kind for s in deck.slides]
        if not prep.objectives:
            assert "selfcheck" not in kinds
            continue
        (i,) = [i for i, k in enumerate(kinds) if k == "selfcheck"]
        assert set(kinds[i + 1 :]) <= {"quiz", "homework"}
        assert not {"check", "exit"} & set(kinds[i + 1 :])
        slide = deck.slides[i]
        assert slide.phase == "closing"
        assert slide.bullets == tuple(objective_bullet(prep, k) for k in range(len(prep.objectives)))
        assert slide.levels == tuple(PERIOD_TEXT[f"level_{level}"] for level in SELF_LEVELS)
        assert SELF_LEVELS == (3, 2, 1)
    assert KIND_CODE["selfcheck"] == "S" and "S17" in DECK_BLOCKING


def _swap(deck, i, **fields):
    return replace(deck, slides=(*deck.slides[:i], replace(deck.slides[i], **fields), *deck.slides[i + 1 :]))


@pytest.mark.django_db
def test_s17_fails_for_a_wrong_reveal_a_misplaced_prompt_or_scale(built):
    prep, deck = next(
        (p, d) for p, d in built if p.objectives and any(s.kind == "exit" and _keyed(s) for s in d.slides)
    )
    assert s17_item_interaction(deck).status == PASS
    check = next(i for i, s in enumerate(deck.slides) if s.answer is not None)
    wrong = (deck.slides[check].answer + 1) % len(OPTION_LETTERS)
    exit_ = next(i for i, s in enumerate(deck.slides) if s.kind == "exit")
    own = next(i for i, s in enumerate(deck.slides) if s.kind == "selfcheck")
    cases = {
        "على غير البديل": _swap(deck, check, answer=wrong),
        "في غير موضعه (exit)": _swap(deck, exit_, answer=0),
        "«اختر ثم برّر» في غير موضعه": _swap(deck, exit_, prompt=PERIOD_TEXT["justify_prompt"]),
        "سلّم التقييم الذاتي ناقص": _swap(deck, own, levels=()),
        "بلا خانات": _swap(deck, check, option_cols=0, answer=None),
    }
    for expected, broken in cases.items():
        result = s17_item_interaction(broken)
        assert result.status == FAIL and any(expected in d for d in result.details), (
            expected,
            result.details,
        )
    missing = replace(deck, slides=tuple(s for s in deck.slides if s.kind != "selfcheck"))
    assert s4_objectives(missing, prep).status == FAIL
    other = _swap(deck, own, bullets=deck.slides[own].bullets[:-1] + ("هدف آخر",))
    assert s4_objectives(other, prep).status == FAIL


# ---- الملف ----


@pytest.mark.django_db
def test_a_two_line_stem_with_tall_math_gets_a_taller_box_above_the_prompt(built):
    """السؤال ذو السطرين برمز طويل يطول صندوقه (قياس PowerPoint: كان يلامس سطر «اختر ثم برّر») والبدائل تحته بلا حاشية رأسية."""
    _, deck = next((p, d) for p, d in built if any(s.prompt and s.option_cols for s in d.slides))
    i = next(i for i, s in enumerate(deck.slides) if s.prompt and s.option_cols and s.kind != "selfcheck")
    slide = deck.slides[i]
    tall = "أيّ مما يأتي يصف كيف ينتج التمثيل البياني للدالة $g(x)=\\frac{1}{2}x^2+8$ من التمثيل البياني للدالة $f(x)=\\frac{1}{2}x^2$"
    assert stem_height(slide) == (
        TALL_STEM_H if text_lines(slide.bullets[0], ITEM_LINE_CHARS) > 2 else OPTIONS_STEM_H
    )
    tall_slide = replace(slide, bullets=(tall, *slide.bullets[1:]))
    assert text_lines(tall, ITEM_LINE_CHARS) == 3 and stem_height(tall_slide) == TALL_STEM_H
    broken = replace(deck, slides=(*deck.slides[:i], tall_slide, *deck.slides[i + 1 :]))
    root = _slides(_parts(build_period_pptx(broken)))[i]
    x, y, cx, cy = CONTENT_BOX
    stems, prompts = _boxes(root, "نص"), _boxes(root, "تعليمات")
    assert [b for b in stems if b[2] == cx] == [(x, y, cx, TALL_STEM_H)]
    (prompt,) = prompts
    assert prompt[1] == y + TALL_STEM_H
    options = [
        sp
        for sp in root.iter(f"{P}sp")
        if sp.find(f"{P}nvSpPr/{P}cNvPr").get("name").startswith(OPTION_PREFIX)
    ]
    assert options and all(sp.find(f".//{A}bodyPr").get("tIns") == "0" for sp in options)
    assert min(b[1] for b in _boxes(root, OPTION_PREFIX)) >= prompt[1] + prompt[3]


def _boxes(root, name):
    out = []
    for sp in root.iter(f"{P}sp"):
        if sp.find(f"{P}nvSpPr/{P}cNvPr").get("name", "").startswith(name):
            off, ext = sp.find(f".//{A}off"), sp.find(f".//{A}ext")
            out.append((int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy"))))
    return sorted(set(out))  # ذات المعادلة مكررة في بديلها النصي


@pytest.mark.django_db
def test_the_answer_frame_surrounds_the_right_cell_and_appears_on_click(built):
    _, deck = next(
        (p, d) for p, d in built if any(s.answer is not None and s.option_cols == 2 for s in d.slides)
    )
    data = build_period_pptx(deck)
    assert s17_answer_reveal(data).status == PASS
    roots = _slides(_parts(data))
    for root, slide in zip(roots, deck.slides, strict=True):
        frames = _boxes(root, ANSWER_PREFIX)
        timing = root.find(f"{P}timing")
        clicks = timing.findall(f".//{P}cTn[@nodeType='clickEffect']") if timing is not None else []
        if slide.answer is None:
            assert not frames and not clicks
            continue
        (frame,) = frames
        x, y, cx, cy = CONTENT_BOX
        options = _boxes(root, OPTION_PREFIX)
        if slide.option_cols:
            assert len(options) == len(OPTION_LETTERS)
        marker = next(
            sp
            for sp in root.iter(f"{P}sp")
            if sp.find(f"{P}nvSpPr/{P}cNvPr").get("name").startswith(ANSWER_PREFIX)
        )
        spid = marker.find(f"{P}nvSpPr/{P}cNvPr").get("id")
        assert marker.find(f"{P}nvSpPr/{P}cNvPr").get("descr") == PERIOD_TEXT["answer_note"].format(
            letter=OPTION_LETTERS[slide.answer]
        )
        (effect,) = clicks
        assert effect.get("presetClass") == "entr" and effect.get("presetID") == "1"
        assert effect.find(f".//{P}spTgt").get("spid") == spid
        assert x <= frame[0] and frame[0] + frame[2] <= x + cx and frame[1] + frame[3] <= y + cy
    grid = next(i for i, s in enumerate(deck.slides) if s.answer is not None and s.option_cols == 2)
    root, slide = roots[grid], deck.slides[grid]
    (frame,) = _boxes(root, ANSWER_PREFIX)
    cells = option_cells((0, 0, 100, 100), 2)
    assert [c[:2] for c in cells] == [(50, 0), (0, 0), (50, 50), (0, 50)]  # من اليمين: أ ب ثم ج د
    fx = frame[0] + frame[2] // 2
    right = fx > CONTENT_BOX[0] + CONTENT_BOX[2] // 2
    assert right == (slide.answer % 2 == 0)


@pytest.mark.django_db
def test_s17_file_fails_for_a_frame_shown_without_a_click(built):
    _, deck = next((p, d) for p, d in built if any(s.answer is not None for s in d.slides))
    data = build_period_pptx(deck)
    parts = _parts(data)
    k = next(i for i, s in enumerate(deck.slides, 1) if s.answer is not None)
    name = f"ppt/slides/slide{k}.xml"
    stripped = re.sub(rb"<p:timing>.*</p:timing>", b"", parts[name])
    result = s17_answer_reveal(_zip({**parts, name: stripped}))
    assert result.status == FAIL and any("بلا نقر" in d for d in result.details)
    root = etree.fromstring(parts[name])
    marker = next(
        sp
        for sp in root.iter(f"{P}sp")
        if sp.find(f"{P}nvSpPr/{P}cNvPr").get("name").startswith(ANSWER_PREFIX)
    )
    twin = etree.fromstring(etree.tostring(marker))
    twin.find(f"{P}nvSpPr/{P}cNvPr").set("id", "999")
    marker.getparent().append(twin)
    result = s17_answer_reveal(_zip({**parts, name: etree.tostring(root)}))
    assert result.status == FAIL and any("أطر إجابة" in d for d in result.details)


@pytest.mark.django_db
def test_selfcheck_slide_draws_three_levels_from_the_right(built):
    _, deck = next((p, d) for p, d in built if any(s.kind == "selfcheck" for s in d.slides))
    k = next(i for i, s in enumerate(deck.slides) if s.kind == "selfcheck")
    root = _slides(_parts(build_period_pptx(deck)))[k]
    levels = [
        sp
        for sp in root.iter(f"{P}sp")
        if sp.find(f"{P}nvSpPr/{P}cNvPr").get("name").startswith("درجة") and sp.find(f"{P}txBody") is not None
    ]
    digits = ["".join(sp.find(f"{P}txBody/{A}p").itertext()) for sp in levels]
    xs = [int(sp.find(f".//{A}off").get("x")) for sp in levels]
    assert digits == ["3", "2", "1"] and xs == sorted(xs, reverse=True)
    assert not root.findall(f".//{P}cTn[@nodeType='clickEffect']")  # المؤقت وحده بلا كشف
