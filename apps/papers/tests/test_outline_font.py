"""قارئ حدود الحروف (`outline_font`) الذي ترسم به صورة ورقة التظليل في Word بخط الورقة المضمَّن: يطابق ما يرسمه
FreeType من الملف نفسه (عبر Pillow، تبعية تطوير لا تشغيل) شكلًا وتقدّمًا، لكل محرف يُرسم في الإطار."""

import string

import cv2
import numpy as np
import pytest

from apps.papers.domain import answer_grid as g
from apps.papers.domain.outline_font import GlyphError, OutlineFont

ImageFont = pytest.importorskip("PIL.ImageFont")
Image = pytest.importorskip("PIL.Image")
ImageDraw = pytest.importorskip("PIL.ImageDraw")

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


@pytest.mark.parametrize("char", ["é", "\U0001f600"], ids=["composite", "missing"])
def test_a_character_without_a_simple_glyph_is_refused(char):
    """الحرف المركّب (é) والمحرف الذي لا حرف له خطأ صريح لا حرف فارغ؛ ومحارف الإطار كلها بسيطة (أعلاه)."""
    with pytest.raises(GlyphError):
        OutlineFont.load(g.CODE_FONT).glyph(char)
