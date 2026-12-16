"""رسم السؤال في ورقة التحضير (ملفها وWord) وبنود إدخال النتائج، وفي ورقة الطالب العلاجية (المرحلة 5، 2 من 5).

القيم المثبتة قيست على main قبل إضافة حقول الرسوم: ما لا رسم له لا يتغير منه حرف.
"""

import hashlib
import json
import random
from collections import Counter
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
# تجزئات الحقول أُعيد قياسها بعد حقل `named_sheets` (فارغ فيها): بحذفه تعود تجزئاتها القديمة، ونص Word كما هو
# أُعيد قياس ما تغيّر سؤاله من تمرين كتاب إلى جدول أو دالة متعددة التعريف جملًا (`linear_math`، 2026-12-16)
PINNED = [
    (
        GRADE10_SLUG,
        "1.2",
        1,
        "bc2a750d371e808c67bd70b430bf87645b7a7385b97d9ab7f4e3c91102efb099",  # pragma: allowlist secret
        "c78d8abe55235a52b84c0456d388a6204b4d3d45990a4fb1ef471c374341c78e",  # pragma: allowlist secret
    ),
    (
        GRADE10_SLUG,
        "3.3",
        3,
        # أُعيد قياسهما بعد قرار المالك 2026-12-13 (الحزمة أ التربوية): غلق الحصة الأخيرة «خلاصة بجملة» بدوريها لا
        # «بطاقة الخروج» ودقائقه أربع، وقبله بعد قرار 2026-12-12 سطر الغلق وحده «تلخيص أفكار الدرس»
        "b2a68ae49174a47196507c901cfb2587c615bd034ae595c8a980c1cd854009c2",  # pragma: allowlist secret
        "bdfb78f57e091e536f9b80d46f2566c1475e515fb5f0840a91c2e8c7d8fb9eac",  # pragma: allowlist secret
    ),
    (
        G12,
        "1.1",
        1,
        "5b1c4b33a594923cc1d503bd5d1005091a1119b2fb3ebc89bd4f323270188197",  # pragma: allowlist secret
        "b6f0e852902bd9278bed143fa03b3e046c117256d3dc0ab6f40763a0b63632b5",  # pragma: allowlist secret
    ),
    (
        G12,
        "1.2",
        1,
        "7442c86b60baeeaef58f3c39735267c9cfb44cca3016aaf03f8f1bf2b8731f87",  # pragma: allowlist secret
        "c7a24c2c7c872ef68fbef4d8ed89a42d3fde07b88b9268cccbe201c69669bbea",  # pragma: allowlist secret
    ),
]


# حصص تغيّرت فعلًا بالرسم أولًا (البطاقتان أ وب، 2026-12-02): (المقرر، الدرس، الحصة، تجزئة الحقول، تجزئة نص Word،
# (رسوم التهيئة، رسوم الإغلاق، صور Word)) مقيسة بعد البطاقة ب
CHANGED_PINNED = [
    (
        GRADE10_SLUG,
        "1.1",
        1,
        "6686040cda7cd7fd2aadcbacd85f52584a198edeb58d2cda65ac84de42802b2b",  # pragma: allowlist secret
        "78eec9b6e7af5bf07371000dd3a5834dcbc79e913064758c338ea18052019ca0",  # pragma: allowlist secret
        ({"closing_graphs": 1}, 1),
    ),
    (
        G12,
        "2.1",
        4,
        # أُعيد قياسهما بعد قرار المالك 2026-12-13 كالعاشر 3.3: غلق الحصة الأخيرة «خلاصة بجملة»، وقبله سطر الغلق وحده
        "c4f045c8af3868fd31b1debb25e72109712ca1cef2e4891bbc3ffcf596832476",  # pragma: allowlist secret
        "13eb0cbf6862e6736acecdd7d361afe6d4b467cc70eea8d7284886542f4c183d",  # pragma: allowlist secret
        ({"warmup_graphs": 1}, 1),
    ),
    (
        G12,
        "3.1",
        1,
        # أُعيد قياسهما بعد قرارات البنك (البطاقة 20261206-7db218): «و» بين الفترتين ولا الفترات المغلقة مموّهًا
        "26b033cc556833d5f6b6fca10c149d6013467dab681226e06498352b8fa2854e",  # pragma: allowlist secret
        "7264a513261472be42c5a88b209fcc99c489a9f21b6dc539cc332da32c380c7b",  # pragma: allowlist secret
        ({"closing_graphs": 1, "check_assessment_graphs": 6}, 7),  # شكل بخيارات رسومية: 6 رسوم في خانة التحقق
    ),
]


def plane() -> dict:
    return Graph(Window(-4, 4, -4, 4)).add_curve(lambda v: v * v - 2, -3, 3).as_dict()


def number_line() -> dict:
    return NumberLine(-5, 5).add_interval(-2, 3, True, False).as_dict()


def rectangle() -> dict:
    return Rectangle(6, 4, "ABCD").label_side("A", "B", "6").as_dict()


def without_graphs(value, tally=None):
    """الورقة بلا حقول الرسوم. بلا `tally` يُتحقق أنها فارغة؛ ومعه يُجمع فيه عدد رسوم كل حقل في الورقة كلها."""
    if isinstance(value, dict):
        for key in GRAPH_KEYS:
            if key in value:
                if tally is None:
                    assert not value[key]
                else:
                    tally[key] += len(value[key])
        return {k: without_graphs(v, tally) for k, v in value.items() if k not in GRAPH_KEYS}
    if isinstance(value, list | tuple):
        return [without_graphs(v, tally) for v in value]
    return value


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.mark.parametrize(
    ("course", "lesson", "k", "fields", "word", "drawn"), [*((*row, None) for row in PINNED), *CHANGED_PINNED]
)
def test_sheet_without_graphs_is_unchanged(course, lesson, k, fields, word, drawn):
    """الثابتة بلا رسم أصلًا (`drawn` غائب)، والمتغيرة بالرسم أولًا: رسوم الورقة وصور Word مثبّتة معها."""
    sheet = selectors.period_sheet(course, lesson, k)
    graphs, pictures = drawn or ({}, 0)
    tally = Counter()
    data = without_graphs(asdict(sheet), tally)
    assert {key: n for key, n in tally.items() if n} == graphs
    assert sha(json.dumps(data, ensure_ascii=False, sort_keys=True)) == fields
    body = Document(BytesIO(prep_docx(sheet, "معلم"))).element.body
    lines = ("".join(t.text or "" for t in p.iter("{*}t")) for p in body.iter("{*}p"))
    assert sha("\n".join(lines)) == word
    assert len(list(body.iter(qn("wp:inline")))) == pictures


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
    assert plain
    # بطاقة الخروج برسم الآن حيث تصلح صيغة الرسم؛ يُحقن الرسم في أول بند بلا رسم (وإلا الأول) ويبقى غيره كما هو
    index = next(
        (i for i, item in enumerate(plain) if item["graph"] is None and not item["option_graphs"]), 0
    )
    first = plain[index]["seed"]

    def draw_first(prep):
        items = period_items(prep)
        if items.exit is None or items.exit_seed != first:
            return items
        return replace(items, exit=replace(items.exit, graph=plane()))

    monkeypatch.setattr(selectors, "period_items", draw_first)
    response = teacher_client.get(url)
    drawn = response.json()["items"]
    assert drawn[index]["graph"]["curves"]
    assert [i for n, i in enumerate(drawn) if n != index] == [i for n, i in enumerate(plain) if n != index]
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
