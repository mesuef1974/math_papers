"""عروض الدروس للمعلم المسجَّل (خلف `TeacherAuth`).

- GET  /decks/periods?course=        حصص الدروس بحالة معاييرها وجاهزية مقاطع أمثلتها
- POST /decks/                       يطلب بناء عرض حصة (مهمة خلفية) ويعيد حالته؛ `section` اختياري: عرض الشعبة بتهيئتها المعتمدة
- GET  /decks/status?course=&lesson=&k=[&section=]   الحالة: pending | ready | failed
- GET  /decks/download?course=&lesson=&k=[&section=] ملف PPTX الجاهز (403 لشعبة ليست للمعلم)
- GET  /preps/<مقرر>                 حصص الدروس بترتيب الخطة وحالة معاييرها
- GET  /preps/<مقرر>/<درس>/<k>       تحضير الحصة بنصوصه ومعاييره
- GET  /preps/<مقرر>/<درس>/<k>/word[?section=]  التحضير في Word بنموذج الوزارة (بنسخة المعلم من أهدافه، وبتهيئة الشعبة المعتمدة)
- GET  /preps/<مقرر>/<درس>/<k>/warmup?section=  التهيئة المتكيّفة لشعبة المعلم: قراره أو الاقتراح الحالي بأعداده وبنوده
- POST /preps/<مقرر>/<درس>/<k>/warmup  اعتماد الاقتراح كله أو رفضه للشعبة (نهائي؛ 409 لعكسه أو لاعتماد بلا اقتراح)
- GET  /preps/<مقرر>/<درس>/<k>/package[?section=]  فهرس باقة الحصة وحالتها: idle | pending | ready | stale | failed
- POST /preps/<مقرر>/<درس>/<k>/package[?section=]  يطلب بناء ملفها المضغوط (مهمة خلفية)؛ 503 بلا وسيط في الإنتاج
- GET  /preps/<مقرر>/<درس>/<k>/package/download[?section=]  الملف المضغوط؛ مع شعبة المعلم بعرضها وتحضيرها بتهيئتها
  المعتمدة (403 لشعبة ليست له)
- POST /preps/<مقرر>/<درس>/<k>/exit-cards  بطاقات الخروج بأسماء شعبة المعلم ورموزها الموقَّعة (M7.1) PDF أو Word: مهمة
  ملف تُستطلع بمسارات /pdf نفسها؛ 403 لشعبة ليست له و503 بلا وسيط في الإنتاج
- GET  /preps/<مقرر>/<درس>/<k>/run?section=  وضع الحصة: مراحل تحضير المعلم بدقائقها وحدّيها وما يُفعل وما يوزَّع وأسئلتها
  بإجاباتها منفصلة للكشف (403 لشعبة ليست له؛ وبلا شعبة بتحضيره كما هو)
- POST /preps/<مقرر>/<درس>/<k>/run/replan  اقتراح دقائق المراحل الباقية من سجل الواجهة، أو العجز والفائض بقدرهما
- POST /preps/<مقرر>/<درس>/<k>/run/report  تقرير الحصة للشعبة (المخطط مقابل الفعلي)، idempotent ببدايتها؛ وبلا شعبة الملخص وحده بلا حفظ
- PUT  /preps/<مقرر>/<درس>/<k>/objectives/<مثال>  نسخة المعلم من شرط الهدف ومعياره، واقتراحها اختياريًا
- DELETE /preps/<مقرر>/<درس>/<k>/objectives/<مثال>  استرجاع النص المعتمد
- POST /preps/<مقرر>/<درس>/<k>/review  علامة «راجعتُ أهداف الحصة»
- PUT  /preps/<مقرر>/<درس>/<k>/override  تعديل المعلم لحصص الدرس (التوزيع والاستراتيجيات والتمارين المحذوفة)، له وحده
- DELETE /preps/<مقرر>/<درس>/<k>/override  استرجاع التحضير المشترك للدرس
- POST /results/<مقرر>/<درس>          نتائج طلاب شعبة في بنود الدرس دفعة واحدة (idempotent؛ نوع الخطأ من بنك البنود)
- GET  /results/<مقرر>/<درس>?section=  نتائج شعبة من شعب المعلم وأعداد أخطائها بالنوع؛ 403 لشعبة ليست له
- GET  /results/sections              شعب المعلم (ما له فيه طلاب)
- GET  /results/<مقرر>/<درس>/items    بنود بطاقات الخروج المعروضة في حصص الدرس (المثال والبذرة والنص) بلا الصحيح
- GET  /misconceptions/<مقرر>/<درس>?section=  لوحة سوء الفهم: طلاب كل نوع خطأ في شعبة المعلم؛ 403 لشعبة ليست له
- POST /remedial-packs/<مقرر>/<درس>             يطلب الحزمة العلاجية لشعبة المعلم (مهمة خلفية)؛ 503 بلا وسيط في الإنتاج
- GET  /remedial-packs/<مقرر>/<درس>?section=    حالتها: idle | pending | ready | failed
- GET  /remedial-packs/<مقرر>/<درس>/download?section=  ملف PDF من التطبيق، بمفتاح يشتقه الخادم
- GET  /readiness                     جداول المواصفات بجاهزيتها للتوليد (صفحة الجاهزية)
- GET  /readiness/<جدول>              خريطة الجاهزية: خانة × شعبة من شعب المعلم في مقرر الجدول
- GET  /readiness/<جدول>/review?section=&periods=  خطة مراجعة شعبة المعلم قبل الاختبار؛ 403 لشعبة ليست له
- GET  /coordinator/readiness         الجداول نفسها لمنسّق المادة وحده (M10.2)؛ 403 لغيره ويُسجَّل
- GET  /coordinator/readiness/<جدول>  لوحة مقارنة شعب مدرسة المنسّق: صف لكل (معلم، شعبة) بأعداد بلا أسماء طلاب
- GET  /consents/<مقرر>?section=       طلاب شعبة المعلم وحالة موافقة أولياء أمورهم في عام المقرر؛ 403 لشعبة ليست له
- POST /consents/<مقرر>                وصول الموافقة الموقّعة لطلاب من الشعبة (idempotent؛ بلا بيان لولي الأمر)
- POST /consents/<مقرر>/withdraw       سحب موافقة طالب (idempotent): لا تقرير يُبنى له بعدها، ويُحذف ملف التقارير المبني
- GET  /guardian-reports/<مقرر>?section=&week=  حالة ملف تقارير الأسبوع لأولياء الأمور وأعداده (M9.2)
- POST /guardian-reports/<مقرر>        يطلب بناءه (مهمة خلفية)؛ 503 بلا وسيط، 422 لأسبوع ليس أحدًا أو لم يبدأ
- GET  /guardian-reports/<مقرر>/download?section=&week=  ملف PDF الجاهز لهذا الأسبوع وحده
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from django.contrib.auth.models import AbstractBaseUser
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from ninja import Field, Query, Router, Schema, Status
from ninja.errors import HttpError
from ninja.throttling import UserRateThrottle

from apps.assets.storage import StorageError, get_storage
from apps.core.middleware import request_id_of
from apps.core.services import record_audit
from apps.curriculum.models import AssessmentSlot
from apps.papers import pdf
from apps.papers import selectors as paper_selectors
from apps.papers import services as paper_services
from apps.papers.access import TeacherAuth
from apps.papers.api import GraphOut, PdfJobOut
from apps.papers.domain.item_bank import OPTION_COUNT

from . import (
    cover_pack,
    exit_cards,
    lesson_mode,
    package_build,
    selectors,
    services,
    student_copies,
    weekly_report,
)
from .domain.calendar_engine import PlanningError
from .domain.deck import DeckError
from .domain.guardian_report import WeekError
from .domain.item_results import MAX_ENTRIES, MAX_EXAMPLE, MAX_SEED, Entry, ResultsError
from .domain.objective_text import ObjectiveLockedError, ObjectiveNotFoundError, ObjectiveTextError
from .domain.prep_override import OverrideError
from .prep_word import DOCX_CONTENT_TYPE, prep_docx, prep_filename
from .tasks import (
    build_class_pack_task,
    build_cover_pack_task,
    build_exit_cards_task,
    build_guardian_report_task,
    build_lesson_package_task,
    build_period_deck_task,
    build_student_copies_task,
)

logger = logging.getLogger(__name__)
router = Router(tags=["العروض"], auth=TeacherAuth(), throttle=[UserRateThrottle()])


class PrepPeriodOut(Schema):
    lesson: str
    title: str
    unit: int
    k: int
    n: int
    week: int
    status: str
    customized: bool = False
    kind: str = "lesson"  # أو نوع حصة غير الدرس: orientation | quiz | review | exam | project | support


class DeckPeriodOut(PrepPeriodOut):
    examples: int
    clips: bool
    stale: bool


class DeckRequest(Schema):
    course: str
    lesson: str
    k: int = Field(ge=1)
    section: str = Field("", max_length=40)  # فارغ: عرض المعلم المشترك؛ شعبة: عرضها بتهيئتها المعتمدة (M5.2)


class DeckOut(Schema):
    status: str
    detail: str = ""
    filename: str


@contextmanager
def _section_errors(request: HttpRequest, scope: str, target: str):
    """شعبة المعلم وحده: 403 لغيرها (ويُسجَّل `<scope>.denied` بلا طالب)، و404 لدرس أو حصة مجهولة."""
    try:
        yield
    except selectors.SectionNotOwnedError as error:
        record_audit(
            action=f"{scope}.denied", actor=request.user, target=target, request_id=request_id_of(request)
        )
        raise HttpError(403, "الشعبة ليست من شعبك") from error
    except (selectors.PrepNotFoundError, selectors.ResultsNotFoundError) as error:
        raise HttpError(404, str(error)) from error


def _prepare(request: HttpRequest, course: str, lesson: str, k: int, section: str = "") -> str:
    target = services.warmup_target(course, lesson, k, section[:40])
    with _section_errors(request, "decks", target):
        try:
            return services.prepare_deck(course, lesson, k, request.user, section)
        except DeckError as error:
            raise HttpError(422, str(error)) from error


def _filename(course: str, lesson: str, key: str) -> str:
    """اسم الملف من مفتاحه: المقرر والدرس ورقم الحصة من عددها (`…-k2of3-…`)."""
    period = key.rsplit("/", 1)[-1].split("-")[1]
    return f"{course}-lesson-{lesson}-{period}.pptx"


@router.get("decks/periods", response=list[DeckPeriodOut])
def deck_periods(request: HttpRequest, course: str):
    try:
        return selectors.deck_periods(course, request.user)
    except selectors.PrepNotFoundError as error:
        raise HttpError(404, str(error)) from error


@router.post("decks/", response=DeckOut)
def request_deck(request: HttpRequest, payload: DeckRequest):
    section = payload.section.strip()
    key = _prepare(request, payload.course, payload.lesson, payload.k, section)
    services.record_deck_build(request.user, payload.course, payload.lesson, payload.k, key, section)
    state, detail = services.deck_state(key)
    if state != "ready":
        if state == "failed":
            services.clear_deck_failure(key)
        scope = (payload.course, payload.lesson, payload.k, request.user.pk, *((section,) if section else ()))
        try:
            build_period_deck_task.delay(*scope)
        except Exception:  # الوضع الفوري يرفع هنا؛ الفشل مسجَّل في التخزين فيقرؤه الرد
            logger.exception("فشل بناء عرض %s", key)
        state, detail = services.deck_state(key)  # الوضع الفوري (تطوير واختبار) ينتهي هنا جاهزًا
    record_audit(
        action="decks.request",
        actor=request.user,
        target=key,
        payload={
            "course": payload.course,
            "lesson": payload.lesson,
            "k": payload.k,
            **({"section": section} if section else {}),
        },
        request_id=request_id_of(request),
    )
    return {"status": state, "detail": detail, "filename": _filename(payload.course, payload.lesson, key)}


@router.get("decks/status", response=DeckOut)
def deck_status(request: HttpRequest, filters: Query[DeckRequest]):
    key = _prepare(request, filters.course, filters.lesson, filters.k, filters.section.strip())
    state, detail = services.deck_state(key)
    return {"status": state, "detail": detail, "filename": _filename(filters.course, filters.lesson, key)}


@router.get("decks/download")
def download(request: HttpRequest, filters: Query[DeckRequest]):
    key = _prepare(request, filters.course, filters.lesson, filters.k, filters.section.strip())
    try:
        data = get_storage().get(key)
    except StorageError as error:
        raise HttpError(404, "العرض غير جاهز بعد: اطلب بناءه أولًا") from error
    record_audit(
        action="decks.download",
        actor=request.user,
        target=key,
        request_id=request_id_of(request),
    )
    response = HttpResponse(data, content_type=selectors.PPTX_CONTENT_TYPE)
    response["Content-Disposition"] = (
        f'attachment; filename="{_filename(filters.course, filters.lesson, key)}"'
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


class SharedObjectiveOut(Schema):
    behavior: str
    condition: str
    criterion: str


class MyObjectiveOut(Schema):
    condition: str
    criterion: str


class SuggestionOut(Schema):
    status: str  # pending | accepted | rejected | applied
    condition: str
    criterion: str
    note: str
    created_at: datetime


class PrepGraphOut(GraphOut):
    option: str = ""  # حرف الخيار حين يكون الرسم خيارًا في «اختر الرسم الصحيح»


class ObjectiveOut(Schema):
    example: int | None
    text: str
    pending: bool
    shared: SharedObjectiveOut | None = None
    mine: MyObjectiveOut | None = None
    stale: bool = False
    editable: bool = False
    suggestion: SuggestionOut | None = None
    teach_activity: str
    teach_assessment: str
    teach_minutes: int
    check_activity: str
    check_assessment: str
    check_minutes: int
    teach_assessment_graphs: list[PrepGraphOut] = []  # رسوم أسئلة الحقل بترتيبها
    check_assessment_graphs: list[PrepGraphOut] = []


class StageOut(Schema):
    name: str
    label: str
    minutes: int
    strategy: str


class CheckOut(Schema):
    code: str
    title: str
    status: str
    kind: str
    details: list[str]


class ReviewOut(Schema):
    reviewed_at: datetime
    stale: bool


class StrategyOptionOut(Schema):
    slug: str
    title: str


class StageEditOut(Schema):
    name: str
    current: str
    chosen: str | None
    options: list[StrategyOptionOut]


class PrepEditOut(Schema):
    """ما تعرضه واجهة تعديل الحصة (`selectors.prep_edit`)."""

    state: str
    allocation: list[list[int]]
    default_allocation: list[list[int]]
    example_pages: dict[int, int] = {}
    stages: list[StageEditOut]
    exercises: list[int]
    exercise_pages: dict[int, int] = {}
    removed: list[int]


class PaperLinkOut(Schema):
    """ورقة يولّدها «أوراق» لحصة غير درس (`non_lesson.PaperLink`): تفتح صفحة التوليد بمدخلاتها."""

    kind: str
    label: str
    lessons: list[str]
    level: str
    blueprint: str


class PrepOut(Schema):
    course: str
    lesson: str
    lesson_title: str
    unit: int
    k: int
    n: int
    week: int
    minutes: int
    year: str
    semester: str
    grade: str
    day_date: str
    outcomes: str
    main_sources: str
    support_sources: str
    terms: list[tuple[str, str]] = []
    warmup: str
    warmup_minutes: int
    warmup_graphs: list[PrepGraphOut] = []
    objectives: list[ObjectiveOut]
    closing: str
    closing_minutes: int
    closing_graphs: list[PrepGraphOut] = []
    homework: str
    basic: str
    advanced: str
    quiz: str
    stages: list[StageOut]
    checks: list[CheckOut]
    pending: bool
    review: ReviewOut | None = None
    edit: PrepEditOut | None = None  # حصة غير الدرس مشتركة بلا تعديل
    kind: str = "lesson"
    papers: list[PaperLinkOut] = []
    scope: list[str] = []


class PrepOverrideIn(Schema):
    """تعديل المعلم للحصة `k`: استراتيجيات مراحلها وتمارينها المحذوفة تحل محل المحفوظ لها، والتوزيع (إن أُرسل) لحصص الدرس كلها.
    المخطط القانوني وقواعده في `domain/prep_override.py`."""

    allocation: list[list[int]] | None = Field(default=None, max_length=8)
    strategies: dict[str, str] = Field(default_factory=dict, max_length=6)
    removed: list[int] = Field(default_factory=list, max_length=40)


class ObjectiveIn(Schema):
    condition: str = Field(max_length=2000)
    criterion: str = Field(max_length=2000)
    suggest: bool = False
    note: str | None = Field(default=None, max_length=2000)


def _teacher_sheet(
    request: HttpRequest, course: str, lesson: str, k: int, section: str = ""
) -> selectors.TeacherSheet:
    try:
        return selectors.teacher_sheet(course, lesson, k, request.user, section)
    except selectors.PrepNotFoundError as error:
        raise HttpError(404, str(error)) from error


def _prep_out(view: selectors.TeacherSheet) -> dict:
    """ورقة الحصة بنسخة المعلم، ولكل هدف حاله (المعتمد ونسخته وقِدمها واقتراحه)، وعلامة المراجعة."""
    data = asdict(view.sheet)
    data["pending"] = view.sheet.pending
    for row in data["objectives"]:
        state = view.objectives.get(row["example"])
        if state is not None:
            row.update(asdict(state))
    data["review"] = view.review
    data["edit"] = view.edit or None
    return data


@contextmanager
def _objective_errors():
    try:
        yield
    except (selectors.PrepNotFoundError, ObjectiveNotFoundError) as error:
        raise HttpError(404, str(error)) from error
    except ObjectiveLockedError as error:
        raise HttpError(409, str(error)) from error
    except (ObjectiveTextError, OverrideError) as error:
        raise HttpError(422, str(error)) from error


@router.get("preps/{course}", response=list[PrepPeriodOut])
def prep_periods(request: HttpRequest, course: str):
    try:
        return selectors.prep_periods(course, request.user)
    except selectors.PrepNotFoundError as error:
        raise HttpError(404, str(error)) from error


@router.get("preps/{course}/{lesson}/{k}", response=PrepOut)
def prep(request: HttpRequest, course: str, lesson: str, k: int):
    return _prep_out(_teacher_sheet(request, course, lesson, k))


@router.put("preps/{course}/{lesson}/{k}/objectives/{example}", response=PrepOut)
def save_objective(
    request: HttpRequest, course: str, lesson: str, k: int, example: int, payload: ObjectiveIn
):
    with _objective_errors():
        services.save_objective(
            request.user,
            course,
            lesson,
            k,
            example,
            condition=payload.condition,
            criterion=payload.criterion,
            suggest=payload.suggest,
            note=payload.note,
            request_id=request_id_of(request),
        )
    return _prep_out(_teacher_sheet(request, course, lesson, k))


@router.delete("preps/{course}/{lesson}/{k}/objectives/{example}", response=PrepOut)
def reset_objective(request: HttpRequest, course: str, lesson: str, k: int, example: int):
    with _objective_errors():
        services.reset_objective(request.user, course, lesson, k, example, request_id=request_id_of(request))
    return _prep_out(_teacher_sheet(request, course, lesson, k))


@router.put("preps/{course}/{lesson}/{k}/override", response=PrepOut)
def save_override(request: HttpRequest, course: str, lesson: str, k: int, payload: PrepOverrideIn):
    """يحفظ تعديل المعلم للحصة `k` (وتوزيع أمثلة الدرس إن أُرسل) ويعيد ورقة الحصة بعده."""
    with _objective_errors():
        services.save_period_override(
            request.user,
            course,
            lesson,
            k,
            allocation=payload.allocation,
            strategies=payload.strategies,
            removed=payload.removed,
            request_id=request_id_of(request),
        )
    return _prep_out(_teacher_sheet(request, course, lesson, k))


@router.delete("preps/{course}/{lesson}/{k}/override", response=PrepOut)
def reset_override(request: HttpRequest, course: str, lesson: str, k: int):
    with _objective_errors():
        services.reset_prep_override(request.user, course, lesson, request_id=request_id_of(request))
    return _prep_out(_teacher_sheet(request, course, lesson, k))


@router.post("preps/{course}/{lesson}/{k}/review", response=PrepOut)
def review_prep(request: HttpRequest, course: str, lesson: str, k: int):
    with _objective_errors():
        services.mark_reviewed(request.user, course, lesson, k, request_id=request_id_of(request))
    return _prep_out(_teacher_sheet(request, course, lesson, k))


# ───── تشخيص الخطأ: نتيجة الطالب لكل بند (قرار المالك 2026-11-25) ─────


class ItemResultIn(Schema):
    """اختيار طالب في بند. لا حقل للصحة ولا لنوع الخطأ: يُشتقان من بنك البنود في الخادم."""

    enrollment_no: str = Field(max_length=40)
    first_name: str = Field(max_length=120)
    last_name: str = Field(max_length=120)
    example: int = Field(ge=1, le=MAX_EXAMPLE)
    seed: int = Field(ge=0, le=MAX_SEED)
    choice: int = Field(ge=0, lt=OPTION_COUNT)


class SectionResultsIn(Schema):
    section: str = Field(max_length=40)
    results: list[ItemResultIn] = Field(min_length=1, max_length=MAX_ENTRIES)


class ResultsSavedOut(Schema):
    students: int
    results: int
    created: int
    updated: int


class ItemResultOut(Schema):
    example: int
    seed: int
    choice: int
    correct: bool
    error_kind: str | None
    misconception: str | None


class StudentResultsOut(Schema):
    enrollment_no: str
    first_name: str
    last_name: str
    results: list[ItemResultOut]


class ErrorKindOut(Schema):
    kind: str
    label: str
    count: int


class SectionResultsOut(Schema):
    course: str
    lesson: str
    section: str
    attempted: int
    correct: int
    kinds: list[ErrorKindOut]
    students: list[StudentResultsOut]


@router.post("results/{course}/{lesson}", response=ResultsSavedOut)
def record_results(request: HttpRequest, course: str, lesson: str, payload: SectionResultsIn):
    """نتائج شعبة المعلم في بنود درس دفعة واحدة (idempotent)."""
    try:
        return services.record_item_results(
            request.user,
            course,
            lesson,
            payload.section,
            [Entry(**row.dict()) for row in payload.results],
            request_id=request_id_of(request),
        )
    except ResultsError as error:
        raise HttpError(422, str(error)) from error
    except PlanningError as error:  # مقرر أو درس مجهول، أو شعبة بلا اسم
        raise HttpError(404, str(error)) from error


def _read_section(
    request: HttpRequest, response: HttpResponse, scope: str, read, counts, *where: str
) -> dict:
    """قراءة بيانات شعبة في درس: 403 لشعبة ليست للمعلم و404 لدرس مجهول (`_audited_read`)."""
    course, lesson, section = where
    target = services.results_target(course, lesson, section.strip()[:40])
    return _audited_read(
        request, response, scope, target, lambda: read(request.user, course, lesson, section), counts
    )


def _audited_read(
    request: HttpRequest, response: HttpResponse, scope: str, target: str, read, counts
) -> dict | list:
    """قراءة مدققة لبيانات شعب المعلم: 403 لشعبة ليست له (أو لغير المنسّق في لوحته) و404 لما لا يوجد، وكل قراءة وكل رفض في سجل التدقيق بالأعداد
    وحدها (`counts`) بلا أسماء ولا أرقام قيد، والرد لا يُخزَّن."""
    try:
        data = read()
    except selectors.SectionNotOwnedError as error:
        record_audit(
            action=f"{scope}.denied", actor=request.user, target=target, request_id=request_id_of(request)
        )
        raise HttpError(403, "الشعبة ليست من شعبك") from error
    except selectors.NotCoordinatorError as error:
        record_audit(
            action=f"{scope}.denied", actor=request.user, target=target, request_id=request_id_of(request)
        )
        raise HttpError(403, str(error)) from error
    except selectors.ResultsNotFoundError as error:
        raise HttpError(404, str(error)) from error
    record_audit(
        action=f"{scope}.read",
        actor=request.user,
        target=target,
        payload=counts(data),
        request_id=request_id_of(request),
    )
    response["Cache-Control"] = "private, no-store"
    return data


@router.get("results/sections", response=list[str])
def result_sections(request: HttpRequest):
    """شعب المعلم: ما أدخل فيه طلابًا."""
    return selectors.owned_sections(request.user)


class EntryItemOut(Schema):
    """بند بطاقة خروج لإدخال النتائج: نصه وخياراته بترتيبها. لا حقل للصحيح ولا لنوع الخطأ."""

    k: int
    n: int
    example: int
    page: int | None = None
    seed: int
    stem: str
    options: list[str]
    graph: GraphOut | None = None  # رسم السؤال وحده
    option_graphs: list[GraphOut] = []  # رسوم الخيارات بترتيبها، بلا دلالة على الصحيح


class EntryItemsOut(Schema):
    course: str
    lesson: str
    items: list[EntryItemOut]


@router.get("results/{course}/{lesson}/items", response=EntryItemsOut)
def entry_items(request: HttpRequest, course: str, lesson: str):
    """بنود بطاقات الخروج التي عُرضت على طلاب المعلم في حصص الدرس، بمثالها وبذرتها، لإدخال اختيارات الطلاب."""
    try:
        return selectors.entry_items(request.user, course, lesson)
    except selectors.PrepNotFoundError as error:
        raise HttpError(404, str(error)) from error


@router.get("results/{course}/{lesson}", response=SectionResultsOut)
def section_results(request: HttpRequest, response: HttpResponse, course: str, lesson: str, section: str):
    """نتائج شعبة من شعب المعلم في درس؛ 403 لشعبة ليست له. كل قراءة وكل رفض في سجل التدقيق بلا أسماء."""
    return _read_section(
        request,
        response,
        "results",
        selectors.section_results,
        lambda data: {"students": len(data["students"]), "results": data["attempted"]},
        course,
        lesson,
        section,
    )


# ───── موافقة ولي الأمر (M9.1، قرار المالك 2026-12-05) ─────

MAX_CONSENTS = 60  # طلاب دفعة تسجيل واحدة: أكبر من أي شعبة


class ConsentStudentOut(Schema):
    enrollment_no: str
    first_name: str
    last_name: str
    status: str  # active | withdrawn | none
    received_on: date | None = None
    withdrawn_on: date | None = None


class SectionConsentsOut(Schema):
    course: str
    academic_year: str
    section: str
    consented: int
    students: list[ConsentStudentOut]


class ConsentsIn(Schema):
    """وصول الموافقة الموقّعة لطلاب من الشعبة. لا حقل لولي الأمر: النموذج الورقي عند المدرسة."""

    section: str = Field(max_length=40)
    received_on: date
    enrollment_nos: list[Annotated[str, Field(max_length=40)]] = Field(min_length=1, max_length=MAX_CONSENTS)


class ConsentWithdrawIn(Schema):
    section: str = Field(max_length=40)
    enrollment_no: str = Field(max_length=40)


class ConsentsChangedOut(Schema):
    students: int


@contextmanager
def _consent_errors(request: HttpRequest, course: str, section: str):
    """403 لشعبة ليست للمعلم (ويُسجَّل `consent.denied`)، و404 لمقرر مجهول أو رقم قيد ليس فيها، و422 لتاريخ بعد اليوم."""
    with _section_errors(request, "consent", services.consent_target(course, section.strip()[:40])):
        try:
            yield
        except selectors.StudentNotFoundError as error:
            raise HttpError(404, str(error)) from error
        except services.ConsentDateError as error:
            raise HttpError(422, str(error)) from error


@router.get("consents/{course}", response=SectionConsentsOut)
def section_consents(request: HttpRequest, response: HttpResponse, course: str, section: str):
    """طلاب شعبة من شعب المعلم وحالة موافقة أولياء أمورهم في عام المقرر؛ 403 لشعبة ليست له."""
    target = services.consent_target(course, section.strip()[:40])
    return _audited_read(
        request,
        response,
        "consent",
        target,
        lambda: selectors.section_consents(request.user, course, section),
        lambda data: {"students": len(data["students"]), "consented": data["consented"]},
    )


@router.post("consents/{course}", response=ConsentsChangedOut)
def record_consents(request: HttpRequest, course: str, payload: ConsentsIn):
    """وصول موافقة ولي الأمر لطلاب من شعبة المعلم (idempotent)؛ يعيد عدد ما تغيّر."""
    with _consent_errors(request, course, payload.section):
        changed = services.record_consents(
            request.user,
            course,
            payload.section,
            payload.enrollment_nos,
            payload.received_on,
            request_id=request_id_of(request),
        )
    return {"students": changed}


@router.post("consents/{course}/withdraw", response=ConsentsChangedOut)
def withdraw_consent(request: HttpRequest, course: str, payload: ConsentWithdrawIn):
    """سحب موافقة ولي أمر طالب من شعبة المعلم (idempotent): لا تقرير يُبنى له بعدها."""
    with _consent_errors(request, course, payload.section):
        withdrawn = services.withdraw_consent(
            request.user, course, payload.section, payload.enrollment_no, request_id=request_id_of(request)
        )
    return {"students": int(withdrawn)}


class BoardStudentOut(Schema):
    enrollment_no: str
    first_name: str
    last_name: str
    examples: list[int]


class BoardKindOut(Schema):
    kind: str
    label: str
    count: int
    examples: list[int]
    students: list[BoardStudentOut]


class MisconceptionBoardOut(Schema):
    course: str
    lesson: str
    section: str
    students: int
    entered: int
    correct: int
    missing: int
    kinds: list[BoardKindOut]


@router.get("misconceptions/{course}/{lesson}", response=MisconceptionBoardOut)
def misconception_board(request: HttpRequest, response: HttpResponse, course: str, lesson: str, section: str):
    """لوحة سوء الفهم لشعبة من شعب المعلم في درس؛ 403 لشعبة ليست له. السجل أعداد كل نوع بلا أسماء."""
    return _read_section(
        request,
        response,
        "misconceptions",
        selectors.misconception_board,
        lambda data: {
            "students": data["students"],
            "entered": data["entered"],
            "correct": data["correct"],
            "kinds": {kind["kind"]: kind["count"] for kind in data["kinds"]},
        },
        course,
        lesson,
        section,
    )


# ───── صفحة الجاهزية (M4.3) ─────

MAX_REVIEW_PERIODS = 100  # سقف حصص المراجعة التي يطلبها المعلم: أيام تدريس الفصل كله دونه


class ReadinessBlueprintOut(Schema):
    """جدول مواصفات في صفحة الجاهزية. `ready`: يُعرض للتوليد؛ غير الجاهز خريطته للقياس وحدها بلا تنزيل اختبار."""

    slug: str
    title: str
    course: str
    course_title: str
    assessment: str
    assessment_label: str
    total_marks: int
    is_forecast: bool
    ready: bool


class ReadingOut(Schema):
    rate: float | None  # None: «لم تُقَس»، لا صفر
    correct: int
    total: int
    mastery: str | None  # mastered | developing | not_yet بعتبتي `feedback.mastery_level`، وNone حين لم تُقَس


class ReadinessCellOut(Schema):
    question: int
    position: int
    lesson: str
    kind: str
    kind_label: str
    marks: int
    level: str | None
    sections: dict[str, ReadingOut]

    @staticmethod
    def resolve_kind_label(obj) -> str:
        return AssessmentSlot.Kind(obj["kind"]).label


class ReadinessMapOut(Schema):
    blueprint: str
    title: str
    course: str
    sections: list[str]
    lesson_titles: dict[str, str]
    cells: list[ReadinessCellOut]


class ReviewQuery(Schema):
    section: str = Field(max_length=40)
    periods: int | None = Field(None, ge=0, le=MAX_REVIEW_PERIODS)


class ReviewBlockOut(Schema):
    lesson: str
    minutes: int


class ReviewPeriodOut(Schema):
    date: str
    blocks: list[ReviewBlockOut]


class ReviewCellOut(Schema):
    question: int
    position: int
    kind: str
    marks: int
    level: str | None
    rate: float | None
    weakness: float


class ReviewLessonOut(Schema):
    lesson: str
    minutes: int
    weight: float
    measured: bool
    cells: list[ReviewCellOut]


class ReviewPlanOut(Schema):
    blueprint: str
    title: str
    course: str
    assessment: str
    section: str
    exam_before: str | None
    days: list[str]
    requested: int
    shortfall: int
    reason: str | None
    periods: list[ReviewPeriodOut]
    lessons: list[ReviewLessonOut]


@router.get("readiness", response=list[ReadinessBlueprintOut])
def readiness_blueprints(request: HttpRequest):
    """جداول المواصفات كلها بجاهزيتها للتوليد (`papers.services.blueprint_ready`): الخريطة لكل جدول، والتنزيل للجاهز."""
    return _blueprint_rows()


def _blueprint_rows() -> list[dict]:
    """قائمة الجداول بجاهزيتها للتوليد، مصدر واحد لصفحة الجاهزية ولوحة المنسّق."""
    ready = {row.slug for row in paper_services.ready_blueprints()}
    return [
        {
            "slug": row.slug,
            "title": row.title,
            "course": row.course.slug,
            "course_title": row.course.title,
            "assessment": row.assessment,
            "assessment_label": row.get_assessment_display(),
            "total_marks": row.total_marks,
            "is_forecast": row.is_forecast,
            "ready": row.slug in ready,
        }
        for row in selectors.readiness_blueprints()
    ]


@router.get("readiness/{blueprint}", response=ReadinessMapOut)
def readiness_map(request: HttpRequest, response: HttpResponse, blueprint: str):
    """خريطة الجاهزية لشعب المعلم في مقرر الجدول (`selectors.readiness_map`)؛ 404 لجدول مجهول. السجل أعداد بلا أسماء."""
    return _audited_read(
        request,
        response,
        "readiness",
        services.readiness_target(blueprint[:64]),
        lambda: selectors.readiness_map(request.user, blueprint),
        lambda data: {
            "sections": len(data["sections"]),
            "cells": len(data["cells"]),
            "measured": sum(
                1 for cell in data["cells"] if any(r["total"] for r in cell["sections"].values())
            ),
        },
    )


@router.get("readiness/{blueprint}/review", response=ReviewPlanOut)
def readiness_review(request: HttpRequest, response: HttpResponse, blueprint: str, query: Query[ReviewQuery]):
    """خطة مراجعة شعبة المعلم قبل اختبار الجدول (`selectors.review_plan`) من اليوم بتوقيت الخادم؛ 403 لشعبة ليست له
    (ويُسجَّل)، و404 لجدول مجهول أو فصل بلا تقويم. السجل أعداد بلا أسماء."""
    return _audited_read(
        request,
        response,
        "readiness.review",
        services.readiness_target(blueprint[:64], query.section.strip()[:40]),
        lambda: selectors.review_plan(
            request.user, blueprint, query.section, timezone.localdate(), query.periods
        ),
        lambda data: {
            "requested": data["requested"],
            "days": len(data["days"]),
            "lessons": len(data["lessons"]),
        },
    )


# ───── لوحة منسّق المادة (M10.2، قرار المالك 2026-12-06) ─────


class BoardRowOut(Schema):
    teacher: str  # اسم المعلم المعروض: الاسم الأول والأخير، وإلا اسم الدخول
    section: str


class BoardCellOut(Schema):
    question: int
    position: int
    lesson: str
    kind: str
    kind_label: str
    marks: int
    level: str | None
    readings: list[ReadingOut]  # بترتيب `rows`

    @staticmethod
    def resolve_kind_label(obj) -> str:
        return AssessmentSlot.Kind(obj["kind"]).label


class CoordinatorBoardOut(Schema):
    blueprint: str
    title: str
    course: str
    school: str
    teachers: int
    rows: list[BoardRowOut]
    lesson_titles: dict[str, str]
    cells: list[BoardCellOut]


def _coordinator_blueprints(user: AbstractBaseUser) -> list[dict]:
    selectors.coordinator_school(user)  # NotCoordinatorError قبل أي قراءة
    return _blueprint_rows()


@router.get("coordinator/readiness", response=list[ReadinessBlueprintOut])
def coordinator_blueprints(request: HttpRequest, response: HttpResponse):
    """جداول المواصفات بجاهزيتها كـ /readiness، لمنسّق المادة وحده: غيره 403 ويُسجَّل `coordinator.denied`."""
    return _audited_read(
        request,
        response,
        "coordinator",
        "blueprints",
        lambda: _coordinator_blueprints(request.user),
        lambda rows: {"blueprints": len(rows)},
    )


@router.get("coordinator/readiness/{blueprint}", response=CoordinatorBoardOut)
def coordinator_readiness(request: HttpRequest, response: HttpResponse, blueprint: str):
    """لوحة مقارنة شعب مدرسة المنسّق على الجدول (`selectors.coordinator_board`): غير المنسّق 403 (ويُسجَّل) قبل البحث عن
    الجدول، و404 لجدول مجهول. السجل أعداد (معلمون وشعب وخانات) بلا أسماء، والرد لا يُخزَّن."""
    return _audited_read(
        request,
        response,
        "coordinator",
        services.readiness_target(blueprint[:64]),
        lambda: selectors.coordinator_board(request.user, blueprint),
        lambda data: {
            "teachers": data["teachers"],
            "sections": len(data["rows"]),
            "cells": len(data["cells"]),
        },
    )


# ───── الحزمة العلاجية للشعبة (M2.3) ─────

PACK_UNAVAILABLE = "الأوراق العلاجية غير متاحة الآن: خدمة المهام الخلفية (Redis) غير مفعّلة على الخادم"


class PackIn(Schema):
    section: str = Field(max_length=40)


class PackOut(Schema):
    status: str
    detail: str = ""


def _pack_section(request: HttpRequest, course: str, lesson: str, section: str) -> str:
    """شعبة المعلم وحده: 403 لغيرها (ويُسجَّل) و404 لدرس مجهول."""
    try:
        return selectors.owned_section(request.user, course, lesson, section)
    except selectors.SectionNotOwnedError as error:
        record_audit(
            action="remedial.pack.denied",
            actor=request.user,
            target=services.results_target(course, lesson, section.strip()[:40]),
            request_id=request_id_of(request),
        )
        raise HttpError(403, "الشعبة ليست من شعبك") from error
    except selectors.ResultsNotFoundError as error:
        raise HttpError(404, str(error)) from error


def _require_worker() -> None:
    if not services.class_pack_available():
        raise HttpError(503, PACK_UNAVAILABLE)


def _pack_out(scope: tuple[int, str, str, str]) -> dict:
    state, detail = services.class_pack_state(*scope)
    return {"status": state, "detail": detail or (services.PACK_BUSY if state == "pending" else "")}


@router.post("remedial-packs/{course}/{lesson}", response=PackOut)
def request_class_pack(request: HttpRequest, course: str, lesson: str, payload: PackIn):
    section = _pack_section(request, course, lesson, payload.section)
    _require_worker()
    scope = (request.user.pk, course, lesson, section)
    record_audit(
        action="remedial.pack.request",
        actor=request.user,
        target=services.results_target(course, lesson, section),
        request_id=request_id_of(request),
    )
    if services.start_class_pack(*scope):
        try:
            build_class_pack_task.delay(*scope)
        except services.PackBusyError:  # الوضع الفوري: بناء آخر يمسك القفل
            pass
        except Exception as error:  # الوضع الفوري يرفع هنا، أو الوسيط لا يُبلغ
            # النوع وحده بلا رسالة ولا أثر استدعاء: قد تحمل اسم طالب (`PackBuildError` رسالته نوع الأصل)
            reason = error if isinstance(error, services.PackBuildError) else type(error).__name__
            logger.error("فشل بناء الحزمة العلاجية: %s", reason)
            if services.class_pack_state(*scope)[0] == "pending":
                services.fail_class_pack(*scope)
    return _pack_out(scope)


@router.get("remedial-packs/{course}/{lesson}", response=PackOut)
def class_pack_status(request: HttpRequest, course: str, lesson: str, section: str):
    section = _pack_section(request, course, lesson, section)
    _require_worker()
    return _pack_out((request.user.pk, course, lesson, section))


@router.get("remedial-packs/{course}/{lesson}/download")
def download_class_pack(
    request: HttpRequest, course: str, lesson: str, section: str, format: Literal["pdf", "docx"] = "pdf"
):
    """ملف الحزمة بصيغته: PDF أو Word بالأوراق والأسماء والرموز نفسها (M7.1 ب)."""
    section = _pack_section(request, course, lesson, section)
    try:
        data = services.class_pack_file(request.user.pk, course, lesson, section, fmt=format)
    except StorageError as error:
        raise HttpError(404, "تعذّرت قراءة الحزمة: أعد طلبها") from error
    if data is None:
        raise HttpError(404, "الحزمة غير جاهزة: اطلبها أولًا")
    record_audit(
        action="remedial.pack.download",
        actor=request.user,
        target=services.results_target(course, lesson, section),
        payload={"format": format},
        request_id=request_id_of(request),
    )
    response = HttpResponse(data, content_type=services.PACK_FILES[format][1])
    response["Content-Disposition"] = f'attachment; filename="remedial-{course}-{lesson}.{format}"'
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


# ───── باقة الحصة (المرحلة 3) ─────

PACKAGE_UNAVAILABLE = "باقة الحصة غير متاحة الآن: خدمة المهام الخلفية (Redis) غير مفعّلة على الخادم"


class LessonPackageOut(Schema):
    """حالة ملف الحصة المضغوط وما فيه: باقة الحصة وحزمة المعلم البديل."""

    status: str
    detail: str = ""
    sheets: list[str]
    notes: list[str]


def _require_package_worker(unavailable: str = PACKAGE_UNAVAILABLE) -> None:
    if not services.class_pack_available():
        raise HttpError(503, unavailable)


def _package_scope(
    request: HttpRequest, course: str, lesson: str, k: int, section: str
) -> package_build.Scope:
    """نطاق باقة المعلم، ولشعبته بتهيئتها المعتمدة (M5.2): 403 لشعبة ليست له قبل أي قراءة أخرى (ويُسجَّل
    `package.denied`)؛ وبلا شعبة أو بلا قرار معتمد النطاق كما كان."""
    section = section.strip()[:40]
    target = f"{course}/{lesson}/{k}" + (f"/{section}" if section else "")
    with _section_errors(request, "package", target):
        return package_build.scope_of(request.user, course, lesson, k, section)


def _period_view[V](
    view: Callable[[AbstractBaseUser, str, str, int], V],
    request: HttpRequest,
    course: str,
    lesson: str,
    k: int,
) -> V:
    """ملف حصة المعلم بنسخته من التحضير (`package_build.view`): 404 لحصة مجهولة."""
    try:
        return view(request.user, course, lesson, k)
    except selectors.PrepNotFoundError as error:
        raise HttpError(404, str(error)) from error


def _package_view(request: HttpRequest, course: str, lesson: str, k: int) -> package_build.PackageView:
    return _period_view(package_build.view, request, course, lesson, k)


def _package_out(scope: package_build.Scope, view: package_build.PackageView) -> dict:
    status, detail = package_build.state(scope, view.signature)
    return {
        "status": status,
        "detail": detail,
        "sheets": list(view.sheets),
        "notes": list(view.notes),
    }


@router.get("preps/{course}/{lesson}/{k}/package", response=LessonPackageOut)
def lesson_package_status(request: HttpRequest, course: str, lesson: str, k: int, section: str = ""):
    scope = _package_scope(request, course, lesson, k, section)
    view = _package_view(request, course, lesson, k)
    _require_package_worker()
    return _package_out(scope, view)


@router.post("preps/{course}/{lesson}/{k}/package", response=LessonPackageOut)
def request_lesson_package(request: HttpRequest, course: str, lesson: str, k: int, section: str = ""):
    scope = _package_scope(request, course, lesson, k, section)
    view = _package_view(request, course, lesson, k)
    _require_package_worker()
    record_audit(
        action="package.request", actor=request.user, target=scope.target, request_id=request_id_of(request)
    )
    _enqueue_build(
        scope,
        lambda: package_build.state(scope, view.signature)[0] == "ready",
        lambda: build_lesson_package_task.delay(
            scope.owner_id, course, lesson, k, *((scope.section,) if scope.section else ())
        ),
    )
    return _package_out(scope, view)


def _enqueue_build(
    scope: package_build.BuildScope, ready: Callable[[], bool], enqueue: Callable[[], object]
) -> None:
    """يرسل مهمة بناء ملف مرة واحدة (باقة الحصة وحزمة المعلم البديل وتقارير الأسبوع) إلا إن كان جاهزًا أو مطلوبًا."""
    package_build.clear_failure(scope)
    if ready() or not package_build.start(scope):
        return
    try:
        enqueue()
    except package_build.PackageBusyError:  # الوضع الفوري: بناء آخر يمسك القفل
        pass
    except Exception:  # الوضع الفوري يرفع هنا، أو الوسيط لا يُبلغ
        logger.exception("فشل بناء ملف الحصة %s", scope.target)
        if (package_build.cached_state(scope) or ("",))[0] == "pending":
            package_build.fail(scope)


def _zip_response(data: bytes, filename: str) -> HttpResponse:
    response = HttpResponse(data, content_type=package_build.ZIP_CONTENT_TYPE)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@router.get("preps/{course}/{lesson}/{k}/package/download")
def download_lesson_package(request: HttpRequest, course: str, lesson: str, k: int, section: str = ""):
    scope = _package_scope(request, course, lesson, k, section)
    _package_view(request, course, lesson, k)
    try:
        data = package_build.file(scope)
    except StorageError as error:
        raise HttpError(404, "تعذّرت قراءة الباقة: أعد طلبها") from error
    if data is None:
        raise HttpError(404, "الباقة غير جاهزة: اطلبها أولًا")
    record_audit(
        action="package.download", actor=request.user, target=scope.target, request_id=request_id_of(request)
    )
    return _zip_response(data, f"package-{course}-{lesson}-k{k}.zip")


@router.get("preps/{course}/{lesson}/{k}/word")
def prep_word(request: HttpRequest, course: str, lesson: str, k: int, section: str = ""):
    """التحضير في Word؛ مع `section` من شعب المعلم سؤالا التهيئة من تهيئتها المعتمدة (403 لشعبة ليست له)."""
    section = section.strip()[:40]
    target = f"{course}/{lesson}/{k}" + (f"/{section}" if section else "")
    with _section_errors(request, "preps.word", target):
        sheet = _teacher_sheet(request, course, lesson, k, section).sheet
    user = request.user
    data = prep_docx(sheet, teacher=user.get_full_name() or user.get_username())
    record_audit(
        action="preps.word",
        actor=user,
        target=target,
        request_id=request_id_of(request),
    )
    response = HttpResponse(data, content_type=DOCX_CONTENT_TYPE)
    response["Content-Disposition"] = f'attachment; filename="{prep_filename(sheet)}"'
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


# ───── اعتماد التهيئة المتكيّفة (M5.2، قرار المالك 2026-12-05) ─────


class WarmupQuery(Schema):
    section: str = Field(max_length=40)


class WarmupDecisionIn(Schema):
    section: str = Field(max_length=40)
    approve: bool  # الاقتراح كله بضغطة: اعتماد أو رفض، لا سؤالًا سؤالًا
    digest: str | None = Field(
        None, max_length=16
    )  # بصمة ما عُرض (`WarmupOut.digest`): الاعتماد يُرفض 409 إن تغيّر


class WarmupTargetOut(Schema):
    """سؤال تهيئة مقترح أو معتمد: موضعه ومثاله وأعداد سببه (بلا أسماء)، وبنده كما يظهر على الشريحة."""

    position: int
    lesson: str
    example: int
    page: int | None = None  # صفحة المثال المطبوعة (`book_ref`)؛ None حين لا تُعرف
    kind: str | None
    misconception: str | None
    correct: int
    total: int
    stem: str
    options: list[str]
    graph: GraphOut | None = None
    option_graphs: list[GraphOut] = []


class WarmupOut(Schema):
    course: str
    lesson: str
    k: int
    section: str
    decision: str | None  # None بلا قرار | approved | rejected
    decided_at: datetime | None
    suggested: bool  # اقتراح ينتظر القرار (بلا قرار وحده)
    reason: str | None  # سبب غياب الاقتراح: no_results | mastered | no_item | covered
    digest: str  # بصمة الأهداف المعروضة، تُرسل مع الاعتماد؛ فارغة بلا أهداف
    targets: list[WarmupTargetOut]


def _warmup_counts(data: dict) -> dict:
    return {"decision": data["decision"], "suggested": data["suggested"], "targets": len(data["targets"])}


@router.get("preps/{course}/{lesson}/{k}/warmup", response=WarmupOut)
def warmup_state(
    request: HttpRequest, response: HttpResponse, course: str, lesson: str, k: int, query: Query[WarmupQuery]
):
    """تهيئة الحصة لشعبة من شعب المعلم (`selectors.warmup_state`)؛ 403 لشعبة ليست له (ويُسجَّل) و404 لدرس أو حصة
    مجهولة. السجل أعداد بلا أسماء."""
    try:
        return _audited_read(
            request,
            response,
            "warmup",
            services.warmup_target(course, lesson, k, query.section.strip()[:40]),
            lambda: selectors.warmup_state(request.user, course, lesson, k, query.section),
            _warmup_counts,
        )
    except selectors.PrepNotFoundError as error:
        raise HttpError(404, str(error)) from error


@router.post("preps/{course}/{lesson}/{k}/warmup", response=WarmupOut)
def decide_warmup(
    request: HttpRequest, response: HttpResponse, course: str, lesson: str, k: int, payload: WarmupDecisionIn
):
    """قرار المعلم في اقتراح تهيئة الحصة لشعبته (`services.decide_warmup`): تكراره يعيده كما هو، وعكسه أو اعتماد بلا
    اقتراح أو اعتماد ببصمة غير بصمة الاقتراح الحالي (تغيّر بعد عرضه) 409، و403 لشعبة ليست له (ويُسجَّل)."""
    target = services.warmup_target(course, lesson, k, payload.section.strip()[:40])
    with _section_errors(request, "warmup", target):
        try:
            services.decide_warmup(
                request.user,
                course,
                lesson,
                k,
                payload.section,
                payload.approve,
                digest=payload.digest,
                request_id=request_id_of(request),
            )
        except (
            services.WarmupDecidedError,
            services.WarmupNotSuggestedError,
            services.WarmupChangedError,
        ) as error:
            raise HttpError(409, str(error)) from error
        data = selectors.warmup_state(request.user, course, lesson, k, payload.section)
    response["Cache-Control"] = "private, no-store"
    return data


# ───── حزمة المعلم البديل (M6.1) ─────

COVER_UNAVAILABLE = "حزمة المعلم البديل غير متاحة الآن: خدمة المهام الخلفية (Redis) غير مفعّلة على الخادم"


def _cover_view(request: HttpRequest, course: str, lesson: str, k: int, section: str) -> cover_pack.CoverView:
    """حزمة المعلم بنسخته من التحضير، ولشعبته بتهيئتها المعتمدة (M6.2): 403 لشعبة ليست له قبل أي قراءة أخرى (ويُسجَّل
    `cover.denied`)، و404 لحصة مجهولة؛ وبلا شعبة أو بلا قرار معتمد كما كانت."""
    section = section.strip()[:40]
    target = f"{course}/{lesson}/{k}" + (f"/{section}" if section else "")
    with _section_errors(request, "cover", target):
        return cover_pack.view(request.user, course, lesson, k, section)


def _cover_out(current: cover_pack.CoverView) -> dict:
    status, detail = cover_pack.state(current.scope, current)
    return {"status": status, "detail": detail, "sheets": list(current.sheets), "notes": list(current.notes)}


@router.get("preps/{course}/{lesson}/{k}/cover-pack", response=LessonPackageOut)
def cover_pack_status(request: HttpRequest, course: str, lesson: str, k: int, section: str = ""):
    current = _cover_view(request, course, lesson, k, section)
    _require_package_worker(COVER_UNAVAILABLE)
    return _cover_out(current)


@router.post("preps/{course}/{lesson}/{k}/cover-pack", response=LessonPackageOut)
def request_cover_pack(request: HttpRequest, course: str, lesson: str, k: int, section: str = ""):
    current = _cover_view(request, course, lesson, k, section)
    _require_package_worker(COVER_UNAVAILABLE)
    scope = current.scope
    record_audit(
        action="cover.request", actor=request.user, target=scope.target, request_id=request_id_of(request)
    )
    _enqueue_build(
        scope,
        lambda: cover_pack.state(scope, current)[0] == "ready",
        lambda: build_cover_pack_task.delay(
            scope.owner_id, course, lesson, k, *((scope.section,) if scope.section else ())
        ),
    )
    return _cover_out(current)


@router.get("preps/{course}/{lesson}/{k}/cover-pack/download")
def download_cover_pack(request: HttpRequest, course: str, lesson: str, k: int, section: str = ""):
    current = _cover_view(request, course, lesson, k, section)
    target = current.scope.target
    try:
        data = cover_pack.file(current)
    except StorageError as error:
        raise HttpError(404, "تعذّرت قراءة الحزمة: أعد طلبها") from error
    if data is None:
        raise HttpError(404, "الحزمة غير جاهزة: اطلبها أولًا")
    record_audit(
        action="cover.download", actor=request.user, target=target, request_id=request_id_of(request)
    )
    return _zip_response(data, f"cover-{course}-{lesson}-k{k}.zip")


# ───── بطاقات الخروج بأسماء الشعبة ورموزها (M7.1، قرار المالك 2026-12-05) ─────

EXIT_CARDS_UNAVAILABLE = (
    "بطاقات الخروج بالأسماء غير متاحة الآن: خدمة المهام الخلفية (Redis) غير مفعّلة على الخادم"
)


class ExitCardsIn(Schema):
    section: str = Field(max_length=40)
    format: Literal["pdf", "docx"] = "pdf"


@router.post("preps/{course}/{lesson}/{k}/exit-cards", response={202: PdfJobOut})
def request_exit_cards(request: HttpRequest, course: str, lesson: str, k: int, payload: ExitCardsIn):
    """بطاقة خروج لكل طالب في شعبة المعلم باسمه ورمز ورقته: مهمة ملف يبنيها العامل ويستطلعها المعلم بمسارات /pdf نفسها
    (المالك وحده يرى مهمته، والجارية للطلب نفسه تُعاد). 403 لشعبة ليست له قبل أي قراءة أخرى، وسبب تعذّر البناء (حصة
    مجهولة أو بلا بند موضوعي) رسالة المهمة نفسها. سجل التدقيق الصيغة وعدد البطاقات بلا اسم."""
    target = exit_cards.target(course, lesson, k, payload.section.strip())
    with _section_errors(request, "exit_cards", target):
        section, _ = selectors.owned_roster(request.user, payload.section)
    _require_package_worker(EXIT_CARDS_UNAVAILABLE)
    try:
        meta, new = exit_cards.start(request.user, course, lesson, k, section, payload.format)
    except pdf.UnavailableError as error:
        raise HttpError(503, str(error)) from error
    if not new:  # مهمة الحصة والشعبة والصيغة نفسها جارية: تُستطلع هي
        return Status(202, meta)
    record_audit(
        action="exit_cards.request",
        actor=request.user,
        target=target,
        payload={"format": payload.format},
        request_id=request_id_of(request),
    )
    try:
        build_exit_cards_task.delay(meta["id"], request.user.pk, course, lesson, k, section)
    except Exception as error:  # noqa: BLE001 — الوسيط لا يُبلغ: النوع وحده، والمهمة تُعلَّم فاشلة
        logger.error("تعذّر طلب بطاقات الخروج: %s", type(error).__name__)
        pdf.fail_job(meta["id"])
    return Status(202, pdf.job_status(request.user.pk, meta["id"]) or meta)


# ───── نسخ الطلاب من اختبار قصير محفوظ برموزها (M7.1 ب2، قرار المالك 2026-12-06) ─────

COPIES_UNAVAILABLE = "نسخ الطلاب غير متاحة الآن: خدمة المهام الخلفية (Redis) غير مفعّلة على الخادم"


class StudentCopiesIn(Schema):
    section: str = Field(max_length=40)
    form: Literal["A", "B", "alternate"] = "A"  # أ للجميع، ب للجميع، تناوب بترتيب رقم القيد
    format: Literal["pdf", "docx"] = "pdf"


@router.post("saved/{int:pk}/copies", response={202: PdfJobOut})
def request_student_copies(request: HttpRequest, pk: int, payload: StudentCopiesIn):
    """نسخة من الاختبار القصير المحفوظ لكل طالب في شعبة المعلم باسمه ورمز ورقته، بالنموذج المختار، ثم مفتاح كل نموذج:
    مهمة ملف يبنيها العامل ويستطلعها المعلم بمسارات /pdf نفسها (الجارية للطلب نفسه تُعاد). 403 لشعبة ليست له قبل أي
    قراءة أخرى، و404 لورقة ليست له، و422 لغير الاختبار القصير، و503 بلا وسيط؛ وسبب تعذّر البناء (نموذج ب لا تبنيه
    المولّدات الحالية) رسالة المهمة نفسها. سجل التدقيق النموذج والصيغة وعدد النسخ بلا اسم."""
    target = student_copies.target(pk, payload.section.strip())
    with _section_errors(request, "copies", target):
        section, _ = selectors.owned_roster(request.user, payload.section)
    row = paper_selectors.saved_paper(request.user, pk)
    if row is None:
        raise HttpError(404, student_copies.GONE)
    if row.kind not in paper_services.COPY_KINDS:
        raise HttpError(422, paper_services.COPY_KIND_ONLY)
    _require_package_worker(COPIES_UNAVAILABLE)
    try:
        meta, new = student_copies.start(request.user, pk, row.title, section, payload.form, payload.format)
    except pdf.UnavailableError as error:
        raise HttpError(503, str(error)) from error
    if not new:  # مهمة الورقة والشعبة والنموذج والصيغة نفسها جارية: تُستطلع هي
        return Status(202, meta)
    record_audit(
        action="copies.request",
        actor=request.user,
        target=student_copies.target(pk, section),
        payload={"form": payload.form, "format": payload.format},
        request_id=request_id_of(request),
    )
    try:
        build_student_copies_task.delay(meta["id"], request.user.pk, pk, section, payload.form)
    except Exception as error:  # noqa: BLE001 — الوسيط لا يُبلغ: النوع وحده، والمهمة تُعلَّم فاشلة
        logger.error("تعذّر طلب نسخ الطلاب: %s", type(error).__name__)
        pdf.fail_job(meta["id"])
    return Status(202, pdf.job_status(request.user.pk, meta["id"]) or meta)


# ───── تقارير الأسبوع لأولياء الأمور (M9.2، قرار المالك 2026-12-05) ─────

GUARDIAN_UNAVAILABLE = "تقارير الأسبوع غير متاحة الآن: خدمة المهام الخلفية (Redis) غير مفعّلة على الخادم"


class GuardianReportIn(Schema):
    section: str = Field(max_length=40)
    week: date


class GuardianReportOut(Schema):
    status: str
    detail: str = ""
    week_start: date
    week_end: date
    consented: int  # طلاب الشعبة ذوو الموافقة السارية في العام
    reports: int  # من له منهم نتائج في الأسبوع: من يُبنى له تقرير


def _report_view(request: HttpRequest, course: str, section: str, week: date) -> weekly_report.ReportView:
    """403 لشعبة ليست للمعلم (ويُسجَّل `guardian.denied`)، و404 لمقرر مجهول، و422 لأسبوع ليس أحدًا أو لم يبدأ."""
    target = services.consent_target(course, section.strip()[:40])
    with _section_errors(request, "guardian", target):
        try:
            return weekly_report.view(request.user, course, section[:40], week)
        except WeekError as error:
            raise HttpError(422, str(error)) from error


def _report_out(current: weekly_report.ReportView) -> dict:
    status, detail = weekly_report.state(current)
    return {
        "status": status,
        "detail": detail,
        "week_start": current.scope.week,
        "week_end": weekly_report.week_end(current.scope.week),
        "consented": current.results.consented,
        "reports": current.reports,
    }


@router.get("guardian-reports/{course}", response=GuardianReportOut)
def guardian_report_status(request: HttpRequest, course: str, section: str, week: date):
    current = _report_view(request, course, section, week)
    _require_package_worker(GUARDIAN_UNAVAILABLE)
    return _report_out(current)


@router.post("guardian-reports/{course}", response=GuardianReportOut)
def request_guardian_report(request: HttpRequest, course: str, payload: GuardianReportIn):
    current = _report_view(request, course, payload.section, payload.week)
    _require_package_worker(GUARDIAN_UNAVAILABLE)
    scope = current.scope
    record_audit(
        action="guardian.request",
        actor=request.user,
        target=scope.target,
        payload={"reports": current.reports},
        request_id=request_id_of(request),
    )
    _enqueue_build(
        scope,
        lambda: weekly_report.state(current)[0] == "ready",
        lambda: build_guardian_report_task.delay(
            scope.owner_id, course, scope.section, scope.week.isoformat()
        ),
    )
    return _report_out(current)


@router.get("guardian-reports/{course}/download")
def download_guardian_report(request: HttpRequest, course: str, section: str, week: date):
    current = _report_view(request, course, section, week)
    try:
        data = weekly_report.file(current)
    except StorageError as error:
        raise HttpError(404, "تعذّرت قراءة التقارير: أعد طلبها") from error
    if data is None:
        raise HttpError(404, "تقارير هذا الأسبوع غير جاهزة: اطلبها أولًا")
    record_audit(
        action="guardian.download",
        actor=request.user,
        target=current.scope.target,
        payload={"reports": current.reports},
        request_id=request_id_of(request),
    )
    response = HttpResponse(data, content_type=services.PDF_CONTENT_TYPE)
    response["Content-Disposition"] = (
        f'attachment; filename="guardian-{course}-{current.scope.week.isoformat()}.pdf"'
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


# ───── وضع الحصة (قرار المالك 2026-12-11) ─────

MAX_RUN_SECONDS = 4 * 3600  # حدّ أي زمن ممرَّر: لا حصة أطول من أربع ساعات
RUN_CLOCK_SKEW = timedelta(minutes=1)  # فرق ساعة الجهاز المقبول في بداية الحصة


class RunQuery(Schema):
    section: str = Field("", max_length=20)  # فارغة: الحصة بتحضير المعلم بلا شعبة ولا يُحفظ تقريرها


class RunQuestionOut(Schema):
    kind: str  # recall | check | exit
    example: int | None
    stem: str
    options: list[str]
    answer: str
    answer_index: int | None
    graph: GraphOut | None = None
    option_graphs: list[GraphOut] = []
    answer_graph: GraphOut | None = None


class RunStageOut(Schema):
    name: str
    label: str
    minutes: int
    bounds: tuple[int, int]
    tasks: list[str]
    hand_outs: list[str]
    graphs: list[GraphOut]
    questions: list[RunQuestionOut]
    objectives: list[str] = []  # نص الهدفين في مرحلة الأهداف وحدها


class RunPlanOut(Schema):
    course: str
    lesson: str
    title: str
    kind: str  # lesson أو نوع حصة غير الدرس (quiz، review...)
    k: int
    section: str
    period_minutes: int
    stages: list[RunStageOut]
    notes: list[str]
    server_time: datetime  # ساعة الخادم: الواجهة تقيس بها فرق ساعة الجهاز فتُرسل بداية الحصة بزمن الخادم


class ClosedStageIn(Schema):
    phase: str = Field(max_length=20)
    seconds: float = Field(ge=0, le=MAX_RUN_SECONDS)
    skipped: bool = False


class ReplanIn(Schema):
    section: str = Field("", max_length=20)
    closed: list[ClosedStageIn] = Field(default=[], max_length=12)
    elapsed: float = Field(0, ge=0, le=MAX_RUN_SECONDS)  # ثواني المرحلة الجارية
    targets: dict[str, Annotated[int, Field(ge=0, le=240)]] = Field(default={}, max_length=12)


class ReplanOut(Schema):
    stage: str | None  # المرحلة الجارية
    overrun: bool  # المؤقت أحمر
    minutes: dict[str, int] | None  # اقتراح دقائق المراحل الباقية؛ None عند العجز أو الفائض
    left: int
    shortfall: int
    surplus: int


class ReportIn(Schema):
    section: str = Field("", max_length=20)
    started_at: datetime
    closed: list[ClosedStageIn] = Field(max_length=12)


class ReportPhaseOut(Schema):
    phase: str
    label: str
    planned: int
    actual: float
    skipped: bool


class ReportOut(Schema):
    saved: bool  # لا يُحفظ تقرير الحصة بلا شعبة
    created: bool
    finished: bool
    planned_minutes: int
    actual_minutes: float
    phases: list[ReportPhaseOut]


@contextmanager
def _run_errors(request: HttpRequest, course: str, lesson: str, k: int, section: str):
    """شعبة المعلم قبل أي قراءة (403 ويُسجَّل `run.denied`)، و404 لحصة مجهولة، و422 لسجل لا يتبع خطة الحصة."""
    with _section_errors(request, "run", f"{course}/{lesson}/{k}/{section.strip()[:20]}"):
        try:
            yield
        except PlanningError as error:  # RunError
            raise HttpError(422, str(error)) from error


def _closed(rows: list[ClosedStageIn]) -> list[tuple[str, float, bool]]:
    return [(row.phase, row.seconds, row.skipped) for row in rows]


@router.get("preps/{course}/{lesson}/{k}/run", response=RunPlanOut)
def run_plan(
    request: HttpRequest, response: HttpResponse, course: str, lesson: str, k: int, query: Query[RunQuery]
):
    """خطة الحصة لشعبة المعلم: مراحل تحضيره بدقائقها وحدّيها، وما يُفعل وما يوزَّع، وأسئلة المرحلة بإجاباتها للكشف."""
    with _run_errors(request, course, lesson, k, query.section):
        current = lesson_mode.view(request.user, course, lesson, k, query.section)
    response["Cache-Control"] = "private, no-store"  # فيها الإجابات
    bounds = {s.name: s.bounds for s in current.plan.stages}
    return {
        "course": course,
        "lesson": lesson,
        "title": current.title,
        "kind": current.kind,
        "k": k,
        "section": current.section,
        "period_minutes": current.plan.period_minutes,
        "stages": [{**asdict(stage), "bounds": bounds[stage.name]} for stage in current.stages],
        "notes": list(current.notes),
        "server_time": timezone.now(),
    }


@router.post("preps/{course}/{lesson}/{k}/run/replan", response=ReplanOut)
def run_replan(
    request: HttpRequest, response: HttpResponse, course: str, lesson: str, k: int, payload: ReplanIn
):
    """اقتراح دقائق المراحل الباقية من سجل الحصة كما في الواجهة (المغلقة بثوانيها ثم ثواني الجارية والمعتمد)؛ لا يحفظ
    شيئًا. العجز والفائض بقدرهما في الرد لا خطأً."""
    with _run_errors(request, course, lesson, k, payload.section):
        run, suggestion, red = lesson_mode.suggest(
            request.user,
            course,
            lesson,
            k,
            payload.section,
            _closed(payload.closed),
            payload.elapsed,
            payload.targets,
        )
    response["Cache-Control"] = "private, no-store"
    return {
        "stage": None if run.finished else run.stage.name,
        "overrun": red,
        "minutes": None if suggestion.minutes is None else dict(suggestion.minutes),
        "left": suggestion.left,
        "shortfall": suggestion.shortfall,
        "surplus": suggestion.surplus,
    }


@router.post("preps/{course}/{lesson}/{k}/run/report", response=ReportOut)
def run_report(
    request: HttpRequest, response: HttpResponse, course: str, lesson: str, k: int, payload: ReportIn
):
    """يحفظ تقرير الحصة للشعبة (المخطط مقابل الفعلي لكل مرحلة)؛ idempotent ببدايتها، والتدقيق أعداد بلا أسماء.

    البداية بزمن الخادم (الواجهة تصحّحها بفرق ساعة الجهاز من `server_time`)، وتُفحص بعد الشعبة: شعبة غيره 403 أولًا."""
    started_at = payload.started_at
    if timezone.is_naive(started_at):
        started_at = timezone.make_aware(started_at)
    with _run_errors(request, course, lesson, k, payload.section):
        if payload.section.strip():
            selectors.owned_roster(request.user, payload.section)
        if started_at > timezone.now() + RUN_CLOCK_SKEW:
            raise HttpError(422, "بداية الحصة بعد الآن")
        record, created, summary, plan = lesson_mode.save(
            request.user, course, lesson, k, payload.section, started_at, _closed(payload.closed)
        )
    labels = {s.name: s.label for s in plan.stages}
    record_audit(
        action="run.report",
        actor=request.user,
        target=f"{course}/{lesson}/{k}/{record.section if record else ''}",
        payload={
            "saved": record is not None,
            "created": created,
            "finished": summary.finished,
            "phases": len(summary.phases),
            "skipped": len(summary.skipped),
        },
        request_id=request_id_of(request),
    )
    response["Cache-Control"] = "private, no-store"
    return {
        "saved": record is not None,
        "created": created,
        "finished": summary.finished,
        "planned_minutes": summary.planned_minutes,
        "actual_minutes": round(summary.actual_minutes, 2),
        "phases": [
            {
                "phase": c.phase,
                "label": labels.get(c.phase, c.phase),
                "planned": c.planned,
                "actual": round(c.actual, 2),
                "skipped": c.skipped,
            }
            for c in summary.phases
        ],
    }
