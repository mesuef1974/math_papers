"""مسودة مهارة كل مثال وتمثيلاته بالرؤية من مقاطع الأمثلة، لمقرر من كتاب بلا دروس بصياغتنا.

المدخل مقاطع `dirs.<student_clips.target>` بأسماء `student_clips.NAME`؛ المقطع الأول للمثال وحده يُسأل عنه (لا التتمات).
المخرج `example_skills.json` في مجلد الكتاب (خارج المستودع) مسودةً (`status: "draft"`) يعتمدها المالك، ثم يكتبها
`manage.py write_example_skills` في ملفات الدروس. مستأنَفة: مثال له مدخل لا يُسأل ثانية إلا بـ `--force`، والملف يُكتب بعد كل
درس. ما اعتمده المالك (`status` غير `draft`) لا يُكتب فوقه إلا بـ `--force`، فيعود مسودةً بلا نص اعتماد.
الرؤية مُحقَنة: `ask(صورة، سؤال، مخطط) -> dict`. الملخص أعداد وحدها: لا مهارة ولا نص في أي مخرج.

الإعداد `example_skills` في book.yaml: `course` (معرّف المقرر، مطلوب) و`questions` (تتقدم على الافتراضية بالمعرّف).
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from . import reps, student_clips
from .config import Book
from .reps import Ask, schema

SCHEMA_VERSION = 1
DRAFT = "draft"
MAX_SKILL = 160  # حد القبول؛ السؤال يطلب 120
SKILL = schema("k", {"skill": {"type": "string"}})
QUESTIONS: dict[str, str] = {
    "skill": (
        "في هذه الصورة مثال محلول في الرياضيات. اكتب بصياغتك جملة عربية واحدة تبدأ بفعل مضارع للغائب (يحسب، يجد، يكامل، يحدد) "
        "تصف المهارة الرياضية التي يتدرب عليها الطالب فيه، بلا أرقام المثال ولا عباراته ولا نسخ من نصه، في 120 محرفًا على الأكثر."
    ),
}
# تمثيل `schemas.REPRESENTATIONS` -> معرّف سؤاله في `reps.QUESTIONS`
REPRESENTATION_QUESTIONS: dict[str, str] = {
    "جدول": "table",
    "بياني": "axes",
    "جبري": "base_algebra",
    "سياق": "context",
}


class ExampleSkillsError(RuntimeError):
    pass


def settings(book: Book) -> dict[str, Any]:
    return book.get("example_skills") or {}


def question(book: Book, qid: str) -> str:
    return {**QUESTIONS, **settings(book).get("questions", {})}[qid]


def clips(book: Book, lessons: list[str] | None = None) -> dict[str, dict[int, Path]]:
    """{درس: {مثال: مقطعه الأول}} بترتيب عددي؛ إن تعدد المقطع بلا `_cont` للمثال فأقدم صفحاته."""
    key = student_clips.settings(book)["target"]
    if not book.has_dir(key) or not book.dir(key).is_dir():
        raise ExampleSkillsError(f"لا مجلد مقاطع (dirs.{key})")
    first: dict[tuple[str, int], tuple[int, Path]] = {}
    for path in book.dir(key).glob("*.png"):
        clip = student_clips.parse(path.name)
        if clip is None or clip.cont or (lessons and clip.lesson not in lessons):
            continue
        at = (clip.lesson, clip.n)
        if at not in first or clip.page < first[at][0]:
            first[at] = (clip.page, path)
    out: dict[str, dict[int, Path]] = {}
    for lesson, n in sorted(first, key=lambda k: (_order(k[0]), k[1])):
        out.setdefault(lesson, {})[n] = first[lesson, n][1]
    if not out:
        raise ExampleSkillsError("لا مقاطع أمثلة للدروس المطلوبة")
    return out


def _order(code: str) -> tuple[int, ...]:
    return tuple(int(part) for part in code.split("."))


def prepare(book: Book, lessons: list[str] | None = None, force: bool = False) -> dict[str, Any]:
    """فحوص ما قبل الخادم (المقرر والمقاطع والملف القائم)؛ ترفع ExampleSkillsError قبل تشغيل أي نموذج."""
    from apps.knowledge.domain.example_skills import check_shape

    course = settings(book).get("course")
    if not isinstance(course, str) or not course:
        raise ExampleSkillsError("لا example_skills.course في book.yaml")
    found = clips(book, lessons)
    path = book.output("example_skills")
    document: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "course": course,
        "status": DRAFT,
        "approved": "",
        "lessons": {},
    }
    if path.exists():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            status, known, owner = old["status"], old["lessons"], old["course"]
        except (ValueError, KeyError, TypeError) as e:
            raise ExampleSkillsError(f"ملف قائم غير صالح: {path.name}") from e
        try:
            check_shape(known)  # قبل الخادم: `_save` و`run` يفترضان هذا الشكل
        except ValueError as e:  # رسائل check_shape موضع وسبب بلا قيمة
            raise ExampleSkillsError(f"ملف قائم غير صالح: {path.name}: {e}") from None
        known = {code: dict(entries) for code, entries in known.items()}
        if status != DRAFT and not force:
            raise ExampleSkillsError(f"{path.name} ليس مسودة (اعتمده المالك)؛ --force يعيده مسودة")
        if owner != course:
            raise ExampleSkillsError(f"{path.name} لمقرر آخر")
        document["lessons"] = known
    return {"path": path, "clips": found, "document": document, "force": force}


def _skill(got: Any) -> str:
    from apps.knowledge.domain.schemas import safe_text

    value = got.get("skill") if isinstance(got, dict) else None
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if len(value) > MAX_SKILL:
        return ""
    try:
        return safe_text(value)
    except ValueError:
        return ""


def _save(path: Path, document: dict[str, Any]) -> None:
    lessons = document["lessons"]
    ordered = {
        code: {n: lessons[code][n] for n in sorted(lessons[code], key=int)}
        for code in sorted(lessons, key=_order)
    }
    payload = json.dumps({**document, "lessons": ordered}, ensure_ascii=False, indent=1) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def run(book: Book, ask: Ask, plan: dict[str, Any]) -> dict[str, Any]:
    """يسأل عن أمثلة خطة `prepare` الغائبة عن الملف (أو كلها بـ force) ويكتب بعد كل درس؛ يعيد أعدادًا فقط."""
    from apps.knowledge.domain.schemas import REPRESENTATIONS

    document, force = plan["document"], plan["force"]
    texts = {name: reps.question(book, REPRESENTATION_QUESTIONS[name]) for name in REPRESENTATIONS}
    done: dict[str, Any] = {
        "lessons": len(plan["clips"]),
        "asked": 0,
        "skipped": 0,
        "empty": 0,
        "representations": dict.fromkeys(REPRESENTATIONS, 0),
    }
    for lesson, examples in plan["clips"].items():
        entries = dict(document["lessons"].get(lesson, {}))
        for n, image in examples.items():
            if str(n) in entries and not force:
                done["skipped"] += 1
                continue
            skill = _skill(ask(image, question(book, "skill"), SKILL))
            found = [name for name, text in texts.items() if reps.vote(ask, image, text)]
            entries[str(n)] = {"skill": skill, "representations": found}
            done["asked"] += 1
            done["empty"] += not skill
            for name in found:
                done["representations"][name] += 1
        document["lessons"][lesson] = entries
        _save(plan["path"], document)
    return done
