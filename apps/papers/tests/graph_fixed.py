"""رسوم ثابتة خارج `REGISTRY` تغطي ما لا تسجله صيغة بعد: منحنى بنقطة ومستقيم مساعد، ومنطقة ومحور دوران، واسما المحورين.

بصماتها (`as_dict` وPNG بالمقياسين) في `test_graph_fixed_pins.py`، مقيسة على رأس origin/main قبل أي تعديل في الشيفرة.
"""

from __future__ import annotations

import sympy as sp

from apps.papers.domain.graphs import Graph, Window

_X = sp.Symbol("x", real=True)

FIXED = {
    "plain": (
        Graph(Window(-5, 5, -5, 5))
        .add_curve(_X**2 - 3, -3, 3)
        .add_dot(1, -2)
        .add_dot(-2, 1, False)
        .add_line(1, (0, 1))
    ).as_dict(),
    "shaded": (
        Graph(Window(-5, 5, -5, 5)).add_curve(_X, -4, 4).add_region(_X, 0, 1, 4).add_axis("y", -2)
    ).as_dict(),
    "named": (
        Graph(Window(-5, 5, -5, 5), label="", axis_names=("حقيقي", "تخيلي"))
        .add_curve(_X, -4, 4)
        .add_dot(2, 2)
    ).as_dict(),
    "named_rotation": (
        Graph(Window(-4, 4, -3, 3), label="", axis_names=("حقيقي", "تخيلي"))
        .add_curve(_X, -2, 2)
        .add_axis("x", 1)
    ).as_dict(),
}
