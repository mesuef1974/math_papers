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


APPROVALS: dict[str, Approval] = {}
