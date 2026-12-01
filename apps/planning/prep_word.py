"""تحضير الحصة في Word بنموذج الوزارة (القرار 6 في docs/lesson_prep_plan.md).

القالب `word/assets/ministry/prep.docx` يبقى كما هو (الترويسة والكفايات والقيم والوسائل والمعايير المهنية والتأمل وتوقيع
المنسق للمعلم)، وتُملأ رموزه من `PrepSheet`. كتلة الهدف صفّان (التعليم والتحقق، وخانتا الهدف والزمن مدموجتان رأسيًا)
تُنسخ مرة لكل هدف قبل الملء.
خيارات الكفايات والقيم لدرس الحصة تُؤشَّر بمربع Wingdings مُعلَّم. الملء يجمع نص الفقرة الموزَّع على أشواط ثم يستبدل (`papers.word.school.fill`).
رسم السؤال صورة `render_graph` المدمجة فقرةً موسَّطة في نهاية خلية سؤاله، ضمن عرضها، بنص `graph_alt`.
"""

from __future__ import annotations

import copy
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.table import _Cell

from apps.knowledge.domain.sources import COMPETENCIES, CORE_VALUES
from apps.papers.word import ooxml as x
from apps.papers.word.builder import isolate_number_ranges
from apps.papers.word.graph_png import render_graph
from apps.papers.word.school.fill import fill

from .domain.graph_alt import graph_alt
from .domain.prep_sheet import SUPPORT_SOURCES, Graphs, PrepSheet

TEMPLATE = (Path(__file__).parent / "word" / "assets" / "ministry" / "prep.docx").read_bytes()
TEACH_ROW, CHECK_ROW = 13, 14
OPTION_ROWS = slice(5, 8)  # صفوف «الكفايات الأساسية» و«القيم الأساسية»
AID_ROWS = slice(8, 9)  # صف «الوسائل التعليمية»
AIDS = {"projector": "جهاز العرض", "slides": "العروض التقديمية", "worksheets": "أوراق العمل"}
CHECKED = "\uf0fe"  # مربع مُعلَّم في Wingdings
EMPTY = "\uf072"  # المربع الفارغ، كما في خيارات القالب غير المعلَّمة
DOCX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


GAP_TWIPS, TAIL_TWIPS = 120, 20  # الفاصل بين جداول القالب 6pt، والفقرة الختامية 1pt
CELL_MARGINS_TWIPS = 216  # هامشا خلية Word الافتراضيان (108 لكل جانب)
OPTION_LETTER_CM = 0.6  # حرف الخيار بجانب رسمه
MAX_GRAPH_HEIGHT_CM = 4.5  # حتى لا يدفع الرسم صفَّي الهدف إلى ما يزيد على صفحة


def _shrink(paragraph, twips: int) -> None:
    """فقرة فارغة بارتفاع ثابت صغير: `spacing` بعد `bidi` وقبل `rPr` كما يرتّب المخطط."""
    pr = paragraph.find(qn("w:pPr"))
    if pr is None:
        pr = OxmlElement("w:pPr")
        paragraph.insert(0, pr)
    for old in pr.findall(qn("w:spacing")):
        pr.remove(old)
    spacing = OxmlElement("w:spacing")
    for key, value in (("before", "0"), ("after", "0"), ("line", str(twips)), ("lineRule", "exact")):
        spacing.set(qn(f"w:{key}"), value)
    mark = pr.find(qn("w:rPr"))
    if mark is None:
        pr.append(spacing)
    else:
        mark.addprevious(spacing)
        for old in mark.findall(qn("w:sz")):
            mark.remove(old)
        size = OxmlElement("w:sz")
        size.set(qn("w:val"), "2")
        mark.append(size)


def _is_blank(element) -> bool:
    return (
        element.tag == qn("w:p")
        and not "".join(element.itertext()).strip()
        and element.find(".//" + qn("w:drawing")) is None
    )


def _tighten(document) -> None:
    """يحوّل فواصل القالب الفارغة إلى فاصل واحد صغير بين كل جدولين وفقرة ختامية بحجم 1pt.

    كل فقرة فارغة بالارتفاع العادي كانت تُحسب سطرًا كاملًا؛ إن امتلأت الصفحة بالأهداف المحقونة سقطت الفقرات
    الزائدة وحدها في صفحة شبه فارغة. يبقى فاصل واحد على الأقل لأن Word يدمج جدولين متجاورين بلا فقرة بينهما.
    """
    body = document.element.body
    run: list = []
    for child in [*body, None]:
        if child is not None and _is_blank(child):
            run.append(child)
            continue
        if run:
            last = child is None or child.tag == qn("w:sectPr")
            for extra in run[1:]:
                body.remove(extra)
            _shrink(run[0], TAIL_TWIPS if last else GAP_TWIPS)
            run = []


def _token_cell(element, token: str):
    """خلية الرمز قبل ملئه؛ نص الرمز موزَّع على أشواط فيُقرأ مجمَّعًا."""
    cells = element.iter(qn("w:tc"))
    return next(tc for tc in cells if token in "".join(t.text or "" for t in tc.iter(qn("w:t"))))


def _add_graphs(table, tc, graphs: Graphs) -> None:
    """صورة كل رسم فقرة موسَّطة في نهاية خلية سؤاله، تُصغَّر بعرض الخلية وبسقف ارتفاعها. رسوم الخيارات صورتان في
    الفقرة بحرف كلٍّ منهما، فلا تطول الخلية بأربع صور متتالية؛ وفقرتها من اليمين كشبكة الشريحة (`_option_grid`):
    «أ» يمين «ب» و«ج» يمين «د»، وكل حرف يمين صورته."""
    if not graphs:
        return
    cell = _Cell(tc, table)
    room_cm = (int(tc.tcPr.find(qn("w:tcW")).get(qn("w:w"))) - CELL_MARGINS_TWIPS) / 1440 * 2.54
    paragraph, paired = None, 0
    for graph in graphs:
        png, width, height = render_graph(graph, compact=True)
        width_cm, height_cm = width / 96 * 2.54, height / 96 * 2.54
        letter = graph.get("option")
        room = room_cm / 2 - OPTION_LETTER_CM if letter else room_cm
        scale = min(1.0, room / width_cm, MAX_GRAPH_HEIGHT_CM / height_cm)
        if not letter or paired % 2 == 0:
            paragraph = x.new_paragraph(cell, rtl=bool(letter), align="center", before=2, after=2, line=None)
        paired = paired + 1 if letter else 0
        if letter:
            x.add_text(paragraph, f" {letter}) ", size=9)
        x.add_picture(paragraph, png, width_cm * scale)
        alt = f"{letter}) {graph_alt(graph)}" if letter else graph_alt(graph)
        paragraph._p.findall(".//" + qn("wp:docPr"))[-1].set("descr", alt)


def _keep_objective_rows_together(rows) -> None:
    """صفّا الهدف (التعليم ثم التحقق) في صفحة واحدة، ولا ينقسم أي صف بين صفحتين متى اتسع له."""
    for tr in rows:
        pr = tr.find(qn("w:trPr"))
        if pr is None:
            pr = OxmlElement("w:trPr")
            tr.insert(0, pr)
        if pr.find(qn("w:cantSplit")) is None:
            pr.insert(0, OxmlElement("w:cantSplit"))
    for paragraph in rows[0].iter(qn("w:p")):
        pr = paragraph.find(qn("w:pPr"))
        if pr is None:
            pr = OxmlElement("w:pPr")
            paragraph.insert(0, pr)
        if pr.find(qn("w:keepNext")) is None:
            style = pr.find(qn("w:pStyle"))  # keepNext بعد pStyle مباشرة كما يرتّب المخطط
            keep = OxmlElement("w:keepNext")
            pr.insert(0 if style is None else list(pr).index(style) + 1, keep)


def _start_page(row) -> None:
    """الصف يبدأ صفحة جديدة (فاصل قبل أول فقرة فيه)، بترتيب المخطط: بعد pStyle وkeepNext وkeepLines."""
    paragraph = next(row._tr.iter(qn("w:p")))
    pr = paragraph.find(qn("w:pPr"))
    if pr is None:
        pr = OxmlElement("w:pPr")
        paragraph.insert(0, pr)
    before = {qn(f"w:{tag}") for tag in ("pStyle", "keepNext", "keepLines")}
    pr.insert(sum(child.tag in before for child in pr), OxmlElement("w:pageBreakBefore"))


def _paginate(document) -> None:
    """الصفحة الأولى حتى التهيئة، ثم صفحات الأهداف، والأخيرة للتأمل والاستراتيجيات (قرار المالك 2026-11-29)."""
    _start_page(document.tables[0].rows[TEACH_ROW - 1])
    _start_page(document.tables[1].rows[0])


def _marked_numbering(document, num_id: str, mark: str, made: dict[tuple[str, str], str]) -> str:
    """نسخة من ترقيم الخيار رمزها المربع المطلوب، فيبقى تنسيق الفقرة كما في القالب."""
    if (num_id, mark) in made:
        return made[num_id, mark]
    numbering = document.part.numbering_part.element
    nums = numbering.findall(qn("w:num"))
    abstracts = numbering.findall(qn("w:abstractNum"))
    source = next(n for n in nums if n.get(qn("w:numId")) == num_id)
    abstract_id = source.find(qn("w:abstractNumId")).get(qn("w:val"))
    clone = copy.deepcopy(next(a for a in abstracts if a.get(qn("w:abstractNumId")) == abstract_id))
    new_abstract = str(1 + max(int(a.get(qn("w:abstractNumId"))) for a in abstracts))
    new_num = str(1 + max(int(n.get(qn("w:numId"))) for n in nums))
    clone.set(qn("w:abstractNumId"), new_abstract)
    for tag in ("w:nsid", "w:tmpl"):  # معرّف مكرر يجعل Word يدمج القائمتين
        for old in clone.findall(qn(tag)):
            clone.remove(old)
    clone.find(qn("w:lvl")).find(qn("w:lvlText")).set(qn("w:val"), mark)
    nums[0].addprevious(clone)
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), new_num)
    ref = OxmlElement("w:abstractNumId")
    ref.set(qn("w:val"), new_abstract)
    num.append(ref)
    nums[-1].addnext(num)
    made[num_id, mark] = new_num
    return new_num


def _tick(
    document,
    options: dict[str, str],
    keys: tuple[str, ...],
    made: dict[tuple[str, str], str],
    rows: slice = OPTION_ROWS,
) -> None:
    """يؤشّر خيارات صنف (كفايات أو قيم) ويُفرغ ما سواها: القالب يحمل مربعات معلَّمة سلفًا. بلا مفاتيح لا يُمسّ شيء.

    رمز `w:sym` يُبدَّل، وذو التعداد النقطي يُبدَّل تعداده.
    """
    if not keys:
        return
    marks = {label: CHECKED if key in keys else EMPTY for key, label in options.items()}
    for row in document.tables[0].rows[rows]:
        for paragraph in row._tr.iter(qn("w:p")):
            text = "".join(t.text or "" for t in paragraph.iter(qn("w:t")))
            mark = marks.get(" ".join(text.split()))
            if mark is None:
                continue
            symbol = paragraph.find(".//" + qn("w:sym"))
            if symbol is not None:
                symbol.set(qn("w:char"), f"{ord(mark):04X}")
            else:
                num_id = paragraph.find(qn("w:pPr")).find(qn("w:numPr")).find(qn("w:numId"))
                num_id.set(qn("w:val"), _marked_numbering(document, num_id.get(qn("w:val")), mark, made))


def _minutes(value: int) -> str:
    return f"{value} د"


def prep_docx(sheet: PrepSheet, teacher: str) -> bytes:
    document = Document(BytesIO(TEMPLATE))
    made: dict[tuple[str, str], str] = {}
    _tick(document, COMPETENCIES, sheet.competencies, made)
    _tick(document, CORE_VALUES, sheet.core_values, made)
    if sheet.support_sources == SUPPORT_SOURCES:  # الوسائل التي تذكرها الورقة (قرار المالك 2026-11-29)
        _tick(document, AIDS, tuple(AIDS), made, AID_ROWS)
    table = document.tables[0]
    teach, check = table.rows[TEACH_ROW]._tr, table.rows[CHECK_ROW]._tr
    blank = (copy.deepcopy(teach), copy.deepcopy(check))
    pairs = [(teach, check)]
    anchor = check
    for _ in sheet.objectives[1:]:
        pair = (copy.deepcopy(blank[0]), copy.deepcopy(blank[1]))
        anchor.addnext(pair[0])
        pair[0].addnext(pair[1])
        anchor = pair[1]
        pairs.append(pair)
    for (teach_tr, check_tr), row in zip(pairs, sheet.objectives, strict=True):
        teach_cell = _token_cell(teach_tr, "{teach_assessment}")
        check_cell = _token_cell(check_tr, "{check_assessment}")
        fill(
            [teach_tr, check_tr],
            {
                "{objective}": row.text,
                "{teach_activity}": row.teach_activity,
                "{teach_assessment}": row.teach_assessment,
                "{check_activity}": row.check_activity,
                "{check_assessment}": row.check_assessment,
                "{objective_time}": _minutes(row.teach_minutes + row.check_minutes),
            },
        )
        _add_graphs(table, teach_cell, row.teach_assessment_graphs)
        _add_graphs(table, check_cell, row.check_assessment_graphs)
        _keep_objective_rows_together([teach_tr, check_tr])
    warmup_cell = _token_cell(table._tbl, "{warmup}")
    closing_cell = _token_cell(table._tbl, "{closing}")
    mapping = {
        "{year}": isolate_number_ranges(sheet.year),
        "{semester}": sheet.semester,
        "{teacher}": teacher,
        "{unit}": sheet.unit_label,
        "{lesson_title}": f"{sheet.lesson} {sheet.lesson_title}".strip(),
        "{grade}": sheet.grade,
        "{day_date}": sheet.day_date,
        "{outcomes}": sheet.outcomes,
        "{terms_ar}": "، ".join(ar for ar, _ in sheet.terms),
        "{terms_en}": ", ".join(en for _, en in sheet.terms if en),
        "{main_sources}": sheet.main_sources,
        "{support_sources}": sheet.support_sources,
        "{warmup}": sheet.warmup,
        "{warmup_time}": _minutes(sheet.warmup_minutes),
        "{closing}": sheet.closing,
        "{closing_time}": _minutes(sheet.closing_minutes),
        "{homework}": sheet.homework,
    }
    parts = [document.element.body]
    for section in document.sections:
        parts += [section.header._element, section.footer._element]
    fill(parts, mapping)
    _add_graphs(table, warmup_cell, sheet.warmup_graphs)
    _add_graphs(table, closing_cell, sheet.closing_graphs)
    drawn = [sheet.warmup_graphs, sheet.closing_graphs]
    drawn += [row.teach_assessment_graphs + row.check_assessment_graphs for row in sheet.objectives]
    if any(drawn):
        x.number_shapes(document)  # معرّفات الصور المضافة لا تتصادم مع صور القالب
    _tighten(document)
    _paginate(document)
    out = BytesIO()
    document.save(out)
    return out.getvalue()


def prep_filename(sheet: PrepSheet) -> str:
    return f"prep-{sheet.course}-{sheet.lesson}-k{sheet.k}.docx"
