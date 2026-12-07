"""ربط تدريبات الكتاب بالأمثلة لكتاب بلا جدول «تحليل التمارين»: استنتاج من تجاور الأرقام في الصفحة، يراجعه المالك.

المصدران: `examples.json` (أمثلة الدرس المقبولة وصفحاتها) ورؤية الصفحة `dirs.vision/NNNN.json` (`examples` و`exercises`).
القاعدة: كل صفحة من صفحات الدرس فيها أرقام تدريبات تُربط تدريباتها بكل مثال مقبول يظهر رقمه في الصفحة نفسها (صفحة المثال
نفسه، أو صفحة تمارين تحيل إليه). تدريبات صفحة بلا رقم مثال تبقى في `unlinked`، والصفحة التي فيها أكثر من مثال تُسجَّل في
`shared_pages` لأن تدريباتها نُسبت إليها كلها. أرقام التدريبات سلسلة من 1 بسقف `exercises.max` وقفزة `exercises.jump` (كالدمج)،
وقائمة رؤية أطول من `fusion.degenerate` في صفحة تُسقَط كلها. حالة كل درس `review` دائمًا (أو `missing` بلا أمثلة أو بلا ربط):
الربط مستنتج لا مقروء، ولا يصير `ok` إلا بتصحيح من المالك في `corrections.yaml`.
الربط المقروء يغلب المستنتج، بهذا الترتيب: الدرس الذي في `exercise_try.json` له سطر «حاول أن تحل» مربوط تؤخذ صفوفه منه
(`method: try`، كل مثال لتدريب سطره)؛ وإلا فالكتاب الذي له `student_text.json` تؤخذ صفوف try منه كما هي (`method:
student_text`؛ ودرس بلا صف فيه `missing`، فلا شارات ولا تجاور لصفوف try كتاب له هذا المخرج)؛ وإلا فالذي في
`exercise_badges.json` له شارة مقروءة (`method: badges`: كل تدريب لمثال شارته لا لكل أمثلة الصفحة)، وإلا فالتجاور
(`method: adjacency`).
الدرس المأخوذ من «حاول أن تحل» (`try` أو `student_text`) وله شارة مقروءة يحمل بجانب صفوفه غلافًا ثانيًا `practice` من الشارات
(`method: badges`): تمارين قسم «تمارين» لكل مثال، ومنها أمثلة بلا سطر مقروء. صفوف الشارات فيه كما قُرئت: تمرين في صفوف
try الخام لا يُحذف منه هنا، فالتصحيح قد يُخرجه من صفوف try؛ الكاتب (`book_numbers.practice_groups`) يحذف ما في صفوف try
النهائية. حالته `review` وتُعتمد وحدها بتصحيح مساره `[lessons, <الدرس>, practice]`؛ تصحيح صفوف الدرس يُبقيه.
اختيار المالك في `exercise_manual.json` (`exercise_manual.py`) يغلب غلاف الشارات: `practice` بمصدر teacher وحالة ok.
"""

from __future__ import annotations

import json
from typing import Any

from . import exercise_badges, exercise_manual, exercise_try
from .config import Book
from .fields import field
from .fusion import settings as fusion_settings
from .text import chain_max


def page_numbers(book: Book, page: int) -> tuple[set[int], set[int]]:
    """(أرقام الأمثلة، أرقام التدريبات) كما رأتها الرؤية في الصفحة؛ فارغتان بلا ملف."""
    path = book.dir("vision") / f"{page:04d}.json"
    if not path.exists():
        return set(), set()
    data = json.loads(path.read_text(encoding="utf-8"))

    def ints(key: str) -> set[int]:
        return {x for x in data.get(key, []) if isinstance(x, int) and not isinstance(x, bool) and x >= 1}

    return ints("examples"), ints("exercises")


def link(
    span: tuple[int, int],
    accepted: set[int],
    pages: dict[int, tuple[set[int], set[int]]],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """ربط درس واحد. `pages`: صفحة → (أمثلة، تدريبات) من الرؤية؛ `cfg` فيه max_exercise وjump.exercises وdegenerate."""
    first, last = span
    seen = {
        n: {x for x in pages.get(n, (set(), set()))[1] if x <= cfg["max_exercise"]}
        for n in range(first, last + 1)
    }
    seen = {n: (set() if len(xs) > cfg["degenerate"] else xs) for n, xs in seen.items()}
    cap = chain_max(set().union(*seen.values()), cfg["jump"]["exercises"])
    linked: dict[int, set[int]] = {x: set() for x in accepted}
    where: dict[int, set[int]] = {x: set() for x in accepted}
    unlinked: set[int] = set()
    shared: list[int] = []
    for n, exercises in seen.items():
        exercises = {x for x in exercises if x <= cap}
        if not exercises:
            continue
        here = pages[n][0] & accepted
        if not here:
            unlinked |= exercises
            continue
        if len(here) > 1:
            shared.append(n)
        for example in here:
            linked[example] |= exercises
            where[example].add(n)
    everything = set().union(*linked.values()) if linked else set()
    return {
        "links": [
            {"example": x, "exercises": sorted(linked[x]), "pages": sorted(where[x])}
            for x in sorted(accepted)
        ],
        "unlinked": sorted(unlinked - everything),
        "shared_pages": shared,
    }


def stage_lessons(book: Book, name: str) -> dict[str, Any]:
    """دروس مخرج مرحلة ربط مقروء إن كُتب (يُشغَّل قبل هذه بالاسم)؛ فارغة بلا ملف."""
    path = book.output(name)
    return json.loads(path.read_text(encoding="utf-8"))["lessons"] if path.exists() else {}


def _read_field(rows: list[dict[str, Any]], method: str, **extra: Any) -> dict[str, Any]:
    """غلاف صفوف مستنتجة: للمراجعة إن ربطت تدريبًا وإلا مفقودة."""
    status = "review" if any(row["exercises"] for row in rows) else "missing"
    return field(rows, "derived", status, **extra, method=method)


def build(book: Book, layout: dict[str, Any], examples: dict[str, Any]) -> dict[str, Any]:
    cfg = fusion_settings(book)
    tried = stage_lessons(book, "exercise_try")
    badged = stage_lessons(book, "exercise_badges")
    # كتاب له طبقة نص: صفوف try منها وحدها حيث لا سطر مقروء، فلا شارات ولا تجاور لصفوفه
    layered = book.output("student_text").exists()
    texts = stage_lessons(book, "student_text")
    result: dict[str, Any] = {"book": book.id, "lessons": {}}
    for r in layout["lessons"]:
        lesson = r["id"]
        accepted = exercise_manual.accepted_examples(examples, lesson)
        usable = bool(r["pages_pdf"] and accepted)
        # إحالة مقروءة واحدة تكفي: الصفحة نفسها تغلب تجاور الأرقام
        if usable and exercise_try.readable(tried.get(lesson)):
            method, rows, unlinked = "try", tried[lesson]["value"], tried[lesson]["unlinked"]
        elif layered:
            rows = texts.get(lesson, {}).get("try", {}).get("value") or []
            method, unlinked = "student_text", []
        elif usable and exercise_badges.readable(badged.get(lesson)):
            method, rows, unlinked = "badges", badged[lesson]["value"], badged[lesson]["unlinked"]
        else:
            method = "adjacency"
        if method != "adjacency":
            result["lessons"][lesson] = _read_field(rows, method, unlinked=unlinked, shared_pages=[])
            badges = badged.get(lesson)
            if method != "badges" and exercise_badges.readable(badges):
                practice = [dict(row) for row in badges["value"]]
                result["lessons"][lesson]["practice"] = _read_field(practice, "badges")
            continue
        if not usable or not book.has_dir("vision"):
            result["lessons"][lesson] = field([], "derived", "missing", method=method)
            continue
        span = (r["pages_pdf"][0], r["pages_pdf"][1])
        pages = {n: page_numbers(book, n) for n in range(span[0], span[1] + 1)}
        got = link(span, accepted, pages, cfg)
        result["lessons"][lesson] = _read_field(
            got["links"], method, unlinked=got["unlinked"], shared_pages=got["shared_pages"]
        )
    exercise_manual.apply(book, result, examples)
    return result


def summarize(result: dict[str, Any]) -> dict[str, Any]:
    ls = result["lessons"]
    rows = [row for v in ls.values() for row in v["value"]]
    return {
        "lessons": len(ls),
        "examples": len(rows),
        "linked_examples": sum(bool(row["exercises"]) for row in rows),
        "practice_examples": sum(
            bool(row["exercises"]) for v in ls.values() for row in v.get("practice", {}).get("value", [])
        ),
        "review": [k for k, v in ls.items() if v["status"] == "review"],
        "practice_review": [k for k, v in ls.items() if v.get("practice", {}).get("status") == "review"],
        "missing": [k for k, v in ls.items() if v["status"] == "missing"],
    }
