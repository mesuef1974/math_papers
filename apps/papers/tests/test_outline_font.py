"""قارئ حدود الحروف (`outline_font`) الذي ترسم به صورة ورقة التظليل في Word بخط الورقة المضمَّن: يطابق ما يرسمه
FreeType من الملف نفسه (عبر Pillow، تبعية تطوير لا تشغيل) شكلًا وتقدّمًا، لكل محرف يُرسم في الإطار."""

import string

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont  # تبعية تطوير (python-pptx)، لا تشغيل

from apps.papers.domain import answer_grid as g
from apps.papers.domain.outline_font import BOLD, REGULAR, GlyphError, OutlineFont

EM = 640  # بكسل لكل em: فرق التقريب نصف بكسل لا يغلب على المقارنة
MIN_IOU = 0.93  # المقيس 0.957 لأسوأ حرف في الخطين؛ الفرق إزاحة نصف بكسل ثابتة في النعومة
ADVANCE_PX = 1.0  # عند EM: المقيس دون نصف بكسل

DRAWN: dict = {}  # لكل ملف خط محارفه في الإطار (الحروف ونص الرمز قد يشتركان في ملف)
for _path, _chars in (
    (g.NUMBER_FONT, string.digits + "".join(g.OPTIONS)),
    (g.LABEL_FONT, "".join(g.OPTIONS)),
    (g.CODE_FONT, g.CODE_ALPHABET),
):
    DRAWN[_path] = "".join(dict.fromkeys(DRAWN.get(_path, "") + _chars))


def _ours(font: OutlineFont, char: str, size: tuple[int, int], origin: tuple[int, int]) -> np.ndarray:
    k = EM / font.units_per_em
    img = np.zeros(size, np.uint8)
    polygons = [
        np.array([[round((origin[0] + x * k) * 16), round((origin[1] - y * k) * 16)] for x, y in c], np.int32)
        for c in font.glyph(char).contours
    ]
    if polygons:
        cv2.fillPoly(img, polygons, 255, cv2.LINE_AA, 4)
    return img


def _freetype(path, char: str, size: tuple[int, int], origin: tuple[int, int]) -> np.ndarray:
    img = Image.new("L", (size[1], size[0]), 0)
    ImageDraw.Draw(img).text(origin, char, font=ImageFont.truetype(str(path), EM), fill=255, anchor="ls")
    return np.array(img)


@pytest.mark.parametrize("path", sorted(DRAWN, key=str), ids=lambda p: p.stem)
def test_glyphs_match_freetype(path):
    font = OutlineFont.load(path)
    pil = ImageFont.truetype(str(path), EM)
    size, origin = (int(1.6 * EM), int(1.4 * EM)), (int(0.2 * EM), int(1.2 * EM))
    for char in DRAWN[path]:
        ours = _ours(font, char, size, origin) > 127
        theirs = _freetype(path, char, size, origin) > 127
        iou = (ours & theirs).sum() / max(1, (ours | theirs).sum())
        assert iou >= MIN_IOU, (path.stem, char, round(float(iou), 3))
        assert abs(pil.getlength(char) - font.advance(char) * EM / font.units_per_em) <= ADVANCE_PX, char


def test_metrics_in_the_spec_come_from_the_glyph_boxes():
    """أعلى الأرقام في المواصفة أعلى حبرها في الخط، فارتفاع الرقم المرسوم `NUMBER_HEIGHT` في PDF وWord."""
    font = OutlineFont.load(g.NUMBER_FONT)
    top = max(font.glyph(c).box[3] for c in string.digits) / font.units_per_em
    assert g.font_metrics()["number"]["digit_top"] == pytest.approx(top, abs=1e-4)


# اسما محوري المستوى المركب بأشكال العرض التي يأخذها كل حرف في كلمته (نقاط يونيكود مكتوبة هنا لا مأخوذة من وحدة التشكيل)
HAQIQI = ["ﺣ", "ﻘ", "ﻴ", "ﻘ", "ﻲ"]  # ح أول، ق وسط، ي وسط، ق وسط، ي آخر
TAKHAYULI = ["ﺗ", "ﺨ", "ﻴ", "ﻠ", "ﻲ"]  # ت أول، خ وسط، ي وسط، ل وسط، ي آخر
AXIS_WORD_FORMS = HAQIQI + TAKHAYULI + ["ﺡ", "ﻝ"]  # + ح و ل معزولان (البسيطان في الخط)


@pytest.mark.parametrize("path", [BOLD, REGULAR], ids=["bold", "regular"])
def test_arabic_axis_word_forms_match_freetype(path):
    """أشكال حروف «حقيقي» و«تخيلي» في كلمتيهما، ومنها المركّبة في الخط، تطابق FreeType شكلًا وتقدّمًا."""
    font = OutlineFont.load(path)
    pil = ImageFont.truetype(str(path), EM)
    size, origin = (int(1.6 * EM), int(1.4 * EM)), (int(0.2 * EM), int(1.2 * EM))
    for char in AXIS_WORD_FORMS:
        ours = _ours(font, char, size, origin) > 127
        theirs = _freetype(path, char, size, origin) > 127
        assert theirs.any(), hex(ord(char))
        iou = (ours & theirs).sum() / max(1, (ours | theirs).sum())
        assert iou >= MIN_IOU, (path.stem, hex(ord(char)), round(float(iou), 3))
        assert abs(pil.getlength(char) - font.advance(char) * EM / font.units_per_em) <= ADVANCE_PX, char


def test_the_word_forms_include_composite_glyphs():
    """القارئ القديم كان يرفض «ق ي ت خ»: تأكيد أن في الأشكال المختبَرة مركّبًا فعلًا، فالاختبار أعلاه يقيس القراءة المركّبة."""
    font = OutlineFont.load(BOLD)
    composite = [c for c in AXIS_WORD_FORMS if font.is_composite(c)]
    assert composite, "لا حرف مركّب بين أشكال الكلمتين"
    assert {"ﻘ", "ﻴ", "ﺗ", "ﺨ"} & set(composite)


def test_a_composite_glyph_has_the_ink_box_of_its_components():
    """صندوق الحرف المركّب في ترويسته هو اتحاد صناديق مكوّناته بعد التحويل، فحبره داخله."""
    font = OutlineFont.load(BOLD)
    for char in AXIS_WORD_FORMS + ["é"]:
        glyph = font.glyph(char)
        xs = [x for c in glyph.contours for x, _ in c]
        ys = [y for c in glyph.contours for _, y in c]
        x0, y0, x1, y1 = glyph.box
        assert min(xs) >= x0 - 2 and max(xs) <= x1 + 2, hex(ord(char))
        assert min(ys) >= y0 - 2 and max(ys) <= y1 + 2, hex(ord(char))


@pytest.mark.parametrize("char", ["é", "ﻘ"], ids=["latin", "arabic"])
def test_composite_matches_freetype(char):
    font = OutlineFont.load(REGULAR)
    size, origin = (int(1.6 * EM), int(1.4 * EM)), (int(0.2 * EM), int(1.2 * EM))
    ours = _ours(font, char, size, origin) > 127
    theirs = _freetype(REGULAR, char, size, origin) > 127
    assert (ours & theirs).sum() / max(1, (ours | theirs).sum()) >= MIN_IOU


def test_a_character_without_a_glyph_is_refused():
    """المحرف الذي لا حرف له خطأ صريح لا حرف فارغ."""
    with pytest.raises(GlyphError):
        OutlineFont.load(g.CODE_FONT).glyph("\U0001f600")
