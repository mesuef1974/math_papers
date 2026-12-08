"""بصمة رسوم كل صيغ المقررات ببذور ثابتة: تثبت أن إضافة المنطقة والمحور لم تغيّر رسمًا قائمًا بايتًا ببايت."""

from __future__ import annotations

import hashlib
import json
import random

from apps.papers.domain.generators import REGISTRY

SEEDS = (0, 1, 2)


def form_digest(fn) -> str | None:
    """بصمة (graph, option_graphs, answer_graph) لبذور SEEDS كما يعيدها `as_dict`؛ None لصيغة لا رسم لها."""
    drawn = []
    for seed in SEEDS:
        try:
            problem = fn(random.Random(seed))  # noqa: S311
        except Exception as error:  # noqa: BLE001 - رفض البذرة نتيجة حتمية تدخل البصمة
            drawn.append(type(error).__name__)
            continue
        drawn.append([problem.graph, list(problem.option_graphs), problem.answer_graph])
    if all(isinstance(item, str) or (item[0] is None and not item[1] and item[2] is None) for item in drawn):
        return None
    text = json.dumps(drawn, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def fingerprints() -> dict[str, str]:
    found = {}
    for (course, lesson), fns in sorted(REGISTRY.items()):
        for fn in fns:
            digest = form_digest(fn)
            if digest is not None:
                found[f"{course}/{lesson}/{fn.__name__}"] = digest
    return found
