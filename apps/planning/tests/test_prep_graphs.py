"""رسم السؤال في ورقة التحضير (ملفها وWord) وبنود إدخال النتائج، وفي ورقة الطالب العلاجية (المرحلة 5، 2 من 5).

القيم المثبتة قيست على main قبل إضافة حقول الرسوم: ما لا رسم له لا يتغير منه حرف.
"""

import hashlib
import json
import random
from dataclasses import asdict, replace
from io import BytesIO

import pytest
from django.test import Client
from docx import Document
from docx.oxml.ns import qn

from apps.curriculum.courses import GRADE10_SLUG
from apps.papers import services as papers
from apps.papers.domain.generators import REGISTRY
from apps.papers.domain.graphs import Graph, NumberLine, Rectangle, Window
from apps.papers.domain.remedial import RemedialPart, RemedialRecipe
from apps.papers.selectors import print_profile
from apps.papers.word.builder import build_docx
from apps.planning import selectors
from apps.planning.domain import prep_sheet as sheet_domain
from apps.planning.domain.check_items import period_items, split_check_questions
from apps.planning.prep_word import prep_docx
from apps.planning.tests.prep_layout import assert_no_full_height_blank, assert_objective_rows_stay_together

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

G12 = "g12-sci-s1"
GRAPH_KEYS = ("warmup_graphs", "closing_graphs", "teach_assessment_graphs", "check_assessment_graphs")
# (المقرر، الدرس، الحصة، تجزئة حقول الورقة، تجزئة نص ملف Word)
PINNED = [
    (
        GRADE10_SLUG,
        "1.2",
        1,
        "95a4d27a65dc35b24526d3648421d14a686e876d3153f6a85ac1cd3682a38115",  # pragma: allowlist secret
        "c78d8abe55235a52b84c0456d388a6204b4d3d45990a4fb1ef471c374341c78e",  # pragma: allowlist secret
    ),
    (
        GRADE10_SLUG,
        "3.3",
        3,
        "baff9911500943c9aac4bcc64dacdb16faef5934971935c68446d47ca79b8e59",  # pragma: allowlist secret
        "a22d127f198ea0228463f33dde1da5c1a1619b0740fe9a74b5c1e150f72cd5ab",  # pragma: allowlist secret
    ),
    (
        G12,
        "1.1",
        1,
        "d042a9a9534fcebc1f780c584fc5933fc260a396df345c8fb7f0bcbad976a87a",  # pragma: allowlist secret
        "f31a295306df7ab6720a4f7096aee00382f19177722c81d35feea13a55b2f0e9",  # pragma: allowlist secret
    ),
    (
        G12,
        "1.2",
        1,
        "aa2ae9ade7742ceb4e2fa000ed45544f6e91134a5ff0c396a01567a066790d15",  # pragma: allowlist secret
        "c7a24c2c7c872ef68fbef4d8ed89a42d3fde07b88b9268cccbe201c69669bbea",  # pragma: allowlist secret
    ),
]


def plane() -> dict:
    return Graph(Window(-4, 4, -4, 4)).add_curve(lambda v: v * v - 2, -3, 3).as_dict()


def number_line() -> dict:
    return NumberLine(-5, 5).add_interval(-2, 3, True, False).as_dict()


def rectangle() -> dict:
    return Rectangle(6, 4, "ABCD").label_side("A", "B", "6").as_dict()


def without_graphs(value):
    """الورقة بلا حقول الرسوم، بعد التحقق من أنها فارغة."""
    if isinstance(value, dict):
        assert all(not value[key] for key in GRAPH_KEYS if key in value)
        return {k: without_graphs(v) for k, v in value.items() if k not in GRAPH_KEYS}
    if isinstance(value, list | tuple):
        return [without_graphs(v) for v in value]
    return value


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.mark.parametrize(("course", "lesson", "k", "fields", "word"), PINNED)
def test_sheet_without_graphs_is_unchanged(course, lesson, k, fields, word):
    sheet = selectors.period_sheet(course, lesson, k)
    assert sheet.warmup_graphs == sheet.closing_graphs == ()
    data = without_graphs(asdict(sheet))
    assert sha(json.dumps(data, ensure_ascii=False, sort_keys=True)) == fields
    body = Document(BytesIO(prep_docx(sheet, "معلم"))).element.body
    lines = ("".join(t.text or "" for t in p.iter("{*}t")) for p in body.iter("{*}p"))
    assert sha("\n".join(lines)) == word
    assert not list(body.iter(qn("wp:inline")))


def with_graphs(prep):
    """بنود الحصة وقد حُقن فيها رسم: خط أعداد للتهيئة، ومستوى للتقييم البنائي، ومستطيل لبطاقة الخروج."""
    items = period_items(prep)
    warmup = (replace(items.warmup[0], graph=number_line()), *items.warmup[1:])
    formative = {n: replace(item, graph=plane()) for n, item in items.formative.items()}
    ticket = items.exit and replace(items.exit, graph=rectangle())
    return replace(items, warmup=warmup, formative=formative, exit=ticket)


def drawable_period():
    """أول حصة في العاشر لها بند تهيئة وبند تقييم بنائي وبند خروج، غير الأخيرة (غلقها بطاقة خروج)."""
    for row in selectors.lesson_preps(GRADE10_SLUG):
        items = period_items(row.prep)
        asked, _ = split_check_questions(row.prep, items)
        if not row.prep.is_last and items.warmup and items.exit and asked:
            return row.prep
    raise AssertionError("لا حصة ببنودها الثلاثة")


def test_prep_docx_puts_one_picture_per_graph_inside_its_question_cell(monkeypatch):
    prep = drawable_period()
    plain = selectors.period_sheet(GRADE10_SLUG, prep.lesson, prep.k)
    monkeypatch.setattr(sheet_domain, "period_items", with_graphs)
    sheet = selectors.period_sheet(GRADE10_SLUG, prep.lesson, prep.k)
    # النصوص كما هي؛ الرسوم حقول بجوارها
    assert (sheet.warmup, sheet.closing) == (plain.warmup, plain.closing)
    assert [r.check_assessment for r in sheet.objectives] == [r.check_assessment for r in plain.objectives]
    assert sheet.warmup_graphs == (number_line(),)
    assert sheet.closing_graphs == (rectangle(),)
    checks = [r.check_assessment_graphs for r in sheet.objectives]
    assert (plane(),) in checks

    document = Document(BytesIO(prep_docx(sheet, "معلم")))
    # فقرات الصور لا تفصل صفّي الهدف ولا تعيد فاصلًا فارغًا بالارتفاع الكامل
    assert_no_full_height_blank(document)
    assert_objective_rows_stay_together(document, len(sheet.objectives))
    body = document.element.body
    expected = [("خط أعداد", "السؤال 1"), *(("مستوى إحداثي", "تقييم بنائي") for c in checks if c)]
    expected.append(("شكل هندسي", "بطاقة خروج"))
    pictures = list(body.iter(qn("wp:inline")))
    assert len(pictures) == len(expected)
    for picture, (alt, question) in zip(pictures, expected, strict=True):
        assert picture.find(qn("wp:docPr")).get("descr") == alt
        cell = next(a for a in picture.iterancestors() if a.tag == qn("w:tc"))
        assert question in "".join(t.text or "" for t in cell.iter(qn("w:t")))
        room_emu = (int(cell.tcPr.find(qn("w:tcW")).get(qn("w:w"))) - 216) * 635
        assert 0 < int(picture.find(qn("wp:extent")).get("cx")) <= room_emu
        paragraph = next(a for a in picture.iterancestors() if a.tag == qn("w:p"))
        assert paragraph.find(f"{qn('w:pPr')}/{qn('w:jc')}").get(qn("w:val")) == "center"
    ids = [p.get("id") for p in body.iter(qn("wp:docPr"))]
    assert len(ids) == len(set(ids))


def test_prep_api_returns_the_sheet_graphs(monkeypatch, teacher_client):
    prep = drawable_period()
    monkeypatch.setattr(sheet_domain, "period_items", with_graphs)
    response = teacher_client.get(f"/api/v1/preps/{GRADE10_SLUG}/{prep.lesson}/{prep.k}")
    assert response.status_code == 200, response.content
    data = response.json()
    assert [g["kind"] for g in data["warmup_graphs"]] == ["number_line"]
    assert [g["kind"] for g in data["closing_graphs"]] == ["triangle"]
    assert any(row["check_assessment_graphs"] for row in data["objectives"])
    assert all(row["teach_assessment_graphs"] == [] for row in data["objectives"])


def test_entry_items_carry_the_question_graph_only(monkeypatch, teacher_client):
    url = f"/api/v1/results/{GRADE10_SLUG}/{drawable_period().lesson}/items"
    plain = teacher_client.get(url).json()["items"]
    assert plain and all(item["graph"] is None for item in plain)

    first = plain[0]["seed"]

    def draw_first(prep):
        items = period_items(prep)
        if items.exit is None or items.exit_seed != first:
            return items
        return replace(items, exit=replace(items.exit, graph=plane()))

    monkeypatch.setattr(selectors, "period_items", draw_first)
    response = teacher_client.get(url)
    drawn = response.json()["items"]
    assert drawn[0]["graph"]["curves"] and all(item["graph"] is None for item in drawn[1:])
    body = response.content.decode()
    assert "answer_graph" not in body and "correct" not in body and "misconception" not in body
    assert Client().get(url).status_code == 401  # 403 لغير المعلم في `test_result_entry`


def test_remedial_student_sheet_shows_the_part_graph(django_user_model):
    problem = next(
        p
        for (course, _), fns in REGISTRY.items()
        if course == GRADE10_SLUG
        for fn in fns
        if (p := fn(random.Random(1))).graph is not None and p.lesson == "1.1"  # noqa: S311
    )
    part = RemedialPart(lesson="1.1", example=1, misses=1, error_kinds=(), problem=problem)
    paper = papers.remedial_paper(RemedialRecipe(course=GRADE10_SLUG, seed=3, parts=(part,)), "1.1")
    assert paper["questions"][0]["parts"][0]["graph"] == problem.graph

    # ملف Word للورقة: صورة الرسم في متن المستند (الشعار في التذييل خارج المتن)
    payload = {"papers": [paper], "profile": print_profile(django_user_model.objects.create(username="t"))}

    def body_drawings(sheet: dict) -> int:
        data = build_docx({**payload, "papers": [sheet]})
        return len(Document(BytesIO(data)).element.body.findall(f".//{qn('w:drawing')}"))

    bare = json.loads(json.dumps(paper))
    bare["questions"][0]["parts"][0]["graph"] = None
    assert body_drawings(paper) == body_drawings(bare) + 1
