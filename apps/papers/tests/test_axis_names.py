"""اسما المحورين: القياس الواحد في `axis_names` والمواصفة المولَّدة للواجهة وفحص الأسماء."""

import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.papers.domain import arabic_shaping, axis_names, outline_font
from apps.papers.management.commands.write_axis_name_font import SPEC_FILE, spec_json, spec_path


def _forms() -> list[str]:
    shaped = [c for forms in arabic_shaping.FORMS.values() for c in forms if c]
    return shaped + [c for forms in arabic_shaping.LIGATURES.values() for c in forms]


def test_the_ascent_and_descent_bound_the_ink_of_every_arabic_form():
    font = outline_font.OutlineFont.load(axis_names.FONT)
    forms = _forms()
    top = max(font.glyph(c).box[3] for c in forms) / font.units_per_em
    bottom = -min(font.glyph(c).box[1] for c in forms) / font.units_per_em
    assert top <= axis_names.ASCENT < top + 0.05  # حدٌّ أعلى قريب لا فضفاض
    assert bottom <= axis_names.DESCENT < bottom + 0.05


def test_the_box_covers_every_shaped_letter_of_a_name():
    """عرض الصندوق من تقدّم الأشكال المشكَّلة: حبر كل حرف داخله، في أي موضع من الاسم."""
    font = outline_font.OutlineFont.load(axis_names.FONT)
    size = axis_names.NAME_SIZE[False]
    k = size / font.units_per_em
    for name in ("حقيقي", "تخيلي", "لا", "ضظغش"):
        width, height = axis_names.box_size(name, size)
        x = axis_names.PAD
        for char in arabic_shaping.visual(name):
            glyph = font.glyph(char)
            if glyph.contours:
                x0, y0, x1, y1 = glyph.box
                assert x + x0 * k >= axis_names.PAD - 1 and x + x1 * k <= width - axis_names.PAD + 1, (
                    name,
                    char,
                )
                assert y1 * k <= axis_names.ASCENT * size and -y0 * k <= axis_names.DESCENT * size
            x += glyph.advance * k
        assert x + axis_names.PAD == pytest.approx(width)
        assert height == pytest.approx((axis_names.ASCENT + axis_names.DESCENT) * size + 2 * axis_names.PAD)


def test_the_two_names_fit_the_compact_graph():
    assert axis_names.check(("حقيقي", "تخيلي")) == ("حقيقي", "تخيلي")
    assert axis_names.check(["  حقيقي ", "تخيلي"]) == ("حقيقي", "تخيلي")
    assert axis_names.advance_em("حقيقي") == pytest.approx(2.523)
    assert axis_names.advance_em("تخيلي") == pytest.approx(2.227)
    assert max(axis_names.advance_em(n) for n in ("حقيقي", "تخيلي")) <= axis_names.MAX_WIDTH_EM


@pytest.mark.parametrize(
    ("names", "reason"),
    [
        (("", "تخيلي"), "فارغ"),
        (("حقيقي", None), "فارغ"),
        (("حقيقي",), "اثنان"),
        ("حقيقي", "اثنان"),
        (("ا" * 13, "تخيلي"), "أطول"),
        (("حقيقيييييي", "تخيلي"), "أعرض"),
        (("حقيقي", "يً"), "لا يرسمه"),
    ],
)
def test_bad_names_are_refused_in_arabic(names, reason):
    with pytest.raises(ValueError, match=reason):
        axis_names.check(names)


def test_the_generated_font_spec_matches_the_module_and_the_checked_in_file():
    spec = json.loads(spec_json())
    assert spec == axis_names.font_spec()
    assert spec_path().read_text(encoding="utf-8") == spec_json()
    assert spec["forms"]["ل"] == list(arabic_shaping.FORMS["ل"])
    call_command("write_axis_name_font", "--check")  # لا يفشل
    assert SPEC_FILE.as_posix() == "frontend/src/data/axisNameFont.json"


def test_check_command_fails_on_a_stale_file(tmp_path, settings):
    settings.BASE_DIR = tmp_path
    (tmp_path / SPEC_FILE.parent).mkdir(parents=True)
    (tmp_path / SPEC_FILE).write_text("{}\n", encoding="utf-8")
    with pytest.raises(CommandError):
        call_command("write_axis_name_font", "--check")
