"""رمز الورقة (M7.1، قرار المالك 2026-12-05): وصفة الورقة موقَّعة تُطبع QR وتحته نصها نفسه، تمهيدًا للتصحيح بالكاميرا.

الوصفة مفاتيح بلا اسم ولا رقم قيد: نوع الورقة والمقرر والدرس والحصة ومثال البند وبذرته ورقم صف `SectionStudent`
الداخلي وبصمة المولّد (`generator_version`) واسم الصيغة. منها يُعاد البند نفسه (`item_bank.exit_ticket_named`) ويُعرف
صاحب الورقة عند معلمه وحده، بلا جدول جديد. التوقيع لا يُخفي الوصفة، فلا يدخلها بيان شخصي (PDPPL).

الشكل `1/X/<مقرر>/<درس>/<حصة>/<مثال>/<بذرة>/<طالب>/<مولّد>/<صيغة>:<توقيع>`: نص قصير يصلح لـ QR صغير تقرؤه الكاميرا.
ولكل تخطيط إصداره وحقوله (M7.1 ب، قرار المالك 2026-12-05): الورقة العلاجية `2/R/<مقرر>/<درس>/<طالب>/<مولّد>` تعرّف
صاحبها ودرسها وحدهما (`StudentSheet`)، فأجزاؤها مقالية بلا درجات تُختار من أخطاء وقت البناء، وبذرتها تجزئة فيها رقم القيد.
ونسخة الطالب من ورقة محفوظة (M7.1 ب2، قرار المالك 2026-12-06) `3/Q/<ورقة>/<نموذج>/<طالب>/<مولّد>/<بصمة>`: رقم
`SavedPaper` والنموذج (A أو B) والطالب وبصمة المولّد عند الطباعة وبصمة النسخة المطبوعة (`SavedCopy`)، فالورقة المعدَّلة
بعد الطباعة أو النموذج ب الذي غيّر المولّد نسخته لا تُصحَّح بمفتاح غير مفتاحها (`apps/planning/student_copies.py`).
رموز `1/X` و`2/R` المطبوعة تبقى بايتًا بايتًا وتُقرأ كما هي.
التوقيع HMAC-SHA256 من `SECRET_KEY` بملح خاص عبر `signing.Signer` بلا ختم زمني (فالوصفة نفسها رمز واحد في PDF وWord
وكل إعادة بناء، والورقة المطبوعة لا تنتهي)، مقصوصًا إلى 22 محرفًا (132 بتًا)، ومفاتيح `SECRET_KEY_FALLBACKS` تقبل
الرمز القديم بعد تدوير المفتاح. الرمز المعدَّل أو المختلق أو المخالف للشكل `InvalidSheetCodeError` واحد بلا تفصيل.
نقي من Django إلا `signing`؛ التحقق من أن الطالب لمعلم القارئ في `apps/planning/exit_cards.py`."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, fields

import segno
from django.core import signing

SALT = "papers.sheet-code"
SIGNATURE_CHARS = 22
FIELD_SEP = "/"
EXIT = "exit"
REMEDIAL = "remedial"
QUIZ = "quiz"  # نوع `SavedPaper` نفسه
EXAM = "exam"  # الاختبار التجريبي المحفوظ (M7.1 ب3) على تخطيط النسخ نفسه برمز نوعه
KIND_CODES = {EXIT: "X", REMEDIAL: "R", QUIZ: "Q", EXAM: "E"}
KINDS = {code: kind for kind, code in KIND_CODES.items()}
QR_ERROR = "m"  # تصحيح 15%: ثنية الورقة أو بقعة حبر لا تُفسد القراءة، والرمز يبقى صغيرًا
QR_QUIET = 4  # المنطقة الهادئة حول الرمز بالوحدات (معيار QR)

_NAME = re.compile(r"[A-Za-z0-9_.-]{1,40}")
_NUMBER = re.compile(r"0|[1-9][0-9]{0,9}")
_GENERATOR = re.compile(r"[0-9a-f]{12}")
_VARIANT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,79}")
_FORM = re.compile(r"[AB]")
_DIGEST = re.compile(r"[0-9a-f]{12}")
# شكل كل حقل باسمه في أي تخطيط؛ الحقل العددي (`int`) بـ `_NUMBER`
_FIELD_PATTERNS = {
    "course": _NAME,
    "lesson": _NAME,
    "generator": _GENERATOR,
    "variant": _VARIANT,
    "form": _FORM,
    "digest": _DIGEST,
}
# الرمز كما يُطبع بأي تخطيط: يلتقطه قارئ نص Word أو صورة النص تحت QR، وعدد الحقول يفحصه تخطيط النوع
CODE_PATTERN = re.compile(rf"[1-9]/[A-Z](?:/[A-Za-z0-9_.-]+){{3,8}}:[A-Za-z0-9_-]{{{SIGNATURE_CHARS}}}")


class InvalidSheetCodeError(ValueError):
    """رمز لا يُقبل: توقيع لا يطابق، أو شكل مخالف، أو طالب ليس لمعلم القارئ. رسالة واحدة لكل الأسباب."""

    def __init__(self) -> None:
        super().__init__("رمز الورقة غير صالح")


@dataclass(frozen=True)
class SheetRecipe:
    kind: str
    course: str
    lesson: str
    k: int  # الحصة في الدرس
    example: int  # مثال الكتاب الذي يقيسه البند
    seed: int  # البذرة التي ولّدت البند فعلًا (`PeriodItems.exit_seed`)
    student: int  # رقم صف `SectionStudent` الداخلي: لا اسم ولا رقم قيد
    generator: str  # `generator_version(course)` عند الطباعة
    variant: str  # اسم دالة صيغة البند كما تحفظه النتيجة (`ItemResult.variant`)


@dataclass(frozen=True)
class StudentSheet:
    """ورقة طالب لا بند فيها تقرؤه الكاميرا (الورقة العلاجية): صاحبها ودرسها وحدهما، بلا بذرة ولا أجزاء."""

    kind: str
    course: str
    lesson: str
    student: int  # رقم صف `SectionStudent` الداخلي: لا اسم ولا رقم قيد
    generator: str  # `generator_version(course)` عند الطباعة


@dataclass(frozen=True)
class SavedCopy:
    """نسخة طالب من ورقة محفوظة (الاختبار القصير والتجريبي): الورقة ونموذجها وصاحبها، وبصمتان تربطان الرمز بما طُبع فعلًا."""

    kind: str  # نوع `SavedPaper` نفسه
    paper: int  # رقم `SavedPaper` الداخلي: حذفها يُبطل الرمز
    form: str  # A لقطة الورقة كما هي، وB المبني منها
    student: int  # رقم صف `SectionStudent` الداخلي: لا اسم ولا رقم قيد
    generator: str  # `generator_version(course)` عند الطباعة
    digest: str  # أول 12 محرفًا من بصمة النسخة المطبوعة (`papers.services.copy_digest`)


Recipe = SheetRecipe | StudentSheet | SavedCopy
# إصدار كل تخطيط وأنواعه: حقل جديد أو ترتيب آخر تخطيط جديد بإصدار جديد، والرموز المطبوعة بالقديم تبقى تُقرأ به
LAYOUTS: dict[str, tuple[type[Recipe], frozenset[str]]] = {
    "1": (SheetRecipe, frozenset({EXIT})),
    "2": (StudentSheet, frozenset({REMEDIAL})),
    "3": (SavedCopy, frozenset({QUIZ, EXAM})),
}
_VERSION_OF = {layout: version for version, (layout, _) in LAYOUTS.items()}


class _Signer(signing.Signer):
    """توقيع Django نفسه (المفتاح والملح والمفاتيح السابقة والمقارنة الثابتة الزمن) مقصوصًا ليبقى QR صغيرًا."""

    def signature(self, value, key=None):
        return super().signature(value, key)[:SIGNATURE_CHARS]


def _signer() -> _Signer:
    return _Signer(salt=SALT, algorithm="sha256")  # يُبنى عند كل استدعاء: يقرأ المفاتيح الحالية من الإعدادات


def _fields(recipe: Recipe) -> list[str]:
    """حقول الرمز بعد إصداره: رمز النوع ثم قيم تخطيطه بترتيبها، وكل حقل بشكله (`_FIELD_PATTERNS` أو العدد)."""
    version = _VERSION_OF.get(type(recipe))
    if version is None or recipe.kind not in LAYOUTS[version][1]:
        raise ValueError(f"نوع ورقة بلا رمز في هذا التخطيط: {recipe.kind}")
    values = []
    for field in fields(recipe)[1:]:
        value = str(getattr(recipe, field.name))
        pattern = _NUMBER if field.type == "int" else _FIELD_PATTERNS[field.name]
        if not pattern.fullmatch(value):
            raise ValueError("وصفة الورقة خارج شكل الرمز")
        values.append(value)
    return [KIND_CODES[recipe.kind], *values]


def encode(recipe: Recipe) -> str:
    """الرمز الموقَّع للوصفة بإصدار تخطيطها: حتمي، فالوصفة نفسها رمز واحد في كل إخراج."""
    values = _fields(recipe)
    return _signer().sign(FIELD_SEP.join([_VERSION_OF[type(recipe)], *values]))


def decode(code: str) -> Recipe:
    """الوصفة من رمز موقَّع؛ التوقيع أولًا ثم التخطيط بإصداره ونوعه وعدد حقوله وشكلها. `InvalidSheetCodeError` لكل رمز
    لا يُقبل."""
    code = code.strip()
    if not CODE_PATTERN.fullmatch(code):
        raise InvalidSheetCodeError
    try:
        value = _signer().unsign(code)
    except signing.BadSignature as error:
        raise InvalidSheetCodeError from error
    version, kind, *values = value.split(FIELD_SEP)
    layout = LAYOUTS.get(version)
    if layout is None or KINDS.get(kind) not in layout[1]:
        raise InvalidSheetCodeError
    names = fields(layout[0])[1:]
    if len(values) != len(names):
        raise InvalidSheetCodeError
    try:
        recipe = layout[0](
            KINDS[kind], *(int(v) if f.type == "int" else v for f, v in zip(names, values, strict=True))
        )
        canonical = _fields(recipe)
    except ValueError as error:
        raise InvalidSheetCodeError from error
    if canonical != [kind, *values]:
        raise InvalidSheetCodeError  # الأرقام بصيغتها الوحيدة: لا أصفار بادئة ولا إشارة
    return recipe


def find_codes(text: str) -> list[str]:
    """الرموز المطبوعة في نص (نص Word أو ما يُقرأ من الورقة) بترتيبها."""
    return CODE_PATTERN.findall(text)


def _qr(code: str) -> segno.QRCode:
    return segno.make(code, error=QR_ERROR, micro=False)


def qr_rows(code: str, border: int = 0) -> tuple[str, ...]:
    """مصفوفة QR من segno: صف لكل سطر وحدات، «1» للداكنة. ترسمها صفحة الطباعة مسارًا واحدًا بلا منطقة هادئة،
    وورقة التظليل (`answer_grid`) بمنطقتها `border=QR_QUIET` فتملأ صندوقها الثابت."""
    return tuple(
        "".join("1" if module else "0" for module in row) for row in _qr(code).matrix_iter(border=border)
    )


def qr_png(code: str, scale: int = 8) -> bytes:
    """QR صورة PNG بمنطقته الهادئة لملف Word (segno يكتب PNG بلا Pillow)."""
    out = io.BytesIO()
    _qr(code).save(out, kind="png", scale=scale, border=QR_QUIET)
    return out.getvalue()
