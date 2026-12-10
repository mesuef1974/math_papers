"""المعادلة السطرية في Word لا تنكسر بين سطرين: التي يسعها سطر حاويها صندوق لا ينكسر (m:box بـ m:noBreak) فتنزل
كاملة إلى السطر التالي، والأعرض منه تبقى بلا صندوق فتنكسر داخله ولا تخرج عن الهامش. نظير الصندوق السطري في
MathText.vue على الشاشة. عرض الحاوي يذكره كل موضع يكتب معادلة (`room_cm` إلزامي في `rich` و`add_math`)."""

import io

import pytest
from docx import Document
from lxml import etree

from apps.papers.tests.test_docx import sample_payload
from apps.papers.word import ooxml
from apps.papers.word.builder import CONTENT_CM, build_docx, rich
from apps.papers.word.omml import MATH_PT, to_omml, width_cm

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
EQUATION = "g(x)=3(x+5)^2+7x-12"
WORD_MEASURED_CM = 4.37  # عرض EQUATION في Word (Cambria Math 11، مصيَّرة إلى PDF في 2026-12-01)
WIDE = "f(x)=" + "+".join(f"{k}x^{{{k}}}" for k in range(1, 30))
TWIPS_PER_CM = 1440 / 2.54


def boxed(math) -> bool:
    """المعادلة كلها صندوق واحد لا ينكسر."""
    children = list(math)
    return (
        len(children) == 1
        and children[0].tag == f"{M}box"
        and children[0].find(f"{M}boxPr/{M}noBreak").get(f"{M}val") == "1"
    )


def test_equation_that_fits_its_line_is_one_unbreakable_box():
    math = etree.fromstring(to_omml(EQUATION, room_cm=CONTENT_CM))
    assert boxed(math)
    inside = [etree.tostring(node) for node in math[0].find(f"{M}e")]
    assert inside == [etree.tostring(node) for node in etree.fromstring(to_omml(EQUATION))]


def test_equation_wider_than_its_line_stays_breakable():
    """الصندوق الأعرض من حاويه يخرج عن الهامش ويُقصّ في الخلية (مقيس في Word)، فلا صندوق لما لا يسعه السطر."""
    assert width_cm(to_omml(WIDE)) > CONTENT_CM
    assert not boxed(etree.fromstring(to_omml(WIDE, room_cm=CONTENT_CM)))
    # الحد عرض الحاوي نفسه: المعادلة الواحدة صندوق في سطر الصفحة وبلا صندوق في خلية أضيق منها
    assert boxed(etree.fromstring(to_omml(EQUATION, room_cm=6.0)))
    assert not boxed(etree.fromstring(to_omml(EQUATION, room_cm=4.0)))


def test_no_known_room_means_no_box():
    """كل موضع بلا عرض: المعادلة كما كانت (الشرائح تذكر عرض مربعها، `test_slide_math.py`)."""
    assert not boxed(etree.fromstring(to_omml(EQUATION)))
    assert not boxed(etree.fromstring(to_omml(EQUATION, room_cm=None)))


def test_width_estimate_overshoots_word_but_not_wildly():
    """التقدير زائد عمدًا: الخطأ المقبول معادلة تسع سطرها وتبقى قابلة للكسر، لا صندوق أعرض من حاويه."""
    assert WORD_MEASURED_CM < width_cm(to_omml(EQUATION)) < WORD_MEASURED_CM * 1.3
    # الكسر بعرض الأعرض من بسطه ومقامه، والأس أصغر من أساسه
    fraction = width_cm(to_omml(r"\dfrac{x^2+1}{x}"))
    assert width_cm(to_omml("x^2+1")) < fraction < width_cm(to_omml("x^2+1")) + width_cm(to_omml("x"))
    assert width_cm(to_omml("x^{2}")) < width_cm(to_omml("x2"))
    # وسم الخصائص لا عرض له، والصندوق بعرض ما فيه
    assert width_cm(to_omml(EQUATION, room_cm=CONTENT_CM)) == width_cm(to_omml(EQUATION))


def test_every_writer_of_math_states_its_room():
    """العرض إلزامي في المصدرين، فلا موضع جديد يكتب معادلة تنكسر بلا أن يُرى."""
    cell = ooxml.make_table(Document(), 1, [17.0]).cell(0, 0)
    with pytest.raises(TypeError):
        rich(cell, "$x$")
    with pytest.raises(TypeError):
        ooxml.add_math(ooxml.new_paragraph(cell), "x")


def room_of(math) -> float:
    """عرض حاوي المعادلة في الملف: خليتها إن كانت في جدول، وإلا سطر الصفحة."""
    cell = next(math.iterancestors(f"{W}tc"), None)
    if cell is None:
        return CONTENT_CM
    return int(cell.find(f"{W}tcPr/{W}tcW").get(f"{W}w")) / TWIPS_PER_CM


@pytest.mark.parametrize("kind", ["exam", "worksheet"])
def test_built_paper_boxes_what_fits_and_nothing_overflows(client, kind):
    doc = Document(io.BytesIO(build_docx(sample_payload(client, kind, show_key=True))))
    assert doc.styles["Normal"].font.size.pt == MATH_PT  # حجم المعادلات الذي يُقدَّر به العرض
    maths = list(doc.element.body.iter(f"{M}oMath"))
    assert len(maths) > 20
    for math in maths:
        width, room = width_cm(etree.tostring(math)), room_of(math)
        if boxed(math):
            assert width <= room, (width, room, "".join(math.itertext()))
        elif next(math.iterancestors(f"{W}tc"), None) is None:
            # نص السؤال في سطر الصفحة: ما يسعه السطر صندوق دائمًا
            assert width > CONTENT_CM, (width, "".join(math.itertext()))
    assert sum(boxed(math) for math in maths) >= 0.9 * len(maths)
