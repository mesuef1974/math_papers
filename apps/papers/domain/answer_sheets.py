"""أيّ أوراق الحمولة تُطبع لها ورقة تظليل (M7.2 ب): مصدر واحد يقرؤه باني Word وحارس حمولة الطباعة `PdfIn`.

الحمولة قاموس `PdfIn.dict()`. لا ورقة تظليل بلا `bubble` ولا في الحزمة (PDF وWord). وفي قالب المدرسة (Word وحده؛
لا يرسل العميل `template` في طلب PDF) لا ورقة لورقة العمل ولا مفتاح بعد ملف الأسئلة، والمفتاح المستقل `key_only`
مفتاح ورقة تظليل لكل ورقة. وبلا قالب المدرسة: ورقة لكل ورقة فيها موضوعي، ومفتاح ورقة لكل ورقة مفتاحية (`keys`
نسخ الطلاب، أو الأوراق نفسها مع `show_key`) كما ترسمها `PaperSet.vue`. نقية بلا Django.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

SCHOOL_KINDS = ("exam", "worksheet")  # ما يأخذ قالب المدرسة؛ الاختبار القصير يبقى بإخراج «أوراق»


@dataclass(frozen=True)
class SheetPlan:
    papers: frozenset[int]  # مواضع `papers` التي تليها ورقة تظليل الطالب
    keys: frozenset[int]  # مواضع الأوراق المفتاحية (`keyed_papers`) التي يليها مفتاح ورقة التظليل


def has_mcq(paper: Mapping) -> bool:
    return any(q["kind"] == "mcq" for q in paper["questions"])


def rows(paper: Mapping) -> list[tuple[int, int]]:
    """(رقم السؤال، رقم الخيار الصحيح أو -1) لكل سؤال موضوعي بترتيبه: الخانة i للسؤال i."""
    return [
        (q["number"], q["parts"][0].get("answer_index", -1) if q["parts"] else -1)
        for q in paper["questions"]
        if q["kind"] == "mcq"
    ]


def school_template(payload: Mapping) -> bool:
    return payload.get("template") == "school" and any(p["kind"] in SCHOOL_KINDS for p in payload["papers"])


def keyed_papers(payload: Mapping) -> Sequence[Mapping]:
    """الأوراق التي يُطبع مفتاحها بعد الأسئلة: مفاتيح نسخ الطلاب، أو الأوراق نفسها مع `show_key`؛ والمفتاح المستقل
    (`key_only`) مفتاح أوراقه نفسها."""
    if payload.get("key_only"):
        return payload["papers"]
    return payload.get("keys") or (payload["papers"] if payload.get("show_key") else [])


def plan(payload: Mapping) -> SheetPlan:
    if not payload.get("bubble") or payload.get("bundle"):
        return SheetPlan(frozenset(), frozenset())
    papers = payload["papers"]
    keyed = keyed_papers(payload)
    keys = frozenset(i for i, paper in enumerate(keyed) if has_mcq(paper))
    if payload.get("key_only"):
        return SheetPlan(frozenset(), keys)
    school = school_template(payload)
    sheets = frozenset(
        i
        for i, paper in enumerate(papers)
        if has_mcq(paper) and not (school and paper["kind"] == "worksheet")
    )
    return SheetPlan(sheets, frozenset() if school else keys)


def sheet_papers(payload: Mapping) -> list[Mapping]:
    """كل ورقة يُطبع لها إطار تظليل (للطالب أو مفتاحًا) بترتيب الملف، لحارس الحمولة."""
    chosen = plan(payload)
    keyed = keyed_papers(payload)
    return [payload["papers"][i] for i in sorted(chosen.papers)] + [keyed[i] for i in sorted(chosen.keys)]
