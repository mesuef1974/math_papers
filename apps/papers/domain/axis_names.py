"""اسما محوري الرسم الإحداثي (أفقي، رأسي) مثل «حقيقي» و«تخيلي» (قرار المالك 2026-12-08، محورا المستوى المركب).

المصدر الواحد لقياس الاسم وفحصه: عرضه من تقدّم أشكال حروفه في خط الورقة المضمَّن (`outline_font`)، وارتفاعه من أعلى
حبر أحرف العربية وأعمقه في الخط. صورة Word (`word/graph_png.py`) ترسمه بحدود الحروف بعد التشكيل، وGraphPlot.vue يكتبه
نصًّا يشكّله المتصفح بالخط نفسه؛ وتخطيط الصندوق واحد لهما (`rotation_layout` وتوأمه `rotationLayout`)، وTypeScript
لا يقيس خطًّا فيقرأ مواصفة مولَّدة من هنا (`font_spec`، `frontend/src/data/axisNameFont.json`) ويشكّل بجدولها.
نقية بلا Django.
"""

from __future__ import annotations

import string
from functools import lru_cache
from typing import Any

from . import arabic_shaping, outline_font

FONT = outline_font.BOLD  # خط الورقة، وبه تُرسم الأسماء في الإخراجين
NAME_SIZE = {False: 13, True: 11}  # مقاس الاسم (em) ببكسل CSS للرسم الكبير والمصغّر
ASCENT = 0.95  # أعلى حبر حرف عربي فوق خط الأساس (em)، يحرسه الاختبار على كل أشكال الجدول
DESCENT = 0.43  # أعمق حبر تحته (em)
PAD = 1.0  # هامش الصندوق عن أطراف الحبر (بكسل CSS)
GAP = 3.0  # فجوة الصندوق عن رأس سهم محوره
ARROW = 10.0  # امتداد رأس السهم خارج الشبكة (كما في graph_png.py)
MAX_WIDTH_EM = 3.2  # أطول اسم يتسع في الرسم المصغّر: مجموع تقدّم أشكال حروفه (em)
MAX_LENGTH = 12
ALLOWED = frozenset(arabic_shaping.FORMS) | frozenset(string.ascii_letters + string.digits + " ")


def _font() -> outline_font.OutlineFont:
    return outline_font.OutlineFont.load(FONT)


@lru_cache(maxsize=256)
def advance_em(name: str) -> float:
    """مجموع تقدّم أشكال حروف الاسم مشكَّلة (em)."""
    font = _font()
    return sum(font.glyph(char).advance for char in arabic_shaping.shape(name)) / font.units_per_em


def box_size(name: str, size: float) -> tuple[float, float]:
    """(عرض الصندوق، ارتفاعه) ببكسل CSS للاسم بمقاس `size`: التقدّم كله والحبر الأعلى والأعمق وهامش من كل جهة."""
    return advance_em(name) * size + 2 * PAD, (ASCENT + DESCENT) * size + 2 * PAD


def check(names: object) -> tuple[str, str]:
    """يتحقق من اسمي المحورين (أفقي، رأسي) ويعيدهما مقصوصَي الأطراف، وإلا `ValueError` بالعربية."""
    if not isinstance(names, tuple | list) or len(names) != 2:
        raise ValueError("اسما المحورين اثنان: الأفقي ثم الرأسي")
    clean = []
    for raw in names:
        name = raw.strip() if isinstance(raw, str) else ""
        if not name:
            raise ValueError("اسم المحور فارغ")
        if len(name) > MAX_LENGTH:
            raise ValueError(f"اسم المحور {name!r} أطول من {MAX_LENGTH} حرفًا")
        if not set(name) <= ALLOWED:
            raise ValueError(f"اسم المحور {name!r} فيه محرف لا يرسمه الخط")
        try:
            width = advance_em(name)
        except outline_font.GlyphError:
            raise ValueError(f"اسم المحور {name!r} فيه حرف ليس في خط الورقة") from None
        if width > MAX_WIDTH_EM:
            raise ValueError(f"اسم المحور {name!r} أعرض مما يتسع في الرسم المصغّر")
        clean.append(name)
    return clean[0], clean[1]


def font_spec() -> dict[str, Any]:
    """مواصفة الخط والتشكيل التي يقرؤها `utils/graphTicks.ts`: جدول الأشكال والربط وتقدّم كل محرف مسموح وأشكاله."""
    font = _font()
    shaped = {c for forms in arabic_shaping.FORMS.values() for c in forms if c}
    shaped |= {c for forms in arabic_shaping.LIGATURES.values() for c in forms}
    chars = sorted(shaped | set(string.ascii_letters + string.digits + " "))
    return {
        "unitsPerEm": font.units_per_em,
        "ascent": ASCENT,
        "descent": DESCENT,
        "forms": {k: list(v) for k, v in arabic_shaping.FORMS.items()},
        "ligatures": {k: list(v) for k, v in arabic_shaping.LIGATURES.items()},
        "advances": {c: font.glyph(c).advance for c in chars},
    }
