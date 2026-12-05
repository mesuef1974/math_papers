"""بطاقات الخروج بأسماء الشعبة في Word (M7.1): بطاقة لكل طالب باسمه، وبجانبها QR ورقته وتحته نص الرمز نفسه.

الحمولة حمولة صفحة الطباعة نفسها (`apps/planning/exit_cards.payload`): ورقة بطاقة الخروج من لقطة الباقة و`cards` بطالب
ورمز لكل بطاقة، فالبند ونص الرمز واحد في PDF وWord. البطاقة جدول من صف واحد لا ينقسم بين صفحتين: المحتوى يمينًا
(العنوان والاسم والشعبة، ثم السؤال ورسمه وبدائله بحروف البنود العربية كما في العرض وإدخال النتائج)، والرمز يسارًا.
QR صورة PNG من segno (`sheet_code.qr_png`)، ونص الرمز فقرة لاتينية خارج `isolate_number_ranges`: يُقرأ من نص الملف كما هو."""

from __future__ import annotations

from typing import Any

from .. import sheet_code
from . import ooxml as x
from .builder import (
    CONTENT_CM,
    OPTION_MARGIN_CM,
    OPTION_MARK_CM,
    branded_document,
    document_bytes,
    graph_picture,
    option_value,
    rich,
)

LETTERS = ("أ", "ب", "ج", "د")  # حروف بنود الفحص والخروج: `OPTION_LETTERS` في planning/domain/check_items.py
CODE_COLUMN_CM = 3.6
QR_CM = 2.8
CODE_PT = 6.5
CARD_PAD_CM = 0.25
CONTENT_COLUMN_CM = CONTENT_CM - CODE_COLUMN_CM
DASHED = {"val": "dashed", "sz": 6, "color": x.RULE}
CARD_EDGES = {"top": DASHED, "left": DASHED, "bottom": DASHED, "right": DASHED, "insideV": x.NONE}
GRAPH_CM = 4.2
OPTION_GRAPH_CM = 3.4


def _options(cell, entry: dict[str, Any]) -> None:
    """البدائل صفّان من اليمين (أ ثم ب): خلية الحرف ثم خلية القيمة باتجاه محتواها (`option_value`) عند يمينها."""
    options = entry["options"]
    width = (CONTENT_COLUMN_CM - 2 * CARD_PAD_CM) / 2
    rows = (len(options) + 1) // 2
    table = x.make_table(
        cell,
        rows,
        [OPTION_MARK_CM, width - OPTION_MARK_CM] * 2,
        borders=None,
        align="center",
        cell_margin_cm=OPTION_MARGIN_CM,
    )
    valign = "top" if entry.get("option_graphs") else "center"
    for r in range(rows):
        x.set_row(table.rows[r])
        for c in range(2):
            index = r * 2 + c
            mark, value = table.cell(r, c * 2), table.cell(r, c * 2 + 1)
            x.set_cell(mark, OPTION_MARK_CM, valign=valign)
            x.set_cell(value, width - OPTION_MARK_CM, valign=valign)
            if index >= len(options):
                x.new_paragraph(mark, after=0)
                x.new_paragraph(value, after=0)
                continue
            par = x.new_paragraph(mark, align="right", after=2)
            x.add_text(par, "☐ ", size=11, font=x.SYMBOL_FONT)
            x.add_text(par, f"{LETTERS[index]})", size=11, bold=True, color=x.BRAND_STRONG)
            option_value(
                value,
                index,
                entry,
                keep_next=False,
                graph_cm=OPTION_GRAPH_CM,
                room_cm=width - OPTION_MARK_CM - 2 * OPTION_MARGIN_CM,
                after=2,
                align="right",  # القيمة تلاصق حرفها عن يمينها لا حرف البديل الذي يليها
            )


def _code(cell, code: str) -> None:
    x.add_picture(
        x.new_paragraph(cell, rtl=False, align="center", after=1, line=None), sheet_code.qr_png(code), QR_CM
    )
    x.add_text(x.new_paragraph(cell, rtl=False, align="center", after=0, line=None), code, size=CODE_PT)


def _card(doc, head: str, section: str, entries: list[dict[str, Any]], card: dict[str, Any]) -> None:
    table = x.make_table(
        doc, 1, [CONTENT_COLUMN_CM, CODE_COLUMN_CM], borders=CARD_EDGES, cell_margin_cm=CARD_PAD_CM
    )
    x.set_row(table.rows[0])  # لا تنقسم البطاقة بين صفحتين
    content, code = table.cell(0, 0), table.cell(0, 1)
    x.set_cell(content, CONTENT_COLUMN_CM, valign="top")
    x.set_cell(code, CODE_COLUMN_CM, valign="top")
    x.add_text(x.new_paragraph(content, after=1), head, size=10.5, bold=True, color=x.BRAND_STRONG)
    who = x.new_paragraph(content, after=3)
    x.add_text(who, "الاسم: ", size=10, bold=True, color=x.BRAND_STRONG)
    x.add_text(who, card["student"], size=10)
    # فاصل ثابت لا جدولة: مسافة الجدولة تضيق حتى تكاد تختفي حين يقترب الاسم الطويل من موقفها. مسافات عادية في
    # جريها وحدها: المسافة الواسعة (U+2003) ليست في خط الورقة فيُبدَّل خط جريها كله ومعه «الشعبة»
    x.add_text(who, " " * 6, size=10)
    x.add_text(who, "الشعبة: ", size=10, bold=True, color=x.BRAND_STRONG)
    x.add_text(who, section, size=10)
    room = CONTENT_COLUMN_CM - 2 * CARD_PAD_CM
    for entry in entries:
        rich(content, entry["stem"], room_cm=room, size=11, after=2)
        if entry.get("graph"):
            graph_picture(content, entry["graph"], True, cap_cm=GRAPH_CM)
        if entry.get("options"):
            _options(content, entry)
    _code(code, card["code"])
    x.spacer(doc, 6)


def cards_docx(payload: dict[str, Any]) -> bytes:
    """ملف Word لبطاقات الطلاب: كل ورقة في الحمولة بطاقاتها بترتيبها، بطاقة لكل طالب."""
    package = payload["package"]
    section = payload.get("section", "")
    sheets = [sheet for sheet in package["sheets"] if sheet.get("cards")]
    if not sheets:
        raise ValueError("Word الباقة لبطاقات الطلاب بأسمائهم وحدها")
    footer = f"{sheets[0]['title']} — الدرس {package['lesson']} (الحصة {package['k']})"
    doc = branded_document(footer)
    for sheet in sheets:
        head = f"{sheet['title']} — الدرس {package['lesson']}، الحصة {package['k']}"
        for card in sheet["cards"]:
            _card(doc, head, section, sheet["entries"], card)
    return document_bytes(doc)
