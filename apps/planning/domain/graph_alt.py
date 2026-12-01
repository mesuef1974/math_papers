"""النص البديل لرسم البند بنوع مسار عرضه: المصدر الواحد لشريحة العرض وملف التحضير.

«شكل هندسي» لكل kind = "triangle" (مثلثات وقواطع ومستطيل). القوالب تدخل `deck.PERIOD_TEXT` فيقيسها S13.
"""

from __future__ import annotations

from apps.papers.domain.bidi import isolate_number_ranges
from apps.papers.domain.graphs import is_number_line, is_triangle

GRAPH_ALT_TEXT = {
    "graph_plane_alt": "مستوى إحداثي",
    "graph_number_line_alt": "خط أعداد",
    "graph_figure_alt": "شكل هندسي",
}


def graph_alt(graph: dict) -> str:
    shape = "number_line" if is_number_line(graph) else "figure" if is_triangle(graph) else "plane"
    return isolate_number_ranges(GRAPH_ALT_TEXT[f"graph_{shape}_alt"])
