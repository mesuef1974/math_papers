"""رمز الورقة (M7.1، قرار المالك 2026-12-05): وصفة الورقة موقَّعة تُطبع QR وتحته نصها نفسه، تمهيدًا للتصحيح بالكاميرا.

الوصفة مفاتيح بلا اسم ولا رقم قيد: نوع الورقة والمقرر والدرس والحصة ومثال البند وبذرته ورقم صف `SectionStudent`
الداخلي وبصمة المولّد (`generator_version`) واسم الصيغة. منها يُعاد البند نفسه (`item_bank.exit_ticket_named`) ويُعرف
صاحب الورقة عند معلمه وحده، بلا جدول جديد. التوقيع لا يُخفي الوصفة، فلا يدخلها بيان شخصي (PDPPL).

الشكل `1/X/<مقرر>/<درس>/<حصة>/<مثال>/<بذرة>/<طالب>/<مولّد>/<صيغة>:<توقيع>`: نص قصير يصلح لـ QR صغير تقرؤه الكاميرا.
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

FORMAT = "1"  # إصدار الشكل: حقل جديد أو ترتيب آخر إصدار جديد، والرموز المطبوعة بالقديم تبقى تُقرأ به
SALT = "papers.sheet-code"
SIGNATURE_CHARS = 22
FIELD_SEP = "/"
EXIT = "exit"
KIND_CODES = {EXIT: "X"}  # الورقة العلاجية والاختبار القصير والتجريبي تُضاف هنا (M7.1 ب) بالحقول نفسها
KINDS = {code: kind for kind, code in KIND_CODES.items()}
QR_ERROR = "m"  # تصحيح 15%: ثنية الورقة أو بقعة حبر لا تُفسد القراءة، والرمز يبقى صغيرًا
QR_QUIET = 4  # المنطقة الهادئة حول الرمز بالوحدات (معيار QR)

_NAME = re.compile(r"[A-Za-z0-9_.-]{1,40}")
_NUMBER = re.compile(r"0|[1-9][0-9]{0,9}")
_GENERATOR = re.compile(r"[0-9a-f]{12}")
_VARIANT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,79}")
# الرمز كما يُطبع: يلتقطه قارئ نص Word أو صورة النص تحت QR
CODE_PATTERN = re.compile(rf"{FORMAT}/[A-Z](?:/[A-Za-z0-9_.-]+){{8}}:[A-Za-z0-9_-]{{{SIGNATURE_CHARS}}}")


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


class _Signer(signing.Signer):
    """توقيع Django نفسه (المفتاح والملح والمفاتيح السابقة والمقارنة الثابتة الزمن) مقصوصًا ليبقى QR صغيرًا."""

    def signature(self, value, key=None):
        return super().signature(value, key)[:SIGNATURE_CHARS]


def _signer() -> _Signer:
    return _Signer(salt=SALT, algorithm="sha256")  # يُبنى عند كل استدعاء: يقرأ المفاتيح الحالية من الإعدادات


def _fields(recipe: SheetRecipe) -> list[str]:
    values = [getattr(recipe, f.name) for f in fields(SheetRecipe)]
    if recipe.kind not in KIND_CODES:
        raise ValueError(f"نوع ورقة بلا رمز: {recipe.kind}")
    checks = (
        (_NAME, recipe.course),
        (_NAME, recipe.lesson),
        (_GENERATOR, recipe.generator),
        (_VARIANT, recipe.variant),
        *((_NUMBER, str(n)) for n in (recipe.k, recipe.example, recipe.seed, recipe.student)),
    )
    if any(not pattern.fullmatch(value) for pattern, value in checks):
        raise ValueError("وصفة الورقة خارج شكل الرمز")
    return [KIND_CODES[recipe.kind], *(str(v) for v in values[1:])]


def encode(recipe: SheetRecipe) -> str:
    """الرمز الموقَّع للوصفة: حتمي، فالوصفة نفسها رمز واحد في كل إخراج."""
    return _signer().sign(FIELD_SEP.join([FORMAT, *_fields(recipe)]))


def decode(code: str) -> SheetRecipe:
    """الوصفة من رمز موقَّع؛ التوقيع أولًا ثم الشكل. `InvalidSheetCodeError` لكل رمز لا يُقبل."""
    code = code.strip()
    if not CODE_PATTERN.fullmatch(code):
        raise InvalidSheetCodeError
    try:
        value = _signer().unsign(code)
    except signing.BadSignature as error:
        raise InvalidSheetCodeError from error
    version, kind, course, lesson, k, example, seed, student, generator, variant = value.split(FIELD_SEP)
    if version != FORMAT or kind not in KINDS:
        raise InvalidSheetCodeError
    try:
        recipe = SheetRecipe(
            KINDS[kind], course, lesson, int(k), int(example), int(seed), int(student), generator, variant
        )
        canonical = _fields(recipe)
    except ValueError as error:
        raise InvalidSheetCodeError from error
    if canonical != [kind, course, lesson, k, example, seed, student, generator, variant]:
        raise InvalidSheetCodeError  # الأرقام بصيغتها الوحيدة: لا أصفار بادئة ولا إشارة
    return recipe


def find_codes(text: str) -> list[str]:
    """الرموز المطبوعة في نص (نص Word أو ما يُقرأ من الورقة) بترتيبها."""
    return CODE_PATTERN.findall(text)


def _qr(code: str) -> segno.QRCode:
    return segno.make(code, error=QR_ERROR, micro=False)


def qr_rows(code: str) -> tuple[str, ...]:
    """مصفوفة QR من segno بلا منطقة هادئة: صف لكل سطر وحدات، «1» للداكنة. ترسمها صفحة الطباعة مسارًا واحدًا."""
    return tuple("".join("1" if module else "0" for module in row) for row in _qr(code).matrix_iter(border=0))


def qr_png(code: str, scale: int = 8) -> bytes:
    """QR صورة PNG بمنطقته الهادئة لملف Word (segno يكتب PNG بلا Pillow)."""
    out = io.BytesIO()
    _qr(code).save(out, kind="png", scale=scale, border=QR_QUIET)
    return out.getvalue()
