"""حرّاس عيوب ورقة التحضير (20261129-a2c40e): تمرين الخروج المحجوز، ووسائل الورقة، وتنسيق القالب."""

import re
import zipfile
from io import BytesIO

import pytest
from docx import Document

from apps.curriculum.courses import GRADE10_SLUG
from apps.planning import selectors
from apps.planning.domain import check_items
from apps.planning.domain.check_items import PeriodItems, book_exercise
from apps.planning.prep_word import AID_ROWS, AIDS, CHECKED, TEACH_ROW, TEMPLATE, prep_docx


def _document_xml() -> str:
    return zipfile.ZipFile(BytesIO(TEMPLATE)).read("word/document.xml").decode()


def test_template_token_runs_are_right_to_left_and_stage_text_is_not_justified():
    paragraphs = re.findall(r"<w:p[ >](?:(?!</w:p>).)*</w:p>", _document_xml(), re.S)
    for token in ("{day_date}", "{support_sources}", "{outcomes}"):
        assert all("<w:rtl/>" in p.split("</w:pPr>")[-1] for p in paragraphs if token in p), token
    for token in ("{warmup}", "{closing}"):
        assert not any("lowKashida" in p for p in paragraphs if token in p), token


def test_template_tables_flow_with_the_page_and_do_not_float():
    """الجدول العائم لا يحترم التذييل ولا يتبع ما قبله، فيتراكب مع التذييل أو مع الجدول التالي."""
    assert "tblpPr" not in _document_xml()


@pytest.mark.django_db
def test_exit_card_exercise_is_not_solved_in_class(loaded_courses, monkeypatch):
    """الحجز لمقرر بلا صيغ: كل حصص المقررين صار لخروجها سؤال مولَّد، فتُجرَّب القاعدة بحصصهما بلا بنود."""
    monkeypatch.setattr(check_items, "period_items", lambda prep: PeriodItems(formative={}, exit=None))
    checked = 0
    for course in (GRADE10_SLUG, "g12-sci-s1"):
        for item in selectors.lesson_preps(course):
            prep = check_items.reserve_exit(item.prep)
            if prep.exit_ticket is None:
                continue
            n = prep.exit_ticket.example
            work = next(c for c in prep.classwork if c.example == n)
            number = book_exercise(prep, n, exit=True)
            if number in work.exercises:  # لا حجز ممكن إلا بتمرين صفي وحيد
                assert len(work.exercises) == 1, (course, prep.lesson, prep.k)
                continue
            checked += 1
            assert number != book_exercise(prep, n), (course, prep.lesson, prep.k)
    assert checked


@pytest.mark.django_db
def test_aids_named_by_the_sheet_are_ticked(loaded_courses, django_user_model):
    user = django_user_model.objects.create_user(username="t", password="x" * 12)
    sheet = selectors.teacher_sheet(GRADE10_SLUG, "1.1", 1, user).sheet
    row = Document(BytesIO(prep_docx(sheet, teacher=""))).tables[0].rows[AID_ROWS][0]._tr
    numbering = Document(BytesIO(prep_docx(sheet, teacher=""))).part.numbering_part.element
    ticked = set()
    for paragraph in row.iter("{*}p"):
        text = " ".join("".join(t.text or "" for t in paragraph.iter("{*}t")).split())
        symbols = [s.get(next(k for k in s.keys() if k.endswith("}char"))) for s in paragraph.iter("{*}sym")]
        nums = [v for e in paragraph.iter("{*}numId") for v in e.values()]
        marks = {f"{ord(CHECKED):04X}" in symbols}
        for num in nums:
            abstract = numbering.xpath(f"w:num[@w:numId='{num}']/w:abstractNumId/@w:val")[0]
            level = numbering.xpath(f"w:abstractNum[@w:abstractNumId='{abstract}']/w:lvl[1]/w:lvlText/@w:val")
            marks.add(level == [CHECKED])
        if True in marks:
            ticked.add(text)
    assert ticked >= set(AIDS.values())
    document = Document(BytesIO(prep_docx(sheet, teacher="")))
    for first in (document.tables[0].rows[TEACH_ROW - 1], document.tables[1].rows[0]):
        assert next(first._tr.iter("{*}p")).findall("{*}pPr/{*}pageBreakBefore")
