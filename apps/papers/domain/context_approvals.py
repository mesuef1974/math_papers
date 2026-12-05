"""اعتماد المالك لصياغة قوالب السياق (M8.2، قرار المالك 2026-12-05): اسم القالب وبصمة صياغته التي رآها.

البصمة من `contexts.wording_digest` كما طبعها أمر `contexts_review` في ملف المراجعة الذي اعتمده المالك. القالب الذي
تغيّرت صياغته أو حدوده بعد اعتماده لا يطابق بصمته فيعود مسودة، ويفشل `test_approvals_match_current_wording` باسمه
حتى يُعاد اعتماده أو يُحذف سطره.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Approval:
    digest: str
    note: str  # من اعتمد ومتى وفي أي دفعة


_BATCH_1 = "المالك 2026-12-05، الدفعة 1 (الوحدة 1 والقالبان القائمان في 2.10)"

APPROVALS: dict[str, Approval] = {
    # 1.1
    "arch_through_point": Approval("e7f7aacd0610fcbe", _BATCH_1),
    "span_rule_from_table": Approval("c806331277c32c23", _BATCH_1),
    # 1.2
    "jet_mirror_point": Approval("3035a0d0e3024f53", _BATCH_1),
    "peaked_path_vertex": Approval("2fe32a8eb9ba0fba", _BATCH_1),
    "rule_from_vertex_in_context": Approval("b36b1fb6c7f01ee4", _BATCH_1),
    # 1.3
    "compare_peaks_in_context": Approval("520dd058ed6deeb4", _BATCH_1),
    "peak_from_standard_form": Approval("0ae8c652feb745c8", _BATCH_1),
    "turning_point_in_context": Approval("8e666b34e58c40a1", _BATCH_1),
    # 2.10
    "home_in_service_area": Approval("33f039af2d5762e9", _BATCH_1),
    "service_circle": Approval("6badfca008ae15c5", _BATCH_1),
}
