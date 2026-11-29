"""تأشير الكفايات والقيم في ورقة التحضير من صف الدرس في الخطة الفصلية."""

from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from docx.oxml.ns import qn

from apps.curriculum.models import PlanEntry
from apps.knowledge.domain.sources import COMPETENCIES, CORE_VALUES
from apps.planning import prep_word, selectors
from apps.planning.prep_word import CHECKED, EMPTY, OPTION_ROWS, prep_docx

from .test_ministry_prep_template import _sheet

LABELS = {*COMPETENCIES.values(), *CORE_VALUES.values()}


def _options(data: bytes) -> dict[str, str]:
    """كل خيار في القالب ورمز مربعه."""
    document = Document(BytesIO(data))
    numbering = document.part.numbering_part.element
    abstract = {
        n.get(qn("w:numId")): n.find(qn("w:abstractNumId")).get(qn("w:val"))
        for n in numbering.findall(qn("w:num"))
    }
    bullets = {
        a.get(qn("w:abstractNumId")): a.find(qn("w:lvl")).find(qn("w:lvlText")).get(qn("w:val"))
        for a in numbering.findall(qn("w:abstractNum"))
    }
    out = {}
    for row in document.tables[0].rows[OPTION_ROWS]:
        for p in row._tr.iter(qn("w:p")):
            text = " ".join("".join(t.text or "" for t in p.iter(qn("w:t"))).split())
            if text not in LABELS:
                continue
            symbol = p.find(".//" + qn("w:sym"))
            if symbol is not None:
                out[text] = chr(int(symbol.get(qn("w:char")), 16))
            else:
                num = p.find(".//" + qn("w:numId")).get(qn("w:val"))
                out[text] = bullets[abstract[num]]
    return out


def test_nothing_is_ticked_without_data():
    options = _options(prep_docx(_sheet(1), "معلم"))
    template = Path(prep_word.__file__).parent / "word" / "assets" / "ministry" / "prep.docx"
    assert set(options) == LABELS and options == _options(template.read_bytes())


def test_only_the_given_options_are_ticked():
    sheet = replace(_sheet(1), competencies=("numeracy", "problem_solving"), core_values=("respect",))
    options = _options(prep_docx(sheet, "معلم"))
    ticked = {text for text, mark in options.items() if mark == CHECKED}
    assert {mark for text, mark in options.items() if text not in ticked} == {EMPTY}
    assert ticked == {COMPETENCIES["numeracy"], COMPETENCIES["problem_solving"], CORE_VALUES["respect"]}


@pytest.mark.django_db
def test_period_sheet_takes_the_marks_of_its_lesson_row(loaded_courses):
    period = next(p for p in selectors.plan_periods("g10-s1") if p.kind == "lesson")
    item = next(i for i in selectors.lesson_preps("g10-s1") if i.period.number == period.number)
    lesson = item.prep.lesson
    rows = PlanEntry.objects.filter(week__plan__course__slug="g10-s1")
    rows.update(competencies=["linguistic"])
    rows.filter(week__number=period.week, lesson__code=lesson).update(
        competencies=["inquiry"], core_values=["heritage"]
    )
    sheet = selectors.period_sheet("g10-s1", lesson, item.prep.k)
    assert (sheet.competencies, sheet.core_values) == (("inquiry",), ("heritage",))
