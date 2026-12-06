"""نسخ الطلاب من اختبار قصير أو تجريبي محفوظ (M7.1 ب2 وب3، قرار المالك 2026-12-06): نسخة لكل طالب في شعبة المعلم
باسمه ورمز ورقته الموقَّع (`apps/papers/sheet_code.py`)، بالنموذج الذي يختاره المعلم: أ للجميع، أو ب للجميع، أو تناوب
بترتيب رقم القيد. ونسخة التجريبي معها ورقة تظليل أسئلة الاختيار من متعدد باسم صاحبها ورمزه نفسه (ما تقرؤه الكاميرا في
M7.2)، ومفتاح كل نموذج معه مفتاح ورقة إجابته؛ والقصير بلا ورقة تظليل.

النسخة من `papers.services.copy_paper` نفسه الذي يقرأ به الرمز (`selectors.read_sheet_code`): أ لقطة الورقة كما حُفظت،
وب مبني من لقطتها، وبصمتها في الرمز فلا تُصحَّح نسخة عُدّلت ورقتها بعد الطباعة أو غيّر المولّد نموذجها. الاسم وحده بلا
رقم قيد في ترويسة النسخة، والرمز بعد ختامها، وبعد النسخ مفتاح واحد لكل نموذج استُعمل بلا اسم، وبلا ورقة تظليل. الأسماء
تدخل حمولة الطباعة وحدها: لا لقطة ولا تخزين ولا سجل، وتبقى في الكاش مدة مهمة الملف (`pdf.register_job`). البناء في
عامل Celery كبطاقات الخروج: نموذج ب وQR لكل طالب يتجاوزان زمن الطلب. وكل نسخة تبدأ ورقة جديدة على الوجهين (M7.1 ب4،
قرار المالك 2026-12-06): صفحة فارغة عمدًا بعد كل نسخة صفحاتها فردية في PDF (`paginate`)، وقسم بصفحة فردية في Word."""

from __future__ import annotations

import hashlib
import json
import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractBaseUser
from django.core.cache import cache

from apps.core.services import record_audit
from apps.papers import pdf, sheet_code
from apps.papers.api import PaperOut
from apps.papers.domain.generators import generator_version
from apps.papers.models import SavedPaper
from apps.papers.selectors import print_profile, saved_paper
from apps.papers.services import COPY_FORMS, CopyError, copy_digest, copy_paper
from apps.papers.sheet_code import SavedCopy

from . import selectors
from .domain.calendar_engine import PlanningError

logger = logging.getLogger(__name__)

ALTERNATE = "alternate"
CHOICES = (*COPY_FORMS, ALTERNATE)  # أ للجميع، ب للجميع، تناوب
MAX_COPIES = 40  # حد أوراق صفحة الطباعة كالحزمة العلاجية (`MAX_BUNDLE_PAPERS` في papers/api.py)
GONE = "الورقة المحفوظة غير موجودة"


def target(pk: int, section: str) -> str:
    """هدف سجل التدقيق: الورقة والشعبة، بلا طالب."""
    return f"saved/{pk}/{section}"


def title(paper_title: str, section: str) -> str:
    """اسم الملف: عنوان الورقة والشعبة، بلا اسم طالب."""
    return f"{paper_title} – نسخ الشعبة {section}"


def forms_for(choice: str, count: int) -> list[str]:
    """نموذج كل نسخة بترتيب رقم القيد: التناوب أ ثم ب ثم أ…، وغيره نموذج واحد للجميع."""
    if choice == ALTERNATE:
        return [COPY_FORMS[index % 2] for index in range(count)]
    if choice not in COPY_FORMS:
        raise PlanningError(f"اختيار نموذج غير معروف: {choice}")
    return [choice] * count


def _inflight_key(owner_id: int, pk: int, section: str, choice: str, fmt: str) -> str:
    raw = json.dumps([owner_id, pk, section, choice, fmt], ensure_ascii=False)
    return f"student-copies:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]}"


def start(
    owner: AbstractBaseUser, pk: int, paper_title: str, section: str, choice: str, fmt: str
) -> tuple[dict, bool]:
    """مهمة ملف النسخ للورقة والشعبة والنموذج والصيغة: الجارية منها تُعاد ولا تُسجَّل ثانية (تكرار الضغط لا يملأ طابور
    العامل)، وإلا مهمة جديدة. (المهمة، أهي جديدة؟)؛ UnavailableError من `pdf.register_job`."""
    key = _inflight_key(owner.pk, pk, section, choice, fmt)
    current = pdf.job_status(owner.pk, cache.get(key) or "")
    if current and current["status"] in ("queued", "running"):
        return current, False
    meta = pdf.register_job(owner.pk, title(paper_title, section), fmt)
    cache.set(key, meta["id"], pdf.TTL)
    return meta, True


def payload(owner: AbstractBaseUser, pk: int, section: str, choice: str, date: str = "") -> dict:
    """حمولة الطباعة: نسخة لكل طالب في الشعبة بترتيب رقم القيد باسمه ورمزه ومصفوفة QR، ثم مفتاح لكل نموذج استُعمل
    (`keys`) بلا اسم. حتمية من مدخلاتها. `SectionNotOwnedError` لشعبة ليست للمعلم، و`PlanningError` لورقة ليست له أو
    شعبة تتجاوز الحد، و`CopyError` لورقة لا تُنسخ أو نموذج ب لا يُبنى."""
    section, roster = selectors.owned_roster(owner, section)
    row = saved_paper(owner, pk)
    if row is None:
        raise PlanningError(GONE)
    students = list(roster.order_by("enrollment_no"))
    if len(students) > MAX_COPIES:
        raise PlanningError(f"النسخ تتسع لـ {MAX_COPIES} طالبًا")
    forms = forms_for(choice, len(students))
    printed = {form: copy_paper(row, form) for form in COPY_FORMS if form in forms}
    digests = {form: copy_digest(paper) for form, paper in printed.items()}
    generator = generator_version(row.course.slug)
    # الطباعة بمخطط الورقة نفسه (توزيع الدرجات والمصدر مشتقان)، والبصمة من النسخة كما يبنيها قارئ الرمز
    sheets = {form: PaperOut.model_validate(paper).dict() for form, paper in printed.items()}
    names, codes = [], []
    for student, form in zip(students, forms, strict=True):
        code = sheet_code.encode(SavedCopy(row.kind, row.pk, form, student.pk, generator, digests[form]))
        names.append(f"{student.first_name} {student.last_name}")
        codes.append({"code": code, "qr": list(sheet_code.qr_rows(code))})
    return {
        "papers": [sheets[form] for form in forms],
        "students": names,
        "codes": codes,
        "keys": list(sheets.values()),
        "profile": print_profile(owner),
        "date": date,
        "section": section,
        "show_key": False,  # لا مفتاح لكل نسخة: مفتاح كل نموذج مرة في `keys`
        "bubble": row.kind == SavedPaper.Kind.EXAM,  # ورقة تظليل التجريبي باسم صاحبها ورمزه (M7.1 ب3)
        "copies": True,  # نموذج كل نسخة في ترويستها، وكل نسخة تبدأ ورقة جديدة على الوجهين
    }


def _single(data: dict, index: int, keys: bool = False) -> dict:
    """حمولة نسخة واحدة كما تُطبع في الملف (الترويسة نفسها بـ `copies`)، ومفاتيح النماذج بعدها إن طُلبت."""
    return {
        **data,
        "papers": [data["papers"][index]],
        "students": [data["students"][index]],
        "codes": [data["codes"][index]],
        "keys": data["keys"] if keys else [],
        "blank_after": [],
    }


def paginate(data: dict) -> int:
    """يضع `blank_after` لكل نسخة في الحمولة (قرار المالك 2026-12-06): صفحة فارغة عمدًا بعد كل نسخة صفحاتها فردية،
    ومنها الأخيرة لأن المفاتيح تليها، فتبدأ كل نسخة ورقة جديدة على الوجهين ولا يقع مفتاح على ظهر ورقة طالب. كل نسخة
    تُطبع منفردة (`pdf.part_pages`)، وصفحات المفاتيح فرق النسخة الأولى بمفاتيحها عنها وحدها (المفاتيح تبدأ صفحة جديدة).
    يعيد عدد صفحات الملف الكامل المنتظر؛ `pdf.PaginationError` لنسخة أو مفاتيح بلا صفحات."""
    count = len(data["papers"])
    pages = pdf.part_pages([_single(data, index) for index in range(count)] + [_single(data, 0, keys=True)])
    keys = pages.pop() - pages[0]
    if keys < 1:
        raise pdf.PaginationError(pdf.PAGINATION)
    data["blank_after"], total = pdf.duplex_blanks(pages, followed=True)
    return total + keys


def run(job_id: str, owner_id: int, pk: int, section: str, choice: str) -> str:
    """يبني الحمولة ويطبعها في مهمة الملف المسجَّلة (`pdf.register_job`)، أو يسجّل فيها سبب تعذّرها للمعلم. ملف PDF
    مرتَّب للوجهين (`paginate`) ويُرفض بعدد صفحات مخالف، وWord بلا متصفح يبدأ كل نسخة بصفحة فردية بنفسه. سجل التدقيق
    عدد النسخ بكل نموذج وحالة الملف وحدها. idempotent: إعادتها تطبع الحمولة نفسها في المهمة نفسها."""
    owner = get_user_model().objects.get(pk=owner_id)
    fmt = (pdf.job_status(owner_id, job_id) or {}).get("format")
    expected = 0
    try:
        data = payload(owner, pk, section, choice)
        if fmt == "pdf":
            expected = paginate(data)
    except (PlanningError, CopyError, selectors.SectionNotOwnedError, pdf.PaginationError) as error:
        pdf.fail_job(job_id, str(error))
        return ""
    except Exception as error:  # noqa: BLE001 — النوع وحده في السجل: رسالة الأصل قد تحمل اسم طالب
        logger.error("فشل بناء نسخ الطلاب: %s", type(error).__name__)
        pdf.fail_job(job_id)
        return ""
    pdf.complete_job(job_id, data, pages=expected)
    status = (pdf.job_status(owner_id, job_id) or {}).get("status", "expired")
    forms = [paper["form"] for paper in data["papers"]]
    record_audit(
        action="copies.build",
        actor=owner,
        target=target(pk, section),
        payload={
            "copies": len(forms),
            "forms": {form: forms.count(form) for form in COPY_FORMS},
            "status": status,
        },
    )
    return job_id
