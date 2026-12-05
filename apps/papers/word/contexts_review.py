"""ملف مراجعة صياغة قوالب السياق في Word (M8.2، قرار المالك 2026-12-05): ما يعتمده المالك قبل ظهور أي قالب.

لكل قالب: درسه وصيغته وحدود أعداده وبصمة صياغته، ثم كل مشهد بعيّنته المقالية والموضوعية وخطوة نمذجته (نص المشهد بلا
أعداده واحد لكل نوع، فالعيّنة تعرض كل ما قد يراه الطالب)، ثم مسألتان مولَّدتان بجوابهما. المعادلات أصلية بمحرك ورقة
العمل نفسه (`builder.rich`)، والمحتوى حتمي لمدخله.
"""

from __future__ import annotations

import random
from collections.abc import Sequence

from apps.papers.domain.contexts import Context, generate_in, is_approved, masked, specimen, wording_digest
from apps.papers.word import ooxml as x
from apps.papers.word.builder import branded_document, document_bytes, rich

ROOM_CM = 16.0  # عرض سطر المحتوى
TEXT_PT, SMALL_PT = 11, 10
EXAMPLE_SEEDS = {"essay": 1, "mcq": 2}  # بذرتا المسألتين المولَّدتين
KIND_LABELS = {"essay": "مقالية", "mcq": "اختيار من متعدد"}
SAME_STEM = "النص المقالي نفسه (لا فعل إنشائي فيه)"
GUIDE = (
    "لكل قالب: درسه وصيغته وحدود أعداده وبصمة صياغته، ثم كل مشهد بنصه المقالي والموضوعي وخطوة النمذجة، ثم مسألتان "
    "مولَّدتان بجوابهما. أعداد المشاهد عيّنة تتغير مع كل مسألة، والجواب والمستوى كما في الصيغة حرفيًا. الاعتماد "
    "يُحفظ بالبصمة، فأي تعديل لاحق في النص أو الحدود يعيد القالب مسودة حتى يُعتمد من جديد."
)


def _heading(doc, text: str, size: float = 13) -> None:
    x.add_text(
        x.new_paragraph(doc, before=8, after=3, keep_next=True),
        text,
        size=size,
        bold=True,
        color=x.BRAND_STRONG,
    )


def _labelled(doc, label: str, text: str) -> None:
    paragraph = x.new_paragraph(doc, after=2)
    x.add_text(paragraph, f"{label}: ", size=TEXT_PT, bold=True)
    rich(doc, text, room_cm=ROOM_CM, size=TEXT_PT, first=paragraph, after=2)


def _bounds(context: Context) -> str:
    return "، ".join(f"${name}$ من ${low}$ إلى ${high}$" for name, (low, high) in context.bounds.items())


def _context(doc, number: int, context: Context) -> None:
    _heading(doc, f"القالب {number}: {context.name}")
    status = "معتمد" if is_approved(context) else "مسودة"
    x.add_text(
        x.new_paragraph(doc, after=2),
        f"الدرس {context.lesson} — الصيغة {context.variant} — البصمة {wording_digest(context)} — {status}",
        size=SMALL_PT,
        color=x.SOFT,
    )
    _labelled(doc, "حدود الأعداد", _bounds(context))
    for scene in range(len(context.scenes)):
        _heading(doc, f"المشهد {scene + 1}", size=11.5)
        essay, mcq = specimen(context, scene, "essay"), specimen(context, scene, "mcq")
        _labelled(doc, "النص المقالي", essay.stem_for("essay"))
        if masked(mcq.stem_for("mcq")) == masked(essay.stem_for("essay")):
            _labelled(doc, "النص الموضوعي", SAME_STEM)
        else:
            _labelled(doc, "النص الموضوعي", mcq.stem_for("mcq"))
        _labelled(doc, "خطوة النمذجة", essay.steps[0])
    _heading(doc, "مسألتان مولَّدتان", size=11.5)
    for kind, seed in EXAMPLE_SEEDS.items():
        problem = generate_in(context, random.Random(seed), kind)  # noqa: S311 بذرة عيّنة لا سرّ
        _labelled(doc, f"مسألة {KIND_LABELS[kind]}", problem.stem_for(kind))
        _labelled(doc, "الجواب", problem.answer)
        if kind == "mcq":
            _labelled(doc, "البدائل الخاطئة", " | ".join(problem.wrong))
        _labelled(doc, "خطوة النمذجة", problem.steps[0])


def review_document(contexts: Sequence[Context], batch: str) -> bytes:
    doc = branded_document(f"مراجعة قوالب السياق — {batch}")
    x.add_text(
        x.new_paragraph(doc, after=4),
        f"مراجعة صياغة قوالب السياق القطري — {batch}",
        size=16,
        bold=True,
        color=x.BRAND,
    )
    x.add_text(x.new_paragraph(doc, after=6), GUIDE, size=SMALL_PT)
    for number, context in enumerate(contexts, start=1):
        _context(doc, number, context)
    return document_bytes(doc)
