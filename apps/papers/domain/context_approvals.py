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
_BATCH_2 = "المالك 2026-12-05، الدفعة 2 (الوحدة 2)"
_BATCH_3 = "المالك 2026-12-05، الدفعة 3 (الوحدة 3)"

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
    # 2.1
    "water_reaches_mark": Approval("6fff1d3d6d562d68", _BATCH_2),
    # 2.2
    "feet_and_axis_in_context": Approval("5dd9f127f3108919", _BATCH_2),
    "kicked_ball_rule": Approval("603c3cb5c00c9c52", _BATCH_2),
    # 2.3
    "square_side_as_radical": Approval("f6944315299d2a20", _BATCH_2),
    # 2.5
    "lowest_point_by_completing_square": Approval("b68e1dab36f5bee1", _BATCH_2),
    # 2.6
    "water_surface_crossings": Approval("dbd584427e06e8d6", _BATCH_2),
    # 2.7
    "equal_times_at_two_speeds": Approval("82e95b0461cdcde3", _BATCH_2),
    # 2.8
    "rope_or_tunnel_crossing": Approval("0e67859ff32ac6cb", _BATCH_2),
    # 2.9
    "interval_in_context": Approval("288d3ed1fb54b006", _BATCH_2),
    # 2.10
    "home_in_service_area": Approval("33f039af2d5762e9", _BATCH_1),
    "reach_center_and_radius": Approval("2b0c5c5c62ee13e5", _BATCH_2),
    "roundabout_edge": Approval("d796f1cb808333fd", _BATCH_2),
    "service_circle": Approval("6badfca008ae15c5", _BATCH_1),
    # 3.3
    "enlarged_logo_side": Approval("617e6d8b0ac609fb", _BATCH_3),
    "trim_around_enlarged_triangle": Approval("2e694a62ecd2a9dd", _BATCH_3),
    # 3.4
    "cardboard_cut_segment": Approval("ad53689cc7f92ed5", _BATCH_3),
    "corner_shelf_distance": Approval("a4e630848b285862", _BATCH_3),
    "edge_of_cut_board": Approval("d8d9bfd80606294b", _BATCH_3),
    # 3.5
    "easel_crossbar": Approval("b2efe0b02db0d64a", _BATCH_3),
    "glass_cut_parallel": Approval("1425f6bdd312b0d4", _BATCH_3),
    "pennant_stripe": Approval("61782906f0c3124d", _BATCH_3),
    "sadu_ribbon_triangle": Approval("cab322579a11dc49", _BATCH_3),
}
