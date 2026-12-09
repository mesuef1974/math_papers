"""تشكيل العربي (`arabic_shaping`): كل حرف في مواضعه الأربعة ولام ألف وحرف لا يصل وترتيب العرض.

المرجع جدول نقاط يونيكود مكتوب هنا (أشكال العرض U+FE70 إلى U+FEFF) لا مأخوذ من الوحدة، ويُتحقق منه ثانيةً من بيانات
يونيكود نفسها (`unicodedata`): تفكيك كل شكل إلى حرفه ونوعه.
"""

import unicodedata

import pytest

from apps.papers.domain import arabic_shaping as sh

# الحرف: (معزول، أخير، أول، أوسط) وNone حيث لا يتصل الحرف بما بعده
REFERENCE = {
    0x0621: (0xFE80, None, None, None),
    0x0622: (0xFE81, 0xFE82, None, None),
    0x0623: (0xFE83, 0xFE84, None, None),
    0x0624: (0xFE85, 0xFE86, None, None),
    0x0625: (0xFE87, 0xFE88, None, None),
    0x0626: (0xFE89, 0xFE8A, 0xFE8B, 0xFE8C),
    0x0627: (0xFE8D, 0xFE8E, None, None),
    0x0628: (0xFE8F, 0xFE90, 0xFE91, 0xFE92),
    0x0629: (0xFE93, 0xFE94, None, None),
    0x062A: (0xFE95, 0xFE96, 0xFE97, 0xFE98),
    0x062B: (0xFE99, 0xFE9A, 0xFE9B, 0xFE9C),
    0x062C: (0xFE9D, 0xFE9E, 0xFE9F, 0xFEA0),
    0x062D: (0xFEA1, 0xFEA2, 0xFEA3, 0xFEA4),
    0x062E: (0xFEA5, 0xFEA6, 0xFEA7, 0xFEA8),
    0x062F: (0xFEA9, 0xFEAA, None, None),
    0x0630: (0xFEAB, 0xFEAC, None, None),
    0x0631: (0xFEAD, 0xFEAE, None, None),
    0x0632: (0xFEAF, 0xFEB0, None, None),
    0x0633: (0xFEB1, 0xFEB2, 0xFEB3, 0xFEB4),
    0x0634: (0xFEB5, 0xFEB6, 0xFEB7, 0xFEB8),
    0x0635: (0xFEB9, 0xFEBA, 0xFEBB, 0xFEBC),
    0x0636: (0xFEBD, 0xFEBE, 0xFEBF, 0xFEC0),
    0x0637: (0xFEC1, 0xFEC2, 0xFEC3, 0xFEC4),
    0x0638: (0xFEC5, 0xFEC6, 0xFEC7, 0xFEC8),
    0x0639: (0xFEC9, 0xFECA, 0xFECB, 0xFECC),
    0x063A: (0xFECD, 0xFECE, 0xFECF, 0xFED0),
    0x0641: (0xFED1, 0xFED2, 0xFED3, 0xFED4),
    0x0642: (0xFED5, 0xFED6, 0xFED7, 0xFED8),
    0x0643: (0xFED9, 0xFEDA, 0xFEDB, 0xFEDC),
    0x0644: (0xFEDD, 0xFEDE, 0xFEDF, 0xFEE0),
    0x0645: (0xFEE1, 0xFEE2, 0xFEE3, 0xFEE4),
    0x0646: (0xFEE5, 0xFEE6, 0xFEE7, 0xFEE8),
    0x0647: (0xFEE9, 0xFEEA, 0xFEEB, 0xFEEC),
    0x0648: (0xFEED, 0xFEEE, None, None),
    0x0649: (0xFEEF, 0xFEF0, None, None),
    0x064A: (0xFEF1, 0xFEF2, 0xFEF3, 0xFEF4),
}
# لام ألف: الألف -> (معزولة، أخيرة)
LAM_ALEF = {
    0x0622: (0xFEF5, 0xFEF6),
    0x0623: (0xFEF7, 0xFEF8),
    0x0625: (0xFEF9, 0xFEFA),
    0x0627: (0xFEFB, 0xFEFC),
}
BA = chr(0x0628)  # حرف يصل من الجهتين، حاملٌ لاختبار المواضع
LETTERS = sorted(REFERENCE)
DUAL = [c for c in LETTERS if REFERENCE[c][2] is not None]
NON_JOINING_NEXT = [c for c in LETTERS if REFERENCE[c][2] is None]


def chars(*points: int) -> str:
    return "".join(map(chr, points))


def test_the_reference_is_the_unicode_data():
    """الجدول المكتوب هنا يطابق تفكيك يونيكود: كل شكل يفكَّك إلى حرفه بنوعه."""
    kinds = ("<isolated>", "<final>", "<initial>", "<medial>")
    for letter, forms in REFERENCE.items():
        for kind, point in zip(kinds, forms, strict=True):
            if point is not None:
                assert unicodedata.decomposition(chr(point)) == f"{kind} {letter:04X}", hex(point)
    for alef, (isolated, final) in LAM_ALEF.items():
        assert unicodedata.decomposition(chr(isolated)) == f"<isolated> 0644 {alef:04X}"
        assert unicodedata.decomposition(chr(final)) == f"<final> 0644 {alef:04X}"


@pytest.mark.parametrize("letter", LETTERS, ids=lambda c: f"{c:04X}")
def test_every_letter_in_its_four_positions(letter):
    isolated, final, initial, medial = REFERENCE[letter]
    ch = chr(letter)
    assert sh.shape(ch) == chars(isolated)
    # أخير: بعد حرف يصل (الباء)
    carrier = 0xFE91 if final else 0xFE8F  # الباء لا تصل بما لا شكل أخير له (الهمزة)
    assert sh.shape(BA + ch) == chars(carrier, final or isolated)
    # أول: قبل حرف يصل وبعد فراغ، فالسابق لا يصله
    assert sh.shape(" " + ch + BA) == " " + chars(initial or isolated, 0xFE90 if initial else 0xFE8F)
    # أوسط: بين حرفين يصلان
    medial_expected = chars(carrier, medial, 0xFE90) if medial else chars(carrier, final or isolated, 0xFE8F)
    assert sh.shape(BA + ch + BA) == medial_expected


def test_a_letter_that_does_not_join_forward_breaks_the_chain():
    """الألف والدال والذال والراء والزاي والواو والتاء المربوطة لا تصل بما بعدها: التالي يبدأ شكلًا أول."""
    for letter in NON_JOINING_NEXT:
        word = BA + chr(letter) + BA + BA
        expected = sh.shape(BA + chr(letter)) + sh.shape(BA + BA)
        assert sh.shape(word) == expected, hex(letter)
    # دَرَسَ-نمط: د ر س بلا وصل بين الدال والراء، ثم الراء والسين
    assert sh.shape(chars(0x062F, 0x0631, 0x0633)) == chars(0xFEA9, 0xFEAD, 0xFEB1)


def test_hamza_never_joins():
    assert sh.shape(BA + chr(0x0621) + BA) == chars(0xFE8F, 0xFE80, 0xFE8F)


@pytest.mark.parametrize("alef", LAM_ALEF, ids=lambda c: f"{c:04X}")
def test_lam_alef_is_a_single_ligature(alef):
    isolated, final = LAM_ALEF[alef]
    assert sh.shape(chars(0x0644, alef)) == chars(isolated)
    assert sh.shape(BA + chars(0x0644, alef)) == chars(0xFE91, final)
    # ما بعد الربط يبدأ شكلًا جديدًا
    assert sh.shape(chars(0x0644, alef) + BA) == chars(isolated, 0xFE8F)


def test_lam_before_a_non_alef_is_a_plain_lam():
    assert sh.shape(chars(0x0644, 0x0628)) == chars(0xFEDF, 0xFE90)
    assert sh.shape(chars(0x0644, 0x0644, 0x0647)) == chars(0xFEDF, 0xFEE0, 0xFEEA)  # للّه بلا شدّة: ل ل ه


WORDS = {
    "حقيقي": chars(0xFEA3, 0xFED8, 0xFEF4, 0xFED8, 0xFEF2),
    "تخيلي": chars(0xFE97, 0xFEA8, 0xFEF4, 0xFEE0, 0xFEF2),
}


def test_the_two_axis_names_take_their_forms():
    assert sh.shape("حقيقي") == WORDS["حقيقي"]
    assert sh.shape("تخيلي") == WORDS["تخيلي"]


def test_word_with_lam_alef_inside():
    # «الأول»: ا (معزولة لأنها لا تصل بما بعدها) ثم لأ ربطًا (أول) ثم و (لا تصل) ثم ل (معزولة)
    assert sh.shape("الأول") == chars(0xFE8D, 0xFEF7, 0xFEED, 0xFEDD)


def test_visual_order_reverses_arabic_and_keeps_numbers():
    assert sh.visual("حقيقي") == WORDS["حقيقي"][::-1]
    assert sh.visual("x") == "x"
    assert sh.visual("12") == "12"
    # عربي ثم رقم: الرقم يقع يسار الكلمة ويبقى 12 لا 21
    assert sh.visual("ص 12") == "12 " + chars(0xFEB9)
    # لاتيني بين عربيين: ترتيبه داخله
    assert sh.visual("ب xy ب") == chars(0xFE8F) + " xy " + chars(0xFE8F)
    # نقطة بين رقمين تبقى في مقطعهما
    assert sh.visual("ص 1.5") == "1.5 " + chars(0xFEB9)


def test_visual_mirrors_brackets_in_arabic_runs():
    assert sh.visual("(ب)") == "(" + chars(0xFE8F) + ")"
