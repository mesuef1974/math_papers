"""تأشير الكفايات والقيم في ورقة التحضير من صف الدرس في الخطة الفصلية."""

from dataclasses import replace
from io import BytesIO

import pytest
from docx import Document
from docx.oxml.ns import qn

from apps.curriculum.models import PlanEntry
from apps.knowledge.domain.sources import COMPETENCIES, CORE_VALUES
from apps.planning import selectors
from apps.planning.prep_word import CHECKED, OPTION_ROWS, prep_docx

from .test_ministry_prep_template import _sheet

LABELS = {*COMPETENCIES.values(), *CORE_VALUES.values()}


def _options(data: bytes) -> dict[str, bool]:
    """كل خيار في القالب وهل هو مؤشَّر."""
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
                out[text] = symbol.get(qn("w:char")) == "F0FE"
            else:
                num = p.find(".//" + qn("w:numId")).get(qn("w:val"))
                out[text] = bullets[abstract[num]] == CHECKED
    return out


def test_nothing_is_ticked_without_data():
    options = _options(prep_docx(_sheet(1), "معلم"))
    assert set(options) == LABELS and not any(options.values())


def test_only_the_given_options_are_ticked():
    sheet = replace(_sheet(1), competencies=("numeracy", "problem_solving"), core_values=("respect",))
    ticked = {text for text, on in _options(prep_docx(sheet, "معلم")).items() if on}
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
