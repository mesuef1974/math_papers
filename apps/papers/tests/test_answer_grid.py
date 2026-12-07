"""هندسة ورقة التظليل (M7.2 ب): السعة، ومواضع ثابتة لا تتداخل، وهامش أبيض حول العلامات، والرمز في صندوقه، وصورة
يجد فيها OpenCV العلامات الأربع بمعرّفاتها ويضع كل دائرة في مكانها بعد التصحيح، ولو بعد تشويه صورة هاتف.

ليس قياس دقة القراءة: ذلك على صور هواتف حقيقية خارج المستودع (قرار المالك 2026-12-06).
"""

import io
import json
import re

import cv2
import numpy as np
import pytest

from apps.curriculum.models import BlueprintItem
from apps.papers import services, sheet_code
from apps.papers.domain import answer_grid as g
from apps.papers.domain import outline_font
from apps.papers.sheet_code import SavedCopy
from apps.papers.tests.photo import as_photo
from apps.papers.word import builder

DPI = g.DEFAULT_DPI  # دقة ملف Word نفسها
TOLERANCE = 0.15 * g.BUBBLE_RADIUS  # خطأ موضع مركز الدائرة بعد التصحيح، بالمليمتر
GENERATOR = "a1b2c3d4e5f6"  # pragma: allowlist secret — بصمة مولّد مختلقة للاختبار لا سرّ
DIGEST = "0f1e2d3c4b5a"  # pragma: allowlist secret — بصمة نسخة مختلقة للاختبار لا سرّ
LONGEST = SavedCopy(sheet_code.EXAM, 9_999_999_999, "B", 9_999_999_999, GENERATOR, DIGEST)
MIN_MODULE = 0.6  # مم لوحدة QR: رمز M7.1 نفسه (2.8 سم) الذي قرأه اختبار الاعتماديات بعد التشويه
BRAND_STRONG = builder.GRID_NUMBER_RGB  # لون الأرقام في صورة Word


def _code(copy: SavedCopy = LONGEST) -> tuple[tuple[str, ...], str]:
    code = sheet_code.encode(copy)
    return sheet_code.qr_rows(code, border=sheet_code.QR_QUIET), code


def _key(n: int) -> list[int]:
    return [i % len(g.OPTIONS) for i in range(n)]


def _element_boxes(label_style: str = g.LABEL_STYLE) -> list[g.Box]:
    boxes = [s.number for s in g.slots()] + [b.box for s in g.slots() for b in s.bubbles]
    if label_style == "above":
        boxes += [h.box for h in g.headers()]
    return [*boxes, g.code_box(), g.code_text_box()]


# ---------- السعة ----------


@pytest.mark.django_db
def test_capacity_covers_every_objective_count(loaded_courses):
    """كل جدول مواصفات محمَّل (الملفات والمبذور بهجرة) والاختبار القصير موضوعياته في سعة الشبكة."""
    per_blueprint: dict[int, set[int]] = {}
    for blueprint, number in BlueprintItem.objects.filter(kind=BlueprintItem.Kind.MCQ).values_list(
        "blueprint", "question_number"
    ):
        per_blueprint.setdefault(blueprint, set()).add(number)
    assert per_blueprint, "لا جدول مواصفات محمَّل: الاختبار لا يقيس شيئًا"
    quiz = sum(1 for kind, _, _ in services.QUIZ_SLOTS if kind == "mcq")
    assert max(max(map(len, per_blueprint.values())), quiz) <= g.CAPACITY
    assert max(n for numbers in per_blueprint.values() for n in numbers) <= g.MAX_NUMBER


def test_more_questions_than_capacity_is_an_error_not_truncation():
    with pytest.raises(g.GridCapacityError):
        g.render(list(range(1, g.CAPACITY + 2)), dpi=50)


@pytest.mark.parametrize(
    ("numbers", "answers", "kwargs"),
    [
        ([0], None, {}),
        ([g.MAX_NUMBER + 1], None, {}),
        ([1, 2], [0], {}),
        ([1], [len(g.OPTIONS)], {}),
        ([1], None, {"code_text": "x"}),
        ([1], None, {"qr_rows": ("1",)}),
        ([1], None, {"label_style": "beside"}),
    ],
)
def test_invalid_input_is_refused(numbers, answers, kwargs):
    with pytest.raises(ValueError):
        g.render(numbers, answers, dpi=50, **kwargs)


# ---------- العلامات ----------


def test_marker_ids_carry_version_and_corner():
    ids = [m.id for m in g.markers()]
    assert ids == [g.marker_id(k) for k in range(4)] == [4 * (g.GRID_VERSION - 1) + k for k in range(4)]
    assert [m.corner for m in g.markers()] == list(g.CORNERS)
    assert max(ids) < g.MARKER_DICTIONARY_SIZE
    assert set(ids).isdisjoint(g.marker_id(k, g.GRID_VERSION + 1) for k in range(4))  # إصدار آخر لا يُقرأ بهذا


def test_marker_cells_are_dark_ring_around_the_dictionary_bits():
    """«1» داكنة: الحدّ كله داكن، والبتّ الداكن حيث قاموس OpenCV يقول 0 (الأبيض 1 فيه)، فلا تنقلب في SVG."""
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    for marker in g.markers():
        cells = marker.cells
        assert len(cells) == g.MARKER_CELLS and all(len(row) == g.MARKER_CELLS for row in cells)
        ring = cells[0] + cells[-1] + "".join(row[0] + row[-1] for row in cells)
        assert set(ring) == {"1"}
        bits = cv2.aruco.Dictionary.getBitsFromByteList(dictionary.bytesList[marker.id : marker.id + 1], 4)
        inner = [[1 if ch == "1" else 0 for ch in row[1:-1]] for row in cells[1:-1]]
        assert inner == (1 - bits).tolist()


def test_markers_sit_in_the_corners_with_their_quiet_zone_inside_the_frame():
    frame = g.frame()
    for marker in g.markers():
        assert frame.contains(marker.box.grown(g.MARKER_QUIET))
        assert marker.points[0] == (marker.box.x0, marker.box.y0)
    corners = {m.corner: m.box for m in g.markers()}
    assert corners["top-left"].x0 == corners["bottom-left"].x0 < corners["top-right"].x0
    assert corners["top-left"].y0 == corners["top-right"].y0 < corners["bottom-right"].y0


# ---------- المواضع ----------


def test_slots_are_fixed_by_capacity_column_first():
    slots = g.slots()
    assert [s.slot for s in slots] == list(range(1, g.CAPACITY + 1))
    assert [(s.column, s.row) for s in slots[: g.ROWS]] == [(0, r) for r in range(g.ROWS)]
    assert slots[g.ROWS].column == 1 and slots[g.ROWS].row == 0
    assert all([b.option for b in s.bubbles] == list(g.OPTIONS) for s in slots)
    assert all(s.bubbles[i].cx < s.bubbles[i + 1].cx for s in slots for i in range(len(g.OPTIONS) - 1))


@pytest.mark.parametrize("label_style", g.LABEL_STYLES)
def test_nothing_is_drawn_in_the_marker_quiet_zones_or_outside_the_frame(label_style):
    frame = g.frame()
    keep_out = [m.box.grown(g.MARKER_QUIET) for m in g.markers()]
    for box in _element_boxes(label_style):
        assert frame.contains(box), box
        assert not any(box.intersects(k) for k in keep_out), box


def test_elements_do_not_overlap():
    boxes = [s.number for s in g.slots()] + [b.box for s in g.slots() for b in s.bubbles]
    boxes += [h.box for h in g.headers()]
    boxes += [g.code_box(), g.code_text_box()]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            assert not a.intersects(b), (a, b)


def test_longest_code_fits_its_box_with_readable_modules():
    """أطول رمز تحمله ورقة تظليل (نسخة طالب من التجريبي بأكبر الأرقام) بمنطقته الهادئة يملأ الصندوق الثابت
    بوحدة لا تقل عن رمز M7.1 المقيس."""
    rows, _ = _code()
    assert len(rows) == len(rows[0])
    assert g.CODE_BOX[2] / len(rows) >= MIN_MODULE


def _ink_mm(path, text: str, place: g.TextPlace) -> g.Box:
    """صندوق حبر النص في الإطار بالمليمتر كما يرسمه `render` ويضعه SVG (مركز التقدّم وخط الأساس)."""
    font = outline_font.OutlineFont.load(path)
    k = place.size / font.units_per_em
    left = place.x - font.advance(text) * k / 2
    x0, y0, x1, y1 = font.ink(text)
    return g.Box(left + x0 * k, place.baseline - y1 * k, left + x1 * k, place.baseline - y0 * k)


def test_every_question_number_and_column_letter_fits_its_box():
    """كل رقم من 1 إلى أكبر رقم مقبول في صندوق خانته بارتفاع `NUMBER_HEIGHT` متمركزًا رأسيًا على صفّ دوائره، وكل حرف
    عمود في صندوقه، وحرف «inside» داخل دائرته بعيدًا عن حدّها."""
    for slot in g.slots():
        place = g.number_place(slot)
        for n in range(1, g.MAX_NUMBER + 1):
            ink = _ink_mm(g.NUMBER_FONT, str(n), place)
            assert slot.number.contains(ink), (slot.slot, n, ink)
        digits = _ink_mm(g.NUMBER_FONT, "10", place)
        assert digits.y1 - digits.y0 == pytest.approx(g.NUMBER_HEIGHT, abs=0.05)
        assert (digits.y0 + digits.y1) / 2 == pytest.approx(slot.cy, abs=0.05)
    for header in g.headers():
        ink = _ink_mm(g.NUMBER_FONT, header.option, g.header_place(header))
        assert header.box.contains(ink), (header, ink)
    room = g.BUBBLE_RADIUS - g.STROKE
    for bubble in g.slots()[0].bubbles:
        ink = _ink_mm(g.LABEL_FONT, bubble.option, g.label_place(bubble))
        corners = [(x, y) for x in (ink.x0, ink.x1) for y in (ink.y0, ink.y1)]
        assert all(np.hypot(x - bubble.cx, y - bubble.cy) < room for x, y in corners), bubble.option


def _class_chars(body: str) -> set[str]:
    chars, i = set(), 0
    while i < len(body):
        if i + 2 < len(body) and body[i + 1] == "-":
            chars |= {chr(c) for c in range(ord(body[i]), ord(body[i + 2]) + 1)}
            i += 3
        else:
            chars.add(body[i])
            i += 1
    return chars


def test_code_alphabet_covers_every_printed_code():
    """كل محرف يقبله نمط الرمز له حرف في خط نص الرمز ومقياس في المواصفة: أصناف النمط ثم الفاصلان الحرفيان."""
    pattern = sheet_code.CODE_PATTERN.pattern
    allowed = set().union(*(_class_chars(c) for c in re.findall(r"\[([^\]]+)\]", pattern)))
    assert "/" in pattern and ":" in pattern
    assert allowed | {"/", ":"} <= set(g.CODE_ALPHABET) == set(g.font_metrics()["code"]["advances"])


@pytest.mark.parametrize("copy", [LONGEST, SavedCopy(sheet_code.EXAM, 1, "A", 1, GENERATOR, DIGEST)])
def test_code_text_fills_its_box_and_stays_inside(copy):
    """نص الرمز بأكبر حجم يسعه صندوقه: حبره داخله، ويبلغ عرضه أو ارتفاعه حدّه (لا تقدير ثابت لعرض المحرف)."""
    _, code = _code(copy)
    place = g.code_text_place(code)
    box = g.code_text_box()
    assert box.contains(_ink_mm(g.CODE_FONT, code, place).grown(-1e-6))
    font = outline_font.OutlineFont.load(g.CODE_FONT)
    width = font.advance(code) * place.size / font.units_per_em
    bottom, top = g.font_metrics()["code"]["ink"]
    assert max(width / (box.x1 - box.x0), (top - bottom) * place.size / (box.y1 - box.y0)) == pytest.approx(
        1, abs=1e-3
    )


def test_label_gray_reads_against_the_paper():
    """رمادي الحروف داخل الدوائر بتباين 4.5:1 على الورق الأبيض (WCAG)."""
    c = g.LABEL_GRAY / 255
    lum = c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    assert 1.05 / (lum + 0.05) >= 4.5


def test_spec_is_plain_numbers_matching_the_geometry():
    spec = g.spec()
    assert json.loads(json.dumps(spec)) == spec
    assert spec["version"] == g.GRID_VERSION and spec["unit"] == "mm"
    assert len(spec["slots"]) == g.CAPACITY == spec["columns"] * spec["rows"]
    assert [m["points"] for m in spec["markers"]] == [[list(p) for p in m.points] for m in g.markers()]
    assert [m["cells"] for m in spec["markers"]] == [list(m.cells) for m in g.markers()]
    slot = spec["slots"][0]
    assert slot["bubbles"][0] == {"option": "A", "cx": g.BUBBLE_X[0], "cy": g.ROW_TOP + g.ROW_PITCH / 2}
    assert spec["code"]["quiet_included"] is True
    assert spec["fonts"] == g.font_metrics()
    # ارتفاعات النص التي يرسم بها `render` هي ما تقرؤه صفحة الطباعة
    assert (spec["number_height"], spec["label_height"], spec["label_inset"]) == (
        g.NUMBER_HEIGHT,
        g.LABEL_HEIGHT,
        g.LABEL_INSET,
    )


# ---------- الصورة ----------


def _gray(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _render(n=g.CAPACITY, *, answers=True, code=True, dpi=DPI, label_style=g.LABEL_STYLE, **kwargs):
    """الصورة رمادية كما يراها القارئ (الأرقام بالعنابي في Word تصير رمادًا داكنًا)."""
    rows, text = _code() if code else ((), "")
    key = _key(n) if answers else None
    return _gray(
        g.render(
            list(range(1, n + 1)),
            key,
            qr_rows=rows,
            code_text=text,
            dpi=dpi,
            label_style=label_style,
            **kwargs,
        )
    )


def test_png_has_the_exact_frame_size():
    png = g.answer_grid_png([1, 2, 3], dpi=DPI)
    img = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    s = DPI / 25.4
    assert img.shape == (round(g.HEIGHT * s), round(g.WIDTH * s))


@pytest.mark.parametrize("label_style", g.LABEL_STYLES)
def test_every_dark_pixel_belongs_to_an_element(label_style):
    """لا حبر في هامش العلامات ولا بين العناصر: كل بكسل داكن في علامة أو في صندوق عنصر."""
    s = DPI / 25.4
    img = _render(label_style=label_style)
    allowed = np.zeros(img.shape, dtype=bool)
    slack = 0.2  # مم: حافة الرسم الناعمة
    for box in [m.box for m in g.markers()] + _element_boxes(label_style):
        b = box.grown(slack)
        allowed[
            max(0, int(b.y0 * s)) : int(np.ceil(b.y1 * s)), max(0, int(b.x0 * s)) : int(np.ceil(b.x1 * s))
        ] = True
    stray = (img < 230) & ~allowed
    assert not stray.any(), np.argwhere(stray)[:5] / s


def test_slot_drawing_does_not_depend_on_the_question_count():
    """الخانة 1 بكسلاتها نفسها في ورقة من 4 أسئلة ومن 20."""
    s = DPI / 25.4
    first = g.slots()[0]
    region = (slice(int(first.number.y0 * s), int(first.number.y1 * s)), slice(0, int(g.COLUMN_OFFSET * s)))
    few = _render(4, code=False)
    many = _render(g.CAPACITY, code=False)
    assert np.array_equal(few[region], many[region])


def test_key_fills_the_correct_bubble_only():
    s = DPI / 25.4
    img = _render(answers=True, code=False)
    yy, xx = np.mgrid[0 : img.shape[0], 0 : img.shape[1]]
    for index, slot in enumerate(g.slots()):
        for option, bubble in enumerate(slot.bubbles):
            disk = (xx - bubble.cx * s) ** 2 + (yy - bubble.cy * s) ** 2 <= (0.6 * g.BUBBLE_RADIUS * s) ** 2
            mean = img[disk].mean()
            assert (mean < 60) if option == _key(g.CAPACITY)[index] else (mean > 150), (
                slot.slot,
                option,
                mean,
            )


def test_numbers_and_letters_take_the_given_colour_and_the_rest_stays_ink():
    """أرقام الأسئلة وحروف الأعمدة بلون `number_color` (عنابي الهوية في Word)، والعلامات والدوائر بالحبر الأسود."""
    s = DPI / 25.4
    img = g.render(list(range(1, g.CAPACITY + 1)), _key(g.CAPACITY), dpi=DPI, number_color=BRAND_STRONG)
    brand = np.array(BRAND_STRONG[::-1], dtype=np.uint8)

    def region(box: g.Box) -> np.ndarray:
        return img[int(box.y0 * s) : int(np.ceil(box.y1 * s)), int(box.x0 * s) : int(np.ceil(box.x1 * s))]

    for box in [g.slots()[0].number, g.slots()[-1].number, *(h.box for h in g.headers())]:
        assert (region(box) == brand).all(axis=2).any(), box
    for box in [m.box for m in g.markers()] + [b.box for slot in g.slots() for b in slot.bubbles]:
        pixels = region(box).astype(int)
        assert (pixels.max(axis=2) - pixels.min(axis=2)).max() == 0, box


@pytest.mark.parametrize("colour", [BRAND_STRONG, g.INK_RGB], ids=["brand", "ink"])
def test_word_png_is_indexed_and_keeps_the_drawing(colour):
    """صورة Word بلوحة ألوان (بايت للبكسل، لا يضغطها ZIP ملف Word ثانية): الأسود والأبيض ولون الأرقام كما رُسمت
    بالضبط، وحواف الأرقام الناعمة على تدرّجها بفرق مستويات قليلة."""
    rows, code = _code()
    img = g.render(
        list(range(1, g.CAPACITY + 1)),
        _key(g.CAPACITY),
        qr_rows=rows,
        code_text=code,
        dpi=DPI,
        number_color=colour,
    )
    png = g.answer_grid_png(
        list(range(1, g.CAPACITY + 1)),
        _key(g.CAPACITY),
        qr_rows=rows,
        code_text=code,
        dpi=DPI,
        number_color=colour,
    )
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR" and (png[24], png[25]) == (8, 3)
    back = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_COLOR)
    error = np.abs(back.astype(int) - img.astype(int)).max(axis=2)
    assert error.max() <= 6 and (error >= 3).mean() < 1e-4, (error.max(), (error >= 3).sum())
    for exact in [(0, 0, 0), (255, 255, 255), colour]:
        where = (img == np.array(exact[::-1], dtype=np.uint8)).all(axis=2)
        assert where.any() and (back[where] == img[where]).all(), exact


def test_copies_of_one_paper_share_the_drawn_layer():
    """نسخ الشعبة من ورقة واحدة ترسم العلامات والدوائر والأرقام مرة، ورمز كل نسخة على نسخة من الطبقة لا عليها."""
    g._static_layer.cache_clear()
    numbers = list(range(1, g.CAPACITY + 1))
    images = []
    for student in (1, 2, 3):
        rows, code = _code(SavedCopy(sheet_code.EXAM, 7, "A", student, GENERATOR, DIGEST))
        images.append(g.render(numbers, qr_rows=rows, code_text=code, dpi=DPI))
    info = g._static_layer.cache_info()
    assert (info.misses, info.hits) == (1, 2)
    images[0][:] = 0
    assert g.render(numbers, dpi=DPI).min() < 255 == g.render(numbers, dpi=DPI).max()
    s = DPI / 25.4
    box = g.code_box().grown(0.5)
    outside = np.ones(images[1].shape[:2], dtype=bool)
    outside[int(box.y0 * s) : int(np.ceil(box.y1 * s)), int(box.x0 * s) : int(np.ceil(box.x1 * s))] = False
    text = g.code_text_box().grown(0.5)
    outside[int(text.y0 * s) : int(np.ceil(text.y1 * s)), int(text.x0 * s) : int(np.ceil(text.x1 * s))] = (
        False
    )
    assert np.array_equal(images[1][outside], images[2][outside])
    assert not np.array_equal(images[1], images[2])


def _detect(image: np.ndarray) -> dict[int, np.ndarray]:
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    corners, ids, _ = cv2.aruco.ArucoDetector(dictionary, params).detectMarkers(image)
    assert ids is not None
    return {int(i): c.reshape(4, 2) for i, c in zip(ids.ravel(), corners, strict=True)}


def _homography(found: dict[int, np.ndarray]) -> np.ndarray:
    """من الصورة إلى المليمتر بزوايا العلامات الأربع كلها (16 نقطة)."""
    markers = {m.id: m for m in g.markers()}
    src = np.concatenate([found[i] for i in sorted(markers)]).astype(np.float32)
    dst = np.float32([p for i in sorted(markers) for p in markers[i].points])
    h, _ = cv2.findHomography(src, dst, 0)
    return h


def _to_mm(h: np.ndarray, points: np.ndarray) -> np.ndarray:
    return cv2.perspectiveTransform(points.reshape(-1, 1, 2).astype(np.float64), h).reshape(-1, 2)


def _bubble_centers() -> np.ndarray:
    return np.array([(b.cx, b.cy) for s in g.slots() for b in s.bubbles])


def test_clean_png_markers_are_found_at_their_spec_corners():
    png = g.answer_grid_png(list(range(1, g.CAPACITY + 1)), _key(g.CAPACITY), dpi=DPI)
    img = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    found = _detect(img)
    assert sorted(found) == [m.id for m in g.markers()]
    s = DPI / 25.4
    for marker in g.markers():
        assert (
            np.abs(found[marker.id] / s - np.array(marker.points)).max() < 0.3
        )  # مم: تقريب الخلية لبكسل صحيح


@pytest.mark.parametrize("label_style", g.LABEL_STYLES)
def test_bubbles_are_located_after_a_phone_photo(label_style):
    """الإطار على صفحة بيضاء، ثم صورة هاتف مشوَّهة: العلامات الأربع تُكشف، والتصحيح منها يضع مركز كل دائرة ضمن
    0.15 من نصف قطرها؛ والمرجع موضع الدائرة الحقيقي بعد التشويه نفسه لا ما يقدّره القارئ."""
    s = DPI / 25.4
    pad = round(20 * s)
    frame = _render(label_style=label_style, number_color=BRAND_STRONG)
    page = np.pad(frame, pad, constant_values=255)
    photo, transform = as_photo(page)

    found = _detect(cv2.cvtColor(photo, cv2.COLOR_BGR2GRAY))
    assert sorted(found) == [m.id for m in g.markers()]

    centers = _bubble_centers()
    true_px = cv2.perspectiveTransform((centers * s + pad).reshape(-1, 1, 2), transform).reshape(-1, 2)
    error = np.linalg.norm(_to_mm(_homography(found), true_px) - centers, axis=1)
    assert error.max() < TOLERANCE, error.max()


def _read_qr(image: np.ndarray) -> str:
    text, _, _ = cv2.QRCodeDetector().detectAndDecode(image)
    return text


def test_longest_code_is_read_from_the_clean_frame():
    rows, code = _code()
    img = g.render([1, 2, 3], qr_rows=rows, code_text=code, dpi=DPI)
    assert _read_qr(_gray(img)) == code


@pytest.mark.parametrize("label_style", g.LABEL_STYLES)
def test_longest_code_is_read_from_its_box_in_the_rectified_photo(label_style):
    """الصندوق الثابت سبب وجوده: قصاصة الرمز من صورة الهاتف بعد تصحيحها بالعلامات تُقرأ وحدها."""
    rows, code = _code()
    s = DPI / 25.4
    pad = round(20 * s)
    frame = _render(label_style=label_style, number_color=BRAND_STRONG)
    photo, _ = as_photo(np.pad(frame, pad, constant_values=255))
    gray = cv2.cvtColor(photo, cv2.COLOR_BGR2GRAY)
    to_mm = _homography(_detect(gray))
    scale = 12.0  # بكسل لكل مم في الصورة المصحَّحة: نحو 7 لكل وحدة رمز
    rectified = cv2.warpPerspective(
        gray,
        np.diag([scale, scale, 1.0]) @ to_mm,
        (round(g.WIDTH * scale), round(g.HEIGHT * scale)),
        borderValue=255,
    )
    box = g.code_box()
    crop = rectified[
        round(box.y0 * scale) : round(box.y1 * scale), round(box.x0 * scale) : round(box.x1 * scale)
    ]
    assert _read_qr(crop) == code


# ---------- المصدر الواحد: ملف صفحة الطباعة وWord ----------


def test_print_page_spec_file_matches_the_module():
    """`frontend/src/data/answerGrid.json` مولَّد من الوحدة: يفشل إن عُدّل يدويًا أو تغيّرت الهندسة بلا إعادة توليده."""
    from django.core.management import call_command

    from apps.papers.management.commands.write_answer_grid import spec_path

    assert spec_path().read_bytes().decode("utf-8") == g.spec_json()
    call_command("write_answer_grid", "--check")


@pytest.mark.django_db
def test_word_answer_sheet_is_one_frame_picture_of_exact_width(client):
    """ورقة التظليل ومفتاحها في Word: صورة إطار واحدة لكل منهما بعرض `WIDTH` مم ونسبة أبعاده، بلا رموز ○ في خلايا،
    تُكشف علاماتها الأربع، والمفتاح دوائره الصحيحة وحدها مظلَّلة."""
    from docx import Document

    from apps.papers.tests.photo import docx_frames
    from apps.papers.tests.test_docx import sample_payload
    from apps.papers.word.builder import ANSWER_GRID_CM, CONTENT_CM, build_docx
    from apps.papers.word.school import CONTENT_CM as SCHOOL_CONTENT_CM

    assert ANSWER_GRID_CM * 10 == g.WIDTH and ANSWER_GRID_CM <= min(CONTENT_CM, SCHOOL_CONTENT_CM)
    payload = sample_payload(client, bubble=True, show_key=True)
    data = build_docx(payload)
    doc = Document(io.BytesIO(data))
    text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(
        cell.text for table in doc.tables for row in table.rows for cell in row.cells
    )
    assert "○" not in text and "●" not in text
    frames = docx_frames(data, ANSWER_GRID_CM)
    assert len(frames) == 2  # ورقة الطالب ثم مفتاحها
    colour = docx_frames(data, ANSWER_GRID_CM, color=True)[0]
    s = colour.shape[1] / g.WIDTH
    number = g.slots()[0].number
    region = colour[
        int(number.y0 * s) : int(np.ceil(number.y1 * s)), int(number.x0 * s) : int(np.ceil(number.x1 * s))
    ]
    assert (region == np.array(BRAND_STRONG[::-1], dtype=np.uint8)).all(axis=2).any()  # الرقم بعنابي الهوية
    mcq = [q for q in payload["papers"][0]["questions"] if q["kind"] == "mcq"]
    for frame, is_key in zip(frames, (False, True), strict=True):
        assert abs(frame.shape[0] / frame.shape[1] - g.HEIGHT / g.WIDTH) < 1e-3
        assert sorted(_detect(frame)) == [m.id for m in g.markers()]
        s = frame.shape[1] / g.WIDTH
        yy, xx = np.mgrid[0 : frame.shape[0], 0 : frame.shape[1]]
        for question, slot in zip(mcq, g.slots(), strict=False):
            correct = question["parts"][0]["answer_index"]
            for option, bubble in enumerate(slot.bubbles):
                disk = (xx - bubble.cx * s) ** 2 + (yy - bubble.cy * s) ** 2 <= (
                    0.6 * g.BUBBLE_RADIUS * s
                ) ** 2
                assert (frame[disk].mean() < 60) == (is_key and option == correct)


@pytest.mark.django_db
def test_print_payload_refuses_a_bubble_sheet_over_capacity(client):
    """أكثر من السعة رفض صريح في حمولة الطباعة (422 في /pdf و/docx) قبل أي رسم، ومنها مفاتيح نسخ الطلاب؛ وبلا ورقة
    تظليل لا حد."""
    from pydantic import ValidationError

    from apps.papers.api import PdfIn, PrintPayload
    from apps.papers.tests.test_docx import sample_payload

    payload = sample_payload(client, bubble=True)
    fits = payload["papers"][0]
    mcq = next(q for q in fits["questions"] if q["kind"] == "mcq")
    over = {**fits, "questions": [{**mcq, "number": n} for n in range(1, g.CAPACITY + 2)]}
    with pytest.raises(ValidationError, match="ورقة التظليل تسع"):
        PdfIn.model_validate({**payload, "papers": [over]})
    PdfIn.model_validate({**payload, "papers": [over], "bubble": False})
    copies = {**payload, "students": ["س"], "copies": True}
    PrintPayload.model_validate({**copies, "keys": [fits]})
    with pytest.raises(ValidationError, match="ورقة التظليل تسع"):
        PrintPayload.model_validate({**copies, "keys": [over]})


@pytest.mark.django_db
def test_school_template_exam_carries_the_same_frame(client):
    """قالب المدرسة يضع الإطار نفسه بعرضه بعد الكراسة (وعرض صفحته يسعه)."""
    from apps.papers.tests.photo import docx_frames
    from apps.papers.tests.test_docx import sample_payload
    from apps.papers.word.builder import ANSWER_GRID_CM, build_docx

    frames = docx_frames(build_docx(sample_payload(client, bubble=True, template="school")), ANSWER_GRID_CM)
    assert len(frames) == 1
    assert sorted(_detect(frames[0])) == [m.id for m in g.markers()]
