"""مستخرج الشرائح النصية: PDF شرائح بطبقة نص إلى `<اسم الملف>.slides.json` خارج المستودع، بلا OCR ولا رؤية ولا شبكة.

    python -m tools.extraction.slides <ملف PDF أو مجلد ملفات PDF> --out <مجلد خارج المستودع> [--check] [--force]

طبقتان: قارئ PDF (`read_pdf`، pymupdf باستيراد كسول) يعيد لكل صفحة قواميس وقوائم بسيطة، ومحلّل نقي (`parse`) يحوّلها إلى
شرائح بعنوان وبنود. المنطق لا يفترض لغة. نص الشرائح لا يُطبع ولا يدخل المستودع: الملخص والأخطاء أعداد ومواضع (ملف وشريحة).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .text import norm

SCHEMA_VERSION = 5
DEFAULTS: dict[str, Any] = {
    "title_ratio": 1.15,  # أقل نسبة لحجم خط العنوان إلى حجم المتن
    "title_lines": 4,  # أقصى أسطر شريحة العنوان ذات الحجم الواحد
    "near_title_lines": 2,  # أقصى أسطر عنوان أعلى الشريحة القريب من حجم المتن
    "wrap_gap": 0.3,  # من ارتفاع السطر: ما دونه التفاف بلا شرط امتلاء
    "wrap_slack": 0.05,  # فوق أصغر تباعد أسطر في الشريحة، من ارتفاع السطر
    "repeat_share": 0.6,  # حصة الصفحات التي يصير بها السطر المتكرر أثاثًا
    "figure_cover": 0.3,  # حصة صورة المحتوى من الصفحة لتصير الشريحة رسمًا
    "decor_pages": 3,  # عدد الشرائح التي يصير بها صندوق الصورة المتكرر زخرفة قالب
    "background_cover": 0.9,  # حصة الصورة لتصير خلفية في شريحة فيها نص
    "min_coverage": 0.98,
    "direction": "auto",
}
CONFIG_NAME = "slides.yaml"
INDEX_NAME = "slides_index.json"
SUFFIX = ".slides.json"
FOOTER_BAND = 0.12  # شريط التذييل الذي يُقرأ فيه رقم الشريحة
_SAME_X = 0.01  # تفاوت إزاحة البدء، من عرض الصفحة
_SAME_SIZE = 0.5  # تفاوت حجم الخط بالنقاط
_SPACE = 0.25  # عرض الفراغ من حجم الخط (المقيس 0.28 و0.30)
_REPEAT_DX, _REPEAT_DY = 0.03, 0.01  # «الموضع نفسه»، من عرض الصفحة وارتفاعها

# الرموز التي لا تلتبس بمتن تُقبل ولو لاصقت النص، والملتبسة يلزمها فراغ بعدها. U+E000–U+F8FF رموز خطوط النقط (Wingdings)
_BULLET = re.compile("^(?:[•▪◦‣●○■□◆◇➢➤►▶✓✔⁃∙-]|[–—§·»*\\-](?=\\s|$))\\s*")
_NUMBER = re.compile(
    r"^(?:\((?:\d{1,3}|[^\W\d_]|[ivxIVX]{2,4})\)|(?:\d{1,3}|[^\W\d_]|[ivxIVX]{2,4})[.)])(?=\s|$)\s*"
)

Page = dict[str, Any]
Line = dict[str, Any]


class SlidesError(ValueError):
    """مدخل لا يُستخرج منه: يُذكر الملف والشريحة لا النص."""


def _count(text: str) -> int:
    return len("".join(text.split()))


class _PageError(Exception):
    """خطأ غير متوقع في تحليل شريحة: رقمها واسم نوعه وحدهما."""


@contextmanager
def _at(n: int) -> Iterator[None]:
    try:
        yield
    except Exception as error:
        raise _PageError(f"الشريحة {n}: {type(error).__name__}") from None


# ── القارئ ──


def read_pdf(path: Path) -> list[Page]:
    """صفحات الملف: المقاس والأسطر (نص وصندوق وحجم وغامق وموضع بدء النص بعد الرمز ومدى الحبر وعرض أول كلمة) والصور ومرجع المحارف الخام."""
    import pymupdf  # ليس في بيئة المشروع: المستخرج يُشغَّل ببايثون فيه pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)  # رسائل المكتبة قد تقتبس من الملف
    pages: list[Page] = []
    number = 0
    try:
        with pymupdf.open(path) as document:
            for number, page in enumerate(document, start=1):
                pages.append(_read_page(pymupdf, page))
    except Exception as error:  # رسالة المكتبة لا تُمرَّر
        where = f"{path.name}، الشريحة {number}" if number else path.name
        raise SlidesError(f"تعذّرت قراءة الملف ({where}: {type(error).__name__})") from None
    return pages


def _read_page(pymupdf: Any, page: Any) -> Page:
    flags = pymupdf.TEXTFLAGS_TEXT  # خيارات واحدة للأسطر ولمرجع التغطية
    lines: list[Line] = []
    for block in page.get_text("rawdict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            chars = [char for span in spans for char in span["chars"]]
            text = "".join(char["c"] for char in chars).strip()
            if not text:
                continue
            inked = [span for span in spans if any(not c["c"].isspace() for c in span["chars"])]
            lines.append(
                {
                    "text": text,
                    "bbox": [round(v, 2) for v in line["bbox"]],
                    "size": round(max(span["size"] for span in inked), 2),
                    "bold": any(span["flags"] & 16 or "bold" in span["font"].lower() for span in inked),
                    "text_x": _text_x(chars),
                    "ink": _extent([c for c in chars if not c["c"].isspace()]),
                    "first_word": _first_word(chars),
                }
            )
    rect = page.rect
    images = []
    for image in page.get_image_info():
        box = pymupdf.Rect(image["bbox"]) & rect
        if not box.is_empty:
            images.append(
                {"box": [round(v) for v in box], "cover": round(box.get_area() / rect.get_area(), 4)}
            )
    return {
        "width": round(rect.width, 2),
        "height": round(rect.height, 2),
        "lines": lines,
        "images": images,
        "chars": _count(page.get_text("text", flags=flags)),
    }


def _after_marker(chars: list[dict[str, Any]]) -> int | None:
    """فهرس أول محرف من النص بعد الرمز؛ None بلا رمز أو بلا نص بعده."""
    raw = "".join(char["c"] for char in chars)
    text = raw.strip()
    marker, rest = _split_marker(text)
    if marker == "none" or not rest:
        return None
    return len(raw) - len(raw.lstrip()) + len(text) - len(rest)


def _extent(chars: list[dict[str, Any]]) -> list[float]:
    """المدى الأفقي [x0, x1] لمحارف."""
    return [round(min(c["bbox"][0] for c in chars), 2), round(max(c["bbox"][2] for c in chars), 2)]


def _text_x(chars: list[dict[str, Any]]) -> list[float] | None:
    """[x0, x1] لأول محرف غير أبيض بعد الرمز، فصله فراغ أم لا؛ None بلا رمز أو بلا نص بعده."""
    first = _after_marker(chars)
    return None if first is None else _extent(chars[first : first + 1])


def _first_word(chars: list[dict[str, Any]]) -> float:
    """عرض أول كلمة من النص بعد الرمز، ومن السطر كله إن لم يكن رمز أو لم يكن بعده نص."""
    word: list[dict[str, Any]] = []
    for char in chars[_after_marker(chars) or 0 :]:
        if not char["c"].isspace():
            word.append(char)
        elif word:
            break
    x0, x1 = _extent(word)
    return round(x1 - x0, 2)


# ── المحلّل النقي ──


def _direction(pages: list[Page]) -> str:
    kinds: list[str] = []
    for n, page in enumerate(pages, start=1):
        with _at(n):
            kinds += [unicodedata.bidirectional(c) for line in page["lines"] for c in line["text"]]
    return "rtl" if sum(k in ("R", "AL") for k in kinds) > kinds.count("L") else "ltr"


def _start(box: list[float], direction: str) -> float:
    """إزاحة البدء: الأصغر أقرب إلى جهة بدء الاتجاه."""
    return -box[2] if direction == "rtl" else box[0]


def _end(box: list[float], direction: str) -> float:
    """حافة النهاية على محور `_start` نفسه: الأكبر أبعد عن جهة البدء."""
    return -box[0] if direction == "rtl" else box[2]


def _height(line: Line) -> float:
    return line["bbox"][3] - line["bbox"][1]


def _gap(a: Line, b: Line) -> float:
    return max(a["bbox"][1], b["bbox"][1]) - min(a["bbox"][3], b["bbox"][3])


def _same_row(a: Line, b: Line) -> bool:
    return -_gap(a, b) > 0.5 * min(_height(a), _height(b))


def _ordered(lines: list[Line], direction: str) -> list[Line]:
    """ترتيب القراءة: من الأعلى، وأسطر الصف الواحد من جهة البدء."""
    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda item: (item["bbox"][1], item["bbox"][0])):
        if rows and _same_row(rows[-1][0], line):
            rows[-1].append(line)
        else:
            rows.append([line])
    return [line for row in rows for line in sorted(row, key=lambda item: _start(item["bbox"], direction))]


def _split_marker(text: str) -> tuple[str, str]:
    for marker, pattern in (("bullet", _BULLET), ("number", _NUMBER)):
        found = pattern.match(text)
        if found:
            return marker, text[found.end() :]
    return "none", text


def _marker_only(line: Line) -> bool:
    marker, rest = _split_marker(line["text"].strip())
    return marker != "none" and not rest


def _trails(glyph: Line, line: Line, direction: str) -> bool:
    """رمز نقطة وحيد يقع بعد نهاية سطر نصي بلا رمز في صفه، بفجوة لا تتجاوز ضعفي ارتفاع السطر."""
    if _split_marker(glyph["text"].strip())[0] != "bullet" or not _plain(line) or not _same_row(line, glyph):
        return False
    gap = _start(glyph["bbox"], direction) - _end(line["bbox"], direction)
    return 0 <= gap <= 2 * _height(line)


def _place_lone(out: list[Line], glyph: Line, direction: str) -> None:
    """رمز لم يُضمّ إلى ما بعده: رمزُ السطر السابق إن لحق نهايته، وإلا سطر وحده."""
    if out and _trails(glyph, out[-1], direction):
        line = out[-1]
        out[-1] = {
            **line,
            "text": f"{glyph['text'].strip()} {line['text'].strip()}",
            "text_x": [line["bbox"][0], line["bbox"][2]],
        }
    else:
        out.append(glyph)


def _join_markers(lines: list[Line], direction: str) -> list[Line]:
    """رمز نقطة خرج من القارئ سطرًا وحده يُضمّ إلى نص صفّه: الذي يليه، وإلا الذي يسبقه."""
    out: list[Line] = []
    pending: Line | None = None
    for line in lines:
        if pending is not None:
            if _same_row(pending, line) and not _marker_only(line):
                a, b = pending["bbox"], line["bbox"]
                line = {
                    **line,
                    "text": f"{pending['text'].strip()} {line['text'].strip()}",
                    "bbox": [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])],
                    "text_x": [b[0], b[2]],
                }
                if "ink" in line:
                    u, v = pending.get("ink", [a[0], a[2]]), line["ink"]
                    line["ink"] = [min(u[0], v[0]), max(u[1], v[1])]
            else:
                _place_lone(out, pending, direction)
            pending = None
        if _marker_only(line):
            pending = line
        else:
            out.append(line)
    if pending is not None:
        _place_lone(out, pending, direction)
    return out


def _repeated(pages: list[Page], share: float) -> set[tuple[int, int]]:
    """(صفحة، سطر) لما تكرر نصه المطبَّع في الموضع نفسه في حصة `share` من الصفحات (وصفحتين على الأقل)."""
    seen: dict[str, list[tuple[int, int, float, float]]] = {}
    for p, page in enumerate(pages):
        with _at(p + 1):
            for i, line in enumerate(page["lines"]):
                x0, y0, x1, y1 = line["bbox"]
                key = re.sub(r"\d+", "#", norm(line["text"]).strip())
                spot = (p, i, (x0 + x1) / 2 / page["width"], (y0 + y1) / 2 / page["height"])
                seen.setdefault(key, []).append(spot)
    needed = max(2, math.ceil(share * len(pages) - 1e-9))
    found: set[tuple[int, int]] = set()
    for spots in seen.values():
        if len(spots) < needed:
            continue
        for p, i, x, y in spots:
            near = {q for q, _, u, v in spots if abs(u - x) <= _REPEAT_DX and abs(v - y) <= _REPEAT_DY}
            if len(near) >= needed:
                found.add((p, i))
    return found


def _body_size(lines: list[Line]) -> float:
    """حجم الخط الذي يحمل أكثر المحارف غير البيضاء، وعند التساوي الأصغر."""

    def carried(size: float) -> int:
        return sum(_count(line["text"]) for line in lines if abs(line["size"] - size) <= _SAME_SIZE)

    return max(sorted({line["size"] for line in lines}), key=carried)


def _plain(line: Line) -> bool:
    """بلا رمز نقطة ولا ترقيم في أوله."""
    return _split_marker(line["text"].strip())[0] == "none"


def _adjacent(line: Line, other: Line, options: dict[str, Any]) -> bool:
    """سطر يلي `other` أو يسبقه رأسيًا (لا في صفّه) ومداهما الأفقي متقاطع."""
    a, b = line["bbox"], other["bbox"]
    return (
        not _same_row(line, other)
        and _gap(line, other) <= options["wrap_gap"] * _height(line)
        and min(a[2], b[2]) > max(a[0], b[0])
    )


def _grow(lines: list[Line], seed: int, options: dict[str, Any]) -> list[int]:
    """البذرة وما يتصل بها من أسطر بحجمها بلا رمز نقطة ولا ترقيم."""
    chosen = {seed}
    grown = True
    while grown:
        grown = False
        for i, line in enumerate(lines):
            if i in chosen or abs(line["size"] - lines[seed]["size"]) > _SAME_SIZE or not _plain(line):
                continue
            if any(_adjacent(line, lines[j], options) for j in chosen):
                chosen.add(i)
                grown = True
    return sorted(chosen)


def _one_size(lines: list[Line]) -> bool:
    sizes = [line["size"] for line in lines]
    return max(sizes) - min(sizes) <= _SAME_SIZE


def _title(lines: list[Line], options: dict[str, Any]) -> list[int]:
    """القاعدة الأولى: أكبر خط في الشريحة أينما وقع، أو الشريحة كلها حين تكون مجموعة قصيرة بحجم واحد."""
    candidates = [
        i
        for i, line in enumerate(lines)
        if not _marker_only(line) and _split_marker(line["text"].strip())[0] != "bullet"
    ]
    if not candidates:
        return []
    largest = max(lines[i]["size"] for i in candidates)
    seed = min(
        (i for i in candidates if largest - lines[i]["size"] <= _SAME_SIZE),
        key=lambda i: (lines[i]["bbox"][1], i),
    )
    if _one_size(lines):
        if len(lines) > options["title_lines"] or not all(map(_plain, lines)):
            return []
        chosen = _grow(lines, seed, options)
        return chosen if len(chosen) == len(lines) else []
    if largest < options["title_ratio"] * _body_size(lines):
        return []
    return _grow(lines, seed, options)


def _cover_title(lines: list[Line], options: dict[str, Any]) -> list[int]:
    """القاعدة الثانية: شريحة قصيرة بلا رموز.

    متعددة الأحجام وأكبر خطها هو حجم المتن: عنوانها مجموعة أكبر خط. بحجم واحد: عنوانها الكتلة الوحيدة متعددة الأسطر
    بين أكثر من كتلة.
    """
    if not lines or len(lines) > options["title_lines"] or not all(map(_plain, lines)):
        return []
    if _one_size(lines):
        blocks = {tuple(_grow(lines, i, options)) for i in range(len(lines))}
        tall = [list(block) for block in blocks if len(block) > 1]
        return tall[0] if len(blocks) > 1 and len(tall) == 1 else []
    largest = max(line["size"] for line in lines)
    if largest - _body_size(lines) > _SAME_SIZE:
        return []
    seed = min(
        (i for i, line in enumerate(lines) if largest - line["size"] <= _SAME_SIZE),
        key=lambda i: (lines[i]["bbox"][1], i),
    )
    return _grow(lines, seed, options)


def _spot(lines: list[Line], indices: list[int], page: Page, direction: str) -> tuple[float, float, float]:
    """موضع كتلة من الصفحة: إزاحة بدئها ومداها الرأسي، نسبًا من العرض والارتفاع."""
    boxes = [lines[i]["bbox"] for i in indices]
    return (
        min(_start(box, direction) for box in boxes) / page["width"],
        min(box[1] for box in boxes) / page["height"],
        max(box[3] for box in boxes) / page["height"],
    )


def _top_title(
    lines: list[Line],
    page: Page,
    spots: list[tuple[float, float, float]],
    direction: str,
    options: dict[str, Any],
) -> list[int]:
    """القاعدة الثالثة: كتلة منفصلة أعلى الشريحة، أكبر من المتن أو في موضع عناوين الملف (`spots`)."""
    if not lines or not _plain(lines[0]):
        return []
    block = _grow(lines, 0, options)
    others = [line for i, line in enumerate(lines) if i not in block]
    if len(block) > options["title_lines"] or not others:
        return []
    if any(_same_row(o, lines[i]) or _adjacent(o, lines[i], options) for o in others for i in block):
        return []
    if len(block) <= options["near_title_lines"] and lines[0]["size"] - _body_size(lines) > _SAME_SIZE:
        return block
    start, top, bottom = _spot(lines, block, page, direction)
    matching = sum(abs(s - start) <= _SAME_X and min(bottom, b) > max(top, t) for s, t, b in spots)
    return block if matching >= 2 else []


def _text_start(line: Line, direction: str) -> float | None:
    """إزاحة بدء النص بعد الرمز؛ None بلا `text_x`."""
    text_x = line.get("text_x")
    return _start([text_x[0], 0, text_x[1], 0], direction) if text_x else None


def _ink_end(line: Line, direction: str) -> float:
    """نهاية الحبر: صندوق السطر يضم فراغ آخره."""
    x0, x1 = line.get("ink") or (line["bbox"][0], line["bbox"][2])
    return _end([x0, 0, x1, 0], direction)


def _full(
    lines: list[Line], last: Line, starts: tuple[float, float], line: Line, direction: str, tolerance: float
) -> bool:
    """`last` ممتلئ قبل `line`: بقيته إلى حافة العمود لا تتسع لفراغ وأول كلمة منه."""
    word = line.get("first_word")
    if word is None:
        return False
    column = [
        _ink_end(other, direction)
        for other in lines
        if abs(other["size"] - last["size"]) <= _SAME_SIZE
        and any(abs(_start(other["bbox"], direction) - start) <= tolerance for start in starts)
    ]
    end = _ink_end(last, direction)
    return word + _SPACE * line["size"] > max([*column, end]) - end


def _loose_gap(lines: list[Line], direction: str, tolerance: float, options: dict[str, Any]) -> float:
    """الحد الموسَّع لفجوة الالتفاف: أصغر تباعد في الشريحة، حين يكون أكثر أسطره ممتلئًا."""
    pairs: list[tuple[float, Line, Line]] = []
    for a, b in zip(lines, lines[1:], strict=False):
        if abs(a["size"] - b["size"]) > _SAME_SIZE or not _plain(b) or _same_row(a, b):
            continue
        start = _start(b["bbox"], direction)
        aligned = any(
            x is not None and abs(start - x) <= tolerance
            for x in (_start(a["bbox"], direction), _text_start(a, direction))
        )
        if aligned and b["bbox"][1] > a["bbox"][1]:
            pairs.append((_gap(a, b) / _height(b), a, b))
    if not pairs:
        return options["wrap_gap"]
    base = min(ratio for ratio, _, _ in pairs) + options["wrap_slack"]
    full = []
    for ratio, a, b in pairs:
        if ratio <= base:
            start = _start(a["bbox"], direction)
            text_start = _text_start(a, direction)
            starts = (start, start if text_start is None else text_start)
            full.append(_full(lines, a, starts, b, direction, tolerance))
    return max(options["wrap_gap"], base) if 2 * sum(full) > len(full) else options["wrap_gap"]


def _items(lines: list[Line], page: Page, direction: str, options: dict[str, Any]) -> list[dict[str, Any]]:
    tolerance = _SAME_X * page["width"]
    items: list[dict[str, Any]] = []
    loose = _loose_gap(lines, direction, tolerance, options)

    def same_start(item: dict[str, Any], start: float) -> bool:
        return abs(start - item["text_start"]) <= tolerance

    def same_end(item: dict[str, Any], line: Line) -> bool:
        """فقرة بلا رمز محاذاتها إلى جهة النهاية: الحجم وحافة النهاية كآخر أسطرها."""
        last = item["last"]
        return (
            item["marker"] == "none"
            and abs(line["size"] - last["size"]) <= _SAME_SIZE
            and abs(_end(line["bbox"], direction) - _end(last["bbox"], direction)) <= tolerance
        )

    def marker_start(item: dict[str, Any], start: float) -> bool:
        """بلا إزاحة معلّقة: سطر الالتفاف يبدأ عند بدء رمز بنده لا عند بدء نصه."""
        return (
            item["marker"] != "none"
            and not same_start(item, start)
            and abs(start - item["start"]) <= tolerance
        )

    def continues(item: dict[str, Any], line: Line, start: float) -> bool:
        last = item["last"]
        if item["lone"] or _same_row(last, line) or line["bbox"][1] <= last["bbox"][1]:
            return False
        aligned = same_start(item, start) or same_end(item, line)
        gap = _gap(last, line)
        if aligned and gap <= options["wrap_gap"] * _height(line):
            return True
        # فجوة أوسع، أو بدء الرمز وحده: بشرط امتلاء السطر السابق
        starts = (item["start"], item["text_start"])
        return (
            (aligned or marker_start(item, start))
            and gap <= loose * _height(line)
            and _full(lines, last, starts, line, direction, tolerance)
        )

    for line in lines:
        text = line["text"].strip()
        marker, rest = _split_marker(text)
        start = _start(line["bbox"], direction)
        # رمز وحيد بلا نص: بند نصه الرمز نفسه، لا يُضمّ إليه سطر ولا يزيح مستويات غيره
        lone = marker != "none" and not rest
        if lone:
            marker, rest = "none", text
        elif marker == "none":
            # من الأحدث: عمود مجاور يتخلل ترتيب القراءة لا يقطع التفاف البند
            owner = next((item for item in reversed(items) if continues(item, line, start)), None)
            if owner is not None:
                owner["text"] = f"{owner['text']} {text}".strip()
                owner["last"] = line
                # لا بدء النص ولا بدء الرمز: ضُمّ بحافة النهاية، فإزاحة بدء البند ليست مستوى
                joined_start = same_start(owner, start) or marker_start(owner, start)
                owner["ragged"] = owner["ragged"] or not joined_start
                continue
        text_start = _text_start(line, direction) if marker != "none" else None
        text_start = start if text_start is None else text_start
        items.append(
            {
                "marker": marker,
                "marker_chars": _count(text) - _count(rest),
                "text": rest,
                "start": start,
                "text_start": text_start,
                "last": line,
                "lone": lone,
                "ragged": False,
            }
        )

    clusters: list[float] = []
    previous = -math.inf
    for start in sorted(item["start"] for item in items if not item["lone"] and not item["ragged"]):
        if start - previous > tolerance:
            clusters.append(start)
        previous = start
    return [
        {
            "level": 1 if item["ragged"] else max(1, sum(first <= item["start"] for first in clusters)),
            "marker": item["marker"],
            "marker_chars": item["marker_chars"],
            "text": item["text"],
        }
        for item in items
    ]


def _decor_boxes(pages: list[Page], options: dict[str, Any]) -> set[tuple[int, ...]]:
    """صناديق الصور المتكررة في `decor_pages` شرائح فأكثر، أيًّا كان محتواها."""
    seen: Counter[tuple[int, ...]] = Counter()
    for n, page in enumerate(pages, start=1):
        with _at(n):
            seen.update({tuple(image["box"]) for image in page["images"]})
    return {box for box, count in seen.items() if count >= options["decor_pages"]}


def _images(
    page: Page, has_text: bool, decor: set[tuple[int, ...]], options: dict[str, Any]
) -> dict[str, Any]:
    """صور الشريحة: خلفية أو زخرفة قالب أو محتوى. الصورة المغطية للصفحة لا تصير زخرفة بتكرارها."""
    content: list[float] = []
    ornaments = 0
    background = False
    for image in page["images"]:
        if image["cover"] >= options["background_cover"]:
            if has_text:
                background = True
            else:
                content.append(image["cover"])
        elif tuple(image["box"]) in decor:
            ornaments += 1
        else:
            content.append(image["cover"])
    return {
        "images": len(content),
        "decor": ornaments,
        "background": background,
        "cover": max(content, default=0.0),
    }


def _sheet(page: Page, repeated: set[int], direction: str) -> dict[str, Any]:
    """أسطر الشريحة بترتيب القراءة بعد إسقاط الأثاث ورقم الشريحة المطبوع."""
    footer = (1 - FOOTER_BAND) * page["height"]
    numbers = [
        i
        for i, line in enumerate(page["lines"])
        if line["text"].strip().isdecimal() and (line["bbox"][1] + line["bbox"][3]) / 2 >= footer
    ]
    number = max(numbers, key=lambda i: page["lines"][i]["bbox"][1], default=None)
    printed = None if number is None else int(page["lines"][number]["text"].strip())
    dropped = repeated | ({number} if number is not None else set())
    furniture = [line for i, line in enumerate(page["lines"]) if i in dropped]
    furniture_chars = sum(_count(line["text"]) for line in furniture)
    body = [line for i, line in enumerate(page["lines"]) if i not in dropped and line["text"].strip()]
    return {
        "body": _join_markers(_ordered(body, direction), direction),
        "printed": printed,
        "furniture": len(furniture),
        "furniture_chars": furniture_chars,
    }


def _slide(
    n: int,
    page: Page,
    sheet: dict[str, Any],
    spots: list[tuple[float, float, float]],
    decor: set[tuple[int, ...]],
    direction: str,
    options: dict[str, Any],
) -> dict[str, Any]:
    body, chosen, furniture_chars = sheet["body"], sheet["title"], sheet["furniture_chars"]
    cover_slide = False
    if not chosen:
        chosen = _cover_title(body, options)
        cover_slide = bool(chosen)
    chosen = chosen or _top_title(body, page, spots, direction, options)
    title = " ".join(body[i]["text"].strip() for i in chosen) or None
    rest = [line for i, line in enumerate(body) if i not in chosen]
    items = _items(rest, page, direction, options)
    images = _images(page, bool(body), decor, options)

    # التغطية من الناتج لا من أسطر المصدر: سطر يُسقطه المحلّل أو يكرره يظهر فرقًا
    in_items = sum(_count(item["text"]) + item["marker_chars"] for item in items)
    accounted = _count(title or "") + in_items + furniture_chars
    coverage = accounted / page["chars"] if page["chars"] else 1.0
    complete = coverage >= options["min_coverage"] and accounted <= page["chars"]
    if images["cover"] >= options["figure_cover"]:
        kind = "figure"
    else:
        kind = "title" if title and (cover_slide or not items) else "content"
    return {
        "n": n,
        "printed": sheet["printed"],
        "kind": kind,
        "title": title,
        "items": items,
        "furniture": sheet["furniture"],
        "furniture_chars": furniture_chars,
        "chars": page["chars"],
        **images,
        "coverage": round(coverage, 4),
        "status": "ok" if complete else "review",
    }


def parse(pages: list[Page], options: dict[str, Any] | None = None) -> dict[str, Any]:
    """المحلّل النقي: صفحات القارئ إلى `{direction, slides}`."""
    options = {**DEFAULTS, **(options or {})}
    direction = options["direction"] if options["direction"] != "auto" else _direction(pages)
    repeated = _repeated(pages, options["repeat_share"])
    decor = _decor_boxes(pages, options)
    # مرحلتان: عناوين القاعدة الأولى لكل الشرائح (ومنها مواضع العنوان في الملف)، ثم البقية
    sheets = []
    spots = []
    for p, page in enumerate(pages):
        with _at(p + 1):
            sheet = _sheet(page, {i for q, i in repeated if q == p}, direction)
            body = sheet["body"]
            sheet["title"] = _title(body, options)
            if sheet["title"] and not _one_size(body):
                spots.append(_spot(body, sheet["title"], page, direction))
            sheets.append(sheet)
    slides = []
    for n, (page, sheet) in enumerate(zip(pages, sheets, strict=True), start=1):
        with _at(n):
            slides.append(_slide(n, page, sheet, spots, decor, direction, options))
    return {"direction": direction, "slides": slides}


# ── الأمر ──


def _repo_roots() -> list[Path]:
    """جذر هذه الشجرة، ومعه المستودع الرئيسي حين تكون worktree."""
    root = Path(__file__).resolve().parents[2]
    roots = [root]
    pointer = root / ".git"
    if pointer.is_file():
        gitdir = Path(pointer.read_text(encoding="utf-8").partition("gitdir:")[2].strip())
        if gitdir.parent.name == "worktrees":
            roots.append(gitdir.parents[2].resolve())
    return roots


def _options(out: Path) -> dict[str, Any]:
    path = out / CONFIG_NAME
    if not path.exists():
        return dict(DEFAULTS)
    import yaml

    try:
        given = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError:
        raise SlidesError(f"{CONFIG_NAME} ليس YAML صالحًا") from None
    if not isinstance(given, dict):
        raise SlidesError(f"{CONFIG_NAME} يجب أن يكون خريطة مفاتيح")
    unknown = sorted(str(key) for key in given.keys() - DEFAULTS.keys())
    if unknown:
        raise SlidesError(f"مفتاح مجهول في {CONFIG_NAME}: {'، '.join(unknown)}")
    for key, value in given.items():
        if key == "direction":
            valid = value in ("ltr", "rtl", "auto")
        else:
            valid = isinstance(value, int | float) and not isinstance(value, bool) and value >= 0
        if not valid:
            raise SlidesError(f"قيمة غير صالحة في {CONFIG_NAME}: {key}")
    return {**DEFAULTS, **given}


def _sources(path: Path) -> list[tuple[Path, str]]:
    """ملفات المصدر مع اسم ناتج كل منها."""
    if path.is_dir():
        found = sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")
    else:
        found = [path] if path.is_file() and path.suffix.lower() == ".pdf" else []
    if not found:
        raise SlidesError(f"لا ملف PDF في المسار: {path}")
    named = [(p, re.sub(r"\s+", "_", p.stem.lower()) + SUFFIX) for p in found]
    if len({name for _, name in named}) < len(named):
        raise SlidesError("ملفان يعطيان اسم ناتج واحدًا بعد التطبيع")
    return named


def _load(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["source"]["sha256"], data["slides"]
    except (ValueError, KeyError, TypeError):
        raise SlidesError(f"ناتج تالف: {path.name}") from None
    return data


def _write(path: Path, data: dict[str, Any]) -> None:
    """كتابة ذرّية: ملف مؤقت في المجلد نفسه ثم استبدال."""
    payload = (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(payload)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _extract(
    source: Path, digest: str, options: dict[str, Any], read: Callable[[Path], list[Page]]
) -> dict[str, Any]:
    try:
        pages = read(source)
        if not any(page["chars"] for page in pages):
            raise SlidesError(f"لا نص في أي صفحة (ملف ممسوح؟ يُحال إلى خط OCR): {source.name}")
        parsed = parse(pages, options)
    except (SlidesError, OSError, ImportError):
        raise
    except _PageError as error:
        raise SlidesError(f"خطأ غير متوقع ({source.name}، {error})") from None
    except Exception as error:  # رسالته قد تقتبس من المصدر
        raise SlidesError(f"خطأ غير متوقع ({source.name}: {type(error).__name__})") from None
    number = re.search(r"\d+", source.stem)
    return {
        "schema_version": SCHEMA_VERSION,
        "source": {"file": source.name, "sha256": digest, "pages": len(pages)},
        "chapter": int(number[0]) if number else None,
        "direction": parsed["direction"],
        "options": options,
        "slides": parsed["slides"],
    }


def _totals(data: dict[str, Any]) -> dict[str, int]:
    slides = data["slides"]
    return {
        "slides": len(slides),
        "titled": sum(slide["title"] is not None for slide in slides),
        "items": sum(len(slide["items"]) for slide in slides),
        "chars": sum(slide["chars"] for slide in slides),
        "review": sum(slide["status"] != "ok" for slide in slides),
    }


def _index(out: Path) -> dict[str, Any]:
    """أعداد كل النواتج في المجلد: تشغيل ملف فصل واحد لا يمحو ما قبله."""
    files = []
    for path in sorted(out.glob(f"*{SUFFIX}")):
        data = _load(path)
        source = data["source"]
        files.append(
            {
                "file": source["file"],
                "sha256": source["sha256"],
                "chapter": data["chapter"],
                "pages": source["pages"],
                **_totals(data),
            }
        )
    return {"schema_version": SCHEMA_VERSION, "files": files}


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _check(sources: list[tuple[Path, str]], out: Path) -> int:
    problems: list[str] = []
    for source, name in sources:
        data = _load(out / name)
        if data is None:
            problems.append(f"{source.name}: ناتج غائب")
        elif data.get("schema_version") != SCHEMA_VERSION:
            problems.append(f"{source.name}: مخطط قديم")
        elif data["source"]["sha256"] != _digest(source):
            problems.append(f"{source.name}: تجزئة مختلفة")
        else:
            problems += [f"{source.name}: الشريحة {s['n']}" for s in data["slides"] if s["status"] != "ok"]
    print(f"فروق: {len(problems)} ({'، '.join(problems)})" if problems else "مطابق")
    return 1 if problems else 0


def _run(
    sources: list[tuple[Path, str]],
    out: Path,
    options: dict[str, Any],
    force: bool,
    read: Callable[[Path], list[Page]],
) -> dict[str, Any]:
    results: list[tuple[str, dict[str, Any]]] = []
    fresh: list[tuple[str, dict[str, Any]]] = []
    for source, name in sources:
        digest = _digest(source)
        data = None if force else _load(out / name)
        if data is None or (
            data.get("schema_version"),
            data["source"]["sha256"],
            data.get("options"),
        ) != (SCHEMA_VERSION, digest, options):
            data = _extract(source, digest, options, read)
            fresh.append((name, data))
        results.append((source.name, data))
    # لا يُكتب شيء قبل نجاح الملفات كلها
    out.mkdir(parents=True, exist_ok=True)
    for name, data in fresh:
        _write(out / name, data)
    _write(out / INDEX_NAME, _index(out))

    totals = [_totals(data) for _, data in results]
    summed = {key: sum(item[key] for item in totals) for key in totals[0]}
    return {
        "files": len(results),
        "written": len(fresh),
        "skipped": len(results) - len(fresh),
        "pages": sum(data["source"]["pages"] for _, data in results),
        "slides": summed["slides"],
        "titled": summed["titled"],
        "untitled": summed["slides"] - summed["titled"],
        "items": summed["items"],
        "chars": summed["chars"],
        "review": summed["review"],
        "per_file": [{"file": name, "chars": [s["chars"] for s in data["slides"]]} for name, data in results],
    }


def main(argv: list[str] | None = None, read: Callable[[Path], list[Page]] = read_pdf) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.extraction.slides", description=__doc__)
    parser.add_argument("source", type=Path, help="ملف PDF أو مجلد ملفات PDF")
    parser.add_argument("--out", type=Path, required=True, help="مجلد المخرجات خارج المستودع")
    parser.add_argument("--check", action="store_true", help="يقارن النواتج بالمصادر ولا يكتب")
    parser.add_argument("--force", action="store_true", help="يعيد الاستخراج ولو لم يتغير شيء")
    args = parser.parse_args(argv)
    try:
        out = args.out.resolve()
        if any(out.is_relative_to(root) for root in _repo_roots()):
            raise SlidesError("--out داخل المستودع: نص المصدر لا يدخله")
        options = _options(out)
        sources = _sources(args.source)
        if args.check:
            return _check(sources, out)
        summary = _run(sources, out, options, args.force, read)
    except (SlidesError, OSError, ImportError) as error:
        print(f"تعذّر الاستخراج: {error}", file=sys.stderr)
        return 2
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
