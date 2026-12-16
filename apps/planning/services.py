"""خدمات التخطيط: الورقة العلاجية، وسجلات الحصة، والعروض، ونسخة المعلم من أهداف حصته. لا نص كتاب."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractBaseUser
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from pydantic import ValidationError

from apps.assets.models import Asset
from apps.assets.storage import Storage, get_storage
from apps.core.services import record_audit
from apps.curriculum import selectors as curriculum
from apps.curriculum.courses import grade_label
from apps.curriculum.models import Lesson
from apps.knowledge.domain.contract import COURSES_DIR
from apps.knowledge.domain.unit_prep import PREP_DIR, UnitPrep, course_standards, unit_prep, unit_problems
from apps.knowledge.selectors import course_index
from apps.papers import pdf, sheet_code
from apps.papers import services as papers
from apps.papers.domain.book_source import number_list, numbers_with_pages
from apps.papers.domain.item_bank import ItemBankError, exit_ticket_named
from apps.papers.domain.remedial import StudentError, remedial_recipe
from apps.papers.selectors import print_profile
from apps.papers.sheet_code import StudentSheet
from apps.papers.word.builder import build_docx

from . import selectors
from .domain.adaptive_prep import PinnedTarget, effective_items, pin, pins_digest
from .domain.calendar_engine import PlanningError
from .domain.deck import DeckError, build_period_deck, school_key, warmup_key
from .domain.deck_checks import check_deck
from .domain.feedback import ClassOutcome, Decision
from .domain.item_results import Entry, clean_entries, mark
from .domain.lesson_package import book_numbers, fills_gaps, repeats_classwork
from .domain.lesson_run import LessonRun
from .domain.objective_text import (
    ObjectiveLockedError,
    ObjectiveNotFoundError,
    ObjectiveTextError,
    clean_note,
    clean_part,
    shared_digest,
)
from .domain.package_print import entry_snapshot
from .domain.prep import Objective, prep_digest
from .domain.prep_checks import CheckResult, blocking_failures
from .domain.prep_override import OverrideError, dump_override, parse_override, unknown_removed
from .domain.suggestion_apply import AcceptedSuggestion, ApplyResult, apply_accepted
from .example_clips import merge_short_continuations
from .models import (
    Assignment,
    AssignmentItem,
    ClassOutcomeRecord,
    DeckBuild,
    GuardianConsent,
    ItemResult,
    LessonRunRecord,
    ObjectiveOverride,
    ObjectiveSuggestion,
    PeriodPrepOverride,
    PrepReview,
    SectionStudent,
    WarmupDecision,
)
from .pptx_checks import check_pptx
from .pptx_export import build_period_pptx
from .prep_word import DOCX_CONTENT_TYPE

MAX_PACK_STUDENTS = 40  # حد أوراق صفحة الطباعة (`MAX_BUNDLE_PAPERS` في papers/api.py)
# أسئلة ورقة الطالب في الحزمة: صفحة واحدة. قيس بـ Chromium على دروس العاشر: سؤالان صفحة، وثلاثة تفيض في أغلبها
PACK_MAX_PARTS = 2
REMEDIAL_PER_PERIOD = 5  # أسئلة لكل حصة إعادة تدريس؛ المراجعة السريعة بلا حصة تأخذ حصة واحدة في الحساب


def remedial_worksheet(decision: Decision, seed: int | None = None) -> dict | None:
    """ورقة علاجية (مستوى سهل) للدرس بحسب القرار؛ لا ورقة عند التقدّم. الدرس المجهول يرفع `UnknownLessonError`."""
    if decision.action == "advance":
        return None
    count = REMEDIAL_PER_PERIOD * max(decision.extra_periods, 1)
    return papers.build_worksheet(decision.lesson_id, count, seed, purpose="remedial")


def _section(value: str) -> str:
    section = value.strip()
    if not section or len(section) > 20:
        raise PlanningError("الشعبة مطلوبة وبحد أقصى 20 حرفًا")
    return section


def _lesson(course: str, code: str) -> Lesson:
    """درس السجل في مقرره؛ الرمز وحده لا يكفي فهو يتكرر بين الكتب."""
    try:
        lesson = curriculum.lessons(curriculum.course_by_slug(course)).filter(code=code).first()
    except curriculum.UnknownCourseError as error:
        raise PlanningError(f"المقرر غير موجود: {course}") from error
    if lesson is None:
        raise PlanningError(f"الدرس {code} غير موجود في المقرر {course}")
    return lesson


def record_outcome(
    owner: AbstractBaseUser, section: str, outcome: ClassOutcome, course: str = selectors.PLAN_COURSE
) -> tuple[ClassOutcomeRecord, bool]:
    """يحفظ آخر نتيجة لشعبة في درس من مقرر؛ idempotent: التكرار يحدّث السجل نفسه ولا يضاعفه."""
    return ClassOutcomeRecord.objects.update_or_create(
        owner=owner,
        section=_section(section),
        lesson=_lesson(course, outcome.lesson_id),
        defaults={
            "attempted": outcome.attempted,
            "correct": outcome.correct,
            "pace": outcome.pace,
            "obstacles": sorted(outcome.obstacles),
        },
    )


def save_run_report(
    owner: AbstractBaseUser,
    section: str,
    lesson_code: str,
    run: LessonRun,
    started_at: datetime,
    course: str = selectors.PLAN_COURSE,
    period: int | None = None,
    *,
    non_lesson: bool = False,
) -> tuple[LessonRunRecord, bool]:
    """يحفظ تقرير حصة (المخطط مقابل الفعلي لكل مرحلة)؛ المفتاح بداية الحصة فتكرار الحفظ لا يضاعف التقرير. `period` رقم
    الحصة في الدرس (وضع الحصة يمرّره، والسجل القديم بلا رقم). ومع `non_lesson` فـ `lesson_code` مفتاح بند غير الدرس في
    الخطة («quiz-u1») يُحفظ بمقرره بلا درس (قرار المالك 2026-12-12)."""
    if non_lesson:
        try:
            found = curriculum.course_by_slug(course)
        except curriculum.UnknownCourseError as error:
            raise PlanningError(f"المقرر غير موجود: {course}") from error
        where = {"lesson": None, "course": found, "item": lesson_code}
    else:
        where = {"lesson": _lesson(course, lesson_code)}
    return LessonRunRecord.objects.update_or_create(
        owner=owner,
        section=_section(section),
        started_at=started_at,
        **where,
        defaults={
            "period": period,
            "period_minutes": run.plan.period_minutes,
            "finished": run.finished,
            "phases": [
                {"phase": c.phase, "planned": c.planned, "actual": round(c.actual, 2), "skipped": c.skipped}
                for c in run.closed
            ],
        },
    )


# ───── تشخيص الخطأ: نتيجة الطالب لكل بند (قرار المالك 2026-11-25) ─────


@dataclass(frozen=True)
class ResultsSaved:
    """أعداد دفعة نتائج: طلابها وبنودها، وما أُنشئ منها وما تغيّر. بلا أسماء، فتصلح لسجل التدقيق كما هي."""

    students: int
    results: int
    created: int
    updated: int


def results_target(course: str, lesson: str, section: str) -> str:
    """هدف سجل التدقيق لنتائج شعبة في درس: المقرر والدرس والشعبة، بلا طالب."""
    return f"{course}/{lesson}@{section}"


def readiness_target(blueprint: str, section: str = "") -> str:
    """هدف سجل التدقيق لقراءة الجاهزية: جدول المواصفات والشعبة إن وُجدت، بلا طالب."""
    return f"blueprint:{blueprint}" + (f"@{section}" if section else "")


@transaction.atomic
def record_item_results(
    owner: AbstractBaseUser,
    course: str,
    lesson: str,
    section: str,
    entries: Iterable[Entry],
    *,
    request_id: str = "",
) -> ResultsSaved:
    """يحفظ نتائج شعبة في بنود درس دفعة واحدة؛ idempotent: إعادة الإدخال نفسه لا تضيف صفًّا ولا تغيّر صفًّا.

        الطالب مفتاحه (المعلم، الشعبة، رقم القيد) واسمه يُحدَّث، والنتيجة مفتاحها (الطالب، الدرس، المثال، البذرة) وخيارها
        يُحدَّث. الصحة ونوع الخطأ ومستوى البند من بنك البنود وحده (`item_results.mark`)، وإعادة إدخال صف قديم بلا مستوى تملؤه.
    السجل في AuditLog أعداد فقط بلا أسماء ولا أرقام قيد."""
    section = _section(section)
    record = _lesson(course, lesson)
    entries = clean_entries(entries)
    try:
        variants = selectors.exit_variants(owner, course, record.code)
    except PlanningError:  # مقرر بلا خطة: بنود بالصيغة الأولى كما قبل حفظ الصيغة
        variants = {}
    stored = {
        (no, example, seed): (choice, variant, level)
        for no, example, seed, choice, variant, level in ItemResult.objects.filter(
            student__owner=owner,
            student__section=section,
            student__enrollment_no__in={e.enrollment_no for e in entries},
            lesson=record,
        ).values_list("student__enrollment_no", "example", "seed", "choice", "variant", "level")
    }
    # الصف المحفوظ يبقى على صيغته (ولو فارغة قبل حفظ الصيغة) وإن تغيّر بند الحصة بعده
    marked = mark(course, record.code, entries, variants, {key: v for key, (_, v, _) in stored.items()})
    wanted = {m.entry.enrollment_no: (m.entry.first_name, m.entry.last_name) for m in marked}
    roster = SectionStudent.objects.filter(owner=owner, section=section, enrollment_no__in=wanted)
    known = {s.enrollment_no: (s.first_name, s.last_name) for s in roster}
    SectionStudent.objects.bulk_create(
        [
            SectionStudent(owner=owner, section=section, enrollment_no=no, first_name=first, last_name=last)
            for no, (first, last) in wanted.items()
            if known.get(no) != (first, last)
        ],
        update_conflicts=True,
        unique_fields=["owner", "section", "enrollment_no"],
        update_fields=["first_name", "last_name", "updated_at"],
    )
    students = {s.enrollment_no: s for s in roster.all()}
    rows, created = [], 0
    for m in marked:
        student = students[m.entry.enrollment_no]
        previous = stored.get((m.entry.enrollment_no, m.entry.example, m.entry.seed))
        if previous == (m.entry.choice, m.variant, m.level):
            continue
        created += previous is None
        rows.append(
            ItemResult(
                student=student,
                lesson=record,
                example=m.entry.example,
                seed=m.entry.seed,
                choice=m.entry.choice,
                correct=m.correct,
                error_kind=m.error_kind,
                variant=m.variant,
                level=m.level,
            )
        )
    ItemResult.objects.bulk_create(
        rows,
        update_conflicts=True,
        unique_fields=["student", "lesson", "example", "seed"],
        update_fields=["choice", "correct", "error_kind", "variant", "level", "updated_at"],
    )
    saved = ResultsSaved(
        students=len(wanted), results=len(marked), created=created, updated=len(rows) - created
    )
    record_audit(
        action="results.record",
        actor=owner,
        target=results_target(course, record.code, section),
        payload=asdict(saved),
        request_id=request_id,
    )
    return saved


# ───── حزمة الشعبة العلاجية (M2.2): ملف PDF واحد، صفحة لكل طالب أخطأ، ثم مفاتيحهم مجمَّعة ─────
# ونظيره Word بالأوراق والأسماء والرموز نفسها (M7.1 ب)؛ البصمة بعد الملفين فلا يُقدَّم أحدهما بلا الآخر
PDF_CONTENT_TYPE = "application/pdf"
PACK_FILE, PACK_STAMP = "pack.pdf", "digest"
PACK_FILES = {"pdf": (PACK_FILE, PDF_CONTENT_TYPE), "docx": ("pack.docx", DOCX_CONTENT_TYPE)}
PACK_LOCK_SECONDS = 600
PACK_STATE_SECONDS = 3600
PACK_BUSY = "الحزمة قيد البناء"
PACK_FAILED = "تعذّر بناء الحزمة"


class PackBusyError(PlanningError):
    """بناء آخر للملف نفسه جارٍ: ليس فشلًا فلا يُسجَّل في حالة الحزمة."""


class PackBuildError(RuntimeError):
    """فشل غير متوقع في بناء الحزمة، برسالة هي اسم نوعه وحده: رسالة الأصل قد تحمل بيانات طالب فلا تبلغ أي سجل."""


def _digest(value: object) -> str:
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _pack_folder(owner_id: int, course: str, lesson: str, section: str) -> str:
    """مجلد حزمة (المعلم، المقرر، الدرس، الشعبة) في التخزين: تجزئة فلا يظهر في اسم الملف أي بيان."""
    return f"remedial/{_digest([owner_id, course, lesson, section])[:32]}"


# ───── ملف تقارير الأسبوع لأولياء الأمور (M9.2): مجلده وحذفه هنا، وبناؤه في `weekly_report` ─────
GUARDIAN_FILE, GUARDIAN_STAMP = "report.pdf", "stamp.json"


def guardian_folder(owner_id: int, course: str, section: str) -> str:
    """مجلد ملف تقارير (المعلم، المقرر، الشعبة): ملف واحد ثابت يستبدله كل أسبوع جديد، بتجزئة لا بيان فيها."""
    return f"guardian/{_digest([owner_id, course, section])[:32]}"


def delete_guardian_reports(scopes: Iterable[tuple[int, str, str]], storage: Storage) -> None:
    """يحذف ملفات تقارير النطاقات (المعلم، المقرر، الشعبة)، الختم قبل الملف فلا يُقدَّم ملف بلا ختم؛ idempotent."""
    for scope in scopes:
        folder = guardian_folder(*scope)
        storage.delete(f"{folder}/{GUARDIAN_STAMP}")
        storage.delete(f"{folder}/{GUARDIAN_FILE}")


def _withdrawn_reports(owner_id: int, section: str, year: str) -> list[tuple[int, str, str]]:
    """نطاقات تقارير شعبة المعلم في كل مقررات عام الموافقة: الموافقة للعام لا للمقرر."""
    return [(owner_id, course, section) for course in selectors.year_courses(year)]


def class_pack_payload(
    owner: AbstractBaseUser, course: str, lesson: str, section: str, date: str = ""
) -> dict:
    """حمولة طباعة الحزمة: ورقة لكل طالب أخطأ في الدرس (بترتيب رقم القيد) واسمه ورمز ورقته بجوارها لا داخلها. حتمية
    من مدخلاتها.

    الرمز (M7.1 ب) يعرّف صاحب الورقة ودرسها وحدهما (`StudentSheet`): رقم صفه الداخلي لا اسمه ولا رقم قيده، ولا بذرة
    ورقته (تجزئة فيها رقم القيد). الطالب الذي لا صيغة لأي من أخطائه بلا ورقة. `PlanningError` حين لا ورقة تُبنى أو
    تجاوز عددها حد الملف."""
    sheets, names, codes = [], [], []
    for student in selectors.class_errors(owner, course, lesson, section):
        number = student["enrollment_no"]
        seed = int(_digest([course, lesson, section, number])[:12], 16) % papers.MAX_SEED
        errors = [StudentError(**e) for e in student["errors"]]
        recipe = remedial_recipe(course, errors, seed, max_parts=PACK_MAX_PARTS)
        if recipe.empty:
            continue
        paper = papers.remedial_paper(recipe, lesson)
        code = sheet_code.encode(
            StudentSheet(sheet_code.REMEDIAL, course, lesson, student["student"], paper["generator_version"])
        )
        sheets.append(paper)
        names.append(f"{student['first_name']} {student['last_name']} ({number})")
        codes.append({"code": code, "qr": list(sheet_code.qr_rows(code))})
    if not sheets:
        raise PlanningError("لا أخطاء في هذا الدرس تُبنى منها أوراق علاجية")
    if len(sheets) > MAX_PACK_STUDENTS:
        raise PlanningError(f"الحزمة تتسع لـ {MAX_PACK_STUDENTS} طالبًا")
    return {
        "papers": sheets,
        "students": names,
        "codes": codes,
        "profile": print_profile(owner),
        "date": date,
        "section": section,
        "show_key": True,  # المفاتيح كلها بعد الأوراق: مفتاح المعلم المجمَّع
        "bubble": False,
    }


def build_class_pack(
    owner: AbstractBaseUser,
    course: str,
    lesson: str,
    section: str,
    date: str = "",
    *,
    storage: Storage | None = None,
) -> str:
    """يبني ملفي الحزمة (PDF وWord) ويضعهما في التخزين ويعيد مفتاح PDF. idempotent: تجزئة الحمولة تُحفظ بجانبهما،
    فالمدخلات نفسها لا تعيد بناءهما.

    ملفا الشعبة في الدرس بمفتاحين ثابتين: تغيّر المدخلات يستبدلهما، وزوال ما تُبنى منه الأوراق يحذفهما، ويحذفهما
    `purge_ended_results` مع النتائج. قفل في الكاش المشترك يمنع بناءين معًا للملف نفسه. سجل التدقيق عدد الأوراق وحده."""
    storage = storage or get_storage()
    section = _section(section)
    scope = (owner.pk, course, lesson, section)
    folder = _pack_folder(*scope)
    lock = f"class-pack:{folder}"
    if not cache.add(lock, 1, PACK_LOCK_SECONDS):
        raise PackBusyError(PACK_BUSY)
    try:
        try:
            payload = class_pack_payload(owner, course, lesson, section, date)
        except PlanningError:
            _delete_class_packs([scope], storage)  # لا ملف قديمًا بأسماء وأخطاء لم تعد قائمة
            raise
        key, stamp, digest = f"{folder}/{PACK_FILE}", f"{folder}/{PACK_STAMP}", _digest(payload)
        files = {f"{folder}/{name}": kind for name, kind in PACK_FILES.values()}
        if (
            storage.exists(stamp)
            and storage.get(stamp).decode("ascii") == digest
            and all(storage.exists(name) for name in files)
        ):
            return key
        built = {"pdf": pdf.render_payload(payload), "docx": build_docx(payload)}
        # البصمة تُزال قبل الملفين وتُكتب بعدهما: موت العامل بينهما يعيد البناء ولا يترك ملفًا لا يعرفه الحذف
        storage.delete(stamp)
        for fmt, (name, content_type) in PACK_FILES.items():
            storage.put(f"{folder}/{name}", built[fmt], content_type)
        storage.put(stamp, digest.encode("ascii"), "text/plain")
    finally:
        cache.delete(lock)
    record_audit(
        action="remedial.pack.build",
        actor=owner,
        target=results_target(course, lesson, section),
        payload={"sheets": len(payload["papers"])},
    )
    return key


def class_pack_available() -> bool:
    """هل يجوز طلب الحزمة من مسار الويب؟ التطوير والاختبار ينفّذان المهمة في مكانها؛ وما عداهما (الإنتاج) يلزمه وسيط Redis
    ومهمة غير فورية، فلا يُشغَّل متصفح الطباعة داخل طلب الويب."""
    # من متغير البيئة لا من `settings.SETTINGS_MODULE`: تجاوز الإعدادات يجعله None
    if settings.DEBUG or os.environ.get("DJANGO_SETTINGS_MODULE", "").endswith(".testing"):
        return True
    return bool(settings.REDIS_URL) and not settings.CELERY_TASK_ALWAYS_EAGER


def _pack_state_key(owner_id: int, course: str, lesson: str, section: str) -> str:
    return f"class-pack-state:{_pack_folder(owner_id, course, lesson, section)}"


def class_pack_state(owner_id: int, course: str, lesson: str, section: str) -> tuple[str, str]:
    """آخر طلب للحزمة من الكاش المشترك بين الويب والعامل: (idle | pending | ready | failed، السبب)."""
    return cache.get(_pack_state_key(owner_id, course, lesson, section), ("idle", ""))


def _set_pack_state(scope: tuple[int, str, str, str], status: str, detail: str = "") -> None:
    ttl = PACK_LOCK_SECONDS if status == "pending" else PACK_STATE_SECONDS
    cache.set(_pack_state_key(*scope), (status, detail), ttl)


def start_class_pack(owner_id: int, course: str, lesson: str, section: str) -> bool:
    """يعلّم الحزمة قيد البناء؛ False حين يكون بناؤها مطلوبًا فلا تُرسل مهمة ثانية."""
    scope = (owner_id, course, lesson, section)
    if class_pack_state(*scope)[0] == "pending":
        return False
    _set_pack_state(scope, "pending")
    return True


def fail_class_pack(owner_id: int, course: str, lesson: str, section: str, detail: str = PACK_FAILED) -> None:
    _set_pack_state((owner_id, course, lesson, section), "failed", detail)


def run_class_pack(owner_id: int, course: str, lesson: str, section: str, date: str = "") -> str:
    """`build_class_pack` وتسجيل نتيجته في حالة الحزمة؛ رسالة `PlanningError` تصل المعلم كما هي، وغيرها
    `PackBuildError`. كل ما قد يفشل (ومنه قراءة المعلم) داخل المعالجة فلا تبقى الحالة `pending`."""
    scope = (owner_id, course, lesson, section.strip())
    try:
        owner = get_user_model().objects.get(pk=owner_id)
        key = build_class_pack(owner, course, lesson, section, date)
    except PackBusyError:
        raise
    except PlanningError as error:
        fail_class_pack(*scope, str(error))
        raise
    except Exception as error:
        fail_class_pack(*scope)
        raise PackBuildError(type(error).__name__) from None
    _set_pack_state(scope, "ready")
    return key


def class_pack_file(
    owner_id: int, course: str, lesson: str, section: str, storage: Storage | None = None, fmt: str = "pdf"
) -> bytes | None:
    """ملف الحزمة المكتمل بصيغته (`PACK_FILES`، وبصمته بجانبه) بمفتاح يشتقه الخادم وحده؛ None ما لم يكن آخر طلب
    `ready`: فشل إعادة البناء لا يترك الملف السابق يُقدَّم."""
    if class_pack_state(owner_id, course, lesson, section)[0] != "ready":
        return None
    storage = storage or get_storage()
    folder = _pack_folder(owner_id, course, lesson, section)
    key = f"{folder}/{PACK_FILES[fmt][0]}"
    if not (storage.exists(f"{folder}/{PACK_STAMP}") and storage.exists(key)):
        return None
    return storage.get(key)


def _delete_class_packs(scopes: Iterable[tuple[int, str, str, str]], storage: Storage) -> None:
    for scope in scopes:
        folder = _pack_folder(*scope)
        storage.delete(f"{folder}/{PACK_STAMP}")
        for name, _ in PACK_FILES.values():
            storage.delete(f"{folder}/{name}")


@dataclass(frozen=True)
class ResultsPurged:
    years: tuple[str, ...]
    students: int
    results: int
    decisions: int = 0  # قرارات التهيئة المتكيّفة (`WarmupDecision`) المشتقة من نتائج تلك السنوات
    consents: int = 0  # موافقات أولياء الأمور (`GuardianConsent`) لتلك السنوات


@transaction.atomic
def purge_ended_results(today: date | None = None, *, write: bool = True) -> ResultsPurged:
    """يحذف نتائج البنود لمقررات انتهت سنتها الأكاديمية (آخر فصل في `AcademicCalendar` قبل اليوم) وطلابها الذين لم تبقَ
    لهم نتيجة ولا موافقة ولي أمر في سنة جارية، وقرارات التهيئة المتكيّفة لدروسها (مشتقة من النتائج، فلا يرثها اسم شعبة
    يتكرر)، وموافقات أولياء الأمور لتلك السنوات (M9.1: تُطلب كل عام)؛ idempotent، و`write=False` يعدّ بلا حذف.

    أعداد `ClassOutcomeRecord` المجمَّعة لا تُمسّ: لا بيان فرديًا فيها. سنة بلا تقويم لا تُعدّ منتهية فلا يُحذف منها شيء."""
    years = tuple(curriculum.ended_academic_years(today or timezone.localdate()))
    if not years:
        return ResultsPurged((), 0, 0)
    ended = ItemResult.objects.filter(lesson__course__academic_year__in=years)
    current = ItemResult.objects.exclude(lesson__course__academic_year__in=years)
    consents = GuardianConsent.objects.filter(academic_year__in=years)
    # الطالب الذي له موافقة لسنة جارية يبقى ولو بلا نتيجة فيها بعد، وإلا محا حذفُه موافقته السارية بالتتالي
    live = GuardianConsent.objects.exclude(academic_year__in=years)
    leaving = SectionStudent.objects.exclude(pk__in=current.values("student_id")).exclude(
        pk__in=live.values("student_id")
    )
    decisions = WarmupDecision.objects.filter(lesson__course__academic_year__in=years)
    purged = ResultsPurged(years, leaving.count(), ended.count(), decisions.count(), consents.count())
    if write and (purged.students or purged.results or purged.decisions or purged.consents):
        # ملفات الحزم العلاجية تحمل أسماء الطلاب فتُحذف معها؛ فشل التخزين يُبقي الصفوف فيُعاد المحو كله
        scopes = ended.values_list(
            "student__owner_id", "lesson__course__slug", "lesson__code", "student__section"
        )
        _delete_class_packs(scopes.order_by().distinct(), get_storage())
        reports = ended.values_list("student__owner_id", "lesson__course__slug", "student__section")
        delete_guardian_reports(reports.order_by().distinct(), get_storage())
        ended.delete()
        consents.delete()
        leaving.delete()
        decisions.delete()
        record_audit(
            action="results.purge",
            target=",".join(years),
            payload={
                "students": purged.students,
                "results": purged.results,
                "decisions": purged.decisions,
                "consents": purged.consents,
            },
        )
    return purged


# ───── موافقة ولي الأمر (M9.1، قرار المالك 2026-12-05) ─────


class ConsentDateError(ValueError):
    """تاريخ وصول الموافقة بعد اليوم."""


REVIVED_FIELDS = ("received_on", "recorded_by", "withdrawn_on", "withdrawn_by")  # إعادة تسجيل موافقة مسحوبة


def consent_target(course: str, section: str) -> str:
    """هدف سجل التدقيق لموافقات شعبة في عام مقرر: المقرر والشعبة، بلا طالب."""
    return f"{course}@{section}"


@transaction.atomic
def record_consents(
    owner: AbstractBaseUser,
    course: str,
    section: str,
    enrollment_nos: Iterable[str],
    received_on: date,
    *,
    request_id: str = "",
) -> int:
    """يسجّل وصول موافقة ولي الأمر الموقّعة لطلاب من شعبة المعلم في عام المقرر، ويعيد عدد ما تغيّر؛ idempotent: السارية
    لا تُمسّ، والمسحوبة تعود سارية بتاريخ الوصول الجديد ومن سجّلها.

    `SectionNotOwnedError` لشعبة ليست للمعلم قبل أي قراءة أخرى، و`StudentNotFoundError` لرقم قيد ليس فيها،
    و`ResultsNotFoundError` لمقرر مجهول، و`ConsentDateError` لتاريخ بعد اليوم. السجل في AuditLog عدد الطلاب بلا أسماء
    ولا أرقام قيد، ولا سجل حين لا تغيير."""
    section, students = selectors.roster_students(owner, section, enrollment_nos)
    year = selectors.consent_year(course)
    if received_on > timezone.localdate():
        raise ConsentDateError("تاريخ وصول الموافقة لا يكون بعد اليوم")
    changed = 0
    for student in students:
        # طلبان متزامنان لطالب جديد: الثاني يجد صف الأول (القيد الفريد) فلا خطأ ولا تكرار
        row, created = GuardianConsent.objects.select_for_update().get_or_create(
            student=student, academic_year=year, defaults={"received_on": received_on, "recorded_by": owner}
        )
        if not created:
            if row.withdrawn_on is None:  # السارية لا تُمسّ
                continue
            row.received_on, row.recorded_by = received_on, owner
            row.withdrawn_on = row.withdrawn_by = None
            row.save(update_fields=[*REVIVED_FIELDS, "updated_at"])
        changed += 1
    if changed:
        record_audit(
            action="consent.record",
            actor=owner,
            target=consent_target(course, section),
            payload={"students": changed},
            request_id=request_id,
        )
    return changed


@transaction.atomic
def withdraw_consent(
    owner: AbstractBaseUser, course: str, section: str, enrollment_no: str, *, request_id: str = ""
) -> bool:
    """يسحب موافقة ولي أمر طالب من شعبة المعلم في عام المقرر: الصف يبقى بتاريخ السحب ومن سجّله فيرفضه `ensure_consent`
    بعدها؛ idempotent: سحب المسحوبة أو ما لا موافقة له لا شيء. الأخطاء كـ `record_consents`، والسجل في AuditLog بلا اسم
    ولا رقم قيد. يعيد هل تغيّر شيء."""
    section, (student,) = selectors.roster_students(owner, section, [enrollment_no])
    year = selectors.consent_year(course)
    withdrawn = GuardianConsent.objects.filter(
        student=student, academic_year=year, withdrawn_on__isnull=True
    ).update(withdrawn_on=timezone.localdate(), withdrawn_by=owner, updated_at=timezone.now())
    if withdrawn:
        # ملف تقارير الشعبة يحمل الطالب فيُحذف فورًا (قرار المالك 2026-12-05): داخل المعاملة ففشل التخزين يُبطل السحب
        # فيُعاد، وبعد الالتزام ثانيةً فلا يبقى ملف كتبه بناء جارٍ قبل أن يرى السحب (`weekly_report.build` يفحص بعد كتابته)
        scopes = _withdrawn_reports(owner.pk, section, year)
        delete_guardian_reports(scopes, get_storage())
        transaction.on_commit(lambda: delete_guardian_reports(scopes, get_storage()))
        record_audit(
            action="consent.withdraw",
            actor=owner,
            target=consent_target(course, section),
            payload={"students": withdrawn},
            request_id=request_id,
        )
    return bool(withdrawn)


@dataclass(frozen=True)
class LevelsFilled:
    filled: int
    missing: int  # صفوف لم يعد بندها في البنك (صيغة حُذفت): تبقى بلا مستوى فلا تُقاس بها خانة ذات مستوى


@transaction.atomic
def fill_result_levels(*, write: bool = True) -> LevelsFilled:
    """يملأ مستوى البند (`ItemResult.level`) للصفوف المحفوظة قبله من بنك البنود نفسه الذي يصحّحها (المقرر والدرس والمثال
    والبذرة واسم الصيغة)؛ idempotent: يمسّ الصف الفارغ وحده، فالتشغيل الثاني لا يجد ما يملؤه. `write=False` يعدّ بلا كتابة.

    البند يُبنى مرة لكل مفتاح لا لكل طالب. السجل في AuditLog أعداد بلا أسماء ولا أرقام قيد."""
    rows = ItemResult.objects.filter(level__isnull=True).select_related("lesson__course")
    levels: dict[tuple[str, str, int, int, str | None], str | None] = {}
    changed, missing = [], 0
    for row in rows.only("id", "example", "seed", "variant", "lesson__code", "lesson__course__slug"):
        key = (row.lesson.course.slug, row.lesson.code, row.example, row.seed, row.variant)
        if key not in levels:
            try:
                levels[key] = exit_ticket_named(*key[:3], seed=row.seed, variant=row.variant).level or None
            except ItemBankError:
                levels[key] = None
        if levels[key] is None:
            missing += 1
            continue
        row.level = levels[key]
        changed.append(row)
    filled = LevelsFilled(len(changed), missing)
    if write and changed:
        ItemResult.objects.bulk_update(changed, ["level"], batch_size=500)
        record_audit(
            action="results.fill_levels", payload={"filled": filled.filled, "missing": filled.missing}
        )
    return filled


# ───── عرض الحصة من تحضيرها ومقاطع الأصول المنشورة (المرحلة 4 من docs/lesson_prep_plan.md) ─────
def _error_key(key: str) -> str:
    return f"{key}.error"


def _deck_failure(results: Iterable[CheckResult]) -> str:
    return "؛ ".join(f"{r.code}: {r.details[0]}" if r.details else r.code for r in blocking_failures(results))


def _prepared(
    course: str,
    lesson: str,
    k: int,
    owner: AbstractBaseUser | None = None,
    section: str = "",
    *,
    preps: Sequence[selectors.PreparedPeriod] | None = None,
) -> tuple[selectors.PreparedPeriod, list[Asset], str, tuple[PinnedTarget, ...]]:
    """الحصة (بتحضير المعلم إن أُعطي) وأصولها ومفتاح ملفها وأهداف تهيئة الشعبة المعتمدة؛ `PrepNotFoundError` لحصة مجهولة
    و`DeckError` برسالة عربية لما يمنع البناء. `section` شعبة المعلم: `SectionNotOwnedError` لغيرها قبل أي قراءة أخرى،
    ومع قرار معتمد لاحقة `warmup_key`؛ بلا شعبة أو بلا قرار معتمد المفتاح كما هو. `preps`: حصص المعلم
    (`selectors.owner_preps`) إن بُنيت في الطلب. لا يكتب شيئًا."""
    pins = selectors.warmup_pins(owner, course, lesson, k, section) if section else ()
    item = selectors.period_item(course, lesson, k, owner, preps=preps)
    if blocking_failures(item.checks):
        raise DeckError(f"تحضير الحصة لم يجتز معاييره الحاجبة: {_deck_failure(item.checks)}")
    numbers = [e.n for e in item.prep.examples]
    assets = selectors.deck_assets(course, lesson, numbers)
    missing = sorted(set(numbers) - {a.number for a in assets if a.kind == "example"})
    if missing:
        raise DeckError(f"لا مقاطع منشورة للأمثلة {number_list(missing)} من الدرس {lesson}")
    key = warmup_key(school_key(selectors.deck_key(item.prep, assets), selectors.deck_school(owner)), pins)
    return item, assets, key, pins


def prepare_deck(
    course: str,
    lesson: str,
    k: int,
    owner: AbstractBaseUser | None = None,
    section: str = "",
    *,
    preps: Sequence[selectors.PreparedPeriod] | None = None,
) -> str:
    """يتحقق من طلب عرض الحصة (لشعبة المعلم إن أُعطيت) ويعيد مفتاح ملفه في التخزين."""
    return _prepared(course, lesson, k, owner, section, preps=preps)[2]


def record_deck_build(
    owner: AbstractBaseUser, course: str, lesson: str, k: int, key: str, section: str = ""
) -> None:
    """يسجّل مفتاح آخر عرض طلبه المعلم للحصة (ولشعبته إن أُعطيت) (idempotent): مخالفته مفتاحَ تحضيره بعدُ تعني أن العرض
    قديم."""
    record = Lesson.objects.get(course__slug=course, code=lesson)
    DeckBuild.objects.update_or_create(
        owner=owner, lesson=record, k=k, section=section, defaults={"key": key}
    )


def deck_state(key: str, storage: Storage | None = None) -> tuple[str, str]:
    """حالة التوليد من التخزين وحده: (ready, "") أو (failed, سبب) أو (pending, ""). بلا جدول مهام فتصمد لإعادة تشغيل العامل."""
    storage = storage or get_storage()
    if storage.exists(key):
        return "ready", ""
    if storage.exists(_error_key(key)):
        return "failed", storage.get(_error_key(key)).decode("utf-8")
    return "pending", ""


def build_period_deck_file(
    course: str,
    lesson: str,
    k: int,
    storage: Storage | None = None,
    owner: AbstractBaseUser | None = None,
    section: str = "",
) -> str:
    """يبني ملف PPTX للحصة ويضعه في التخزين تحت مفتاحه المشتق؛ idempotent: الملف الموجود لا يُعاد بناؤه.

    المدخل تحضير الحصة (المشترك، أو تحضير المعلم بتعديله) ومقاطع أمثلتها من طبقة الأصول، والتتمة القصيرة تُضمّ إلى ما قبلها
    (`merge_short_continuations`) فتُرسم معه في شريحة واحدة. ومع شعبة للمعلم اعتمد تهيئتها (M5.2) شريحتا التذكّر من
    `effective_items` بمفتاح ملف خاص بها. معايير النموذج (`check_deck`) ثم معايير الملف (`check_pptx`) تُفحص قبل الكتابة
    على البنود نفسها، والحاجب الفاشل يُسجَّل سببًا في التخزين فتقرؤه الحالة ولا يُكتب ملف."""
    storage = storage or get_storage()
    item, assets, key, pins = _prepared(course, lesson, k, owner, section)
    if storage.exists(key):
        return key
    try:
        clips = selectors.clips_of(assets, storage)
        items = effective_items(item.prep, pins)
        deck = build_period_deck(item.prep, clips, merge_short_continuations(clips), items)
        school = selectors.deck_school(owner)
        if warmup_key(school_key(deck.key, school), pins) != key:
            raise DeckError("مقطع في التخزين لا يطابق تجزئته في فهرس الأصول")
        data = build_period_pptx(deck, school)
        results = (
            *check_deck(deck, item.prep, clips, item.checks, items),
            *check_pptx(data, build_period_pptx(deck, school)),
        )
        if blocking_failures(results):
            raise DeckError(f"العرض لم يجتز معاييره: {_deck_failure(results)}")
    except Exception as error:
        message = str(error) if isinstance(error, PlanningError) else "تعذّر بناء العرض"
        storage.put(_error_key(key), message.encode("utf-8"), "text/plain; charset=utf-8")
        raise
    storage.put(key, data, selectors.PPTX_CONTENT_TYPE)
    if storage.exists(_error_key(key)):
        storage.delete(_error_key(key))
    return key


def build_course_decks(course: str, storage: Storage | None = None) -> tuple[int, tuple[str, ...]]:
    """يبني عرض كل حصة دروس في خطة المقرر: (عدد الناجح، أسباب الفاشل بحصته). idempotent كبناء الحصة الواحدة.

    شاهد المقاطع المنشورة على معايير العروض كلها؛ المقرر بلا خطة يرفع `PrepNotFoundError`."""
    built, failures = 0, []
    for row in selectors.prep_periods(course):
        if row["kind"] != "lesson":  # عروض حصص غير الدروس لاحقًا بقرار مستقل (`domain/non_lesson.py`)
            continue
        try:
            build_period_deck_file(course, row["lesson"], row["k"], storage)
        except PlanningError as error:
            failures.append(f"{row['lesson']} حصة {row['k']}: {error}")
        else:
            built += 1
    return built, tuple(failures)


def clear_deck_failure(key: str, storage: Storage | None = None) -> None:
    """يمحو أثر فشل سابق قبل إعادة المحاولة فلا تبقى الحالة «failed» أثناء المحاولة الجديدة."""
    storage = storage or get_storage()
    if storage.exists(_error_key(key)):
        storage.delete(_error_key(key))


# ───── اعتماد التهيئة المتكيّفة (M5.2، قرار المالك 2026-12-05) ─────


class WarmupDecidedError(PlanningError):
    """قرار تهيئة الحصة للشعبة نهائي: لا يُعكس."""


class WarmupNotSuggestedError(PlanningError):
    """لا اقتراح لتهيئة الحصة يُعتمد."""


class WarmupChangedError(PlanningError):
    """الاعتماد لاقتراح غير الذي عُرض: تغيّرت بصمته منذ عرضه."""


def warmup_target(course: str, lesson: str, k: int, section: str) -> str:
    """هدف سجل التدقيق لتهيئة حصة شعبة: المقرر والدرس والحصة والشعبة، بلا طالب."""
    return f"{course}/{lesson}/{k}/{section}"


@transaction.atomic
def decide_warmup(
    owner: AbstractBaseUser,
    course: str,
    lesson: str,
    k: int,
    section: str,
    approve: bool,
    *,
    digest: str | None = None,
    request_id: str = "",
) -> WarmupDecision:
    """قرار المعلم في اقتراح تهيئة الحصة `k` لشعبته كله بضغطة: الاعتماد يحفظ لقطة أهداف الاقتراح الحالي (`pin`)، والرفض
    يغلق الحصة للشعبة فلا اقتراح بعده. قرار واحد للحصة والشعبة: تكراره لا يغيّر شيئًا ويعيد السجل، وعكسه
    `WarmupDecidedError`، والاعتماد بلا اقتراح `WarmupNotSuggestedError`. و`digest` (بصمة ما عرضته `warmup_state`) مع
    الاعتماد يرفض `WarmupChangedError` حين تخالف بصمة الأهداف التي ستُعتمد أو اعتُمدت؛ بلا بصمة لا فحص.

    `SectionNotOwnedError` لشعبة ليست للمعلم قبل أي قراءة أخرى، و`ResultsNotFoundError` لدرس مجهول، و`PrepNotFoundError`
    لحصة ليست في خطته. السجل في AuditLog الحالة وعدد الأهداف بلا أسماء ولا أرقام قيد."""
    status = WarmupDecision.Status.APPROVED if approve else WarmupDecision.Status.REJECTED
    section, record, row = selectors.warmup_decision(owner, course, lesson, k, section)
    created, targets = False, []
    if row is None:
        if approve:
            suggestion = selectors.adaptive_warmup(owner, course, lesson, k, section)
            if not suggestion.suggested:
                raise WarmupNotSuggestedError(
                    "لا اقتراح لتهيئة هذه الحصة يُعتمد: يبقى سؤالا التهيئة الافتراضيان"
                )
            targets = [asdict(target) for target in pin(suggestion)]
        else:
            selectors.period_item(course, lesson, k, owner)  # الحصة في خطة المعلم قبل حفظ رفضها
        row, created = WarmupDecision.objects.get_or_create(
            owner=owner,
            section=section,
            lesson=record,
            k=k,
            defaults={"status": status, "targets": targets, "decided_at": timezone.now()},
        )
    if row.status != status:
        raise WarmupDecidedError(
            f"قرار تهيئة الحصة {k} للشعبة {section} نهائي ({row.get_status_display()}): لا يُعكس"
        )
    if approve and digest is not None and digest != pins_digest(selectors.decision_pins(row)):
        # الصف الجديد يُلغى مع الخطأ (`transaction.atomic`)، والقائم لا يُمسّ
        raise WarmupChangedError("تغيّر اقتراح التهيئة منذ عرضه: أعد تحميل الصفحة ثم قرّر")
    if created:
        record_audit(
            action="warmup.decide",
            actor=owner,
            target=warmup_target(course, lesson, k, section),
            payload={"status": status, "targets": len(targets)},
            request_id=request_id,
        )
    return row


# ───── تعديل المعلم لتحضير حصص درس (docs/lesson_prep_plan.md، المرحلة 6) ─────


def _lesson_items(items: Iterable[selectors.PreparedPeriod], lesson: str) -> list[selectors.PreparedPeriod]:
    return [i for i in items if i.prep.lesson == lesson]


@transaction.atomic
def save_prep_override(
    owner: AbstractBaseUser, course: str, lesson: str, data: object, *, request_id: str = ""
) -> dict:
    """يحفظ تعديل المعلم لحصص الدرس بشكله القانوني ويعيده؛ idempotent، والتعديل الذي لا يغيّر شيئًا يحذف السجل.

    يُرفض (`OverrideError` برسالة عربية) ما لا يطابق المخطط أو قواعد التوزيع والمكتبة، وحذف تمرين ليس من تمارين الحصة، وما
    يُفشل معيارًا حاجبًا لم يكن فاشلًا في التحضير المشترك: التعديل لا يتجاوز معيارًا حاجبًا."""
    record = Lesson.objects.filter(course__slug=course, code=lesson).first()
    shared = _lesson_items(selectors.lesson_preps(course), lesson)
    if record is None or not shared:
        raise selectors.PrepNotFoundError(f"لا حصص للدرس {lesson} في خطة {course}")
    mine = _lesson_items(selectors.lesson_preps(course, {lesson: data}, strict=True), lesson)
    default = shared[0].default_allocation
    parsed = parse_override(
        data, examples=[x for g in default for x in g], n=len(default), library=selectors.load_library()
    )
    for item in mine:
        edit = parsed.periods.get(item.prep.k)
        available = {x for e in item.prep.practice_examples for _, ex in e.all_rows for x in ex}
        unknown = unknown_removed(edit.removed if edit else (), available)
        if unknown:
            raise OverrideError(
                f"الحصة {item.prep.k}: التمارين {numbers_with_pages(list(unknown), item.exercise_pages)} ليست من تمارين أمثلتها"
            )
    before = {(i.prep.k, r.code) for i in shared for r in blocking_failures(i.checks)}
    new = [
        (i.prep.k, r) for i in mine for r in blocking_failures(i.checks) if (i.prep.k, r.code) not in before
    ]
    if new:
        reasons = "؛ ".join(f"الحصة {k}: {_deck_failure([r])}" for k, r in new)
        raise OverrideError(f"التعديل يُفشل معيارًا حاجبًا فلم يُحفظ: {reasons}")
    canonical = dump_override(parsed, default)
    existing = PeriodPrepOverride.objects.filter(owner=owner, lesson=record).first()
    previous = existing.data if existing else {}
    if canonical == previous:
        return canonical
    if canonical:
        PeriodPrepOverride.objects.update_or_create(owner=owner, lesson=record, defaults={"data": canonical})
    elif existing:
        existing.delete()
    record_audit(
        action="prep.override.save" if canonical else "prep.override.reset",
        actor=owner,
        target=_target(course, lesson),
        payload={"before": previous, "after": canonical},
        request_id=request_id,
    )
    return canonical


def save_period_override(
    owner: AbstractBaseUser,
    course: str,
    lesson: str,
    k: int,
    *,
    allocation: list[list[int]] | None = None,
    strategies: dict[str, str] | None = None,
    removed: list[int] | None = None,
    request_id: str = "",
) -> dict:
    """تعديل حصة واحدة يُدمج في المحفوظ للدرس: اختيارات الحصة `k` تحل محل المحفوظ لها، والتوزيع (إن أُعطي) محل المحفوظ،
    وباقي الحصص كما هي؛ ثم الحفظ بقواعد `save_prep_override` كلها."""
    record = PeriodPrepOverride.objects.filter(
        owner=owner, lesson__course__slug=course, lesson__code=lesson
    ).first()
    data = dict(record.data) if record else {}
    periods = dict(data.get("periods", {}))
    periods[str(k)] = {"strategies": dict(strategies or {}), "removed": list(removed or [])}
    data["periods"] = periods
    if allocation is not None:
        data["allocation"] = allocation
    return save_prep_override(owner, course, lesson, data, request_id=request_id)


def reset_prep_override(owner: AbstractBaseUser, course: str, lesson: str, *, request_id: str = "") -> None:
    """يعيد حصص الدرس إلى التحضير المشترك (idempotent)."""
    save_prep_override(owner, course, lesson, {}, request_id=request_id)


# ───── مراجعة المعلم لأهداف حصته (docs/teacher_objective_review_plan.md) ─────


class SuggestionDecidedError(PlanningError):
    """قرار الاقتراح نهائي: لا يُقرَّر مرتين."""


def _target(course: str, lesson: str, example: int | None = None, k: int | None = None) -> str:
    tail = f"/{k}" if k is not None else ""
    return f"{course}/{lesson}{tail}" + (f"#{example}" if example is not None else "")


def _editable_objective(course: str, lesson: str, k: int, example: int) -> Objective:
    """الهدف المعتمد لمثال في الحصة؛ `ObjectiveNotFoundError` إن لم يكن فيها، و`ObjectiveLockedError` قبل اعتماد وحدتها."""
    item = selectors.period_item(course, lesson, k)
    objective = next((o for o in item.prep.objectives if o.example == example), None)
    if objective is None:
        raise ObjectiveNotFoundError(f"لا هدف للمثال {example} في الحصة {k} من الدرس {lesson}")
    if item.prep.unit_status != "approved" or not all(objective.parts):
        raise ObjectiveLockedError(f"أهداف الوحدة {item.prep.unit} لم تُعتمد بعد فلا تُعدَّل")
    return objective


@transaction.atomic
def save_objective(
    owner: AbstractBaseUser,
    course: str,
    lesson: str,
    k: int,
    example: int,
    *,
    condition: str,
    criterion: str,
    suggest: bool = False,
    note: str | None = None,
    request_id: str = "",
) -> None:
    """يحفظ نسخة المعلم من شرط الهدف ومعياره (idempotent). النسخة المساوية للمعتمد تُحذف، ومع `suggest` تُرسَل
    لقطة اقتراح تحل محل اقتراحه المعلّق للمثال نفسه."""
    shared = _editable_objective(course, lesson, k, example)
    condition = clean_part(condition, "الشرط")
    criterion = clean_part(criterion, "المعيار")
    note = clean_note(note)
    record = _lesson(course, lesson)
    key = {"owner": owner, "lesson": record, "example": example}
    previous = ObjectiveOverride.objects.filter(**key).first()
    before = (previous.condition, previous.criterion) if previous else (shared.condition, shared.criterion)
    same_as_shared = (condition, criterion) == (shared.condition, shared.criterion)
    if suggest and same_as_shared:
        raise ObjectiveTextError("الاقتراح يطابق النص المعتمد")
    if same_as_shared:
        ObjectiveOverride.objects.filter(**key).delete()
    else:
        ObjectiveOverride.objects.update_or_create(
            **key,
            defaults={"condition": condition, "criterion": criterion, "base_digest": shared_digest(shared)},
        )
    target = _target(course, lesson, example)
    if before != (condition, criterion):
        record_audit(
            action="prep.objective.save",
            actor=owner,
            target=target,
            payload={"before": list(before), "after": [condition, criterion]},
            request_id=request_id,
        )
    if suggest:
        pending = ObjectiveSuggestion.objects.filter(**key, decision=ObjectiveSuggestion.PENDING).first()
        if pending and (pending.condition, pending.criterion, pending.note) == (condition, criterion, note):
            return
        if pending:
            pending.delete()
        ObjectiveSuggestion.objects.create(
            **key, condition=condition, criterion=criterion, note=note, base_digest=shared_digest(shared)
        )
        record_audit(
            action="prep.objective.suggest",
            actor=owner,
            target=target,
            payload={"condition": condition, "criterion": criterion, "note": note},
            request_id=request_id,
        )


def reset_objective(
    owner: AbstractBaseUser, course: str, lesson: str, k: int, example: int, *, request_id: str = ""
) -> None:
    """يسترجع النص المعتمد بحذف نسخة المعلم (idempotent)؛ اقتراحه المعلّق يبقى."""
    item = selectors.period_item(course, lesson, k)
    if example not in {o.example for o in item.prep.objectives}:
        raise ObjectiveNotFoundError(f"لا هدف للمثال {example} في الحصة {k} من الدرس {lesson}")
    deleted, _ = ObjectiveOverride.objects.filter(
        owner=owner, lesson=_lesson(course, lesson), example=example
    ).delete()
    if deleted:
        record_audit(
            action="prep.objective.reset",
            actor=owner,
            target=_target(course, lesson, example),
            request_id=request_id,
        )


def mark_reviewed(owner: AbstractBaseUser, course: str, lesson: str, k: int, *, request_id: str = "") -> None:
    """علامة «راجعتُ أهداف الحصة» ببصمة نصوصها كما يراها المعلم الآن (idempotent: التكرار يحدّث العلامة)."""
    sheet = selectors.teacher_sheet(course, lesson, k, owner).sheet
    PrepReview.objects.update_or_create(
        owner=owner,
        lesson=_lesson(course, lesson),
        k=k,
        defaults={"digest": selectors.sheet_digest(sheet), "reviewed_at": timezone.now()},
    )
    record_audit(
        action="prep.review", actor=owner, target=_target(course, lesson, k=k), request_id=request_id
    )


@transaction.atomic
def decide_suggestion(
    actor: AbstractBaseUser, suggestion_id: int, decision: str, note: str | None = None
) -> ObjectiveSuggestion:
    """قرار المالك في اقتراح معلم: قبول أو رفض نهائي. القبول لا يكتب ملف الوحدة؛ ذلك أمر
    `apply_objective_suggestions` ثم طلب دمج يعتمده المالك."""
    if not actor.has_perm("planning.decide_objective_suggestion"):
        raise PermissionError("قرار الاقتراحات للمالك وحده")
    if decision not in (ObjectiveSuggestion.ACCEPTED, ObjectiveSuggestion.REJECTED):
        raise PlanningError(f"قرار غير معروف: {decision}")
    row = (
        ObjectiveSuggestion.objects.select_for_update().select_related("lesson__course").get(pk=suggestion_id)
    )
    if row.decision != ObjectiveSuggestion.PENDING:
        raise SuggestionDecidedError(f"الاقتراح {row.pk} قُرِّر من قبل: {row.get_decision_display()}")
    row.decision = decision
    row.decided_by = actor
    row.decided_at = timezone.now()
    row.decision_note = clean_note(note)
    row.save(update_fields=["decision", "decided_by", "decided_at", "decision_note", "updated_at"])
    record_audit(
        action="prep.suggestion.decide",
        actor=actor,
        target=_target(row.lesson.course.slug, row.lesson.code, row.example),
        payload={"suggestion": row.pk, "decision": decision, "note": row.decision_note},
    )
    return row


def apply_objective_suggestions(
    course: str, unit: int, *, root: Path = COURSES_DIR, today: date | None = None, write: bool = True
) -> ApplyResult:
    """يكتب الاقتراحات المقبولة لوحدة في `prep/unit-<n>.json` (الشرط والمعيار وحدهما) ويحدّث سطر الاعتماد بتاريخ اليوم.
    يتحقق من الناتج بمخطط `UnitPrep` ومطابقته للفهرس (`unit_problems`) قبل الكتابة، ولا يمس الملف إن لم يتغير شيء
    (idempotent). الكتابة محلية في المستودع، ثم طلب دمج يعتمده المالك؛ `write=False` معاينة بلا كتابة."""
    path = root / course / PREP_DIR / f"unit-{unit}.json"
    if not path.is_file():
        raise PlanningError(f"لا ملف للوحدة {unit} في المقرر {course}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if UnitPrep.model_validate(raw).status != "approved":
        raise PlanningError(f"الوحدة {unit} مسودة: لا اقتراحات تُطبَّق على وحدة غير معتمدة")
    rows = (
        ObjectiveSuggestion.objects.filter(
            decision=ObjectiveSuggestion.ACCEPTED, lesson__course__slug=course, lesson__unit=unit
        )
        .select_related("lesson")
        .order_by("decided_at", "id")
    )
    accepted = [
        AcceptedSuggestion(
            suggestion=row.pk,
            lesson=row.lesson.code,
            example=row.example,
            condition=row.condition,
            criterion=row.criterion,
            base_digest=row.base_digest,
        )
        for row in rows
    ]
    result = apply_accepted(raw, accepted, today or timezone.localdate())
    if not result.changed:
        return result
    try:
        data = UnitPrep.model_validate(result.raw)
    except ValidationError as error:
        raise PlanningError(f"ملف الوحدة بعد التطبيق يخالف المخطط: {error}") from error
    plan = selectors.term_plan(course)
    problems = unit_problems(
        data,
        course_index(course).lessons,
        plan.enrichment_lessons,
        plan.enrichment_examples,
        course_standards(course, root),
    )
    if problems:
        raise PlanningError("ملف الوحدة بعد التطبيق لا يطابق الفهرس: " + "؛ ".join(problems))
    if write:
        path.write_text(json.dumps(result.raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        unit_prep.cache_clear()
        course_standards.cache_clear()
        record_audit(
            action="prep.suggestion.apply",
            target=f"{course}/unit-{unit}",
            payload={"suggestions": [item.suggestion for item in result.applied]},
        )
    return result


# ───── باقة الحصة: لقطة أوراقها وملف طباعتها (المرحلة 2 من docs/lesson_package_plan.md) ─────


@transaction.atomic
def save_lesson_package(owner: AbstractBaseUser, course: str, lesson: str, k: int) -> list[Assignment]:
    """يحفظ أوراق باقة الحصة من تحضير المعلم. idempotent: البصمة نفسها لا تكتب شيئًا (فتبقى اللقطة كما سُلّمت) إلا أن
    يملأ التأليف الحالي نقصها (`fills_gaps`، قرار المالك 2026-12-09) أو يزيل منها فحصًا أو خروجًا يعيد تمرينًا صفيًّا
    (`repeats_classwork`، قراره 2026-12-16)، وتغيّر التحضير يستبدل أوراق الحصة كلها.
    `PrepNotFoundError` لحصة مجهولة."""
    item = selectors.period_item(course, lesson, k, owner)
    digest = prep_digest(item.prep)
    row = Lesson.objects.select_for_update().get(course__slug=course, code=lesson)
    saved = Assignment.objects.filter(owner=owner, lesson=row, period=k)
    existing = list(saved.annotate(size=Count("items")).order_by("order").prefetch_related("items"))
    siblings = [p for p in selectors.owner_preps(course, owner) if p.prep.lesson == lesson]
    package = selectors.period_package(item, siblings)
    same_prep = existing and all(a.prep_digest == digest for a in existing)
    if same_prep and not fills_gaps({a.kind: a.size for a in existing}, package):
        numbers = {a.kind: {i.snapshot.get("number") for i in a.items.all()} - {None} for a in existing}
        if not repeats_classwork(numbers) or repeats_classwork(book_numbers(package)):
            return existing
    saved.delete()
    out = []
    for order, sheet in enumerate(package.sheets, start=1):
        assignment = Assignment.objects.create(
            owner=owner,
            lesson=row,
            period=k,
            kind=sheet.kind,
            order=order,
            prep_digest=digest,
            recipe={
                "title": sheet.title,
                "per_page": sheet.per_page,
                "objectives": [list(pair) for pair in sheet.objectives],
                "example_pages": dict(sheet.example_pages),
            },
        )
        AssignmentItem.objects.bulk_create(
            AssignmentItem(assignment=assignment, order=i, snapshot=entry_snapshot(entry))
            for i, entry in enumerate(sheet.entries, start=1)
        )
        out.append(assignment)
    record_audit(
        action="package.save", actor=owner, target=f"{course}/{lesson}/{k}", payload={"sheets": len(out)}
    )
    return out


def lesson_package_payload(
    owner: AbstractBaseUser, course: str, lesson: str, k: int, date: str = "", section: str = ""
) -> dict:
    """حمولة صفحة الطباعة من لقطات الباقة المحفوظة (تُحفظ أولًا إن غابت أو قدمت): الأوراق ثم مفتاحها."""
    sheets = save_lesson_package(owner, course, lesson, k)
    if not sheets:
        raise PlanningError("لا أوراق في باقة هذه الحصة")
    row = sheets[0].lesson
    return {
        "papers": [],
        "package": {
            "lesson": lesson,
            "lesson_title": row.title,
            "grade": grade_label(row.course.grade, row.course.track),
            "k": k,
            "sheets": [
                {
                    "kind": a.kind,
                    "title": a.recipe["title"],
                    "per_page": a.recipe["per_page"],
                    "objectives": a.recipe["objectives"],
                    "example_pages": a.recipe.get("example_pages", {}),
                    "entries": [i.snapshot for i in a.items.order_by("order")],
                }
                for a in sheets
            ],
        },
        "profile": print_profile(owner),
        "date": date,
        "section": section,
        "show_key": True,
        "bubble": False,
    }
