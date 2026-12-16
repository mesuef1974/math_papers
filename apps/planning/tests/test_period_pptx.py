"""ملف عرض الحصة (المرحلة 4، الجزء ب، من docs/lesson_prep_plan.md): التصدير ومعايير الملف S7 وS8 وS12.

حصص العاشر الـ48 تُصدَّر بمقاطع PNG حقيقية وتجتاز معايير الملف، ولكل معيار حالة فاشلة على ملف معدَّل أو مقطع رديء.
"""

import hashlib
import json
import re
import zipfile
from io import BytesIO

import pytest
from lxml import etree

from apps.assets.tests.conftest import make_png
from apps.curriculum.courses import GRADE10_SLUG, GRADE12_SLUG
from apps.papers.word.graph_png import render_graph
from apps.planning.domain.check_items import GRAPH_LINE_CHARS, ITEM_LINE_CHARS
from apps.planning.domain.deck import LEGACY_CUT_RULE, DeckError, ExampleClip, build_period_deck
from apps.planning.domain.prep_checks import FAIL, PASS
from apps.planning.example_clips import load_example_clips
from apps.planning.pptx_checks import (
    MIN_GRAPH_SHARE,
    check_pptx,
    contrast,
    s7_clip_clarity,
    s8_identity,
    s12_package,
    s16_graph_clarity,
    s18_slide_timer,
)
from apps.planning.pptx_export import (
    BADGE_W,
    BRAND,
    CELL_GAP,
    CONTENT_BOX,
    GRAPH_PREFIX,
    INK,
    MARGIN,
    OPTION_PREFIX,
    STEP_BAR_H,
    STEP_BOX,
    STEP_PREFIX,
    TIMER_GAP,
    TIMER_H,
    TIMER_PREFIX,
    TIMER_REST,
    UNIT_BADGE_W,
    WHITE,
    build_period_pptx,
    fit,
    is_step,
)
from apps.planning.selectors import lesson_preps
from apps.planning.tests.test_period_deck import GRAPHS, with_graph_slide

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
CLEAR = make_png(1600, 900)


def clips_for(
    prep, png: bytes = CLEAR, width: int = 1600, height: int = 900, **rule
) -> tuple[ExampleClip, ...]:
    return tuple(
        ExampleClip(n=e.n, png=png, width_px=width, height_px=height, part=part, **rule)
        for e in prep.examples
        for part in range(1, (e.continuations or 1) + 1)
    )


@pytest.fixture
def decks(loaded_courses):
    return [build_period_deck(row.prep, clips_for(row.prep)) for row in lesson_preps(GRADE10_SLUG)]


@pytest.fixture
def sample(decks):
    """عرض حصة فيها أمثلة وتتمة مثال إن وُجدت."""
    return next(d for d in decks if any(s.clip is not None for s in d.slides))


def _parts(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(BytesIO(data)) as z:
        assert z.testzip() is None
        return {n: z.read(n) for n in z.namelist()}


def _zip(parts: dict[str, bytes]) -> bytes:
    out = BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in parts.items():
            z.writestr(name, data)
    return out.getvalue()


def _slides(parts: dict[str, bytes]) -> list[etree._Element]:
    names = sorted(
        (n for n in parts if n.startswith("ppt/slides/slide") and n.endswith(".xml")),
        key=lambda n: int(n[16:-4]),
    )
    return [etree.fromstring(parts[n]) for n in names]


# ---- الحصص الـ48 ----


@pytest.mark.django_db
def test_forty_eight_files_pass_file_checks_and_mirror_the_model(decks):
    assert len(decks) == 48
    for deck in decks:
        data = build_period_pptx(deck)
        assert [r.status for r in check_pptx(data, build_period_pptx(deck))] == [PASS] * 7, deck.key
        parts = _parts(data)
        slides = _slides(parts)
        assert len(slides) == len(deck.slides)
        assert sum(n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml") for n in parts) == len(
            deck.slides
        )
        clip_pics = [
            pic
            for root in slides
            for pic in root.iter(f"{P}pic")
            if pic.find(f".//{P}cNvPr").get("name").startswith("مقطع")
        ]
        assert len(clip_pics) == sum(s.clip is not None for s in deck.slides)


@pytest.mark.django_db
def test_notes_alt_text_and_direction(sample):
    parts = _parts(build_period_pptx(sample))
    for k, slide in enumerate(sample.slides, 1):
        notes = etree.fromstring(parts[f"ppt/notesSlides/notesSlide{k}.xml"])
        assert "".join(notes.itertext()) == "".join(slide.notes)
        root = etree.fromstring(parts[f"ppt/slides/slide{k}.xml"])
        text = "".join(root.itertext())
        assert slide.title in text
        for note in slide.notes:  # جانب المعلم لا يظهر على الشريحة
            assert note not in text
        for p in root.iter(f"{A}p"):
            assert p.find(f"{A}pPr").get("rtl") == "1"
        if slide.clip is not None:
            pic = next(
                p for p in root.iter(f"{P}pic") if p.find(f".//{P}cNvPr").get("name").startswith("مقطع")
            )
            assert pic.find(f".//{P}cNvPr").get("descr") == slide.alt
    presentation = etree.fromstring(parts["ppt/presentation.xml"])
    assert presentation.get("rtl") == "1"


@pytest.mark.django_db
def test_files_open_in_python_pptx_with_notes_alt_text_and_no_empty_placeholder(decks):
    """شاهد مستقل عن قارئ pptx_checks: python-pptx يفتح الملفات الـ48 بشرائحها وملاحظاتها ونصوصها البديلة."""
    from pptx import Presentation

    for deck in decks:
        presentation = Presentation(BytesIO(build_period_pptx(deck)))
        assert len(presentation.slides) == len(deck.slides), deck.key
        for model, slide in zip(deck.slides, presentation.slides, strict=True):
            assert slide.has_notes_slide, deck.key
            assert slide.notes_slide.notes_text_frame.text.replace("\n", "") == "".join(model.notes)
            for placeholder in (*slide.placeholders, *slide.notes_slide.placeholders):
                assert placeholder.text_frame.text.strip(), (deck.key, model.title)
            texts = "".join(sh.text_frame.text for sh in slide.shapes if sh.has_text_frame)
            assert model.title in texts
            clips = [sh for sh in slide.shapes if sh.name.startswith("مقطع")]
            assert len(clips) == (model.clip is not None), (deck.key, model.title)
            for clip in clips:
                assert clip._element.nvPicPr.cNvPr.get("descr") == model.alt


@pytest.mark.django_db
def test_file_is_deterministic(sample):
    assert build_period_pptx(sample) == build_period_pptx(sample)


def test_fit_keeps_aspect_and_stays_inside_the_box():
    cx, cy = fit(968, 795, 6_000_000, 4_900_000)
    assert cx <= 6_000_000 and cy <= 4_900_000
    assert cx / cy == pytest.approx(968 / 795, rel=1e-3)
    assert cx == 6_000_000 or cy == 4_900_000  # يملأ البعد المقيِّد


def test_brand_pairs_meet_contrast():
    assert contrast(WHITE, BRAND) >= 4.5
    assert contrast(INK, WHITE) >= 4.5


# ---- حالة فاشلة لكل معيار ----


@pytest.mark.django_db
def test_s7_fails_for_low_resolution_and_for_short_legacy_clip(loaded_courses):
    prep = next(r.prep for r in lesson_preps(GRADE10_SLUG) if r.prep.examples)
    small = build_period_deck(prep, clips_for(prep, make_png(160, 90), 160, 90))
    result = s7_clip_clarity(build_period_pptx(small))
    assert result.status == FAIL and any("دقة" in d for d in result.details)
    wide = build_period_deck(prep, clips_for(prep, make_png(4000, 300), 4000, 300, rule=LEGACY_CUT_RULE))
    result = s7_clip_clarity(build_period_pptx(wide))
    assert result.status == FAIL and any("ارتفاع منطقة المحتوى" in d for d in result.details)
    _, _, cx, cy = CONTENT_BOX
    assert fit(4000, 300, cx, cy)[1] < 0.6 * cy
    # الخطوة نفسها بالقاعدة الجديدة تُقاس بعرض منطقتها فتجتاز
    step = build_period_deck(prep, clips_for(prep, make_png(4000, 300), 4000, 300))
    assert s7_clip_clarity(build_period_pptx(step)).status == PASS


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("size", "message"),
    [((4000, 300), "من عرض منطقتها"), ((1600, 900), "من ارتفاع منطقتها")],
    ids=["step", "block"],
)
def test_s7_fails_for_a_step_or_block_shown_smaller_than_its_box(loaded_courses, size, message):
    prep = next(r.prep for r in lesson_preps(GRADE10_SLUG) if r.prep.examples)
    data = build_period_pptx(build_period_deck(prep, clips_for(prep, make_png(*size), *size)))
    assert s7_clip_clarity(data).status == PASS
    k, pic = next(
        (k, pic)
        for k, root in enumerate(_slides(_parts(data)), start=1)
        for pic in root.iter(f"{P}pic")
        if pic.find(f".//{P}cNvPr").get("name").startswith(STEP_PREFIX)
    )
    ext = pic.find(f".//{A}ext")
    cx, cy = int(ext.get("cx")), int(ext.get("cy"))
    old = f'<a:ext cx="{cx}" cy="{cy}"/>'.encode()
    smaller = f'<a:ext cx="{cx * 9 // 10}" cy="{cy * 9 // 10}"/>'.encode()
    result = s7_clip_clarity(_tamper(data, f"ppt/slides/slide{k}.xml", old, smaller))
    assert result.status == FAIL and any(message in d for d in result.details)


def _tamper(data: bytes, part: str, old: bytes, new: bytes) -> bytes:
    parts = _parts(data)
    assert old in parts[part]
    parts[part] = parts[part].replace(old, new, 1)
    return _zip(parts)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (f'val="{INK}"'.encode(), b'val="00FF00"', "خارج الهوية"),
        (b'typeface="Cairo"', b'typeface="Arial"', "Cairo"),
        (
            f'sz="2800" b="0" dirty="0"><a:solidFill><a:srgbClr val="{INK}"'.encode(),
            b'sz="2800" b="0" dirty="0"><a:solidFill><a:srgbClr val="DB943C"',
            "الذهبي",
        ),
        (
            f'b="1" dirty="0"><a:solidFill><a:srgbClr val="{WHITE}"'.encode(),
            f'b="1" dirty="0"><a:solidFill><a:srgbClr val="{BRAND}"'.encode(),
            "تباين",
        ),
    ],
)
def test_s8_fails_on_foreign_color_font_gold_text_and_contrast(sample, old, new, message):
    data = build_period_pptx(sample)
    k = next(i for i, s in enumerate(sample.slides, 1) if s.bullets and s.kind != "title")
    result = s8_identity(_tamper(data, f"ppt/slides/slide{k}.xml", old, new))
    assert result.status == FAIL and any(message in d for d in result.details), result.details


@pytest.mark.django_db
def test_s12_fails_on_broken_package_empty_placeholder_and_nondeterminism(sample):
    data = build_period_pptx(sample)
    assert s12_package(data, data).status == PASS
    assert s12_package(data, data + b"x").status == FAIL  # غير حتمي
    assert s12_package(b"not a zip", b"not a zip").status == FAIL
    parts = _parts(data)
    media = next(n for n in parts if n.startswith("ppt/media/"))
    broken = _zip({n: v for n, v in parts.items() if n != media})
    assert any("غير موجود" in d for d in s12_package(broken, broken).details)
    bad_xml = _zip({**parts, "ppt/slides/slide1.xml": b"<p:sld"})
    assert any("لا يُقرأ" in d for d in s12_package(bad_xml, bad_xml).details)
    notes = parts["ppt/notesSlides/notesSlide1.xml"]
    emptied = etree.fromstring(notes)
    for t in emptied.iter(f"{A}t"):
        t.text = ""
    empty = _zip({**parts, "ppt/notesSlides/notesSlide1.xml": etree.tostring(emptied)})
    assert any("عنصر نائب فارغ" in d for d in s12_package(empty, empty).details)


# ---- محمِّل المقاطع المحلية ----


def _write_clips(root, index: dict[str, list[dict]], sizes: dict[str, tuple[int, int]]):
    for name, (w, h) in sizes.items():
        (root / name).write_bytes(make_png(w, h))
    (root / "index.json").write_text(json.dumps(index), encoding="utf-8")


def test_loader_reads_main_and_continuation_clips_in_order(tmp_path):
    _write_clips(
        tmp_path,
        {
            "2.6": [
                {"n": 2, "page": 7, "file": "a2.png", "cont": ["a2c.png"]},
                {"n": 1, "page": 6, "file": "a1.png", "cont": []},
                {"n": 3, "page": 8, "file": None, "cont": []},
            ]
        },
        {"a1.png": (40, 30), "a2.png": (50, 60), "a2c.png": (50, 20)},
    )
    clips = load_example_clips(tmp_path, "2.6")
    assert [(c.n, c.part, c.width_px, c.height_px) for c in clips] == [
        (1, 1, 40, 30),
        (2, 1, 50, 60),
        (2, 2, 50, 20),
    ]


def test_loader_errors_are_loud(tmp_path):
    with pytest.raises(DeckError):
        load_example_clips(tmp_path, "2.6")  # لا index.json
    _write_clips(tmp_path, {"2.6": [{"n": 1, "file": "missing.png", "cont": []}]}, {})
    with pytest.raises(DeckError):
        load_example_clips(tmp_path, "2.6")  # ملف مذكور غير موجود
    with pytest.raises(DeckError):
        load_example_clips(tmp_path, "9.9")  # درس غير مفهرس
    _write_clips(tmp_path, {"2.6": [{"n": 1, "file": "../x.png", "cont": []}]}, {})
    with pytest.raises(DeckError):
        load_example_clips(tmp_path, "2.6")  # خروج من المجلد
    (tmp_path / "bad.png").write_bytes(b"not a png at all, just text bytes")
    _write_clips(tmp_path, {"2.6": [{"n": 1, "file": "bad.png", "cont": []}]}, {})
    with pytest.raises(DeckError):
        load_example_clips(tmp_path, "2.6")


def test_clip_must_be_a_real_png_with_dimensions():
    with pytest.raises(DeckError):
        ExampleClip(n=1, png=b"JPEG", width_px=10, height_px=10)
    with pytest.raises(DeckError):
        ExampleClip(n=1, png=make_png(2, 2), width_px=0, height_px=10)


def test_every_slide_numbers_itself_in_reading_words(sample):
    """رقم الشريحة في التذييل نصًا عربيًا «شريحة k من n» (لا خط مائل بين رقمين: ينقلب في RTL) عدا شريحة العنوان."""
    data = build_period_pptx(sample)
    parts = _parts(data)
    n = len(sample.slides)
    for k, slide in enumerate(sample.slides, start=1):
        text = "".join(etree.fromstring(parts[f"ppt/slides/slide{k}.xml"]).itertext())
        expected = f"شريحة {k} من {n}"
        assert (expected in text) == (slide.kind != "title"), (k, slide.kind)


def test_slides_use_named_master_layouts_by_kind(sample):
    """ثلاثة تخطيطات بأسمائها (عنوان، محتوى، مقطع من الكتاب) تُسند للشرائح بنوعها، وكل تخطيط يصل إلى الماستر."""
    parts = _parts(build_period_pptx(sample))
    names = {
        i: etree.fromstring(parts[f"ppt/slideLayouts/slideLayout{i}.xml"]).find(f"{P}cSld").get("name")
        for i in (1, 2, 3)
    }
    assert names == {1: "عنوان", 2: "محتوى", 3: "مقطع من الكتاب"}
    master = parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"].decode()
    assert all(f"slideLayout{i}.xml" in master for i in (1, 2, 3))
    for k, slide in enumerate(sample.slides, start=1):
        rels = parts[f"ppt/slides/_rels/slide{k}.xml.rels"].decode()
        want = 1 if slide.kind == "title" else 3 if slide.clip is not None else 2
        assert f"slideLayout{want}.xml" in rels, (k, slide.kind)


def _practice_for(prep, numbers, png: bytes = CLEAR) -> tuple[ExampleClip, ...]:
    return tuple(
        ExampleClip(n=n, png=png, width_px=1600, height_px=900, part=1, kind="practice") for n in numbers
    )


def test_practice_clip_makes_a_try_slide_between_the_example_and_the_classwork(loaded_courses):
    """مقطع «حاول أن تحل» لمثال يضيف شريحة try بعد حل المثال وقبل تدريبه الصفي، بنصها البديل ومفتاح عرض جديد."""
    from apps.planning.domain.deck_checks import check_deck
    from apps.planning.domain.prep_checks import blocking_failures

    row = next(r for r in lesson_preps(GRADE10_SLUG) if any(e.n for e in r.prep.examples))
    prep = row.prep
    first = prep.examples[0].n
    plain = build_period_deck(prep, clips_for(prep))
    clips = (*clips_for(prep), *_practice_for(prep, [first]))
    deck = build_period_deck(prep, clips)
    assert deck.key != plain.key
    kinds = [s.kind for s in deck.slides]
    assert kinds.count("try") == 1 and [s.kind for s in plain.slides].count("try") == 0
    i = kinds.index("try")
    assert (
        kinds[i - 1] == "example"
        and deck.slides[i].refs == (first,)
        and deck.slides[i].clip.kind == "practice"
    )
    assert deck.slides[i].alt.startswith("حاول أن تحل") and deck.slides[i].title.startswith("حاول أن تحل")
    data = build_period_pptx(deck)
    assert [r.status for r in check_pptx(data, build_period_pptx(deck))] == [PASS] * 7
    results = check_deck(deck, prep, clips, row.checks)
    assert not blocking_failures(results), [r for r in results if r.status == FAIL]


def test_deck_without_practice_clips_keeps_its_old_key_and_slides(loaded_courses):
    """غياب مقاطع التدريب لا يغيّر شيئًا: المفتاح يُحسب من الأمثلة وحدها والتدريب الصفي نص كما كان."""
    from apps.planning.domain.deck import period_deck_key

    prep = next(iter(lesson_preps(GRADE10_SLUG))).prep
    clips = clips_for(prep)
    deck = build_period_deck(prep, clips)
    assert deck.key == period_deck_key(prep, clips)
    assert all(s.kind != "try" for s in deck.slides)


def test_practice_clip_for_a_foreign_example_or_a_gap_is_loud(loaded_courses):
    prep = next(iter(lesson_preps(GRADE10_SLUG))).prep
    with pytest.raises(DeckError, match="خارج الحصة"):
        build_period_deck(prep, (*clips_for(prep), *_practice_for(prep, [999])))
    gap = ExampleClip(n=prep.examples[0].n, png=CLEAR, width_px=1600, height_px=900, part=2, kind="practice")
    with pytest.raises(DeckError, match="غير متصلة"):
        build_period_deck(prep, (*clips_for(prep), gap))


# ---- شريط المراحل وشارة الدقائق ----


def _named(root, name):
    return [
        sp for sp in root.iter(f"{P}sp") if sp.find(f"{P}nvSpPr/{P}cNvPr").get("name", "").startswith(name)
    ]


def test_stage_strip_marks_the_current_phase_and_badge_shows_its_minutes(sample):
    from apps.planning.domain.deck import STAGE_SHORT

    parts = _parts(build_period_pptx(sample))
    phases = [p for p in STAGE_SHORT if p in {s.phase for s in sample.slides}]
    for k, (slide, root) in enumerate(zip(sample.slides, _slides(parts), strict=True), start=1):
        labels = _named(root, "مرحلة")
        badges = _named(root, "دقائق")
        if slide.kind == "title":
            assert not labels and not badges
            continue
        badge = f"{slide.minutes} د" + (f" • {slide.step} من {slide.steps}" if slide.steps else "")
        if is_step(slide):  # شريط الخطوة: العنوان والدقائق في سطر بلا صف المراحل
            assert not labels and "".join(badges[0].itertext()) == badge, k
            bar = next(sp for sp in root.iter(f"{P}sp") if sp.find(f".//{A}srgbClr") is not None)
            assert int(bar.find(f".//{A}ext").get("cy")) == STEP_BAR_H, k
            continue
        assert ["".join(sp.itertext()) for sp in labels] == [STAGE_SHORT[p] for p in phases], k
        bold = [sp for sp in labels if sp.find(f".//{A}rPr").get("b") == "1"]
        assert ["".join(sp.itertext()) for sp in bold] == [STAGE_SHORT[slide.phase]], k
        assert "".join(badges[0].itertext()) == badge, k


@pytest.mark.django_db
def test_steps_badge_shows_the_example_minutes_once_with_its_position(loaded_courses):
    """في الملف: شارة كل خطوة من المثال الواحد «8 د • 2 من 3» في صندوق أعرض يسعها والعنوان بعده، لا «8 د» على كل خطوة
    (قرار المالك 2026-12-12)؛ والشريحة المفردة بشارتها القصيرة."""
    prep = next(r.prep for r in lesson_preps(GRADE10_SLUG) if r.prep.examples)
    first = prep.examples[0]
    clips = tuple(c for c in clips_for(prep) if c.n != first.n) + tuple(
        ExampleClip(n=first.n, png=CLEAR, width_px=1600, height_px=900, part=p) for p in (1, 2, 3)
    )
    deck = build_period_deck(prep, clips)
    roots = _slides(_parts(build_period_pptx(deck)))
    seen = []
    for slide, root in zip(deck.slides[1:], roots[1:], strict=True):
        badge = _named(root, "دقائق")[0]
        title = _named(root, "عنوان")[0]
        width = int(badge.find(f".//{A}ext").get("cx"))
        if slide.steps:
            seen.append("".join(badge.itertext()))
            assert width == UNIT_BADGE_W and int(title.find(f".//{A}off").get("x")) == MARGIN + UNIT_BADGE_W
        else:
            assert "".join(badge.itertext()) == f"{slide.minutes} د" and width == BADGE_W
    m = next(s.minutes for s in deck.slides if s.refs == (first.n,) and s.kind == "example")
    assert seen == [f"{m} د • {j} من 3" for j in (1, 2, 3)]


def _timer_effect(root):
    return root.find(f".//{P}cTn[@presetID='22']")


def _box(sp):
    off, ext = sp.find(f".//{A}off"), sp.find(f".//{A}ext")
    return int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy"))


@pytest.mark.django_db
def test_every_staged_slide_has_a_timer_that_starts_with_it_for_its_share(decks):
    """مؤقت الشريحة (قرار المالك 2026-12-12): كل شريحة بعد الغلاف شريط يخرج بمؤثر «مسح» من اليسار يبدأ معها، والغلاف بلا
    مؤقت. الشريحة المفردة شريطها كله بدقائقها، وشرائح وحدة الزمن الواحدة أجزاء متصلة من شريط الوحدة من اليمين، مجموع
    مددها دقائق الوحدة، والتسلسل بلا قفز فلا تُنهيه نقرة الكشف."""
    x, _, cx, _ = CONTENT_BOX
    # لا وحدة متعددة الشرائح في عروض العاشر: مصطلحات الثاني عشر 2.1 شريحتان لوحدة واحدة
    units = [
        build_period_deck(r.prep, clips_for(r.prep))
        for r in lesson_preps(GRADE12_SLUG)
        if r.prep.lesson == "2.1"
    ]
    joined = 0
    for deck in (*decks, *units):
        data = build_period_pptx(deck)
        assert s18_slide_timer(data).status == PASS, deck.key
        unit_ms = unit_edge = 0
        for k, (slide, root) in enumerate(zip(deck.slides, _slides(_parts(data)), strict=True), start=1):
            timers, rests = _named(root, TIMER_PREFIX), _named(root, TIMER_REST)
            if slide.kind == "title":
                assert not timers and not rests and root.find(f"{P}timing") is None, k
                continue
            assert slide.minutes > 0, (deck.key, k)
            (timer,) = timers
            effect = _timer_effect(root)
            assert effect.get("presetClass") == "exit" and effect.get("presetSubtype") == "8", k
            assert effect.get("nodeType") == "withEffect", k
            wipe = effect.find(f"{P}childTnLst/{P}animEffect")
            assert wipe.get("filter") == "wipe(left)" and wipe.get("transition") == "out", k
            assert wipe.find(f".//{P}spTgt").get("spid") == timer.find(f"{P}nvSpPr/{P}cNvPr").get("id"), k
            assert root.find(f".//{P}seq").get("nextAc") == "none", k
            ms = int(wipe.find(f"{P}cBhvr/{P}cTn").get("dur"))
            tx, ty, tcx, tcy = _box(timer)
            bar = STEP_BAR_H if is_step(slide) else 1_000_000
            assert (ty, tcy) == (bar + TIMER_GAP, TIMER_H), k
            assert ty + tcy < (STEP_BOX if is_step(slide) else CONTENT_BOX)[1], k
            assert all(c.get("val") == BRAND for sp in (*timers, *rests) for c in sp.iter(f"{A}srgbClr")), k
            if not slide.steps or slide.step == 1:  # أول الوحدة: شريطها كله من بداية منطقة المحتوى
                assert tx == x, k
                unit_ms = 0
            else:  # تبدأ حيث انتهى جزء سابقتها من شريط الوحدة
                assert tx == unit_edge, k
            unit_edge, unit_ms = tx + tcx, unit_ms + ms
            if not slide.steps or slide.step == slide.steps:
                assert not rests and tx + tcx == x + cx, k
                assert unit_ms == slide.minutes * 60000, k
            else:  # ما بعدها من شريط الوحدة ثابت يمين جزئها حتى نهاية منطقة المحتوى
                (rest,) = rests
                rx, ry, rcx, rcy = _box(rest)
                assert (rx, rx + rcx, ry, rcy) == (tx + tcx, x + cx, ty, tcy), k
                joined += 1
    assert joined


def test_s18_fails_for_a_timer_a_click_skips_or_a_timer_without_effect(sample):
    data = build_period_pptx(sample)
    parts = _parts(data)
    k = 2
    name = f"ppt/slides/slide{k}.xml"
    skipped = parts[name].replace(b'nextAc="none"', b'nextAc="seek"')
    result = s18_slide_timer(_zip({**parts, name: skipped}))
    assert result.status == FAIL and any("تقفز" in d for d in result.details)
    bare = re.sub(rb"<p:timing>.*</p:timing>", b"", parts[name])
    result = s18_slide_timer(_zip({**parts, name: bare}))
    assert result.status == FAIL and any("بلا مؤثر" in d for d in result.details)
    late = parts[name].replace(b'<p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond>', b"")
    result = s18_slide_timer(_zip({**parts, name: late}))
    assert result.status == FAIL and any("لا يبدأ مع الشريحة" in d for d in result.details)


def test_stage_strip_stays_inside_the_bar_and_keeps_gold_off_text(sample):
    parts = _parts(build_period_pptx(sample))
    for root in _slides(parts)[1:]:
        for sp in _named(root, "مرحلة") + _named(root, "دقائق"):
            off, ext = sp.find(f".//{A}off"), sp.find(f".//{A}ext")
            assert int(off.get("y")) + int(ext.get("cy")) <= 1_000_000
    assert s8_identity(build_period_pptx(sample)).status == PASS


@pytest.mark.django_db
def test_owner_template_brands_cover_and_footer(sample):
    """قالب المالك (2026-11-28): شعار الوزارة والشارة على الغلاف والتذييل، واسم المدرسة على الغلاف وحده، ولا رقم جوال."""
    school = "مدرسة الاختبار الثانوية"
    data = build_period_pptx(sample, school)
    assert [r.status for r in check_pptx(data, build_period_pptx(sample, school))] == [PASS] * 7
    parts = _parts(data)
    cover, *rest = ("".join(root.itertext()) for root in _slides(parts))
    assert school in cover and not any(school in text for text in rest)
    assert all("© قسم الرياضيات" in text for text in (cover, *rest))
    for name in ("ministry-white.png", "ministry-grey.png", "emblem-white.svg", "emblem-maroon.svg"):
        assert f"ppt/media/shared_{name}" in parts
    assert school not in "".join(_slides(_parts(build_period_pptx(sample)))[0].itertext())


def test_school_name_changes_the_deck_key_only_when_present():
    from apps.planning.domain.deck import school_key

    key = "decks/c/1.1-k1of3-p45-abc.pptx"
    assert school_key(key, "") == key
    assert school_key(key, "أ") != school_key(key, "ب") != key


# ---- رسم البند ----


@pytest.mark.django_db
@pytest.mark.parametrize("name", sorted(GRAPHS))
def test_graph_slide_draws_render_graph_beside_the_text(sample, name):
    """صورة الرسم بنسبة render_graph نفسها داخل منطقة المحتوى، ونصها في بداية السطر (اليمين) لا يتقاطع معها."""
    deck = with_graph_slide(sample, GRAPHS[name])
    data = build_period_pptx(deck)
    assert data == build_period_pptx(deck)
    assert [r.status for r in check_pptx(data, build_period_pptx(deck))] == [PASS] * 7
    k = next(i for i, s in enumerate(deck.slides, 1) if s.graph is not None)
    parts = _parts(data)
    root = etree.fromstring(parts[f"ppt/slides/slide{k}.xml"])
    (pic,) = [p for p in root.iter(f"{P}pic") if p.find(f".//{P}cNvPr").get("name").startswith(GRAPH_PREFIX)]
    assert pic.find(f".//{P}cNvPr").get("descr") == deck.slides[k - 1].alt

    def box(element):
        off, ext = element.find(f".//{A}off"), element.find(f".//{A}ext")
        return int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy"))

    x, y, cx, cy = box(pic)
    left, top, width, height = CONTENT_BOX
    assert left <= x and x + cx <= left + width and top <= y and y + cy <= top + height
    _, css_width, css_height = render_graph(GRAPHS[name])
    assert cx / cy == pytest.approx(css_width / css_height, rel=1e-3)
    # البدائل صفوف في بداية السطر بعرض نص الرسم المعطى، بلا تقاطع مع الصورة (ذات المعادلة مكررة في بديلها النصي)
    options = {box(sp) for sp in _named(root, OPTION_PREFIX)}
    assert len(options) == 4
    text_cx = width * GRAPH_LINE_CHARS // ITEM_LINE_CHARS
    for tx, _, tcx, _ in options:
        assert x + cx <= tx
        assert (tx, tx + tcx) == (left + width - text_cx + CELL_GAP // 2, left + width - CELL_GAP // 2)
    rels = parts[f"ppt/slides/_rels/slide{k}.xml.rels"].decode()
    assert "slideLayout2.xml" in rels


@pytest.mark.django_db
def test_s16_fails_for_a_picture_below_the_limits(sample):
    deck = with_graph_slide(sample, GRAPHS["plane"])
    data = build_period_pptx(deck)
    assert s16_graph_clarity(data).status == PASS
    k = next(i for i, s in enumerate(deck.slides, 1) if s.graph is not None)
    name = f"ppt/slides/slide{k}.xml"
    parts = _parts(data)
    root = etree.fromstring(parts[name])
    pic = next(p for p in root.iter(f"{P}pic") if p.find(f".//{P}cNvPr").get("name").startswith(GRAPH_PREFIX))
    pic.find(f".//{A}ext").set("cy", str(int(MIN_GRAPH_SHARE * CONTENT_BOX[3]) - 1))
    result = s16_graph_clarity(_zip({**parts, name: etree.tostring(root)}))
    assert result.status == FAIL and any("ارتفاع منطقة المحتوى" in d for d in result.details)
    media = f"ppt/media/slide{k}_image1.png"
    result = s16_graph_clarity(_zip({**parts, media: make_png(40, 40)}))
    assert result.status == FAIL and any("دقة" in d for d in result.details)


# ---- العروض القائمة لم يتغير منها بايت ----

# (المقرر، ترتيب الحصة، مفتاح العرض، تجزئة أجزاء الملف). أُعيد قياس ثلاثة بعد الحزمة أ التربوية (قرار المالك 2026-12-13،
# بلا تغيير صيغة العرض لأن التحضير تغيّر فتغيّرت مفاتيحه): الحصتان الأخيرتان غلقهما «خلاصة بجملة» بحدّي دقائقها فتغيّرت
# تجزئتاهما، و12 علمي 2.6 الحصة 2 بلا «ابحث عن الخطأ» فتغيّر مفتاحها وحده. التجزئات مقيسة على main (9eda264، بعد إعادة صياغة البدائل
# #251) بلا شيفرة رسم البند، والمفاتيح بصيغة العرض 33 (سؤال الجدول والدالة متعددة التعريف جملًا، طلب المالك
# 2026-12-16: 12 علمي 1.1 الحصة 1 وحدها من الست تغيّرت تجزئتها)، وقبلها 32 (شرائح التحقّق بقدر دقائق مرحلته بعد حدود التمايز واختبار الدرس،
# قرار المالك 2026-12-12: لم يتغير تقسيم التحقّق في الست فتجزئاتها كما هي)، والتجزئات بصيغة 31 (مؤقت الشريحة، قرار المالك
# 2026-12-12: شكلاه ومؤثره في كل شريحة بعد الغلاف فتغيّرت الست كلها)، وقبلها 30 (اختبار الدرس في الممارسة المستقلة قبل الغلق، قرار المالك 2026-12-12:
# الأخيرتان من الست بلا مثال، اختبارهما في المستقلة من قبل وبلا شريحة غلق قبله، فتجزئاتها كما هي)، وقبلها 29 (شارة الوحدة
# متعددة الشرائح وملاحظتها بمجموعها وموضع الشريحة، قرار المالك 2026-12-12: لا وحدة متعددة في الست فتجزئاتها كما هي). والتجزئات بصيغة 28 (دقائق الشرائح بحد أدنى لنوعها ووحدات
# زمن، والتحقّق في الممارسة المستقلة، قرار المالك 2026-12-11: دقائق الملاحظات في كل عرض فتغيّرت الست كلها). وقبلها 27 البدائل في خانات
# وإطار الإجابة بالنقر وسطر «اختر ثم برّر» في التذكّر والتحقّق وشريحة التقييم الذاتي، و25 المعادلة التي يسعها سطر مربعها
# صندوق لا ينكسر والمصطلح الإنجليزي عبارة لا معادلة، و24 سطر الحقوق. الرسم أولًا غيّر محتوى حصتين فقط من الست: العاشر 2.6
# سؤال تهيئته (البطاقة أ، 2026-12-02)، والعاشر 1.1 بند خروجه صار برسم (البطاقة ب). التجزئة على محتوى الأجزاء لا على
# الأرشيف المضغوط فلا تتبع إصدار zlib، ونهايات أسطر SVG موحدة فلا تتبع autocrlf
PINNED = [
    ("g10-s1", 0, "1.1-k1of3-p45-e3c4afab60269af3","2500e29dd2747269c6e4a76d523b8db8e3c63c8b451272b9f3d91cf69b1004e1"),  # pragma: allowlist secret
    ("g10-s1", 24, "2.6-k1of3-p45-5f53deec1864ce80","72a3c3c942418b981ed72dd8b929a522cb57695a040a1b92962498af2a1de4e6"),  # pragma: allowlist secret
    ("g10-s1", 47, "3.5-k3of3-p45-41f5fcdd74097b31","ba59a24392ac15bcd714b9f1330bfd8938b0a3cd27164bb0a615ad354a78bcc3"),  # pragma: allowlist secret
    ("g12-sci-s1", 0, "1.1-k1of4-p45-b7604cb0a07b7d51","3b58a7171a3cad4a9d25344e62985e2523eb273ac907e4d22a7a802a7b97b916"),  # pragma: allowlist secret
    ("g12-sci-s1", 32, "2.6-k2of3-p45-13ef6567014d0a89","236f1af01e3e249a7e6307351c5252a68366de6e0731c6f315b3669255a06771"),  # pragma: allowlist secret
    ("g12-sci-s1", 63, "3.5-k4of4-p45-aa04e58876470519","446a4bccc0632dba1f7d99b8013693e0393f7a1c32fbf4a9f82663eb4b5bad6f"),  # pragma: allowlist secret
]  # fmt: skip
STALE_DECKS = (
    "تغيّرت بايتات عرض قائم ومفتاحه كما هو: العروض المخزَّنة بهذا المفتاح تُعاد قديمة. "
    "ارفع PERIOD_DECK_FORMAT ثم ثبّت المفاتيح والتجزئات معًا"
)


@pytest.mark.django_db
@pytest.mark.parametrize(("course", "index", "key", "expected"), PINNED)
def test_existing_decks_are_byte_for_byte_unchanged(loaded_courses, course, index, key, expected):
    prep = lesson_preps(course)[index].prep
    clips = clips_for(prep, b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)
    deck = build_period_deck(prep, clips)
    assert deck.key == f"decks/{course}/{key}.pptx"
    digest = hashlib.sha256()
    for name, data in _parts(build_period_pptx(deck)).items():
        if name.endswith(".svg"):
            data = data.replace(b"\r\n", b"\n")
        digest.update(name.encode() + b"\0" + data)
    assert digest.hexdigest() == expected, STALE_DECKS
