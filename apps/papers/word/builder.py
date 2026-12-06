"""ورقة Word بتخطيط الورقة المطبوعة: ترويسة أو غلاف كراسة، أسئلة بخيارات A–D، صناديق حل، جدول رصد، مفتاح.

يستقبل الحمولة نفسها التي يطبعها PDF (PdfIn.dict)، فما في الشاشة والـPDF هو ما في الملف. المعادلات OMML أصلية
قابلة للتحرير في Word، والرسوم صور PNG، والجداول جداول Word حقيقية بحدود وعرض ثابت.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.section import WD_SECTION
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Cm, Pt

from .. import sheet_code
from ..domain.bidi import arabic_prose, isolate_number_ranges
from ..domain.book_source import source_cells
from ..domain.generators import ERROR_KINDS
from ..domain.graphs import is_number_line
from . import ooxml as x
from . import school
from .graph_png import render_graph
from .omml import split_array, to_omml

W = nsdecls("w")
CONTENT_CM = 17.8
OPTION_LABELS = "ABCD"
LEVEL_NAMES = {"K": "سهل", "A": "متوسط", "R": "مهارات عليا"}
# عمود المستوى في المفتاح بعمق المعرفة (قرار المالك 2026-11-18): سهل DOK 1، متوسط DOK 2، صعب DOK 3. نظير KEY_LEVELS في stores/papers.ts
KEY_LEVELS = {"K": "DOK 1", "A": "DOK 2", "R": "DOK 3"}
FORM_LABELS = {"A": "أ", "B": "ب"}
DOTS = "." * 20
NBSP = "\u00a0"
QUIZ_MINUTES = 20
SHORT_OPTION = 26
OPTION_MARK_CM = 1.1  # خلية مربع التظليل وحرف البديل، وبعدها خلية قيمته
OPTION_MARGIN_CM = 0.05  # هامش خلايا جدول البدائل من كل جانب
OPTION_LEAD_CM = 0.15  # المسافة غير المنكسرة التي تسبق قيمة البديل في فقرتها (حجم 11)
CELL_PAD_CM = 0.3  # هامشا خلية الجدول (0.12 سم لكل جانب في make_table) وفسحة: عرض الخلية ناقصها عرض سطرها
MAX_GRAPH_HEIGHT_CM = 6.2
KEY_GRAPH_HEIGHT_CM = 5.0  # رسم الإجابة في خانة المفتاح: أصغر من رسم السؤال حتى لا يطول الصف
FOOTER_LOGO_CM = 1.9  # عرض الشعار المقفل في التذييل (ارتفاعه نحو 0.8 سم): أكبر من الكلمة الحية 8.5pt ويبقى داخل هامش التذييل
COPYRIGHT_NAME = "سفيان مسيف"  # سطر الحقوق في التذييل؛ نظيره في الواجهة frontend/src/utils/brand.ts
COPYRIGHT_PHONE = "55296286"
PHONE_ICON_CM = 0.34
PHONE_ICON = (
    Path(__file__).parent / "assets" / "phone.png"
).read_bytes()  # أيقونة جوال بخط 1.75 كأيقونات الهوية، بلون العلامة
LOGO = (Path(__file__).parent / "assets" / "lockup.png").read_bytes()
# شريط النمط (patterns/motif-soft.svg) بعرض المحتوى؛ تحويل نقطي بدقة 300dpi وخلفية شفافة، يُحدَّث مع كل إصدار من سِمة
PATTERN_BAND = (Path(__file__).parent / "assets" / "pattern_band.png").read_bytes()
HEADER_CM = [3.0, 10.6, 4.2]  # الشعار، العنوان، المدرسة والمعلم
SHEET_CODE_QR_CM = 2.8  # رمز الورقة (M7.1) بعرض `.sheet-code` في SheetCode.vue
SHEET_CODE_PT = 6.5
SIDE_GRAPH_CM = 5.4
LINE_CM = 0.8
FORECAST_NOTE = "هذا الاختبار للتدريب ولا يغطي جميع موضوعات الفصل."
BOOK_NOTE = "الاختبار لا يغني عن الكتاب المدرسي ولا عن الخطة الفصلية."


def cover_notes(paper: dict) -> list[str]:
    """ملاحظة التدريب للجدول التوقّعي وحده؛ الجدول الرسمي يغطي الفصل (يطابقه BookletCover.vue)."""
    return [FORECAST_NOTE, BOOK_NOTE] if paper.get("is_forecast") else [BOOK_NOTE]


# ---------- نصوص مساعدة ----------


def marks_label(marks: int) -> str:
    if marks == 1:
        return "درجة واحدة"
    if marks == 2:
        return "درجتان"
    if 3 <= marks <= 10:
        return f"{marks} درجات"
    return f"{marks} درجة"


def duration_label(minutes: int | None) -> str:
    if not minutes:
        return ""
    named = {
        30: "نصف ساعة",
        45: "ثلاثة أرباع الساعة",
        60: "ساعة",
        90: "ساعة ونصف",
        120: "ساعتان",
        150: "ساعتان ونصف",
        180: "ثلاث ساعات",
    }
    return named.get(minutes, f"{minutes} دقيقة")


def split_math(text: str) -> list[tuple[bool, bool, str]]:
    """(رياضة؟، معروضة؟، قيمة): $...$ سطري و$$...$$ معروض و\\$ دولار حرفي، وغير المغلق يبقى نصًا."""
    out: list[tuple[bool, bool, str]] = []
    buffer = ""
    i = 0
    while i < len(text):
        if text[i] == "\\" and text[i + 1 : i + 2] == "$":
            buffer += "$"
            i += 2
            continue
        if text[i] == "$":
            display = text[i + 1 : i + 2] == "$"
            fence = "$$" if display else "$"
            close = text.find(fence, i + len(fence))
            if close == -1:
                buffer += text[i:]
                break
            if buffer:
                out.append((False, False, buffer))
                buffer = ""
            out.append((True, display, text[i + len(fence) : close]))
            i = close + len(fence)
            continue
        buffer += text[i]
        i += 1
    if buffer:
        out.append((False, False, buffer))
    return out


def header_of(
    paper: dict, profile: dict, date: str, section: str, multi: bool, student: str = "", forms: bool = False
) -> dict:
    """ترويسة الورقة؛ `student` اسم صاحب ورقة الطالب (الحزمة العلاجية) في ترويستها ومفتاحها، فلا تُعدّ الأوراق نماذج.
    و`forms` نسخ الطلاب من ورقة محفوظة (M7.1 ب2): نموذج كل نسخة ومفتاحه في ترويسته مع الاسم (`formLabelled` في
    `PaperSet.vue`)."""
    kind = paper["kind"]
    minutes = profile["exam_minutes"] if kind == "exam" else QUIZ_MINUTES if kind == "quiz" else None
    instructions = profile["worksheet_instructions"] if kind == "worksheet" else profile["exam_instructions"]
    return {
        "school": profile.get("school", ""),
        "teacher": profile.get("teacher_name", ""),
        "subject": profile["subject"],
        "grade": paper.get("grade") or profile.get("grade", ""),
        "title": isolate_number_ranges(paper["title"]),
        "minutes": minutes,
        "date": date,
        "section": section,
        "total": paper["total_marks"],
        "instructions": instructions,
        "form": FORM_LABELS.get(paper.get("form", "A"), "") if (multi and not student) or forms else "",
        "student": student,
    }


def labelled(paragraph, text: str, **fmt) -> None:
    """«تسمية: قيمة» بتشغيلين: القيمة اللاتينية (12/3) في تشغيل غير عربي، فلا يقلب Word طرفي الشرطة."""
    label, separator, value = text.partition(": ")
    x.add_text(paragraph, label + separator, **fmt)
    x.add_text(paragraph, value, **fmt)


def short_grade(grade: str) -> str:
    return re.sub(r"^الصف\s+", "", grade)


# ---------- نص غني: عربي ورياضيات ----------


def rich(
    container,
    text: str,
    *,
    room_cm: float,
    size: float = 11,
    bold: bool = False,
    rtl: bool = True,
    first=None,
    **par,
):
    """يكتب نصًا فيه $...$ في فقرة (أو أكثر عند مصفوفة/معادلة معروضة). first: فقرة جاهزة تُكمَل. يعيد آخر فقرة.
    room_cm عرض السطر في الحاوي: المعادلة التي يسعها لا تنكسر بين سطرين، والأعرض منه تنكسر داخله (to_omml)."""
    paragraph = first if first is not None else x.new_paragraph(container, rtl=rtl, **par)
    fmt = {"size": size, "bold": bold}
    for is_math, display, value in split_math(text):
        if not is_math:
            x.add_text(paragraph, value, **fmt)
            continue
        found = split_array(value)
        if found:
            before, table, after = found
            if before.strip():
                x.add_math(paragraph, before, room_cm)
            value_table(container, table)
            paragraph = x.new_paragraph(container, rtl=rtl, **par)
            if after.strip():
                x.add_math(paragraph, after, room_cm)
        elif display:
            if len(paragraph._p) > 1:  # فيها ما قبلها
                paragraph = x.new_paragraph(container, rtl=rtl, **{**par, "keep_next": True})
            paragraph = x.new_paragraph(
                container, rtl=rtl, align="center", **{k: v for k, v in par.items() if k != "align"}
            )
            x.add_math(paragraph, value, room_cm)
            paragraph = x.new_paragraph(container, rtl=rtl, **par)
        else:
            x.add_math(paragraph, value, room_cm)
    return paragraph


def value_table(container, table) -> None:
    """مصفوفة LaTeX (جدول قيم) → جدول Word باتجاه LTR: عمود العناوين يفصله خط عمودي."""
    cols = max(len(row) for row in table.rows)
    letters = [c for c in table.spec if c in "clr"]
    widths = [2.2] + [1.7] * (cols - 1)
    word = x.make_table(container, len(table.rows), widths, rtl=False, borders=x.box(6, x.INK, inside=False))
    for r, (row, rule) in enumerate(zip(table.rows, table.rules_above, strict=True)):
        x.set_row(word.rows[r], height_cm=0.75)
        for c in range(cols):
            cell = word.cell(r, c)
            edges: dict[str, Any] = {}
            if rule and r:
                edges["top"] = x.BORDER
            if c == 0 and cols > 1:
                edges["right"] = x.BORDER
            x.set_cell(cell, widths[c], borders=edges or None)
            par = x.new_paragraph(cell, rtl=False, align="center", after=0, line=None)
            if c < len(row):
                x.add_math(par, row[c], widths[c] - CELL_PAD_CM)
    x.spacer(container, 4)
    _ = letters


def numbered_step(container, number: int, step: str, *, room_cm: float, size: float = 9.5, **par) -> None:
    """خطوة مرقّمة «1- ». Word يقلب «1-» إلى «-1» ما لم تُحَط الشرطة بعلامتي RLM، وRLM قبل الرقم وبعده يفصله عن خطوة
    تبدأ بمعادلة لاتينية."""
    paragraph = x.new_paragraph(container, after=1, indent_cm=0.0, **par)
    x.add_text(
        paragraph,
        f"{x.RLM}{number}{x.RLM}-{x.RLM} ",
        size=size,
        bold=True,
        color=x.SOFT,
        force_rtl=True,
    )
    rich(container, step, room_cm=room_cm, size=size, first=paragraph, **par)


def spotting_steps(container, part: dict, room_cm: float) -> None:
    """حل «اكتشف الخطأ» المعروض تحت نص السؤال، ملتصقًا بمساحة التصحيح بعده."""
    for number, step in enumerate(part["spotting"]["steps"], start=1):
        numbered_step(container, number, step, room_cm=room_cm, size=11, keep_next=True)


def spotting_key(cell, part: dict, room_cm: float) -> None:
    """خلية المفتاح: رقم الخطوة الخاطئة ونوع الخطأ (مشتق من مفتاحه) والخطوة الصحيحة والجواب."""
    spotting = part["spotting"]
    for label, text in (
        ("الخطوة الخاطئة", str(spotting["wrong_step"])),
        ("نوع الخطأ", ERROR_KINDS[spotting["error_kind"]]),
        ("الخطوة الصحيحة", spotting["correct_step"]),
        ("الجواب", part["answer"]),
    ):
        paragraph = x.new_paragraph(cell, after=1)
        x.add_text(paragraph, f"{label}: ", size=10.5, bold=True, color=x.BRAND_STRONG)
        rich(cell, text, room_cm=room_cm, size=10.5, first=paragraph)


# ---------- الرسوم ----------


def graph_picture(
    container, graph: dict, compact: bool, *, align: str = "center", cap_cm: float = MAX_GRAPH_HEIGHT_CM
):
    png, width, height = render_graph(graph, compact=compact)
    width_cm, height_cm = width / 96 * 2.54, height / 96 * 2.54
    scale = min(1.0, cap_cm / height_cm)
    paragraph = x.new_paragraph(
        container, rtl=False, align=align, before=2, after=2, line=None, keep_next=True
    )
    x.add_picture(paragraph, png, width_cm * scale)
    return paragraph


# ---------- الترويسة والغلاف ----------


def paper_header(doc, header: dict, *, compact: bool = False, page_break: bool = False) -> None:
    if page_break:
        x.spacer(doc, 1, page_break=True)
    top = x.make_table(doc, 1, HEADER_CM, borders=None)
    x.set_row(top.rows[0])
    brand = top.cell(0, 0)
    x.set_cell(brand, HEADER_CM[0])
    x.add_picture(
        x.new_paragraph(brand, rtl=False, align="right", after=0, line=None), LOGO, 2.3 if compact else 2.7
    )
    mid = top.cell(0, 1)
    x.set_cell(mid, HEADER_CM[1])
    # العنوان الطويل (مفتاح اختبار درسين) يصغر قليلًا ليبقى في سطر واحد ما أمكن
    title_size = 14 if len(header["title"]) <= 46 else 12
    x.add_text(
        x.new_paragraph(mid, align="center", after=0),
        header["title"],
        size=title_size,
        bold=True,
        color=x.BRAND_STRONG,
    )
    org = top.cell(0, 2)
    x.set_cell(org, HEADER_CM[2])
    first = True
    if header["school"]:
        x.add_text(x.new_paragraph(org, align="left", after=0), header["school"], size=10, bold=True)
        first = False
    if header["teacher"]:
        x.add_text(x.new_paragraph(org, align="left", after=0), f"المعلم: {header['teacher']}", size=9.5)
        first = False
    if first:
        x.new_paragraph(org, after=0)
    x.spacer(doc, 4)

    items = [("المادة", header["subject"])]
    if header["grade"]:
        items.append(("الصف", short_grade(header["grade"])))
    if header["form"]:
        items.append(("النموذج", header["form"]))
    if header["minutes"]:
        items.append(("زمن الاختبار", duration_label(header["minutes"])))
    if header["total"]:
        items.append(("الدرجة الكلية", f"{header['total']} درجة"))
    if header["date"]:
        items.append(("التاريخ", header["date"]))
    weights = [max(len(label), len(value)) + 6 for label, value in items]
    meta_widths = [CONTENT_CM * weight / sum(weights) for weight in weights]
    meta = x.make_table(doc, 1, meta_widths, borders=x.box(6, x.LINE))
    x.set_row(meta.rows[0])
    for index, (label, value) in enumerate(items):
        cell = meta.cell(0, index)
        x.set_cell(cell, meta_widths[index], borders=None)
        x.add_text(x.new_paragraph(cell, align="center", after=0), label, size=8.5, color=x.BRAND_STRONG)
        x.add_text(x.new_paragraph(cell, align="center", after=0), value, size=10.5, bold=True)
    if compact and header.get("student"):
        # مفتاح ورقة الطالب: اسمه وشعبته فوق جداوله، فيعرف المعلم صاحب كل مفتاح في الحزمة
        who = x.new_paragraph(doc, before=4, after=2)
        labelled(who, f"اسم الطالب: {header['student']}", size=10.5)
        if header["section"]:
            x.add_text(who, " " * 6, size=10.5)
            labelled(who, f"الشعبة: {header['section']}", size=10.5)
    if not compact:
        student = x.make_table(doc, 1, [9.0, 4.4, 4.4], borders=None)
        cells = [
            f"اسم الطالب: {header.get('student') or DOTS + DOTS}",
            f"الشعبة: {header['section'] or DOTS}",
            f"الدرجة: ........ / {header['total']}" if header["total"] else "",
        ]
        for index, (cell, text, w) in enumerate(
            zip(student.rows[0].cells, cells, [9.0, 4.4, 4.4], strict=True)
        ):
            x.set_cell(cell, w)
            labelled(x.new_paragraph(cell, before=6, after=2), text, size=10.5)
            _ = index
        if header["instructions"]:
            par = x.new_paragraph(doc, before=2, after=2)
            x.add_text(par, "تعليمات: ", size=10, bold=True, color=x.BRAND_STRONG)
            x.add_text(par, header["instructions"], size=10)
    x.new_paragraph(doc, before=0, after=6, line=None, exact_pt=2, bottom=("single", 20, x.BRAND))


def sheet_code_figure(container, code: str, *, align: str = "center") -> None:
    """رمز الورقة الموقَّع (M7.1): QR صورة PNG من segno (`sheet_code.qr_png`) وتحته نص الرمز نفسه فقرةً لاتينية خارج
    `isolate_number_ranges`، يُقرأ من نص الملف كما هو. المصدر الواحد لبطاقات الخروج وأوراق الطلاب."""
    x.add_picture(
        x.new_paragraph(container, rtl=False, align=align, after=1, line=None),
        sheet_code.qr_png(code),
        SHEET_CODE_QR_CM,
    )
    x.add_text(
        x.new_paragraph(container, rtl=False, align=align, after=0, line=None), code, size=SHEET_CODE_PT
    )


def accent_bar(doc, width_cm: float = 2.6) -> None:
    """شريط ذهبي قصير في الوسط: تزيين الهوية تحت عنوان الغلاف."""
    bar = x.make_table(doc, 1, [width_cm], borders={"top": {"val": "single", "sz": 36, "color": x.ACCENT}})
    x.set_row(bar.rows[0])
    x.new_paragraph(bar.cell(0, 0), after=0, line=None, exact_pt=4)
    x.spacer(doc, 4)


def cover_page(doc, header: dict, paper: dict) -> None:
    """غلاف كراسة الاختبار ثم صفحة التعليمات الثنائية على نسق كراسات الوزارة."""
    x.add_picture(
        x.new_paragraph(doc, rtl=False, align="center", after=10, line=None), PATTERN_BAND, CONTENT_CM
    )
    x.add_picture(x.new_paragraph(doc, rtl=False, align="center", after=14, line=None), LOGO, 4.4)
    for text, size, bold, gap in (
        (header["school"], 15, True, 2),
        (f"المعلم: {header['teacher']}" if header["teacher"] else "", 11, False, 24),
    ):
        if text:
            x.add_text(x.new_paragraph(doc, align="center", after=gap), text, size=size, bold=bold)
    title = f"اختبار {header['subject']}" + (" (تدريبي)" if paper.get("is_forecast") else "")
    x.add_text(
        x.new_paragraph(doc, align="center", before=18, after=10),
        title,
        size=26,
        bold=True,
        color=x.BRAND_STRONG,
    )
    accent_bar(doc)
    x.add_text(x.new_paragraph(doc, align="center", after=4), header["title"], size=15)
    if header["grade"]:
        x.add_text(x.new_paragraph(doc, align="center", after=4), header["grade"], size=13)
    if header["form"]:
        x.add_text(
            x.new_paragraph(doc, align="center", after=4), f"النموذج {header['form']}", size=13, bold=True
        )
    x.spacer(doc, 14)
    facts = []
    if header["minutes"]:
        facts.append(("زمن الاختبار", duration_label(header["minutes"])))
    facts.append(("الدرجة الكلية", f"{header['total']} درجة"))
    if header["date"]:
        facts.append(("التاريخ", header["date"]))
    width = 4.6
    table = x.make_table(doc, 1, [width] * len(facts), borders=x.box(8, x.BRAND))
    for index, (label, value) in enumerate(facts):
        cell = table.cell(0, index)
        x.set_cell(cell, width, shade=x.SHADE)
        x.add_text(
            x.new_paragraph(cell, align="center", before=4, after=0), label, size=10, color=x.BRAND_STRONG
        )
        x.add_text(x.new_paragraph(cell, align="center", after=4), value, size=13, bold=True)
    x.spacer(doc, 26)
    x.add_text(x.new_paragraph(doc, after=14), f"اسم الطالب: {header.get('student') or '.' * 40}", size=13)
    labelled(x.new_paragraph(doc, after=14), f"الشعبة: {header['section'] or '.' * 16}", size=13)
    x.spacer(doc, 16)
    notes = x.make_table(doc, 1, [CONTENT_CM], borders=x.box(8, x.LINE))
    cell = notes.cell(0, 0)
    x.set_cell(cell, CONTENT_CM)
    x.add_text(x.new_paragraph(cell, before=3, after=2), "ملاحظات:", size=11, bold=True)
    for note in cover_notes(paper):
        x.add_text(x.new_paragraph(cell, after=2, indent_cm=0.4), f"• {note}", size=10.5)
    instructions_page(doc, header, paper)


def instructions_page(doc, header: dict, paper: dict) -> None:
    questions = paper["questions"]
    mcq = sum(1 for q in questions if q["kind"] == "mcq")
    essay = len(questions) - mcq
    minutes = header["minutes"]
    rules = [
        (
            f"عدد الأسئلة {len(questions)}: {mcq} موضوعية و{essay} مقالية، والدرجة الكلية {header['total']}.",
            f"{len(questions)} items: {mcq} multiple-choice and {essay} constructed-response, {header['total']} marks in total.",
        ),
        (
            f"زمن الاختبار {duration_label(minutes)}." if minutes else "",
            f"Testing time: {minutes} minutes." if minutes else "",
        ),
        (
            "أجب بقلم أزرق أو أسود، واستعمل قلم الرصاص للرسوم فقط.",
            "Answer in blue or black ink; use a pencil for drawings only.",
        ),
        (
            "في الأسئلة الموضوعية ضع علامة × في المربع المجاور للإجابة الصحيحة، ولا تختر أكثر من إجابة واحدة.",
            "For multiple-choice items, mark × in the box beside the correct answer; choose one answer only.",
        ),
        (
            "لتغيير إجابتك املأ المربع الذي اخترته أولًا، ثم ضع × في المربع الجديد.",
            "To change an answer, fill in the box you marked first, then mark × in the new box.",
        ),
        (
            "في الأسئلة المقالية اكتب الحل في الفراغ المخصص موضحًا خطواته؛ ما يُكتب خارجه لا يُصحَّح.",
            "For constructed-response items, write your solution with its steps in the space provided; work outside it is not marked.",
        ),
        ("الآلة الحاسبة العلمية غير البيانية مسموح بها.", "A non-graphing scientific calculator is allowed."),
        (
            "لا تقضِ وقتًا طويلًا في سؤال واحد؛ انتقل إلى غيره ثم عد إليه.",
            "Do not spend too long on one item; move on and come back to it.",
        ),
    ]
    rules = [rule for rule in rules if rule[0]]
    x.spacer(doc, 1, page_break=True)
    head = x.make_table(doc, 1, [8.9, 8.9], borders={"bottom": x.BRAND_EDGE})
    x.set_row(head.rows[0])
    x.set_cell(head.cell(0, 0), 8.9)
    x.add_text(
        x.new_paragraph(head.cell(0, 0), before=0, after=2),
        "تعليمات عامة",
        size=15,
        bold=True,
        color=x.BRAND_STRONG,
    )
    x.set_cell(head.cell(0, 1), 8.9)
    x.add_text(
        x.new_paragraph(head.cell(0, 1), rtl=False, align="right", after=2),
        "General instructions",
        color=x.BRAND_STRONG,
        size=13,
        bold=True,
    )
    x.spacer(doc, 6)
    table = x.make_table(doc, len(rules), [8.9, 8.9], borders=None)
    for index, (ar, en) in enumerate(rules):
        x.set_row(table.rows[index])
        right, left = table.cell(index, 0), table.cell(index, 1)
        x.set_cell(right, 8.9, valign="top")
        x.set_cell(left, 8.9, valign="top")
        x.add_text(x.new_paragraph(right, after=5, indent_cm=0), f"• {ar}", size=10.5)
        x.add_text(x.new_paragraph(left, rtl=False, after=5), f"• {en}", size=10.5)
    x.spacer(doc, 10)
    samples = [
        ("☒", "إجابة صحيحة التأشير", "Correctly marked"),
        ("■ ☒", "إجابة مغيَّرة: المملوء ملغى والمؤشَّر معتمد", "Changed answer: the filled box is cancelled"),
        ("☒ ☒", "علامتان: لا تُحتسب الإجابة", "Two marks: no credit"),
    ]
    marking = x.make_table(doc, len(samples), [3.0, 8.4, 6.4], borders=x.box(4, x.RULE))
    for index, (symbol, ar, en) in enumerate(samples):
        cells = [marking.cell(index, c) for c in range(3)]
        for cell, width in zip(cells, [3.0, 8.4, 6.4], strict=True):
            x.set_cell(cell, width)
        x.add_text(
            x.new_paragraph(cells[0], align="center", after=0, rtl=False), symbol, size=14, font=x.SYMBOL_FONT
        )
        x.add_text(x.new_paragraph(cells[1], after=0), ar, size=10.5)
        x.add_text(x.new_paragraph(cells[2], rtl=False, after=0), en, size=10)
    if header["instructions"]:
        par = x.new_paragraph(doc, before=10)
        x.add_text(par, "تعليمات المعلم: ", size=10.5, bold=True)
        x.add_text(par, header["instructions"], size=10.5)


# ---------- الأسئلة ----------


def section_notes(paper: dict) -> dict[int, tuple[str, str]]:
    notes: dict[int, tuple[str, str]] = {}
    questions = paper["questions"]
    for kind in ("mcq", "essay"):
        group = [q for q in questions if q["kind"] == kind]
        if not group or len(group) == len(questions):
            continue
        first, last = group[0]["number"], group[-1]["number"]
        span = f"السؤال {first}" if first == last else f"كل سؤال من {first} إلى {last}"
        span_en = f"question {first}" if first == last else f"questions {first} through {last}"
        notes[first] = (
            (
                f"اختر الإجابة الصحيحة لـ{span} بوضع علامة × في المربع المجاور للإجابة الصحيحة.",
                f"Choose the correct answer for {span_en} by putting × in the box beside it.",
            )
            if kind == "mcq"
            else (
                f"أجب عن {span} في الفراغ المخصص، مبيّنًا خطوات الحل.",
                f"For {span_en}, write your answer in the space provided and show your work.",
            )
        )
    return notes


def question_head(doc, question: dict, booklet: bool) -> None:
    marks = marks_label(question["marks"]) if question["marks"] else ""
    if booklet:
        essay = question["kind"] == "essay"
        widths = [1.3, 3.6, 2.2] if essay else [1.3, 3.6]
        table = x.make_table(doc, 1, widths, rtl=True, borders=None, align="left")
        x.set_row(table.rows[0])
        number, label = table.cell(0, 0), table.cell(0, 1)
        x.set_cell(number, widths[0], borders=x.box(12, x.BRAND, inside=False), shade=x.SHADE)
        x.add_text(
            x.new_paragraph(number, align="center", after=0, keep_next=True),
            str(question["number"]),
            color=x.BRAND_STRONG,
            size=14,
            bold=True,
        )
        x.set_cell(label, widths[1])
        x.add_text(
            x.new_paragraph(label, after=0, keep_next=True, indent_cm=0.2),
            f"{marks}{' /' if essay else ''}",
            size=10.5,
            bold=True,
        )
        if essay:
            score = table.cell(0, 2)
            x.set_cell(score, widths[2], borders=x.box(8, x.INK, inside=False))
            x.new_paragraph(score, after=0, keep_next=True, exact_pt=18)
        x.spacer(doc, 3, keep_next=True)
        return
    par = x.new_paragraph(doc, before=6, after=4, keep_next=True)
    x.add_text(
        par, f"{NBSP}السؤال {question['number']}{NBSP}", size=11.5, bold=True, color="FFFFFF", fill=x.BRAND
    )
    if marks:
        x.add_text(par, f"   {marks}", size=10, color=x.SOFT)


def option_value(
    cell,
    index: int,
    part: dict,
    *,
    keep_next: bool,
    graph_cm: float,
    room_cm: float,
    after: float = 0,
    latin_indent_cm: float = 0,
    align: str = "left",
) -> None:
    """قيمة البديل في خليتها، للإخراجين («أوراق» وقالب المدرسة). الحروف تُصفّ من اليسار، واتجاه القيمة من محتواها:
    البديل الذي فيه كلام عربي فقرته عربية الاتجاه محاذاتها يسار، فتلاصق حرفه ويقع رمزه الأخير في آخر الجملة،
    والرياضي الخالص فقرة لاتينية. في فقرة لاتينية واحدة مع الحرف كان «للدالة $g$» يُعرض والرمز في أقصى اليمين.
    w:ind start في الفقرة العربية طرفها الأيمن، فإزاحة latin_indent_cm عن الحرف للاتينية وحدها.
    room_cm عرض الخلية بعد هامشيها: رسم البديل يُصغَّر ليسعه ارتفاع graph_cm وهذا العرض معًا (خط الأعداد أعرض
    من خليته بحجمه الطبيعي). align طرف الخلية الذي يلي الحرف: يسار في صفّ البدائل من اليسار، ويمين في صفّها من
    اليمين بحروف البنود العربية (بطاقات الخروج بالأسماء)، فلا تقع القيمة بجانب حرف البديل الذي يليها."""
    graphs = part.get("option_graphs") or []
    graph = graphs[index] if index < len(graphs) else None
    rtl = graph is None and arabic_prose(part["options"][index])
    par = x.new_paragraph(
        cell, rtl=rtl, align=align, after=after, keep_next=keep_next, indent_cm=0 if rtl else latin_indent_cm
    )
    # فقرة فيها معادلة وحدها يعرضها Word معادلة مستقلة في الوسط؛ المسافة قبلها تبقيها في السطر عند اليسار
    x.add_text(par, NBSP, size=11)
    if graph is not None:
        png, w, h = render_graph(graph, compact=True)
        w_cm, h_cm = w / 96 * 2.54, h / 96 * 2.54
        scale = min(1.0, graph_cm / h_cm, (room_cm - latin_indent_cm - OPTION_LEAD_CM) / w_cm)
        x.add_picture(par, png, w_cm * scale)
    else:
        rich(
            cell,
            part["options"][index],
            room_cm=room_cm - (0 if rtl else latin_indent_cm) - OPTION_LEAD_CM,
            size=11,
            rtl=rtl,
            first=par,
            keep_next=keep_next,
        )


def option_cells(mark, value, index: int, part: dict, width: float, keep_next: bool) -> None:
    """بديل في خليتين: مربع التظليل وحرفه ثم قيمته. keep_next يربط صف البدائل بالصف الذي يليه، فلا ينقسم سؤال
    الاختيار بين صفحتين. بديل الرسم حرفه عند أعلاه، وغيره في وسط ارتفاع قيمته (كسر أو سطران)."""
    valign = "top" if part.get("option_graphs") else "center"
    x.set_cell(mark, OPTION_MARK_CM, valign=valign)
    par = x.new_paragraph(mark, rtl=False, align="left", after=3, keep_next=keep_next)
    x.add_text(par, "☐ ", size=11, font=x.SYMBOL_FONT)
    x.add_text(par, f"{OPTION_LABELS[index]}.", size=11, bold=True, color=x.BRAND_STRONG)
    x.set_cell(value, width - OPTION_MARK_CM, valign=valign)
    option_value(
        value,
        index,
        part,
        keep_next=keep_next,
        graph_cm=4.0,
        room_cm=width - OPTION_MARK_CM - 2 * OPTION_MARGIN_CM,
        after=3,
    )


def options_block(doc, part: dict, booklet: bool, *, keep: bool = False) -> None:
    options = part["options"]
    graphs = bool(part.get("option_graphs"))
    short = not graphs and all(len(option) <= SHORT_OPTION for option in options)
    if graphs or short:
        rows = (len(options) + 1) // 2
        width = CONTENT_CM / 2 - 0.6
        columns = [OPTION_MARK_CM, width - OPTION_MARK_CM] * 2
    else:
        rows = len(options)
        width = CONTENT_CM - 1.0
        columns = [OPTION_MARK_CM, width - OPTION_MARK_CM]
    table = x.make_table(
        doc, rows, columns, rtl=False, borders=None, align="center", cell_margin_cm=OPTION_MARGIN_CM
    )
    per_row = len(columns) // 2
    for r in range(rows):
        x.set_row(table.rows[r])
        last = r == rows - 1 and not keep
        for c in range(per_row):
            index = r * per_row + c
            mark, value = table.cell(r, c * 2), table.cell(r, c * 2 + 1)
            if index < len(options):
                option_cells(mark, value, index, part, width, not last)
            else:
                for cell in (mark, value):
                    x.new_paragraph(cell, after=0, keep_next=not last)
    x.spacer(doc, 3, keep_next=keep)


def work_lines(part: dict) -> int:
    """أسطر الحل كما في PDF: سطر لكل درجة وسطر زائد (3 إلى 6)، وأربعة حين لا درجات، وستة على الأقل بجوار رسم.
    السطر الأخير بلا خط منقّط: يغلقه فاصل السؤال فلا يتجاور خطان."""
    lines = min(max((part["marks"] or 3) + 1, 3), 6)
    return max(lines, 6) if beside_graph(part) else lines


def beside_graph(part: dict) -> bool:
    """رسم يوضع بجانب أسطر الحل. خط الأعداد عريض قصير فيبقى فوقها بعرضه."""
    return bool(part.get("graph")) and not is_number_line(part["graph"])


DOTTED = {"bottom": {"val": "dotted", "sz": 6, "color": x.RULE}}


def work_box(doc, part: dict, booklet: bool, *, keep: bool = False) -> None:
    marks = part["marks"]
    if booklet:
        height_px = min(max(60 + marks * 45, 96), 300)
        height_cm = height_px / 96 * 2.54
        label = x.make_table(doc, 1, [CONTENT_CM / 2, CONTENT_CM / 2], rtl=True, borders=None)
        x.set_row(label.rows[0])
        x.set_cell(label.cell(0, 0), CONTENT_CM / 2)
        x.add_text(
            x.new_paragraph(label.cell(0, 0), after=0, keep_next=True), "وضح خطوات الحل", size=9.5, bold=True
        )
        x.set_cell(label.cell(0, 1), CONTENT_CM / 2)
        x.add_text(
            x.new_paragraph(label.cell(0, 1), rtl=False, align="left", after=0, keep_next=True),
            "Show your work",
            size=9.5,
            bold=True,
        )
        table = x.make_table(doc, 1, [CONTENT_CM - 1.4, 1.2], rtl=True, borders=None, cell_margin_cm=0.05)
        x.set_row(table.rows[0], height_cm=height_cm)
        x.set_cell(table.cell(0, 0), CONTENT_CM - 1.4, borders=x.box(12, x.INK, inside=False), valign="top")
        x.new_paragraph(table.cell(0, 0), after=0)
        x.set_cell(table.cell(0, 1), 1.2, valign="bottom")
        x.add_text(x.new_paragraph(table.cell(0, 1), align="center", after=0), str(marks), size=12, bold=True)
        x.spacer(doc, 6)
        return
    lines = work_lines(part)
    graph = part.get("graph")
    if not beside_graph(part):
        table = x.make_table(doc, lines, [CONTENT_CM], borders=None)
        for r in range(lines):
            x.set_row(table.rows[r], height_cm=LINE_CM, exact=True)
            x.set_cell(table.cell(r, 0), CONTENT_CM, borders=DOTTED if r < lines - 1 else None)
            x.new_paragraph(table.cell(r, 0), after=0, line=None, exact_pt=10, keep_next=keep)
        x.spacer(doc, 4, keep_next=keep)
        return
    # الرسم يسارًا وأسطر الحل بجواره يمينًا: عمود الرسم خلية واحدة مدموجة رأسيًا، والأسطر تتوزع على ارتفاعه
    png, width, height = render_graph(graph, compact=False)
    width_cm, height_cm = width / 96 * 2.54, height / 96 * 2.54
    scale = min(1.0, SIDE_GRAPH_CM / height_cm, 7.4 / width_cm)
    side = width_cm * scale + 0.5
    widths = [CONTENT_CM - side, side]
    row_cm = max(LINE_CM, (height_cm * scale + 1.0) / lines)
    table = x.make_table(doc, lines, widths, borders=None)
    for r in range(lines):
        x.set_row(table.rows[r], height_cm=row_cm, exact=True)
        x.set_cell(table.cell(r, 0), widths[0], borders=DOTTED if r < lines - 1 else None)
        x.new_paragraph(table.cell(r, 0), after=0, line=None, exact_pt=10, keep_next=True)
    merged = table.cell(0, 1).merge(table.cell(lines - 1, 1))
    for extra in merged.paragraphs[1:]:
        extra._p.getparent().remove(extra._p)
    picture = x.new_paragraph(merged, rtl=False, align="center", after=0, line=None, keep_next=True)
    x.add_picture(picture, png, width_cm * scale)
    if graph["label"]:  # رسم بلا اسم دالة (نظام، أو شبكة فارغة يرسم عليها الطالب) لا تسمية تحته
        caption = x.new_paragraph(merged, rtl=False, align="center", after=0, keep_next=True)
        x.add_math(caption, f"y={graph['label']}(x)", side - CELL_PAD_CM)
    x.spacer(doc, 4, keep_next=keep)


def question_block(
    doc, question: dict, booklet: bool, notes: dict, last_mcq: int, count: int, *, keep: bool = False
) -> None:
    """keep: السؤال الأخير في ورقة غير الكراسة يُربط بسطر «انتهت الأسئلة» فلا ينفرد السطر بصفحة."""
    note = notes.get(question["number"])
    if note:
        par = x.new_paragraph(doc, before=4, after=1, keep_next=True, shade=x.SHADE)
        x.add_text(par, note[0], size=10, bold=True)
        if booklet:
            en = x.new_paragraph(doc, rtl=False, align="left", after=4, keep_next=True, shade=x.SHADE)
            x.add_text(en, note[1], size=9.5)
    question_head(doc, question, booklet)
    parts = question["parts"]
    for position, part in enumerate(parts):
        bind = keep and position == len(parts) - 1
        side = not booklet and beside_graph(part) and not part["options"]
        stem = x.new_paragraph(doc, before=2, after=3, keep_next=True)
        label = part.get("label") or ""
        if label:
            # ترقيم عربي: «.A» بصريًا (الحرف يمينًا ثم النقطة) ثم مسافة قبل نص السؤال
            x.add_text(stem, f"{label}.{x.RLM} ", size=11, bold=True, force_rtl=True, color=x.BRAND_STRONG)
        rich(doc, part["stem"], room_cm=CONTENT_CM, size=11, first=stem)
        if label and not booklet and part.get("marks"):
            x.add_text(stem, f"  ({part['marks']})", size=9.5, color=x.SOFT)
        if part.get("graph") and not side:
            graph_picture(doc, part["graph"], compact=booklet)
            if not booklet and part["graph"]["label"]:  # رسم بلا اسم دالة لا تسمية تحته
                caption = x.new_paragraph(
                    doc, rtl=False, align="center", after=3, keep_next=bool(part["options"])
                )
                x.add_math(caption, f"y={part['graph']['label']}(x)", CONTENT_CM)
        if part.get("spotting"):
            spotting_steps(doc, part, CONTENT_CM)
        if part["options"]:
            options_block(doc, part, booklet, keep=bind)
        else:
            work_box(doc, part, booklet, keep=bind)
    if booklet and question["number"] == last_mcq and last_mcq < count:
        _bilingual_rule(doc, "انتهت الأسئلة الموضوعية", "End of multiple-choice questions")


def _bilingual_rule(doc, ar: str, en: str, form_label: str = "") -> None:
    table = x.make_table(
        doc, 1, [CONTENT_CM / 2, CONTENT_CM / 2], borders={"top": x.BRAND_EDGE, "bottom": x.BRAND_EDGE}
    )
    x.set_row(table.rows[0])
    x.set_cell(table.cell(0, 0), CONTENT_CM / 2, shade=x.SHADE)
    paragraph = x.new_paragraph(table.cell(0, 0), after=0)
    x.add_text(paragraph, ar, size=10, bold=True)
    if form_label:
        x.add_text(paragraph, f"   ·   {form_label}", size=9, color=x.SOFT)
    x.set_cell(table.cell(0, 1), CONTENT_CM / 2, shade=x.SHADE)
    x.add_text(x.new_paragraph(table.cell(0, 1), rtl=False, align="left", after=0), en, size=10, bold=True)
    x.spacer(doc, 6)


def sheet(doc, paper: dict, header: dict, *, page_break: bool = False) -> None:
    booklet = paper["kind"] == "exam"
    if booklet:
        cover_page(doc, header, paper)
        x.spacer(doc, 2, page_break=True)
    else:
        paper_header(doc, header, page_break=page_break)
    notes = section_notes(paper)
    questions = paper["questions"]
    last_mcq = max((q["number"] for q in questions if q["kind"] == "mcq"), default=0)
    first_essay = next((q["number"] for q in questions if q["kind"] != "mcq"), 0)
    for index, question in enumerate(questions):
        if booklet and question["number"] == first_essay and last_mcq:
            x.spacer(doc, 1, page_break=True)  # القسم المقالي يبدأ صفحة جديدة كما في PDF
        final = index == len(questions) - 1
        question_block(doc, question, booklet, notes, last_mcq, len(questions), keep=final and not booklet)
        closes_section = booklet and question["number"] == last_mcq and last_mcq < len(questions)
        if index < len(questions) - 1 and not closes_section:
            # خط مستقيم بعرض النص كاملًا (بين الهامشين) يفصل السؤال عن الذي يليه
            x.new_paragraph(doc, before=2, after=6, line=None, exact_pt=3, bottom=("single", 6, x.RULE))
    form_label = f"رقم النموذج {paper['seed']}"
    if booklet:
        # رقم النموذج في صف الختام نفسه: جدول تذييل منفصل كان يسقط وحده في صفحة شبه فارغة
        _bilingual_rule(doc, "انتهت جميع الأسئلة", "End of all questions", form_label)
        score_page(doc, paper)
        return
    foot = x.make_table(
        doc, 1, [CONTENT_CM / 2, CONTENT_CM / 2], borders={"top": {"val": "single", "sz": 4, "color": x.RULE}}
    )
    x.set_cell(foot.cell(0, 0), CONTENT_CM / 2)
    x.add_text(x.new_paragraph(foot.cell(0, 0), after=0), "انتهت الأسئلة", size=9, color=x.SOFT)
    x.set_cell(foot.cell(0, 1), CONTENT_CM / 2)
    x.add_text(x.new_paragraph(foot.cell(0, 1), align="left", after=0), form_label, size=9, color=x.SOFT)


def score_page(doc, paper: dict) -> None:
    mcq = [q for q in paper["questions"] if q["kind"] == "mcq"]
    essays = [q for q in paper["questions"] if q["kind"] != "mcq"]
    rows: list[tuple[str, int]] = []
    if mcq:
        first, last = mcq[0]["number"], mcq[-1]["number"]
        rows.append((f"{first}" if first == last else f"{first} – {last}", sum(q["marks"] for q in mcq)))
    rows += [(str(q["number"]), q["marks"]) for q in essays]
    total = sum(marks for _, marks in rows)
    x.add_text(
        x.new_paragraph(doc, align="center", page_break=True, after=4),
        "الطلاب: لا تكتب على هذه الصفحة",
        color=x.BRAND_STRONG,
        size=11,
        bold=True,
    )
    x.add_text(
        x.new_paragraph(doc, align="center", before=6, after=8),
        "جدول رصد الدرجات",
        size=16,
        bold=True,
        color=x.BRAND_STRONG,
    )
    widths = [3.2, 3.0, 4.0, 3.8, 3.8]
    table = x.make_table(doc, len(rows) + 2, widths, borders=x.box(8, x.RULE))
    heads = ["رقم السؤال", "الدرجة", "درجة الطالب", "المصحح", "المراجع"]
    for c, text in enumerate(heads):
        cell = table.cell(0, c)
        x.set_cell(cell, widths[c], shade=x.BRAND)
        x.add_text(x.new_paragraph(cell, align="center", after=0), text, size=10.5, bold=True, color=x.WHITE)
    x.set_row(table.rows[0], header=True)
    for r, (label, marks) in enumerate(rows, start=1):
        x.set_row(table.rows[r], height_cm=1.0)
        values = [label, str(marks), "", "", ""]
        for c, text in enumerate(values):
            cell = table.cell(r, c)
            x.set_cell(cell, widths[c])
            x.add_text(x.new_paragraph(cell, align="center", after=0, rtl=False), text, size=11, bold=c == 0)
    last = len(rows) + 1
    x.set_row(table.rows[last], height_cm=1.0)
    for c, text in enumerate(["المجموع", str(total), "", "", ""]):
        cell = table.cell(last, c)
        x.set_cell(cell, widths[c], shade=x.SHADE)
        x.add_text(x.new_paragraph(cell, align="center", after=0), text, size=11, bold=True)
    x.add_text(x.new_paragraph(doc, before=14), f"الدرجة كتابةً: {'.' * 60}", size=12)


# ---------- ورقة التظليل والمفتاح ----------


def answer_sheet(doc, paper: dict, header: dict, *, answers: bool, code: str = "") -> None:
    """ورقة تظليل أسئلة الاختيار من متعدد. نسخة الطالب المسمّاة (M7.1 ب3) اسمه وشعبته في ترويستها المختصرة
    (`paper_header`) بلا خانات فارغة ولا رقم قيد، ورمز ورقته `code` بعد الشبكة كما في `AnswerSheet.vue`؛ وبلا اسم
    تبقى خانات الاسم والشعبة والرقم فارغة كما كانت."""
    rows = [
        (q["number"], q["parts"][0].get("answer_index", -1)) for q in paper["questions"] if q["kind"] == "mcq"
    ]
    if not rows:
        return
    title = f"{'مفتاح ورقة الإجابة' if answers else 'ورقة الإجابة'}: {header['title']}"
    paper_header(doc, {**header, "title": title, "instructions": ""}, compact=True, page_break=True)
    if not answers and not header.get("student"):
        student = x.make_table(doc, 1, [9.0, 4.4, 4.4], borders=None)
        for cell, text, w in zip(
            student.rows[0].cells,
            [f"اسم الطالب: {DOTS}{DOTS}", f"الشعبة: {header['section'] or DOTS}", f"الرقم: {DOTS}"],
            [9.0, 4.4, 4.4],
            strict=True,
        ):
            x.set_cell(cell, w)
            labelled(x.new_paragraph(cell, before=4, after=2), text, size=10.5)
    note = (
        "الدوائر المظلَّلة هي الإجابات الصحيحة لهذا النموذج."
        if answers
        else "ظلّل دائرة واحدة فقط لكل سؤال بقلم أزرق أو أسود. التظليل في أكثر من دائرة يُلغي الإجابة."
    )
    x.add_text(x.new_paragraph(doc, before=6, after=6), note, size=10.5, color=x.SOFT)
    columns = 2 if len(rows) > 12 else 1
    per = -(-len(rows) // columns)
    block = 5  # رقم + أربعة خيارات
    widths: list[float] = []
    for c in range(columns):
        widths += [1.2] + [1.35] * 4
        if c < columns - 1:
            widths.append(1.6)
    table = x.make_table(doc, per, widths, rtl=False, borders=None)
    for r in range(per):
        x.set_row(table.rows[r], height_cm=0.9)
        for c in range(columns):
            base = c * (block + 1)
            row = c * per + r
            for k in range(block):
                cell = table.cell(r, base + k)
                x.set_cell(cell, widths[base + k])
                if row >= len(rows):
                    x.new_paragraph(cell, after=0)
                    continue
                number, correct = rows[row]
                if k == 0:
                    x.add_text(
                        x.new_paragraph(cell, align="center", after=0, rtl=False),
                        str(number),
                        color=x.BRAND_STRONG,
                        size=11,
                        bold=True,
                    )
                    continue
                filled = answers and k - 1 == correct
                par = x.new_paragraph(cell, align="center", after=0, rtl=False)
                x.add_text(par, "●" if filled else "○", size=17, font=x.SYMBOL_FONT)
                x.add_text(par, f" {OPTION_LABELS[k - 1]}", size=9, bold=True)
    x.add_text(
        x.new_paragraph(doc, before=10),
        f"{len(rows)} سؤالًا موضوعيًا    ·    رقم النموذج {paper['seed']}",
        size=9,
        color=x.SOFT,
    )
    if code:
        sheet_code_figure(doc, code, align="left")


# أعمدة مصدر الجزء في كتاب الطالب: المفتاح وعنوانه وعرضه بالسنتيمتر؛ العناوين نفسها في AnswerKey.vue
SOURCE_COLUMNS = (("page", "الصفحة", 1.3), ("example", "المثال", 1.3), ("exercises", "التدريب", 2.2))


def _mark_text(marks: float) -> str:
    """الدرجة كما تُكتب في الجدول: 1 و0.5 و1.5، وفارغة للصفر."""
    return f"{marks:g}" if marks else ""


def _key_rows(part: dict) -> list[dict]:
    """صفوف الجزء في المفتاح: صف لكل بند من توزيع الدرجة (خطوات ثم الجواب النهائي)، أو صف واحد بلا توزيع.

    يطابق keyRows في PaperSheet.vue؛ ترقيم الخطوات متصل عبر الصفوف.
    """
    items = part.get("marking") or []
    if not items:
        return [
            {
                "steps": part.get("steps") or [],
                "start": 1,
                "marks": part.get("marks") or 0,
                "final": False,
                "plain": True,
            }
        ]
    rows, start = [], 1
    for item in items:
        rows.append(
            {
                "steps": item["steps"],
                "start": start,
                "marks": item["marks"],
                "final": item.get("final", False),
                "plain": False,
            }
        )
        start += len(item["steps"])
    return rows


KEY_TABLE_WIDTH = 17.8  # عرض جدول الحلول (سم): عمود الإجابة يأخذ ما تبقى بعد الأعمدة الأخرى


@dataclass(frozen=True)
class _KeyColumn:
    key: str
    head: str
    width: float
    per_item: bool = False  # يتكرر لكل بند من توزيع الدرجة؛ غيره خلية للجزء تمتد على صفوف بنوده


def key_label(paper: dict) -> str:
    return "دليل تقدير الدرجات" if paper["kind"] == "exam" else "مفتاح الحل"


def key_pages(
    doc, paper: dict, header: dict, *, page_break: bool = True, heading: bool = True, sources: bool = False
) -> None:
    """المفتاح بترويسة «أوراق»، أو بلا ترويسة (heading=False) حين تسبقه ترويسة قالب المدرسة.
    sources: أعمدة المصدر ثابتة ولو لم يُعرف مصدر أي جزء (مفتاح قالب المدرسة لكل مقرر، قرار المالك 2026-11-19)،
    والخانة المجهولة «—»؛ وبدونه تظهر الأعمدة متى عُرف مصدر جزء واحد."""
    if heading:
        title = f"{key_label(paper)}: {header['title']}"
        paper_header(doc, {**header, "title": title}, compact=True, page_break=page_break)
    mcq = [
        (q["number"], q["parts"][0].get("answer_index", -1))
        for q in paper["questions"]
        if q["kind"] == "mcq" and q["parts"][0].get("answer_index", -1) >= 0
    ]
    # أوراق العمل بلا درجات: لا عمود درجة فارغ، وعرضه يذهب لعمود الإجابة
    has_marks = any(part.get("marks") for question in paper["questions"] for part in question["parts"])
    if mcq:
        x.add_text(
            x.new_paragraph(doc, before=4, after=3, keep_next=True),
            "إجابات الأسئلة الموضوعية",
            color=x.BRAND_STRONG,
            size=12,
            bold=True,
        )
        per_row = min(10, len(mcq))
        chunks = [mcq[i : i + per_row] for i in range(0, len(mcq), per_row)]
        widths = [2.6] + [1.52] * per_row
        table = x.make_table(doc, len(chunks) * 2, widths, borders=x.box(6, x.RULE), align="left")
        for index, chunk in enumerate(chunks):
            for offset, (label, shade) in enumerate((("رقم السؤال", x.SHADE), ("رمز الإجابة", None))):
                r = index * 2 + offset
                x.set_row(table.rows[r])
                cell = table.cell(r, 0)
                x.set_cell(cell, widths[0], shade=x.BRAND)
                x.add_text(
                    x.new_paragraph(cell, align="center", after=0), label, size=9, bold=True, color=x.WHITE
                )
                for c in range(per_row):
                    target = table.cell(r, c + 1)
                    x.set_cell(target, widths[c + 1], shade=shade)
                    if c < len(chunk):
                        number, answer = chunk[c]
                        text = str(number) if offset == 0 else OPTION_LABELS[answer]
                        x.add_text(
                            x.new_paragraph(target, align="center", after=0, rtl=False),
                            text,
                            size=10.5,
                            bold=True,
                        )
                    else:
                        x.new_paragraph(target, after=0)
        x.spacer(doc, 8)
        x.add_text(
            x.new_paragraph(doc, before=4, after=3, keep_next=True),
            "الحلول والخطوات بدرجاتها" if has_marks else "الحلول والخطوات",
            color=x.BRAND_STRONG,
            size=12,
            bold=True,
        )
    # مع الدرجات: عمود لدرجة كل بند بعد الخطوات، وعمود لمجموع الجزء في آخر الجدول. ومع مصدر جزء واحد على الأقل
    # أعمدة المصدر الثلاثة «الصفحة» و«المثال» و«التدريب» بعد الدرس (كما في AnswerKey.vue)، مشتقة من أرقام المصدر.
    has_sources = sources or any(
        part.get("source") for question in paper["questions"] for part in question["parts"]
    )
    columns = [_KeyColumn("question", "السؤال", 1.7 if has_marks else 1.9)]
    columns.append(_KeyColumn("answer", "الإجابة والخطوات", 0.0, per_item=True))
    if has_marks:
        columns.append(_KeyColumn("mark", "الدرجة", 1.5, per_item=True))
    columns.append(_KeyColumn("lesson", "الدرس", 1.3 if has_sources else 3.1))
    if has_sources:
        columns.extend(_KeyColumn(key, head, width) for key, head, width in SOURCE_COLUMNS)
    columns.append(_KeyColumn("level", "المستوى", 1.7))
    if has_marks:
        columns.append(_KeyColumn("total", "المجموع", 1.7))
    widths = [c.width for c in columns]
    widths[1] = round(KEY_TABLE_WIDTH - sum(widths), 2)
    answer_room = widths[1] - CELL_PAD_CM  # عرض السطر في خانة «الإجابة والخطوات»
    heads = [c.head for c in columns]
    col = {c.key: index for index, c in enumerate(columns)}
    per_item = {
        index for index, c in enumerate(columns) if c.per_item
    }  # أعمدة تتكرر لكل بند؛ ما عداها خلايا الجزء
    table = x.make_table(doc, 1, widths, borders=x.box(6, x.RULE))
    for c, text in enumerate(heads):
        cell = table.cell(0, c)
        x.set_cell(cell, widths[c], shade=x.BRAND)
        x.add_text(x.new_paragraph(cell, align="center", after=0), text, size=10, bold=True, color=x.WHITE)
    x.set_row(table.rows[0], header=True)
    for question in paper["questions"]:
        for part in question["parts"]:
            rows = _key_rows(part)
            label = f"{question['number']}{(' ' + part['label']) if part.get('label') else ''}"
            built = []
            for index, entry in enumerate(rows):
                row = table.add_row()
                built.append(row)
                x.set_row(row)
                cells = row.cells
                # خلايا الجزء (السؤال والدرس والمستوى والمجموع) تمتد رأسيًا على صفوف بنوده
                merge = ("restart" if index == 0 else "continue") if len(rows) > 1 else ""
                # كل الأعمدة في الوسط أفقيًا ورأسيًا عدا الإجابة والخطوات (قرار المالك 2026-11-18)
                for c, width in enumerate(widths):
                    x.set_cell(
                        cells[c],
                        width,
                        valign="top" if c == col["answer"] else "center",
                        vmerge="" if c in per_item else merge,
                    )
                if part.get("spotting"):
                    spotting_key(cells[1], part, answer_room)
                elif entry["plain"] or entry["final"]:
                    first = None
                    if entry["final"]:
                        first = x.new_paragraph(cells[1], after=1)
                        x.add_text(first, "الجواب النهائي: ", size=10.5, bold=True, color=x.BRAND_STRONG)
                    rich(
                        cells[1],
                        part["answer"],
                        room_cm=answer_room,
                        size=10.5,
                        bold=True,
                        after=2,
                        first=first,
                    )
                for number, step in enumerate(entry["steps"], start=entry["start"]):
                    numbered_step(cells[1], number, step, room_cm=answer_room)
                # رسم الإجابة لسؤال «مثّل بيانيًا»: مع الجواب (الصف الوحيد أو صف الجواب النهائي) كما في الشاشة
                if part.get("answer_graph") and (entry["plain"] or entry["final"]):
                    graph_picture(cells[1], part["answer_graph"], compact=True, cap_cm=KEY_GRAPH_HEIGHT_CM)
                if has_marks:
                    x.add_text(
                        x.new_paragraph(cells[col["mark"]], align="center", after=0, rtl=False),
                        _mark_text(entry["marks"]),
                        size=10.5,
                    )
                if index:
                    continue
                x.add_text(
                    x.new_paragraph(cells[0], align="center", after=0),
                    label,
                    size=10.5,
                    bold=True,
                    color=x.BRAND_STRONG,
                )
                x.add_text(
                    x.new_paragraph(cells[col["lesson"]], align="center", after=0, rtl=False),
                    part.get("lesson", ""),
                    size=9,
                )
                if has_sources:
                    for key, text in source_cells(part.get("source")).items():
                        x.add_text(
                            x.new_paragraph(cells[col[key]], align="center", after=0),
                            isolate_number_ranges(text or "—"),
                            size=9,
                        )
                x.add_text(
                    x.new_paragraph(cells[col["level"]], align="center", after=0, rtl=False),
                    KEY_LEVELS.get(part.get("level", ""), ""),
                    size=9,
                    bold=True,
                )
                if has_marks:
                    x.add_text(
                        x.new_paragraph(cells[col["total"]], align="center", after=0, rtl=False),
                        str(part["marks"] or ""),
                        size=10.5,
                        bold=True,
                    )
            # بنود الجزء لا تنقسم بين صفحتين: كل صف يلحق بما بعده حتى الجواب النهائي
            for row in built[:-1]:
                x.keep_row_with_next(row)
    x.add_text(x.new_paragraph(doc, before=8), f"رقم النموذج {paper['seed']}", size=9, color=x.SOFT)


# ---------- الوثيقة ----------


def _setup(doc: Document) -> None:
    normal = doc.styles["Normal"].element
    for old in normal.findall("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rPr"):
        normal.remove(old)
    normal.append(
        parse_xml(
            f'<w:rPr {W}><w:rFonts w:ascii="{x.FONT}" w:hAnsi="{x.FONT}" w:cs="{x.FONT}" w:eastAsia="{x.FONT}"/>'
            '<w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="en-US" w:eastAsia="ar-QA" w:bidi="ar-QA"/></w:rPr>'
        )
    )
    doc.core_properties.author = "أوراق"
    doc.core_properties.language = "ar-QA"


def _configure_section(section, footer_text: str, pages: str = " NUMPAGES ") -> None:
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(1.6)
    section.top_margin, section.bottom_margin = Cm(1.5), Cm(1.8)
    section.footer_distance = Cm(0.8)
    sect_pr = section._sectPr
    if sect_pr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}bidi") is None:
        sect_pr.insert_element_before(
            parse_xml(f"<w:bidi {W}/>"), "w:rtlGutter", "w:docGrid", "w:printerSettings", "w:sectPrChange"
        )
    section.footer.is_linked_to_previous = False
    footer = section.footer
    for paragraph in list(footer.paragraphs)[1:]:
        paragraph._p.getparent().remove(paragraph._p)
    # تذييل الهوية: خط علوي، الشعار المقفل يمينًا، وسطرا الوسط: عنوان الورقة بسطر واحد ثم سطر الحقوق، ورقم الصفحة من المجموع يسارًا
    widths = [2.1, 13.4, 2.3]
    table = x.make_table(footer, 1, widths, borders={"top": x.BRAND_EDGE}, cell_margin_cm=0.05)
    x.set_row(table.rows[0])
    for cell, width in zip(table.rows[0].cells, widths, strict=True):
        x.set_cell(cell, width, valign="top")
    x.add_picture(
        x.new_paragraph(table.cell(0, 0), rtl=False, align="right", before=3, after=0, line=None),
        LOGO,
        FOOTER_LOGO_CM,
    )
    middle = x.new_paragraph(table.cell(0, 1), align="center", before=3, after=0, line=None)
    # العنوان سطر واحد دائمًا: يصغَّر الخط بطوله لأن Word لا يقلّص النص ليتسع، والمقاس يتحمّل خطًا بديلًا أعرض من Noto حين لا يُحمَّل المضمَّن
    title_size = 7.0 if len(footer_text) <= 100 else 6.0 if len(footer_text) <= 115 else 5.5
    x.add_text(middle, footer_text, size=title_size, color=x.SOFT)
    copyright_line = x.new_paragraph(table.cell(0, 1), align="center", before=0, after=0, line=None)
    x.add_text(copyright_line, f"©{NBSP}{COPYRIGHT_NAME}  ", size=7.5)
    x.add_picture(copyright_line, PHONE_ICON, PHONE_ICON_CM)
    x.add_text(copyright_line, f"  {COPYRIGHT_PHONE}", size=7.5)
    total = pages
    pages = x.new_paragraph(table.cell(0, 2), align="left", before=3, after=0, line=None)
    x.add_text(pages, "صفحة ", size=7.5)
    x.add_field(pages, " PAGE ", size=7.5)
    x.add_text(pages, " من ", size=7.5)
    x.add_field(pages, total, size=7.5)
    # الفقرة الفارغة الأصلية تسبق الجدول؛ تُحذف وتُضاف فقرة ختامية دقيقة (الحاوية تنتهي بفقرة لا بجدول)
    for paragraph in footer.paragraphs:
        paragraph._p.getparent().remove(paragraph._p)
    x.spacer(footer, 1)


def bundle_cover(doc, header: dict, bundle: dict, title: str) -> None:
    """غلاف الحزمة: ترويسة بالشعار وعنوانها من فصل مقررها ثم ملخص وفهرس الدروس ورقم الحزمة."""
    plan = bundle["plan"]
    cover = {
        **header,
        "title": title,
        "minutes": None,
        "total": 0,
        "instructions": "",
        "form": "",
    }
    paper_header(doc, cover, compact=True)
    total = sum(entry["count"] for entry in plan)
    x.add_text(
        x.new_paragraph(doc, before=6, after=8),
        f"{len(plan)} ورقة عمل، {total} مسألة، مرتبة من السهل إلى مهارات التفكير العليا.",
        size=11,
        color=x.SOFT,
    )
    x.add_text(
        x.new_paragraph(doc, after=4, keep_next=True), "الفهرس", size=13, bold=True, color=x.BRAND_STRONG
    )
    widths = [2.0, 8.6, 2.0, 5.2]
    table = x.make_table(doc, len(plan) + 1, widths, borders=x.box(6, x.RULE))
    for c, text in enumerate(["الدرس", "العنوان", "المسائل", "المستويات"]):
        x.set_cell(table.cell(0, c), widths[c], shade=x.BRAND)
        x.add_text(
            x.new_paragraph(table.cell(0, c), align="center", after=0),
            text,
            size=10,
            bold=True,
            color=x.WHITE,
        )
    x.set_row(table.rows[0], header=True)
    for r, entry in enumerate(plan, start=1):
        x.set_row(table.rows[r], height_cm=0.72)
        levels = "، ".join(
            f"{name} {entry['levels'][code]}"
            for code, name in LEVEL_NAMES.items()
            if entry["levels"].get(code)
        )
        cells = [table.cell(r, c) for c in range(4)]
        code = x.new_paragraph(cells[0], align="center", after=0, rtl=False)
        x.add_text(code, entry["lesson"], size=10.5, bold=True, color=x.BRAND_STRONG)
        x.add_text(x.new_paragraph(cells[1], after=0), entry["title"], size=10.5)
        count = x.new_paragraph(cells[2], align="center", after=0, rtl=False)
        x.add_text(count, str(entry["count"]), size=10.5)
        x.add_text(x.new_paragraph(cells[3], after=0), levels, size=9.5, color=x.SOFT)
    x.add_text(x.new_paragraph(doc, before=10), f"رقم الحزمة {bundle['seed']}", size=9, color=x.SOFT)


SCHOOL_KINDS = ("exam", "worksheet")


def build_docx(payload: dict[str, Any]) -> bytes:
    """الحمولة هي PdfIn.dict(): papers وprofile وdate وsection وshow_key وbubble، وbundle لحزمة أوراق العمل. وحمولة
    بطاقات الطلاب بأسمائهم (`package` ببطاقاته، M7.1) يبنيها الخادم وحده ولها بانيها."""
    if payload.get("package"):
        from .exit_cards import cards_docx  # محليًّا: exit_cards يستورد مساعدات هذه الوحدة

        return cards_docx(payload)
    papers = payload["papers"]
    profile = payload["profile"]
    bundle = payload.get("bundle")
    multi = len(papers) > 1 and not bundle
    # قالب المدرسة للاختبار وورقة العمل (وأوراق الحزمة)؛ الاختبار القصير يبقى بإخراج «أوراق»
    school_template = payload.get("template") == "school" and any(p["kind"] in SCHOOL_KINDS for p in papers)
    doc = school.new_document() if school_template else Document()
    _setup(doc)
    x.embed_fonts(doc)
    students = payload.get("students") or [""] * len(papers)
    codes = payload.get("codes") or []
    keys = payload.get("keys") or []  # مفتاح كل نموذج مرة بعد نسخ الطلاب (M7.1 ب2)
    copies = bool(payload.get("copies"))
    # نسخ الطلاب: كل نسخة وقسم المفاتيح يبدأ صفحة فردية فيبدأ ورقة جديدة على الوجهين (Word يضيف الفراغ بنفسه، والترقيم
    # متصل فالفردية فردية الورقة؛ `blank_after` في PDF)
    new_section = WD_SECTION.ODD_PAGE if copies else WD_SECTION.NEW_PAGE
    headers = [
        header_of(p, profile, payload.get("date", ""), payload.get("section", ""), multi, student, copies)
        for p, student in zip(papers, students, strict=True)
    ]
    if payload.get("key_only"):
        # المفتاح وحده في ملف مستقل: لكل نموذج أو ورقة ترويسة قالب المدرسة ثم جداول المفتاح
        for index, (paper, header) in enumerate(zip(papers, headers, strict=True)):
            if school_template:
                school.key_header(doc, paper, header, key_label(paper), first=index == 0)
                key_pages(doc, paper, header, heading=False, sources=True)
            else:
                if index == 0:
                    _configure_section(doc.sections[0], "مفتاح الحل")
                key_pages(doc, paper, header, page_break=bool(index))
            if payload.get("bubble") and not bundle and any(q["kind"] == "mcq" for q in paper["questions"]):
                answer_sheet(doc, paper, header, answers=True)
    elif bundle and school_template:
        # الحزمة بقالب المدرسة: كل ورقة قسم بترويسة القالب وترقيمها، بلا غلاف «أوراق» وفهرسه
        for index, (paper, header) in enumerate(zip(papers, headers, strict=True)):
            school.worksheet_sheet(doc, paper, header, first=index == 0, last=index == len(papers) - 1)
    elif bundle:
        # الحزمة قسم واحد بتذييل واحد: غلاف بفهرس، ثم كل ورقة تبدأ صفحة جديدة
        # عنوان الحزمة يختمه الخادم على أوراقها من فصل مقرر جدولها (services.bundle_title)، لا نص ثابت هنا
        title = papers[0]["bundle_title"]
        _configure_section(doc.sections[0], title)
        bundle_cover(doc, headers[0], bundle, title)
        for paper, header in zip(papers, headers, strict=True):
            sheet(doc, paper, header, page_break=True)
    else:
        for index, (paper, header) in enumerate(zip(papers, headers, strict=True)):
            if school_template and paper["kind"] == "exam":
                # قالب المدرسة: الغلاف من ملف القالب والأسئلة في أطره، بقسم وترقيم لكل نموذج
                school.exam_sheet(doc, paper, header, duration_label(header["minutes"]), first=index == 0)
                if payload.get("bubble") and any(q["kind"] == "mcq" for q in paper["questions"]):
                    answer_sheet(doc, paper, header, answers=False)
                continue
            if school_template and paper["kind"] == "worksheet":
                school.worksheet_sheet(doc, paper, header, first=index == 0)
                continue
            section = doc.sections[0] if index == 0 else doc.add_section(new_section)
            footer = (
                " – ".join(v for v in (header["subject"], header["title"], short_grade(header["grade"])) if v)
                if paper["kind"] == "exam"
                else header["title"]
            )
            _configure_section(section, footer)
            sheet(doc, paper, header)
            code = codes[index]["code"] if codes else ""
            if code:
                # رمز ورقة الطالب (M7.1 ب) بعد ختامها عند طرف السطر كما في صفحة الطباعة
                sheet_code_figure(doc, code, align="left")
            if payload.get("bubble") and any(q["kind"] == "mcq" for q in paper["questions"]):
                answer_sheet(doc, paper, header, answers=False, code=code)  # ورقة تظليل النسخة برمزها (ب3)
    # ملف الأسئلة بقالب المدرسة بلا مفتاح: المفتاح ملفه المستقل (key_only). ونسخ الطلاب مفتاح كل نموذج مرة بلا اسم
    keyed = []
    if keys:
        date, section_name = payload.get("date", ""), payload.get("section", "")
        keyed = [(k, header_of(k, profile, date, section_name, True, forms=True)) for k in keys]
    elif payload.get("show_key"):
        keyed = list(zip(papers, headers, strict=True))
    if keyed and not school_template and not payload.get("key_only"):
        section = doc.add_section(new_section)
        _configure_section(section, "مفتاح الحل")
        for index, (paper, header) in enumerate(keyed):
            # القسم الجديد يبدأ صفحة بنفسه؛ فاصل الصفحة قبل الترويسة لما بعد المفتاح الأول فقط
            key_pages(doc, paper, header, page_break=bool(index))
            if payload.get("bubble") and not bundle and any(q["kind"] == "mcq" for q in paper["questions"]):
                answer_sheet(doc, paper, header, answers=True)
    _ = (Pt, to_omml)
    return document_bytes(doc)


def branded_document(footer_text: str):
    """مستند «أوراق» فارغ بخطه المضمَّن وتذييل الهوية، لملف Word خارج الأوراق (صفحة سير الحصة في حزمة المعلم البديل)."""
    doc = Document()
    _setup(doc)
    x.embed_fonts(doc)
    _configure_section(doc.sections[0], footer_text)
    return doc


def document_bytes(doc) -> bytes:
    """الملف النهائي: أول فقرة فارغة من python-docx قبل إضافة أي شيء تُحذف إن كانت فارغة تمامًا، وتُرقَّم الأشكال."""
    body = doc.element.body
    first = body[0]
    if first.tag.endswith("}p") and len(first) == 0:
        body.remove(first)
    x.number_shapes(doc)
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()
