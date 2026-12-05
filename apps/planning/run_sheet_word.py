"""صفحة سير الحصة للمعلم البديل في Word بهوية «أوراق» (خطها المضمَّن وتذييلها)، من `domain.run_sheet.RunSheet`.

العنوان ثم الهدفان مرقّمين، ثم جدول المراحل: المرحلة والزمن وما يُفعل وما يوزَّع، والأعمدة موسَّطة عدا عمود ما يُفعل
(خطواته من بداية السطر)، ثم الواجب والملاحظات. ورسم كل سؤال في خلية مرحلته تحت نصها بإخراج ورقة التحضير نفسه
(`prep_word._add_graphs`: يُصغَّر بعرض الخلية، والخيارات بحروفها). الأحجام هنا لصفحة واحدة لحصة الدرس، ولم تُقس
بإخراج Word. محتوى الوثيقة حتمي لمدخله (والملف المضغوط يختم وقت الحفظ).
"""

from __future__ import annotations

from apps.papers.word import ooxml as x
from apps.papers.word.builder import branded_document, document_bytes

from .domain.run_sheet import TITLE, RunSheet, objectives_label
from .prep_word import _add_graphs  # المصدر الواحد لرسم السؤال في خلية Word

HEADER = ("المرحلة", "الزمن", "ما يُفعل", "ما يوزَّع")
WIDTHS = (3.3, 1.5, 9.4, 3.6)  # سم، مجموعها عرض محتوى الصفحة
TEXT_PT, SMALL_PT = 10, 9


def run_sheet_filename(run: RunSheet) -> str:
    return f"سير الحصة {run.lesson} الحصة {run.k}.docx"


def _heading(doc, text: str) -> None:
    x.add_text(
        x.new_paragraph(doc, before=6, after=3, keep_next=True),
        text,
        size=12,
        bold=True,
        color=x.BRAND_STRONG,
    )


def _table(doc, run: RunSheet) -> None:
    table = x.make_table(doc, len(run.rows) + 1, list(WIDTHS), borders=x.box(6, x.RULE))
    x.set_row(table.rows[0], header=True)
    for c, (label, width) in enumerate(zip(HEADER, WIDTHS, strict=True)):
        cell = table.cell(0, c)
        x.set_cell(cell, width, shade=x.BRAND)
        x.add_text(
            x.new_paragraph(cell, align="center", after=0), label, size=SMALL_PT, bold=True, color=x.WHITE
        )
    for r, row in enumerate(run.rows, start=1):
        x.set_row(table.rows[r])
        stage, minutes, tasks, hand_outs = (table.cell(r, c) for c in range(len(HEADER)))
        for cell, width in zip((stage, minutes, tasks, hand_outs), WIDTHS, strict=True):
            x.set_cell(cell, width, shade=x.SHADE if cell is stage else None)
        x.add_text(x.new_paragraph(stage, align="center", after=0), row.stage, size=SMALL_PT, bold=True)
        x.add_text(x.new_paragraph(minutes, align="center", after=0), f"{row.minutes} د", size=SMALL_PT)
        for task in row.tasks or ("—",):
            x.add_text(x.new_paragraph(tasks, align="right", after=1), task, size=SMALL_PT)
        _add_graphs(table, tasks._tc, row.graphs)
        x.add_text(
            x.new_paragraph(hand_outs, align="center", after=0),
            "، ".join(row.hand_outs) or "—",
            size=SMALL_PT,
        )


def run_sheet_docx(run: RunSheet) -> bytes:
    doc = branded_document(f"{TITLE}: {run.heading}")
    x.add_text(x.new_paragraph(doc, align="center", after=2), TITLE, size=15, bold=True, color=x.BRAND)
    x.add_text(x.new_paragraph(doc, align="center", after=0), run.heading, size=12, bold=True)
    x.add_text(x.new_paragraph(doc, align="center", after=4), run.period, size=TEXT_PT, color=x.SOFT)
    if run.objectives:
        count = len(run.objectives)
        _heading(doc, "الهدفان" if count == 2 else objectives_label(count))
        for number, text in enumerate(run.objectives, start=1):
            x.add_text(x.new_paragraph(doc, after=2), f"{number}- {text}", size=TEXT_PT)
    _heading(doc, "سير الحصة وما يوزَّع")
    _table(doc, run)
    if run.homework:
        x.add_text(
            x.new_paragraph(doc, before=6, after=2), f"الواجب: {run.homework}", size=TEXT_PT, bold=True
        )
    for note in run.notes:
        x.add_text(x.new_paragraph(doc, after=2), note, size=SMALL_PT, color=x.SOFT)
    return document_bytes(doc)
