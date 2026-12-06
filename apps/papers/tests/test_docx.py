"""تصدير Word: المعادلات OMML، رسم PNG، بنية الملف (اتجاه، خطوط، جداول)، ومسار الـAPI."""

import io
import json
import re
import struct
import zipfile

import pytest
from django.core.cache import cache
from docx import Document
from lxml import etree

from apps.core.models import AuditLog
from apps.papers.word import ooxml
from apps.papers.word.builder import (
    BOOK_NOTE,
    COPYRIGHT_NAME,
    COPYRIGHT_PHONE,
    FORECAST_NOTE,
    LOGO,
    PATTERN_BAND,
    build_docx,
    cover_notes,
    header_of,
    isolate_number_ranges,
    marks_label,
    split_math,
    work_lines,
)
from apps.papers.word.graph_png import render_graph
from apps.papers.word.omml import FUNCTIONS, split_array, to_omml

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


def parse(latex: str):
    return etree.fromstring(to_omml(latex))


def test_limit_fraction_and_scripts_become_native_omml():
    root = parse(r"\lim\limits_{x\to 1} \dfrac{x^{2}-1}{x-1}")
    assert root.find(f".//{M}limLow") is not None
    assert root.find(f".//{M}f") is not None
    assert root.find(f".//{M}sSup") is not None
    assert "→" in "".join(root.itertext())


STRUCTURAL = {"begin", "end", "hline", "left", "lim", "frac", "dfrac", "sqrt", "mathbb", "n"}


def test_every_command_in_the_generators_converts_to_a_symbol_not_its_name():
    """أمر LaTeX لا يعرفه المحوّل يُكتب باسمه نصًّا (\\angle كانت «angle»، و\\int «int»)؛ كل أمر في المولّدات له رمز:
    الأوامر من نصوص الشيفرة ومن مخرجات كل صيغة (السلاسل الخام وطابعة sympy لا تظهر في النصوص المزدوجة الشرطة)."""
    import random
    from pathlib import Path

    from apps.papers.domain.generators import REGISTRY

    domain = Path(__file__).resolve().parents[1] / "domain"
    names = set()
    for source in domain.glob("*.py"):
        names |= set(re.findall(r"\\\\([A-Za-z]+)", source.read_text(encoding="utf-8")))
    for fns in REGISTRY.values():
        for fn in fns:
            for seed in range(3):
                problem = fn(random.Random(seed))  # noqa: S311 — عينات ثابتة
                for text in (problem.stem, problem.answer, *problem.wrong, *problem.steps):
                    names |= set(re.findall(r"\\([A-Za-z]+)", text))
    assert {"angle", "int"} <= names
    for name in sorted(names - STRUCTURAL - FUNCTIONS):  # الدالة تُكتب باسمها قائمًا عمدًا (sin، ln)
        text = "".join(parse(f"\\{name} A").itertext())
        assert name not in text, name
    assert "∠" in "".join(parse(r"\angle K").itertext())


def test_cases_and_delimiters_and_roots():
    cases = parse(r"f(x)=\begin{cases} 2x+1 & x<3 \\ 5 & x\ge 3 \end{cases}")
    assert len(cases.findall(f".//{M}mr")) == 2
    assert cases.find(f".//{M}d") is not None
    assert "≥" in "".join(cases.itertext())
    group = parse(r"\left(t - 4\right) \sqrt{x}")
    assert group.find(f".//{M}d") is not None and group.find(f".//{M}rad") is not None


def test_every_generated_formula_converts_to_well_formed_xml(client):
    for seed in (3, 11):
        slug = client.get("/api/v1/blueprints").json()[0]["slug"]
        paper = client.get("/api/v1/papers/exam", {"blueprint": slug, "seed": seed}).json()
        for question in paper["questions"]:
            for part in question["parts"]:
                for text in [part["stem"], part["answer"], *part["steps"], *part["options"]]:
                    for is_math, _, value in split_math(text):
                        if is_math and not split_array(value):
                            etree.fromstring(to_omml(value))


def test_value_table_is_split_out_of_the_formula():
    found = split_array(r"\begin{array}{c|cc} x & 1 & 2 \\ \hline f(x) & 3 & 4 \end{array}")
    assert found is not None
    _, table, _ = found
    assert table.rows == [["x", "1", "2"], ["f(x)", "3", "4"]]
    assert table.rules_above == [False, True]


def test_split_math_handles_literal_dollar_and_unclosed():
    assert split_math(r"سعر \$5 و $x$") == [(False, False, "سعر $5 و "), (True, False, "x")]
    assert split_math("نص $غير مغلق") == [(False, False, "نص $غير مغلق")]


def test_marks_label_arabic_plurals():
    assert [marks_label(n) for n in (1, 2, 5, 12)] == ["درجة واحدة", "درجتان", "5 درجات", "12 درجة"]


def test_graph_png_is_valid_png_with_expected_aspect():
    graph = {
        "window": [-4, 4, -3, 3],
        "label": "f",
        "curves": [[[-3, 2], [0, 0], [3, 2]]],
        "dots": [[0, 0, True]],
        "asymptotes": [],
        "lines": [],
    }
    png, width, height = render_graph(graph)
    assert png.startswith(b"\x89PNG") and width == 8 * 26 + 44 and height == 6 * 26 + 44


PROFILE = {
    "school": "مدرسة",
    "teacher_name": "معلم",
    "subject": "الرياضيات",
    "grade": "الصف 12: المسار العلمي",
    "exam_minutes": 150,
    "exam_instructions": "",
    "worksheet_instructions": "حل المسائل",
}


def sample_payload(client, kind="exam", **options):
    if kind == "exam":
        slug = client.get("/api/v1/blueprints").json()[0]["slug"]
        paper = client.get("/api/v1/papers/exam", {"blueprint": slug, "seed": 11}).json()
    else:
        paper = client.get("/api/v1/papers/worksheet", {"lesson": "3.1", "count": 4, "seed": 5}).json()
    return {"papers": [paper], "profile": PROFILE, "date": "11/11/2026", "section": "12/3", **options}


def test_exam_docx_structure(client):
    data = build_docx({**sample_payload(client, show_key=True, bubble=True)})
    assert zipfile.ZipFile(io.BytesIO(data)).testzip() is None
    doc = Document(io.BytesIO(data))
    body = doc.element.body
    assert body.find(f".//{M}oMath") is not None  # معادلات أصلية
    assert body.find(f".//{W}drawing") is not None  # رسوم PNG
    assert doc.sections[0]._sectPr.find(f"{W}bidi") is not None  # صفحة RTL
    text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(
        cell.text for table in doc.tables for row in table.rows for cell in row.cells
    )
    for expected in (
        "اختبار الرياضيات",
        "تعليمات عامة",
        "General instructions",
        "جدول رصد الدرجات",
        "دليل تقدير الدرجات",
        "ورقة الإجابة",
        "A.",
        "D.",
    ):
        assert expected in text
    assert "الصف: الصف" not in text and "الصف 12" in text
    assert all(t._tbl.find(f"{W}tblPr/{W}bidiVisual") is not None for t in doc.tables[:1])


def test_worksheet_docx_has_header_and_key(client):
    data = build_docx(sample_payload(client, "worksheet", show_key=True))
    doc = Document(io.BytesIO(data))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "السؤال 1" in text and "انتهت الأسئلة" in "".join(
        cell.text for table in doc.tables for row in table.rows for cell in row.cells
    )
    assert any("مفتاح الحل" in cell.text for table in doc.tables for row in table.rows for cell in row.cells)


def test_key_marks_column_only_when_the_paper_has_marks(client):
    def key_heads(kind):
        doc = Document(io.BytesIO(build_docx(sample_payload(client, kind, show_key=True))))
        for table in doc.tables:
            heads = [cell.text for cell in table.rows[0].cells]
            if heads[:2] == ["السؤال", "الإجابة والخطوات"]:
                return heads, [cell.text for cell in table.rows[1].cells]
        raise AssertionError("لا جدول حلول في الوثيقة")

    heads, first = key_heads(
        "worksheet"
    )  # ورقة العمل بلا درجات: لا عمود فارغ، وأعمدة المصدر لأن صيغها برقم مثال
    assert heads == ["السؤال", "الإجابة والخطوات", "الدرس", "الصفحة", "المثال", "التدريب", "المستوى"]
    assert len(first) == 7
    heads, first = key_heads("exam")
    assert heads[2] == "الدرجة" and heads[-1] == "المجموع" and first[-1].strip().isdigit()


@pytest.mark.usefixtures("loaded_courses")
def test_key_shows_the_book_source_of_each_part_like_the_screen(client):
    """أعمدة «الصفحة» و«المثال» و«التدريب» بعد الدرس بخلايا الخادم نفسها لكل جزء (اختبار العاشر، قرار المالك
    2026-11-19)، ولا أعمدة لورقة بلا مصادر."""
    paper = client.get("/api/v1/papers/exam", {"blueprint": "g10-s1-2026-27-final", "seed": 7}).json()
    payload = {"papers": [paper], "profile": PROFILE, "show_key": True}
    doc = Document(io.BytesIO(build_docx(payload)))
    table = next(
        t for t in doc.tables if [c.text for c in t.rows[0].cells][:2] == ["السؤال", "الإجابة والخطوات"]
    )
    heads = [c.text for c in table.rows[0].cells]
    assert heads == [
        "السؤال",
        "الإجابة والخطوات",
        "الدرجة",
        "الدرس",
        "الصفحة",
        "المثال",
        "التدريب",
        "المستوى",
        "المجموع",
    ]
    expected = {
        f"{q['number']} {p['label']}".strip(): (
            p["source_page"] or "—",
            p["source_example"] or "—",
            p["source_exercises"] or "—",
        )
        for q in paper["questions"]
        for p in q["parts"]
    }
    # المدى «16–19» معزول بعلامتي الاتجاه في Word كي لا ينقلب
    shown = {
        row.cells[0].text: tuple(re.sub("[‎‏⁠]", "", row.cells[c].text) for c in (4, 5, 6))
        for row in table.rows[1:]
    }
    assert shown == expected and all(page.isdigit() for page, _, _ in shown.values())
    assert any("–" in exercises for _, _, exercises in shown.values())
    # عمود المستوى بعمق المعرفة (قرار المالك 2026-11-18)
    levels = {row.cells[0].text: row.cells[7].text for row in table.rows[1:]}
    names = {"K": "DOK 1", "A": "DOK 2", "R": "DOK 3"}
    assert levels == {
        f"{q['number']} {p['label']}".strip(): names[p["level"]]
        for q in paper["questions"]
        for p in q["parts"]
    }
    # ترقيم الخطوات «1-» بعلامات RLM حوله، فلا يقلبه Word إلى «-1» ولو بدأت الخطوة بمعادلة
    steps = [
        par.text
        for row in table.rows[1:]
        for par in row.cells[1].paragraphs
        if re.match(r"\u200f\d+\u200f-", par.text)
    ]
    assert steps and steps[0].startswith("\u200f1\u200f-\u200f ")
    widths = [float(w.get(f"{W}w")) for w in table._tbl.iter(f"{W}gridCol")]
    assert len(widths) == len(heads)


def test_key_distributes_essay_marks_over_steps_and_final_answer(client):
    """جدول الحلول في Word: مجموع درجات بنود كل جزء يساوي مجموعه، ولكل جزء مقالي بند جواب نهائي واحد."""
    payload = sample_payload(client, show_key=True)
    doc = Document(io.BytesIO(build_docx(payload)))
    table = next(
        t for t in doc.tables if [c.text for c in t.rows[0].cells][:2] == ["السؤال", "الإجابة والخطوات"]
    )
    sums: dict[str, float] = {}
    totals: dict[str, float] = {}
    finals: dict[str, int] = {}
    for row in table.rows[1:]:
        cells = row.cells  # الخلايا المدموجة رأسيًا تعيد نص أول صف في الجزء
        label = cells[0].text
        sums[label] = sums.get(label, 0) + float(cells[2].text)
        totals[label] = float(cells[-1].text)  # «المجموع» آخر عمود، بعد أعمدة المصدر إن وُجدت
        finals[label] = finals.get(label, 0) + cells[1].text.startswith("الجواب النهائي")
    assert sums == totals
    essay = [
        f"{q['number']} {p['label']}".strip()
        for q in payload["papers"][0]["questions"]
        if q["kind"] == "essay"
        for p in q["parts"]
    ]
    assert essay and all(finals[label] == 1 for label in essay)
    assert all(count == 0 for label, count in finals.items() if label not in essay)
    assert b'<w:vMerge w:val="restart"/>' in parts_of(build_docx(payload))["word/document.xml"]
    # بنود الجزء الواحد لا تنقسم بين صفحتين: كل صف غير أخير في جزئه يلحق بما بعده، بكل فقراته
    rows = table.rows[1:]
    for row, following in zip(rows, rows[1:], strict=False):
        kept = all(p.find(f"{W}pPr/{W}keepNext") is not None for p in row._tr.iter(f"{W}p"))
        assert kept == (row.cells[0].text == following.cells[0].text)


def test_two_forms_make_two_sections(client):
    payload = sample_payload(client, "worksheet")
    payload["papers"] = [payload["papers"][0], {**payload["papers"][0], "form": "B"}]
    doc = Document(io.BytesIO(build_docx(payload)))
    assert len(doc.sections) == 2


def create(client, body):
    return client.post("/api/v1/docx", json.dumps(body), content_type="application/json")


def test_docx_job_serves_word_file_and_audits(client):
    res = create(client, sample_payload(client, "worksheet"))
    assert res.status_code == 202, res.content
    job = res.json()
    assert job["filename"].endswith(".docx")
    # التنفيذ في خيط خلفي؛ ننتظر انتهاءه
    import time

    for _ in range(100):
        status = client.get(f"/api/v1/pdf/{job['id']}").json()
        if status["status"] in ("done", "error"):
            break
        time.sleep(0.1)
    assert status["status"] == "done", status
    file = client.get(f"/api/v1/pdf/{job['id']}/file")
    assert file.status_code == 200 and "wordprocessingml" in file["Content-Type"]
    assert b"".join(file.streaming_content)[:2] == b"PK"
    assert AuditLog.objects.filter(action="docx.create", target=job["id"]).exists()


def test_docx_needs_login():
    from django.test import Client

    assert Client().post("/api/v1/docx", "{}", content_type="application/json").status_code in (401, 403)


# ---------- الهوية والتخطيط والحزمة ----------


def parts_of(data: bytes) -> dict[str, bytes]:
    archive = zipfile.ZipFile(io.BytesIO(data))
    return {name: archive.read(name) for name in archive.namelist()}


def bundle_payload(client, lessons=("1.1", "1.2", "3.1"), slug="", **options):
    slug = slug or client.get("/api/v1/blueprints").json()[0]["slug"]
    plan = [
        entry
        for entry in client.get("/api/v1/papers/bundle-plan", {"blueprint": slug}).json()
        if entry["lesson"] in lessons
    ]
    papers = [
        client.get("/api/v1/papers/bundle-item", {"blueprint": slug, "lesson": e["lesson"], "seed": 9}).json()
        for e in plan
    ]
    return {
        "papers": papers,
        "profile": PROFILE,
        "date": "12/11/2026",
        "section": "12/3",
        "bundle": {"plan": plan, "seed": 9},
        **options,
    }


@pytest.mark.parametrize("kind", ["exam", "worksheet"])
def test_every_document_carries_platform_logo_and_name(client, kind):
    files = parts_of(build_docx(sample_payload(client, kind, show_key=True)))
    assert LOGO in [data for name, data in files.items() if name.startswith("word/media/")]
    footers = [data.decode("utf-8") for name, data in files.items() if name.startswith("word/footer")]
    # التذييل يحمل الشعار المقفل صورةً بدل كلمة «أوراق»
    assert footers and all("<w:drawing>" in footer for footer in footers)
    assert all("أوراق ·" not in footer for footer in footers)
    # سطر الحقوق في كل تذييل: العلامة والاسم والرقم وأيقونة الجوال (رسمان: الشعار والأيقونة)
    assert all(COPYRIGHT_NAME in footer and COPYRIGHT_PHONE in footer for footer in footers)
    assert all(footer.count("<w:drawing>") == 2 for footer in footers)
    # عمود الوسط للعنوان أعرض الأعمدة، ومجموع الأعمدة عرض المحتوى (21 − 3.2 سم)
    for footer in footers:
        grid = [int(w) for w in re.findall(r'<w:gridCol w:w="(\d+)"', footer)]
        assert len(grid) == 3 and grid[1] > 2 * (grid[0] + grid[2])
        assert abs(sum(grid) - 17.8 * 567) < 20
    assert all(" PAGE " in footer and " NUMPAGES " in footer for footer in footers)


def test_exam_cover_opens_with_pattern_band_before_the_logo(client):
    """النمط على الغلاف فقط (الدليل: الأغلفة)، وفوق الشعار لا بجواره؛ وورقة العمل بلا غلاف فلا نمط فيها."""
    exam = parts_of(build_docx(sample_payload(client, "exam")))
    media = {name: data for name, data in exam.items() if name.startswith("word/media/")}
    assert PATTERN_BAND in media.values() and LOGO in media.values()
    document = exam["word/document.xml"].decode("utf-8")
    ids = {data: name.rsplit("/", 1)[1] for name, data in media.items()}
    rels = exam["word/_rels/document.xml.rels"].decode("utf-8")
    order = re.findall(r'r:embed="(rId\d+)"', document)
    target = dict(re.findall(r'Id="(rId\d+)"[^>]*Target="media/([^"]+)"', rels))
    target.update({rid: t for t, rid in re.findall(r'Target="media/([^"]+)"[^>]*Id="(rId\d+)"', rels)})
    first_two = [target.get(rid) for rid in order[:2]]
    assert first_two == [ids[PATTERN_BAND], ids[LOGO]]
    sheet = parts_of(build_docx(sample_payload(client, "worksheet")))
    assert PATTERN_BAND not in [d for n, d in sheet.items() if n.startswith("word/media/")]


def test_rtl_tables_hug_the_leading_edge_so_numbers_sit_at_line_start(client):
    """في جدول bidiVisual تعني jc=right الحافة الخلفية أي يسار الصفحة: شارة رقم السؤال وجدول إجابات المفتاح
    القصيران يجب أن يلتصقا ببداية السطر (اليمين) كما في الويب وPDF، فلا يظهر بينها jc=right أبدًا."""
    for kind in ("exam", "worksheet"):
        doc = Document(io.BytesIO(build_docx(sample_payload(client, kind, show_key=True))))
        for tbl in doc.element.body.iter(f"{W}tbl"):
            pr = tbl.find(f"{W}tblPr")
            if pr.find(f"{W}bidiVisual") is not None:
                jc = pr.find(f"{W}jc")
                assert jc is None or jc.get(f"{W}val") != "right"


def test_worksheet_layout_badge_ruled_lines_and_graph_beside_them(client):
    paper = client.get("/api/v1/papers/worksheet", {"lesson": "3.1", "count": 8, "seed": 5}).json()
    assert any(part["graph"] for q in paper["questions"] for part in q["parts"])
    payload = {"papers": [paper], "profile": PROFILE, "date": "12/11/2026", "section": "12/3"}
    doc = Document(io.BytesIO(build_docx(payload)))
    body = doc.element.body
    badge = next(r for r in body.iter(f"{W}r") if "السؤال 1" in "".join(r.itertext()))
    assert badge.find(f"{W}rPr/{W}shd").get(f"{W}fill") == ooxml.BRAND  # شارة بلون الهوية
    assert body.find(f".//{W}tcBorders/{W}bottom[@{W}val='dotted']") is not None
    assert body.find(f".//{W}tcBorders/{W}bottom[@{W}val='dashed']") is None
    # الرسم في خلية مدموجة رأسيًا بجوار أسطر الحل، داخل جدول واحد
    merged = body.find(f".//{W}tcPr/{W}vMerge[@{W}val='restart']")
    assert merged is not None and merged.getparent().getparent().find(f".//{W}drawing") is not None
    # رقم الشعبة في تشغيل غير عربي فلا يقلب Word «12/3»
    section = next(r for r in body.iter(f"{W}r") if r.findtext(f"{W}t") == "12/3")
    assert section.find(f"{W}rPr/{W}rtl") is None


def test_work_lines_follow_marks_and_fill_beside_a_graph():
    assert work_lines({"marks": 0}) == 4 and work_lines({"marks": 1}) == 3
    assert work_lines({"marks": 3}) == 4 and work_lines({"marks": 9}) == 6
    assert work_lines({"marks": 0, "graph": {"window": [0, 1, 0, 1]}}) == 6


def test_alignment_is_physical_in_arabic_paragraphs():
    doc = Document()
    arabic = ooxml.new_paragraph(doc, align="left")
    latin = ooxml.new_paragraph(doc, rtl=False, align="left")
    assert arabic._p.find(f"{W}pPr/{W}jc").get(f"{W}val") == "right"  # Word يعكسها في فقرة bidi
    assert latin._p.find(f"{W}pPr/{W}jc").get(f"{W}val") == "left"


def test_bundle_docx_has_cover_index_every_sheet_and_keys_last(client):
    payload = bundle_payload(client)
    doc = Document(io.BytesIO(build_docx(payload)))
    assert len(doc.sections) == 1
    cells = [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
    text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(cells)
    title = payload["papers"][0]["bundle_title"]
    assert title == "حزمة أوراق العمل: كل دروس الفصل الأول"  # جدول الثاني عشر ف1
    assert title in text and "الفهرس" in text and "رقم الحزمة 9" in text
    for entry, paper in zip(payload["bundle"]["plan"], payload["papers"], strict=True):
        assert entry["title"] in cells and entry["lesson"] in cells
        assert paper["title"] in cells
    assert "النموذج" not in cells  # الحزمة ليست نماذج أ/ب: لا خانة «النموذج» في الترويسات
    assert cells.count("انتهت الأسئلة") == len(payload["papers"])
    footer = parts_of(build_docx(payload))["word/footer1.xml"].decode("utf-8")
    assert title in footer
    keyed = Document(io.BytesIO(build_docx({**payload, "show_key": True})))
    assert len(keyed.sections) == 2
    keys = [c.text for t in keyed.tables for r in t.rows for c in r.cells if c.text.startswith("مفتاح الحل")]
    assert len(keys) == len(payload["papers"])


def test_s2_bundle_word_cover_and_footer_follow_its_course_term_stamped_by_the_server(client):
    """حزمة 12 علمي ف2: «كل دروس الفصل الثاني» في غلاف Word وتذييله الجاري. والعنوان يختمه الخادم من جدول الحزمة،
    فعنوان «الفصل الأول» يرسله العميل على أوراقها لا يصل إلى الملف."""
    import time

    from apps.knowledge.services import load_all

    load_all()
    s2 = "حزمة أوراق العمل: كل دروس الفصل الثاني"
    payload = bundle_payload(client, ("4.1", "4.2"), slug="g12-sci-s2-2026-27-forecast")
    assert [p["bundle_title"] for p in payload["papers"]] == [s2, s2]
    forged = [{**p, "bundle_title": "حزمة أوراق العمل: كل دروس الفصل الأول"} for p in payload["papers"]]
    res = create(client, {**payload, "papers": forged})
    assert res.status_code == 202, res.content
    job = res.json()
    for _ in range(300):
        status = client.get(f"/api/v1/pdf/{job['id']}").json()
        if status["status"] in ("done", "error"):
            break
        time.sleep(0.1)
    assert status["status"] == "done", status
    data = b"".join(client.get(f"/api/v1/pdf/{job['id']}/file").streaming_content)
    doc = Document(io.BytesIO(data))
    cells = [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
    text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(cells)
    footer = parts_of(data)["word/footer1.xml"].decode("utf-8")
    assert s2 in text and s2 in footer
    assert "الفصل الأول" not in text and "الفصل الأول" not in footer


def test_docx_api_accepts_bundle_and_names_the_file(client):
    res = create(client, bundle_payload(client))
    assert res.status_code == 202, res.content
    assert res.json()["filename"] == "حزمة أوراق العمل.docx"


def test_documents_follow_brand_colors(client):
    """ألوان الهوية في Word: عنوان الترويسة وخطها بالعنابي، ترويسات الجداول عنابية بنص أبيض، والشعار ملوّن."""
    data = build_docx(sample_payload(client, "worksheet", show_key=True))
    doc = Document(io.BytesIO(data))
    body = doc.element.body
    title = next(r for r in body.iter(f"{W}r") if (r.findtext(f"{W}t") or "").startswith("ورقة عمل"))
    assert title.find(f"{W}rPr/{W}color").get(f"{W}val") == ooxml.BRAND_STRONG
    rules = [b.get(f"{W}color") for b in body.iter(f"{W}bottom") if b.getparent().tag == f"{W}pBdr"]
    assert ooxml.BRAND in rules  # خط الترويسة السميك
    heads = [
        tc
        for tc in body.iter(f"{W}tc")
        if tc.find(f"{W}tcPr/{W}shd") is not None
        and tc.find(f"{W}tcPr/{W}shd").get(f"{W}fill") == ooxml.BRAND
    ]
    assert heads and all(
        r.find(f"{W}rPr/{W}color").get(f"{W}val") == ooxml.WHITE for tc in heads for r in tc.iter(f"{W}r")
    )
    footer = parts_of(data)["word/footer1.xml"].decode("utf-8")
    assert f'w:color="{ooxml.BRAND}"' in footer
    assert struct.unpack(">B", LOGO[25:26])[0] in (2, 3, 6)  # PNG ملوّن (RGB أو لوحة ألوان)، لا أحادي


def test_paper_font_is_embedded_and_is_the_print_font(client):
    """خط الورقة واحد في الطباعة وPDF وWord، ومضمَّن في الملف فيظهر على جهاز لا يملكه."""
    files = parts_of(build_docx(sample_payload(client, "worksheet")))
    table = files["word/fontTable.xml"].decode("utf-8")
    rels = files["word/_rels/fontTable.xml.rels"].decode("utf-8")
    assert sorted(n for n in files if n.startswith("word/fonts/")) == [
        "word/fonts/font1.odttf",
        "word/fonts/font2.odttf",
    ]
    for index, (tag, (filename, key)) in enumerate(ooxml.EMBEDDED_FONTS.items(), start=1):
        original = (ooxml.FONT_DIR / filename).read_bytes()
        embedded = files[f"word/fonts/font{index}.odttf"]
        assert original[:4] == b"\x00\x01\x00\x00"  # ملف TrueType
        assert embedded != original and ooxml.obfuscate_font(embedded, key) == original  # معمًّى ويعود كما كان
        assert f"<w:{tag} " in table and f'w:fontKey="{key}"' in table
        assert f"fonts/font{index}.odttf" in rels
    assert f'w:name="{ooxml.FONT}"' in table
    assert ooxml.OBFUSCATED_FONT in files["[Content_Types].xml"].decode("utf-8")
    assert "<w:embedTrueTypeFonts" in files["word/settings.xml"].decode("utf-8")
    document = files["word/document.xml"].decode("utf-8")
    assert f'w:cs="{ooxml.FONT}"' in document and 'w:cs="Arial"' not in document
    tokens = (ooxml.FONT_DIR.parents[4] / "frontend" / "src" / "styles" / "tokens.css").read_text(
        encoding="utf-8"
    )
    assert f'--font-print: "{ooxml.FONT}"' in tokens


def _font_table(data: bytes, tag: bytes) -> bytes:
    count = struct.unpack(">H", data[4:6])[0]
    for index in range(count):
        name, _, offset, length = struct.unpack(">4sLLL", data[12 + 16 * index : 28 + 16 * index])
        if name == tag:
            return data[offset : offset + length]
    raise KeyError(tag)


def test_word_line_height_is_the_print_line_height(client):
    """Word يقيس السطر بارتفاع الخط الطبيعي لا بحجمه؛ المضاعف يعيده إلى ارتفاع سطر الطباعة."""
    for filename, _ in ooxml.EMBEDDED_FONTS.values():
        font = (ooxml.FONT_DIR / filename).read_bytes()
        units = struct.unpack(">H", _font_table(font, b"head")[18:20])[0]
        os2 = _font_table(font, b"OS/2")
        ascent, descent, gap = struct.unpack(">hhh", os2[68:74])
        assert struct.unpack(">H", os2[62:64])[0] & 0x80  # USE_TYPO_METRICS: Word يأخذ مقاييس typo
        assert (ascent - descent + gap) / units == pytest.approx(ooxml.FONT_NATURAL_LINE, abs=0.001)
    css = (ooxml.FONT_DIR.parents[4] / "frontend" / "src" / "styles" / "print.css").read_text(
        encoding="utf-8"
    )
    assert f"--leading-body: {ooxml.PRINT_LEADING};" in css
    assert ooxml.LINE_MULTIPLE * ooxml.FONT_NATURAL_LINE == pytest.approx(ooxml.PRINT_LEADING, abs=0.005)
    document = parts_of(build_docx(sample_payload(client, "worksheet")))["word/document.xml"].decode("utf-8")
    assert f'w:line="{round(ooxml.LINE_MULTIPLE * 240)}" w:lineRule="auto"' in document
    assert 'w:line="276"' not in document  # مضاعف Arial القديم


def test_paper_grade_wins_over_the_print_profile_and_old_papers_fall_back(client):
    """سطر الصف من مقرر الورقة؛ الورقة المحفوظة قبل الحقل (بلا grade) تأخذ صف ملف الطباعة."""
    payload = sample_payload(client)
    assert payload["papers"][0]["grade"] == "الصف 12: المسار العلمي والتكنولوجي"
    assert header_of(payload["papers"][0], PROFILE, "", "", False)["grade"] == payload["papers"][0]["grade"]
    old = {key: value for key, value in payload["papers"][0].items() if key != "grade"}
    assert header_of(old, PROFILE, "", "", False)["grade"] == PROFILE["grade"]


def test_training_note_only_on_a_forecast_cover():
    assert cover_notes({"is_forecast": True}) == [FORECAST_NOTE, BOOK_NOTE]
    assert cover_notes({"is_forecast": False}) == [BOOK_NOTE]


def test_number_range_reads_left_to_right_in_arabic_text():
    title = isolate_number_ranges("اختبار نهاية الفصل الأول: العاشر، 2026-2027")
    assert title == f"اختبار نهاية الفصل الأول: العاشر، {ooxml.LRM}2026{ooxml.NB_HYPHEN}2027{ooxml.RLM}"
    # الشرطة غير القاطعة عنصر Word في تشغيل باتجاه ما حوله، فلا ينكسر العنوان بعد «2026-» ولا ينقلب المدى
    paragraph = Document().add_paragraph()
    ooxml.add_text(paragraph, title)
    runs = paragraph._p.findall(f"{W}r")
    assert [r.find(f"{W}noBreakHyphen") is not None for r in runs] == [False, True, False]
    assert all(r.find(f"{W}rPr/{W}rtl") is not None for r in runs)
    # التذييل يضمّ العنوان المعزول ثم « – 10» (الصف): RLM تُنهي تشغيل اليسار إلى اليمين قبله فلا يُسحب الرقم إليه.
    footer = " – ".join((title, "10"))
    assert footer.endswith(f"2026{ooxml.NB_HYPHEN}2027{ooxml.RLM} – 10")
    assert isolate_number_ranges("الدرس 3.5") == "الدرس 3.5"


def test_booklet_form_number_sits_in_the_closing_row_not_a_table_of_its_own(client):
    data = build_docx({**sample_payload(client, show_key=False)})
    doc = Document(io.BytesIO(data))
    form_cells = [
        cell.text
        for table in doc.tables
        for row in table.rows
        for cell in row.cells
        if "رقم النموذج" in cell.text
    ]
    assert form_cells, "رقم النموذج غاب عن الكراسة"
    assert all(
        "انتهت جميع الأسئلة" in text for text in form_cells
    )  # لا جدول يحمل الرقم وحده فيسقط في صفحة فارغة
