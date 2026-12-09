"""بصمات رسوم ثابتة خارج `REGISTRY` (`graph_fixed.FIXED`): `as_dict` وPNG بالمقياسين مع أبعاد الصورة.

قيست على رأس origin/main (4d2d4a8) قبل أي تعديل في الشيفرة لبطاقة «قطع وأسهم متجهات وتسميات نقاط وقوس زاوية». تمدّد
`test_graph_fingerprints.py` و`test_graph_png_pins.py` لما لا تسجله صيغة (منطقة ومحور دوران واسما المحورين)، وتبقى كما هي
بعد البطاقة: كل رسم قائم بايتًا ببايت.
"""

import hashlib
import json

from apps.papers.tests.graph_fixed import FIXED
from apps.papers.word.graph_png import render_graph

# قيست على رأس origin/main 4d2d4a8 قبل أي تعديل في الشيفرة  # pragma: allowlist secret
PINS = {
    "plain": ("f22db024e20ffce1", "d014f978d5de77b384f6525f00f9c8e0682828eda91d11299509612b9ba80c62"),  # pragma: allowlist secret
    "shaded": ("065c2445efd33a80", "a6f60fa5f49b78c52fce06189589d3595c651f6363f3a05494cb299391825d2f"),  # pragma: allowlist secret
    "named": ("f2964ccd8185fd3d", "db59343aa0662f403f286a6df8065745b8d1a1b494282450ba647d72dadd0fec"),  # pragma: allowlist secret
    "named_rotation": ("0dd486b0f179b1cf", "b22a4b6026aabd9276196c85e03e4963622cdbed3d975c495d83c7c3c4cdbff0"),  # pragma: allowlist secret
}  # fmt: skip


def _measure(graph: dict) -> tuple[str, str]:
    text = json.dumps(graph, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    h = hashlib.sha256()
    for compact in (False, True):
        png, width, height = render_graph(graph, compact)
        h.update(png)
        h.update(f"{width}x{height}".encode())
    return hashlib.sha256(text.encode()).hexdigest()[:16], h.hexdigest()


def test_fixed_graphs_are_byte_identical_to_main():
    assert FIXED.keys() == PINS.keys()
    assert {name: _measure(graph) for name, graph in FIXED.items() if _measure(graph) != PINS[name]} == {}
