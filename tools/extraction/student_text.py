"""شارات الأمثلة وأسطر «حاول أن تحل» من طبقة نص كتاب الطالب بلا OCR ولا رؤية: `student_text.json` أرقامًا فقط.

    python -m tools.extraction <مجلد الكتاب> student_text

طبقتان: قارئ PDF (`read_pdf`، pymupdf باستيراد كسول) يعيد لكل صفحة أسطرها قواميس بسيطة، ومحلّل نقي (`parse`) بلا pymupdf.
الشارة سطر رمزاه بعد `text.norm` كلمة «مثال» وعدد، ولون نصه من `badge_colors` (الأبيض). سطر التدريب فيه علامة
`exercise_try` وأرقامه من نصه وحده (`exercise_try.exercise_numbers`). ترتيب القراءة بقاعدة أعمدة `student_examples`، والربط
بـ `exercise_try.link_slots`. كل شارة رقمها 1 تبدأ درسًا؛ وعدد الدروس وشارات كل درس يطابقان الدليل (`layout.json` وصفحات
الدليل نفسها بالقارئ نفسه)، وإلا رمز الخروج 6 ولا يُكتب شيء. نص الكتاب لا يُطبع ولا يُكتب: الرسائل أعداد ومعرّفات دروس.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import exercise_try, student_clips, student_examples
from .config import Book
from .examples import settings as example_settings
from .fusion import settings as fusion_settings
from .text import norm, squash

SCHEMA_VERSION = 1
DEFAULTS: dict[str, Any] = {"offset": None, "set": {}, "badge_colors": [0xFFFFFF]}
EXIT_CONFIG, EXIT_MISMATCH = 2, 6
WORD = norm("مثال")
Page = dict[str, Any]
Event = tuple[str, int, list[float], Any]  # (النوع، صفحة الملف، الصندوق، رقم الشارة أو قراءة السطر)


class StudentTextError(RuntimeError):
    """خطأ المرحلة: الرمز رمز الخروج، والرسالة بلا نص من الكتاب."""

    def __init__(self, message: str, code: int = EXIT_CONFIG):
        super().__init__(message)
        self.code = code


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def errors(cfg: dict[str, Any]) -> list[str]:
    """أخطاء قسم student_text (قائمة فارغة = سليم أو غائب). لا يلمس القرص."""
    node = cfg.get("student_text")
    if node is None:
        return []
    if not isinstance(node, dict):
        return ["student_text يجب أن يكون خريطة"]
    errs = [f"student_text.{key}: مفتاح مجهول" for key in sorted(map(str, node.keys() - DEFAULTS.keys()))]
    if node.get("offset") is not None and not _is_int(node["offset"]):
        errs.append("student_text.offset عدد صحيح")
    pinned = node.get("set") or {}
    if not isinstance(pinned, dict) or not all(
        str(k).lstrip("-").isdigit() and _is_int(v) for k, v in pinned.items()
    ):
        errs.append("student_text.set: صفحة ملف → رقم مطبوع")
    colors = node.get("badge_colors", DEFAULTS["badge_colors"])
    if not isinstance(colors, list) or not colors or not all(_is_int(c) for c in colors):
        errs.append("student_text.badge_colors قائمة غير فارغة من الأعداد")
    return errs


def settings(book: Book) -> dict[str, Any]:
    """الإعداد المدموج الذي يقرؤه `parse`: قسم student_text وما تعيد المرحلة استعماله من إعداد المراحل الأخرى."""
    given = book.get("student_text") or {}
    own = {**DEFAULTS, **given}
    own["set"] = {int(k): int(v) for k, v in (given.get("set") or {}).items()}
    columns = student_examples.settings(book)
    return {
        **own,
        "marker": exercise_try.settings(book)["marker"],
        "cap": fusion_settings(book)["max_exercise"],
        "max_example": example_settings(book)["max"],
        "columns": columns["columns"],
        "column_pages": columns["column_pages"],
        "gutter": columns["gutter"],
    }


# ── القارئ ──


def read_pdf(path: Path) -> list[Page]:
    """صفحات الملف: المقاس والأسطر (نص وصندوق بالنقاط وأكبر حجم وألوان المقاطع)."""
    import pymupdf  # ليس في بيئة المشروع: المرحلة تُشغَّل ببيئة guide_extract

    pymupdf.TOOLS.mupdf_display_errors(False)  # رسائل المكتبة قد تقتبس من الملف
    pages: list[Page] = []
    number = 0
    try:
        with pymupdf.open(path) as document:
            for number, page in enumerate(document, start=1):
                pages.append(_read_page(page))
    except Exception as error:  # رسالة المكتبة لا تُمرَّر
        raise StudentTextError(
            f"تعذّرت قراءة الملف ({path.name}، الصفحة {number}: {type(error).__name__})"
        ) from None
    return pages


def _read_page(page: Any) -> Page:
    lines: list[dict[str, Any]] = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            text = "".join(span["text"] for span in spans).strip()
            inked = [span for span in spans if span["text"].strip()]
            if not text or not inked:
                continue
            lines.append(
                {
                    "text": text,
                    "bbox": [round(v, 2) for v in line["bbox"]],
                    "size": round(max(span["size"] for span in inked), 2),
                    "colors": sorted({int(span["color"]) for span in inked}),
                }
            )
    rect = page.rect
    return {"width": round(rect.width, 2), "height": round(rect.height, 2), "lines": lines}


# ── المحلّل النقي ──


def badge_number(line: dict[str, Any], cfg: dict[str, Any]) -> int | None:
    """رقم شارة المثال في السطر، أو None: رمزان بعد norm («مثال» وعدد 1..max بأي ترتيب) ومقطع بلون من `badge_colors`."""
    tokens = norm(line["text"]).split()
    if len(tokens) != 2 or WORD not in tokens or not set(line.get("colors", ())) & set(cfg["badge_colors"]):
        return None
    other = tokens[1] if tokens[0] == WORD else tokens[0]
    if tokens[0] == tokens[1] or not re.fullmatch(r"\d{1,2}", other):
        return None
    return int(other) if 1 <= int(other) <= cfg["max_example"] else None


def _reading_order(n: int, page: Page, cfg: dict[str, Any]) -> list[Event]:
    """أحداث صفحة (شارات وأسطر تدريب) بترتيب القراءة: أعمدتها من اليمين ثم من الأعلى."""
    key = squash(cfg["marker"])
    found: list[tuple[str, list[float], Any]] = []
    boxes = []
    for line in page["lines"]:
        box = list(line["bbox"])
        boxes.append((line["text"], box))
        number = badge_number(line, cfg)
        if number is not None:
            found.append(("label", box, number))
        elif key in squash(line["text"]):
            found.append(("try", box, exercise_try.exercise_numbers(line["text"], cfg["cap"])))
    size = (page["width"], page["height"])
    forced = cfg["column_pages"].get(n, cfg["columns"])
    spans = student_examples.page_columns(boxes, found, size, cfg, forced)  # type: ignore[arg-type]
    out: list[Event] = []
    for x0, x1 in spans:
        mine = [e for e in found if x0 <= (e[1][0] + e[1][2]) / 2 < x1 or len(spans) == 1]
        out += [(kind, n, box, value) for kind, box, value in sorted(mine, key=lambda e: (e[1][1], -e[1][2]))]
    return out


def _printed(page: int, cfg: dict[str, Any]) -> int:
    if page in cfg["set"]:
        return cfg["set"][page]
    if cfg["offset"] is None:
        raise StudentTextError("لا student_text.offset ولا set للصفحة " + str(page))
    return page - cfg["offset"]


def _lessons(events: list[Event]) -> list[list[Event]]:
    """كل شارة رقمها 1 تبدأ درسًا (بعد درس فيه شارة)."""
    groups: list[list[Event]] = []
    for event in events:
        if not groups or (event[0] == "label" and event[3] == 1 and any(e[0] == "label" for e in groups[-1])):
            groups.append([])
        groups[-1].append(event)
    return groups


def _slots(group: list[Event]) -> list[exercise_try.Slot]:
    slots: list[exercise_try.Slot] = []
    for kind, page, box, value in group:
        if not slots or slots[-1][0] != page:
            slots.append((page, []))
        slots[-1][1].append(
            (kind, [round(v) for v in box], [] if kind == "label" else ([value] if value else []))
        )
    return slots


def _guide_badges(layout: dict[str, Any], guide: list[Page], cfg: dict[str, Any]) -> list[int]:
    counts = []
    for lesson in layout["lessons"]:
        first, last = lesson["pages_pdf"] or (1, 0)
        counts.append(
            sum(
                badge_number(line, cfg) is not None
                for page in guide[max(first, 1) - 1 : last]
                for line in page["lines"]
            )
        )
    return counts


def parse(
    pages: list[Page], cfg: dict[str, Any], layout: dict[str, Any], guide: list[Page]
) -> dict[str, Any]:
    """المحلّل النقي: صفحات الطالب والدليل إلى `lessons` و`summary` (بلا `book` و`source`)."""
    events = [e for n, page in enumerate(pages, start=1) for e in _reading_order(n, page, cfg)]
    groups = _lessons(events)
    ids = [lesson["id"] for lesson in layout["lessons"]]
    if len(groups) != len(ids):
        raise StudentTextError(f"عدد الدروس: الطالب {len(groups)} والدليل {len(ids)}", EXIT_MISMATCH)
    guide_counts = _guide_badges(layout, guide, cfg)
    lessons: dict[str, Any] = {}
    for lesson_id, group, expected in zip(ids, groups, guide_counts, strict=True):
        labels = [e for e in group if e[0] == "label"]
        if len(labels) != expected:
            raise StudentTextError(
                f"الدرس {lesson_id}: شارات الطالب {len(labels)} وشارات الدليل {expected}", EXIT_MISMATCH
            )
        got = exercise_try.link_slots(_slots(group))
        for row in got["links"]:
            row["pages"] = [_printed(page, cfg) for page in row["pages"]]
        lessons[lesson_id] = {
            "examples": [
                {"number": e[3], "student_page": e[1], "printed_page": _printed(e[1], cfg)} for e in labels
            ],
            "try": {"value": got["links"], "source": "derived", "status": "review"},
            "guide_badges": expected,
            "lines": got["lines"],
            "unread": got["unread"],
            "monotone": got["monotone"],
        }
    return {
        "lessons": lessons,
        "summary": {
            "lessons": len(lessons),
            "examples": sum(len(v["examples"]) for v in lessons.values()),
            "tries": sum(v["lines"] for v in lessons.values()),
            "unread": sum(v["unread"] for v in lessons.values()),
            "lessons_not_monotone": sum(not v["monotone"] for v in lessons.values()),
        },
    }


# ── الأمر ──


def _write(path: Path, data: dict[str, Any]) -> None:
    """كتابة ذرّية: ملف مؤقت في المجلد نفسه ثم استبدال."""
    payload = (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(payload)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def run(book: Book, read: Callable[[Path], list[Page]] | None = None) -> dict[str, Any]:
    """يقرأ ملفي الطالب والدليل، ويكتب `student_text.json`، ويعيد الملخص العددي."""
    read = read or read_pdf
    cfg = settings(book)
    layout = json.loads(book.output("layout").read_text(encoding="utf-8"))
    source = student_clips.student_pdf(book)
    pages = read(source)
    result = parse(pages, cfg, layout, read(book.pdf()))
    _write(
        book.output("student_text"),
        {
            "schema_version": SCHEMA_VERSION,
            "book": book.id,
            "source": {"sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "pages": len(pages)},
            "offset": cfg["offset"],
            "lessons": result["lessons"],
            "summary": result["summary"],
        },
    )
    return result["summary"]
