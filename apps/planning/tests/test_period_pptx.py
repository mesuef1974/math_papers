"""ملف عرض الحصة (المرحلة 4، الجزء ب، من docs/lesson_prep_plan.md): التصدير ومعايير الملف S7 وS8 وS12.

حصص العاشر الـ48 تُصدَّر بمقاطع PNG حقيقية وتجتاز معايير الملف، ولكل معيار حالة فاشلة على ملف معدَّل أو مقطع رديء.
"""

import hashlib
import json
import zipfile
from io import BytesIO

import pytest
from lxml import etree

from apps.assets.tests.conftest import make_png
from apps.curriculum.courses import GRADE10_SLUG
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
)
from apps.planning.pptx_export import (
    BRAND,
    CELL_GAP,
    CONTENT_BOX,
    GRAPH_PREFIX,
    INK,
    OPTION_PREFIX,
    STEP_BAR_H,
    STEP_PREFIX,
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
        assert [r.status for r in check_pptx(data, build_period_pptx(deck))] == [PASS] * 6, deck.key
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
    assert [r.status for r in check_pptx(data, build_period_pptx(deck))] == [PASS] * 6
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
        if is_step(slide):  # شريط الخطوة: العنوان والدقائق في سطر بلا صف المراحل
            assert not labels and "".join(badges[0].itertext()) == f"{slide.minutes} د", k
            bar = next(sp for sp in root.iter(f"{P}sp") if sp.find(f".//{A}srgbClr") is not None)
            assert int(bar.find(f".//{A}ext").get("cy")) == STEP_BAR_H, k
            continue
        assert ["".join(sp.itertext()) for sp in labels] == [STAGE_SHORT[p] for p in phases], k
        bold = [sp for sp in labels if sp.find(f".//{A}rPr").get("b") == "1"]
        assert ["".join(sp.itertext()) for sp in bold] == [STAGE_SHORT[slide.phase]], k
        assert "".join(badges[0].itertext()) == f"{slide.minutes} د", k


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
    assert [r.status for r in check_pptx(data, build_period_pptx(sample, school))] == [PASS] * 6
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
    assert [r.status for r in check_pptx(data, build_period_pptx(deck))] == [PASS] * 6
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

# (المقرر، ترتيب الحصة، مفتاح العرض، تجزئة أجزاء الملف). التجزئات مقيسة على main (9eda264، بعد إعادة صياغة البدائل
# #251) بلا شيفرة رسم البند، والمفاتيح والتجزئات بصيغة العرض 27 (البدائل في خانات، وإطار الإجابة بالنقر وسطر «اختر ثم برّر»
# في التذكّر والتحقّق، وشريحة التقييم الذاتي، وصندوق السؤال والخانة بقياس PowerPoint، قرار المالك 2026-12-11: في كل عرض بند
# فتغيّرت الست كلها؛ وقبلها 25 المعادلة التي
# يسعها سطر مربعها صندوق لا ينكسر والمصطلح الإنجليزي عبارة لا معادلة، و24 سطر الحقوق). الرسم أولًا غيّر محتوى حصتين فقط من الست: العاشر 2.6 سؤال
# تهيئته (البطاقة أ، 2026-12-02) وتجزئته الجديدة، والعاشر 1.1 بند خروجه صار برسم (البطاقة ب) وتجزئته الجديدة؛ والأربع
# الباقية تجزئاتها كما كانت ومفاتيحها وحدها تغيّرت بالصيغة. التجزئة على محتوى الأجزاء لا على الأرشيف المضغوط فلا تتبع
# إصدار zlib، ونهايات أسطر SVG موحدة فلا تتبع autocrlf
PINNED = [
    ("g10-s1", 0, "1.1-k1of3-p45-9a7d7434096e3b60","28895556d33d653e92ad09737566434e64a917b5871f47e742b660c80f00e9c6"),  # pragma: allowlist secret
    ("g10-s1", 24, "2.6-k1of3-p45-bb4d6e9d2c3d3b4d","29f63970ff49cc40bdfc0495f3ee3d738dcc4ed1c2f99e3ce7110f181e80a91e"),  # pragma: allowlist secret
    ("g10-s1", 47, "3.5-k3of3-p45-9ce6b7192bfeb162","61a813bf61c75b4ad9fbe4604d0975fd31bb5ed908f933f8f5cf5d05e131cd47"),  # pragma: allowlist secret
    ("g12-sci-s1", 0, "1.1-k1of4-p45-00b700101d34dcc7","9785bf87751ebbba15da94bf09f292f69d4b15717e8ccceb28fea746f3e6adbd"),  # pragma: allowlist secret
    ("g12-sci-s1", 32, "2.6-k2of3-p45-530dcb9904940830","51f9be43b4b1f04e19ce7233ee9d6ac0c9afacebd30e8caa9994dd349bef1179"),  # pragma: allowlist secret
    ("g12-sci-s1", 63, "3.5-k4of4-p45-2124122340355dbd","1f5d8098be9f7581fc1e190e9bb083089d3a087f4d23fee73895e442f4d7bf72"),  # pragma: allowlist secret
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
