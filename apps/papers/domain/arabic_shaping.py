"""تشكيل النص العربي لرسمه حرفًا حرفًا بلا اعتمادية (صورة الرسم في Word والشرائح والتحضير لا تملك محرك تشكيل).

كل حرف عربي إلى شكله المعزول أو الأول أو الأوسط أو الأخير من أشكال العرض (U+FE70 إلى U+FEFF) بحسب وصل جاريه، واللام
مع الألف ربطًا واحدًا؛ ثم ترتيب العرض من اليمين: المقاطع العربية تُعكس وتُرتَّب من اليمين، والأرقام والحروف اللاتينية
بترتيبها داخل السطر. المنقوص عمدًا: التشكيل (الحركات) والمحارف الخاصة بالفارسية والأردية، فتمر كما هي ويرفضها الرسم إن
لم يكن لها حرف في الخط. نقية بلا Django.
"""

from __future__ import annotations

# الحرف -> (معزول، أخير، أول، أوسط)؛ None حيث لا يتصل الحرف بما بعده (الأول والأوسط) أو بما قبله (الأخير للهمزة)
_FORMS: dict[str, tuple[str, str | None, str | None, str | None]] = {
    "ء": ("ﺀ", None, None, None),  # ء
    "آ": ("ﺁ", "ﺂ", None, None),  # آ
    "أ": ("ﺃ", "ﺄ", None, None),  # أ
    "ؤ": ("ﺅ", "ﺆ", None, None),  # ؤ
    "إ": ("ﺇ", "ﺈ", None, None),  # إ
    "ئ": ("ﺉ", "ﺊ", "ﺋ", "ﺌ"),  # ئ
    "ا": ("ﺍ", "ﺎ", None, None),  # ا
    "ب": ("ﺏ", "ﺐ", "ﺑ", "ﺒ"),  # ب
    "ة": ("ﺓ", "ﺔ", None, None),  # ة
    "ت": ("ﺕ", "ﺖ", "ﺗ", "ﺘ"),  # ت
    "ث": ("ﺙ", "ﺚ", "ﺛ", "ﺜ"),  # ث
    "ج": ("ﺝ", "ﺞ", "ﺟ", "ﺠ"),  # ج
    "ح": ("ﺡ", "ﺢ", "ﺣ", "ﺤ"),  # ح
    "خ": ("ﺥ", "ﺦ", "ﺧ", "ﺨ"),  # خ
    "د": ("ﺩ", "ﺪ", None, None),  # د
    "ذ": ("ﺫ", "ﺬ", None, None),  # ذ
    "ر": ("ﺭ", "ﺮ", None, None),  # ر
    "ز": ("ﺯ", "ﺰ", None, None),  # ز
    "س": ("ﺱ", "ﺲ", "ﺳ", "ﺴ"),  # س
    "ش": ("ﺵ", "ﺶ", "ﺷ", "ﺸ"),  # ش
    "ص": ("ﺹ", "ﺺ", "ﺻ", "ﺼ"),  # ص
    "ض": ("ﺽ", "ﺾ", "ﺿ", "ﻀ"),  # ض
    "ط": ("ﻁ", "ﻂ", "ﻃ", "ﻄ"),  # ط
    "ظ": ("ﻅ", "ﻆ", "ﻇ", "ﻈ"),  # ظ
    "ع": ("ﻉ", "ﻊ", "ﻋ", "ﻌ"),  # ع
    "غ": ("ﻍ", "ﻎ", "ﻏ", "ﻐ"),  # غ
    "ف": ("ﻑ", "ﻒ", "ﻓ", "ﻔ"),  # ف
    "ق": ("ﻕ", "ﻖ", "ﻗ", "ﻘ"),  # ق
    "ك": ("ﻙ", "ﻚ", "ﻛ", "ﻜ"),  # ك
    "ل": ("ﻝ", "ﻞ", "ﻟ", "ﻠ"),  # ل
    "م": ("ﻡ", "ﻢ", "ﻣ", "ﻤ"),  # م
    "ن": ("ﻥ", "ﻦ", "ﻧ", "ﻨ"),  # ن
    "ه": ("ﻩ", "ﻪ", "ﻫ", "ﻬ"),  # ه
    "و": ("ﻭ", "ﻮ", None, None),  # و
    "ى": ("ﻯ", "ﻰ", None, None),  # ى
    "ي": ("ﻱ", "ﻲ", "ﻳ", "ﻴ"),  # ي
}
_LAM = "ل"
# الألف التي تلتحم باللام -> (لام ألف معزولة، أخيرة)
_LIGATURES: dict[str, tuple[str, str]] = {
    "آ": ("ﻵ", "ﻶ"),  # لآ
    "أ": ("ﻷ", "ﻸ"),  # لأ
    "إ": ("ﻹ", "ﻺ"),  # لإ
    "ا": ("ﻻ", "ﻼ"),  # لا
}
_MIRROR = str.maketrans("()[]<>", ")(][><")
_JOINING_PUNCTUATION = " .,:/-"  # محايد بين رقمين أو لاتينيين يبقى في مقطعهما


def _joins(text: str, i: int) -> bool:
    """هل يتصل الحرف عند i بالحرف الذي بعده؟ من ذوات الوصل (له شكل أول) والتالي حرف يقبل الوصل بما قبله (له شكل أخير)."""
    forms = _FORMS.get(text[i])
    if forms is None or forms[2] is None or i + 1 >= len(text):
        return False
    following = _FORMS.get(text[i + 1])
    return following is not None and following[1] is not None


def shape(text: str) -> str:
    """النص بترتيبه المنطقي وكل حرف عربي في شكل العرض الذي يأخذه، ولام ألف ربطًا واحدًا. ما ليس في الجدول كما هو."""
    out: list[str] = []
    i = 0
    while i < len(text):
        forms = _FORMS.get(text[i])
        if forms is None:
            out.append(text[i])
            i += 1
            continue
        linked = i > 0 and _joins(text, i - 1)  # السابق يصل بهذا
        if text[i] == _LAM and i + 1 < len(text) and text[i + 1] in _LIGATURES:
            isolated, final = _LIGATURES[text[i + 1]]
            out.append(final if linked else isolated)
            i += 2
            continue
        isolated, final, initial, medial = forms
        if linked:
            out.append((medial if _joins(text, i) else final) or isolated)
        else:
            out.append((initial if _joins(text, i) else isolated) or isolated)
        i += 1
    return "".join(out)


def is_arabic(char: str) -> bool:
    """حرف عربي (أو شكل عرض) لا رقم: يُكتب من اليمين."""
    return not char.isdigit() and ("؀" <= char <= "ۿ" or "ﹰ" <= char <= "﻿")


def _is_ltr(char: str) -> bool:
    """أرقام وحروف لاتينية: بترتيبها داخل السطر ولو في سياق عربي."""
    return char.isdigit() or (char.isalpha() and not is_arabic(char))


def visual(text: str) -> str:
    """النص مشكَّلًا بترتيب العرض من اليسار إلى اليمين (جاهز لرسم حروفه يسارًا إلى يمين). بلا عربي يعود كما هو.

    السطر بأساس من اليمين: مقاطع الأرقام واللاتيني (والفراغ والنقطة ونحوهما بين حرفين منها) تبقى بترتيبها، وما سواها
    يُعكس، ثم تُرصّ المقاطع من اليمين إلى اليسار بترتيبها المنطقي (أولها في أقصى اليمين). الأقواس تنعكس في المقطع المعكوس.
    """
    if not any(is_arabic(c) for c in text):
        return text
    shaped = shape(text)
    ltr = [_is_ltr(c) for c in shaped]
    for i in range(1, len(shaped) - 1):
        if shaped[i] in _JOINING_PUNCTUATION and ltr[i - 1] and _is_ltr(shaped[i + 1]):
            ltr[i] = True
    runs: list[tuple[bool, str]] = []
    for char, is_ltr in zip(shaped, ltr, strict=True):
        if runs and runs[-1][0] == is_ltr:
            runs[-1] = (is_ltr, runs[-1][1] + char)
        else:
            runs.append((is_ltr, char))
    return "".join(run if is_ltr else run[::-1].translate(_MIRROR) for is_ltr, run in reversed(runs))
