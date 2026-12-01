"""حرّاس تخطيط ملف التحضير في Word: مصدر واحد للورقة بلا رسوم (`test_ministry_prep_template`) وذات الرسوم (`test_prep_graphs`)."""

from docx.oxml.ns import qn

from apps.planning.prep_word import TEACH_ROW


def assert_no_full_height_blank(document) -> None:
    """الفقرات الفارغة بين الجداول وبعد آخرها صغيرة الارتفاع الثابت فلا تنتج صفحة فارغة في آخر الملف."""
    body = list(document.element.body)
    blanks = [c for c in body if c.tag == qn("w:p") and not "".join(c.itertext()).strip()]
    for blank in blanks:
        spacing = blank.find(qn("w:pPr")).find(qn("w:spacing"))
        assert spacing.get(qn("w:lineRule")) == "exact" and int(spacing.get(qn("w:line"))) <= 120
    assert [c.tag.split("}")[1] for c in body] == ["tbl", "p", "tbl", "p", "tbl", "p", "sectPr"]
    last = blanks[-1].find(qn("w:pPr")).find(qn("w:spacing"))
    assert int(last.get(qn("w:line"))) <= 20
    assert b'w:br w:type="page"' not in document.element.xml.encode()


def assert_objective_rows_stay_together(document, objectives: int) -> None:
    """صفّا كل هدف لا ينقسم أحدهما، وكل فقرة في صف التعليم (ومنها فقرات الصور) تلصق بصف التحقق بعده لا غير."""
    rows = document.tables[0].rows[TEACH_ROW : TEACH_ROW + 2 * objectives]
    assert len(rows) == 2 * objectives
    for index, row in enumerate(rows):
        assert row._tr.find(qn("w:trPr")).find(qn("w:cantSplit")) is not None
        keeps = [p.find(f"{qn('w:pPr')}/{qn('w:keepNext')}") is not None for p in row._tr.iter(qn("w:p"))]
        assert all(keeps) if index % 2 == 0 else not any(keeps)
