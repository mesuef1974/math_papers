"""بطاقات الخروج بأسماء الشعبة (M7.1 أ، قرار المالك 2026-12-05): نسخة لكل طالب من قائمة شعبة المعلم باسمه ورمز ورقته
الموقَّع (`apps/papers/sheet_code.py`) في PDF وWord.

البطاقة نفسها بطاقة خروج باقة الحصة (لقطتها المحفوظة)، والرمز وصفة بندها من `period_items` نفسه الذي يبني العرض
وإدخال النتائج، فيُعاد منه البند الذي طُبع ويُعرف صاحبه عند معلمه (`selectors.read_sheet_code`). الأسماء تدخل حمولة
الطباعة وحدها: لا لقطة ولا تخزين ولا سجل، وتبقى في الكاش مدة مهمة الملف (`pdf.register_job`). البناء في عامل Celery:
QR لكل طالب وحده يتجاوز زمن الطلب."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import replace

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractBaseUser
from django.core.cache import cache

from apps.core.services import record_audit
from apps.papers import pdf, sheet_code
from apps.papers.domain.generators import generator_version
from apps.papers.domain.item_bank import Item
from apps.papers.sheet_code import SheetRecipe

from . import selectors, services
from .domain.calendar_engine import PlanningError
from .domain.check_items import period_items
from .domain.lesson_package import EXIT

logger = logging.getLogger(__name__)

MAX_CARDS = 40  # حد أوراق صفحة الطباعة كالحزمة العلاجية (`MAX_BUNDLE_PAPERS` في papers/api.py)
NO_ITEM = "بطاقة خروج هذه الحصة بلا بند موضوعي، فلا رمز لها"
MISMATCH = "بطاقة الخروج في باقة الحصة لا تطابق بند الحصة الآن: أعد المحاولة بعد تحديث التحضير"


def target(course: str, lesson: str, k: int, section: str) -> str:
    """هدف سجل التدقيق: الحصة والشعبة، بلا طالب."""
    return f"{course}/{lesson}/{k}/{section}"


def title(lesson: str, k: int, section: str) -> str:
    """اسم الملف: الدرس والحصة والشعبة، بلا اسم طالب."""
    return f"بطاقات الخروج {lesson} الحصة {k} الشعبة {section}"


def _inflight_key(owner_id: int, course: str, lesson: str, k: int, section: str, fmt: str) -> str:
    raw = json.dumps([owner_id, course, lesson, k, section, fmt], ensure_ascii=False)
    return f"exit-cards:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]}"


def start(
    owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str, fmt: str
) -> tuple[dict, bool]:
    """مهمة ملف البطاقات للحصة والشعبة والصيغة: الجارية منها تُعاد ولا تُسجَّل ثانية (تكرار الضغط لا يملأ طابور العامل)،
    وإلا مهمة جديدة. (المهمة، أهي جديدة؟)؛ UnavailableError من `pdf.register_job`."""
    key = _inflight_key(owner.pk, course, lesson, k, section, fmt)
    current = pdf.job_status(owner.pk, cache.get(key) or "")
    if current and current["status"] in ("queued", "running"):
        return current, False
    meta = pdf.register_job(owner.pk, title(lesson, k, section), fmt)
    cache.set(key, meta["id"], pdf.TTL)
    return meta, True


def exit_recipe(owner: AbstractBaseUser, course: str, lesson: str, k: int) -> tuple[SheetRecipe, Item]:
    """وصفة بطاقة خروج الحصة بلا طالب (`student=0`) وبندها، من تحضير المعلم. `PrepNotFoundError` لحصة مجهولة،
    و`PlanningError` لحصة سؤال خروجها مقالي (التصحيح بالكاميرا للموضوعي وحده)."""
    prep = selectors.period_item(course, lesson, k, owner).prep
    items = period_items(prep)
    if items.exit is None or items.exit_seed is None or prep.exit_ticket is None:
        raise PlanningError(NO_ITEM)
    recipe = SheetRecipe(
        sheet_code.EXIT,
        course,
        lesson,
        k,
        prep.exit_ticket.example,
        items.exit_seed,
        0,
        generator_version(course),
        items.exit.variant,
    )
    return recipe, items.exit


def payload(owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str, date: str = "") -> dict:
    """حمولة الطباعة: بطاقة خروج الباقة وحدها بلا مفتاح، وبطاقة لكل طالب في الشعبة بترتيب رقم القيد باسمه ورمزه ومصفوفة
    QR. `SectionNotOwnedError` لشعبة ليست للمعلم، و`PlanningError` لما لا تُبنى منه البطاقات."""
    section, roster = selectors.owned_roster(owner, section)
    base, item = exit_recipe(owner, course, lesson, k)
    students = list(roster.order_by("enrollment_no"))
    if len(students) > MAX_CARDS:
        raise PlanningError(f"البطاقات تتسع لـ {MAX_CARDS} طالبًا")
    printed = services.lesson_package_payload(owner, course, lesson, k, date, section)
    package = printed["package"]
    sheet = next((s for s in package["sheets"] if s["kind"] == EXIT), None)
    entry = sheet["entries"][0] if sheet and len(sheet["entries"]) == 1 else {}
    # الرمز يصف البند المطبوع نفسه: اللقطة والبند من تحضير واحد، وإلا فلا بطاقة بوصفة غير ورقتها
    if (entry.get("example"), entry.get("variant"), entry.get("options")) != (
        base.example,
        base.variant,
        [option.text for option in item.options],
    ):
        raise PlanningError(MISMATCH)
    cards = []
    for student in students:
        code = sheet_code.encode(replace(base, student=student.pk))
        cards.append(
            {
                "student": f"{student.first_name} {student.last_name}",
                "code": code,
                "qr": list(sheet_code.qr_rows(code)),
            }
        )
    return {
        **printed,
        "package": {**package, "sheets": [{**sheet, "cards": cards}], "part": "sheets"},
        "show_key": False,
    }


def run(job_id: str, owner_id: int, course: str, lesson: str, k: int, section: str) -> str:
    """يبني الحمولة ويطبعها في مهمة الملف المسجَّلة (`pdf.register_job`)، أو يسجّل فيها سبب تعذّرها للمعلم. سجل التدقيق
    عدد البطاقات وحالة الملف وحدهما. idempotent: إعادتها تطبع الحمولة نفسها في المهمة نفسها."""
    owner = get_user_model().objects.get(pk=owner_id)
    try:
        data = payload(owner, course, lesson, k, section)
    except (PlanningError, selectors.SectionNotOwnedError, selectors.PrepNotFoundError) as error:
        pdf.fail_job(job_id, str(error))
        return ""
    except Exception as error:  # noqa: BLE001 — النوع وحده في السجل: رسالة الأصل قد تحمل اسم طالب
        logger.error("فشل بناء بطاقات الخروج: %s", type(error).__name__)
        pdf.fail_job(job_id)
        return ""
    pdf.complete_job(job_id, data)
    status = (pdf.job_status(owner_id, job_id) or {}).get("status", "expired")
    cards = len(data["package"]["sheets"][0]["cards"])
    record_audit(
        action="exit_cards.build",
        actor=owner,
        target=target(course, lesson, k, section),
        payload={"cards": cards, "status": status},
    )
    return job_id
