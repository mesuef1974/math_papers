"""عمودا الكفايات والقيم: جداول اصطناعية بنصوص خيارات القالب."""

import json

import pytest

from apps.knowledge.domain.sources import TermPlanData
from tools.extraction import term_plan
from tools.extraction.term_plan import PageTable, TermPlanError, option_keys, parse

HEAD = ["القيم", "الكفايات الأساسية", "الزمن", "الدروس", "عدد الحصص"]
WEEK1, WEEK2 = "2026/8/30 - 3/9", "2026/9/6 - 10/9"
VALUES = "القيم الإسلامية\nالإيجابية والمثابرة"
SKILLS = "• التواصل و حل\nالمشكلات، التعاون والمشاركة"
KEYS = ["communication", "collaboration", "problem_solving"]


def test_cells_become_template_keys_even_when_the_font_drops_letters():
    assert option_keys(SKILLS, "competencies") == KEYS
    assert option_keys("التقصي والحث", "competencies") == ["inquiry"]  # الباء ساقطة
    assert option_keys("-", "core_values") == []
    assert option_keys("التواصل ومهارة أخرى", "competencies") is None
    assert option_keys("التواصل teamwork", "competencies") is None


def test_lesson_rows_carry_keys_and_merged_cells_repeat():
    table = PageTable(
        1,
        [
            HEAD,
            [VALUES, SKILLS, WEEK1, "الدرس 1.1", "3"],
            [None, None, None, "الدرس 1.2", "1"],
            ["نص لا يُقرأ", "", None, "مشروع تطبيقي", "1"],  # غير الدرس لا تُقرأ خليتاه
        ],
    )
    items = parse([table])["weeks"][0]["items"]
    assert items[0]["core_values"] == items[1]["core_values"] == ["islamic", "positivity"]
    assert items[1]["competencies"] == KEYS
    assert "competencies" not in items[2] and "core_values" not in items[2]


def test_continuation_without_header_finds_the_columns_by_content():
    first = PageTable(1, [HEAD, [VALUES, SKILLS, WEEK1, "الدرس 1.1", "5"]])
    second = PageTable(
        2,
        [
            ["الاحترام والتعاطف", "الكفاية العددية", WEEK2, "الدرس 1.2", "4"],
            ["", "", None, "دعم ومعالجة", "1"],
        ],
    )
    item = parse([first, second])["weeks"][1]["items"][0]
    assert (item["lesson"], item["competencies"], item["core_values"]) == ("1.2", ["numeracy"], ["respect"])


def test_unknown_option_is_an_error_with_page_and_row_and_no_cell_text():
    table = PageTable(3, [HEAD, ["", "كفاية مجهولة", WEEK1, "الدرس 1.1", "5"]])
    with pytest.raises(TermPlanError) as error:
        parse([table])
    assert "الصفحة 3، الصف 2" in str(error.value) and "مجهولة" not in str(error.value)


def test_old_plan_stays_valid_and_is_not_compared_on_the_new_columns():
    old = json.loads((term_plan.COURSES / "g10-s1" / "term_plan.json").read_text(encoding="utf-8"))
    for item in (item for week in old["weeks"] for item in week["items"]):
        item.pop("competencies", None)
        item.pop("core_values", None)
    unified = term_plan.validate(old, 1)
    assert unified["weeks"][0]["items"][0]["competencies"] == []
    marked = TermPlanData(**old).model_dump(mode="json")
    marked["weeks"][1]["items"][0]["competencies"] = ["numeracy"]
    assert term_plan.differences(marked, unified) == []
    assert term_plan.differences(unified, marked) == ["الأسبوع 2"]
    bad = TermPlanData(**old).model_dump(mode="json")
    bad["weeks"][0]["items"][0]["core_values"] = ["x"]
    with pytest.raises(ValueError):
        TermPlanData(**bad)


@pytest.mark.parametrize(
    ("cell", "name", "keys"),
    [
        ("اإلبداع\nوالتفكير الناقد\nحل املشكالت", "competencies", ["creative_critical", "problem_solving"]),
        ("حل املشك ت\nاإلبداع\nوالتفك ر الناقد", "competencies", ["creative_critical", "problem_solving"]),
        ("التقص ي والبحث\nالتعاون واملشاركة", "competencies", ["collaboration", "inquiry"]),
        ("االحترام\nوالتعاطف\nاملهارات الحياتية", "core_values", ["respect", "life_skills"]),
        ("اإليجابية واملثابرة\nالبيئة واالستدامة", "core_values", ["positivity", "environment"]),
    ],
)
def test_garbled_font_cells_match_their_options(cell, name, keys):
    assert option_keys(cell, name) == keys


def test_split_option_column_is_folded_into_its_primary():
    rows = [[None, "حل المشكلات"], ["التواصل", None]]
    term_plan._fold_split_columns(rows, {"competencies": 0}, {0})
    assert [row[0] for row in rows] == ["حل المشكلات", "التواصل"]


def test_header_split_over_two_rows_still_requires_its_option_columns():
    """ترويسة «عدد» فوق «الحصص» لا يعيّن صفها الأعمدة فتُقرأ من المحتوى، وعمود كفايات لا يطابق شيئًا خطأ لا صمت."""

    def table(skills):
        return PageTable(
            1,
            [
                ["القيم", "الكفايات", "عدد", "الدروس", "الزمن"],
                [None, "والمهارات", "الحصص", None, None],
                ["الإيجابية والمثابرة", skills, "4", "4-1 عنوان", WEEK1],
                [None, None, "1", "4-2 عنوان", None],
            ],
        )

    item, _ = parse([table("التفكير الناقد والإبداعي\nالاستقصاء والبحث")])["weeks"][0]["items"]
    assert (item["lesson"], item["competencies"]) == ("4.1", ["creative_critical", "inquiry"])
    with pytest.raises(TermPlanError, match="الصفحة 1"):
        parse([table("كفاية مجهولة")])
