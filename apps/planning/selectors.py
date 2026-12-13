"""قراءة: ملف الدرس الشخصي من الفهرس المشتق لمقرره وسير الحصة المبني عليه. حتمي، بلا نص دليل ولا توكنز.

كل قراءة تأخذ المقرر: الرمز «2.6» درس مختلف في كل كتاب. الافتراضي `PLAN_COURSE` هو المقرر الذي تملك المنصة خطته
الفصلية اليوم؛ مسارات العروض تمرّر مقرر الطلب صراحة.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta

from django.contrib.auth.models import AbstractBaseUser
from django.db.models import Count, Prefetch, Q, QuerySet
from django.utils import timezone

from apps.assets.models import Asset
from apps.assets.selectors import asset_bytes
from apps.assets.storage import Storage
from apps.core.models import School
from apps.core.selectors import membership_of, school_members
from apps.curriculum.courses import GRADE10_SLUG, grade_label
from apps.curriculum.models import Blueprint, Course, Lesson
from apps.curriculum.selectors import calendar_data, lessons, term_plan_data
from apps.knowledge.domain.course_index import LessonIndex
from apps.knowledge.domain.exercise_pages import page_map
from apps.knowledge.domain.unit_prep import approved_standards, unit_prep
from apps.knowledge.models import BookExerciseLink
from apps.knowledge.selectors import course_index, example_numbers, example_page, lesson_index, lesson_terms
from apps.papers.domain.generators import ERROR_KINDS
from apps.papers.domain.item_bank import Item
from apps.papers.domain.remedial import StudentError, original_fingerprints
from apps.papers.selectors import print_profile, saved_paper
from apps.papers.services import CopyError, copy_digest, copy_paper, lessons_offering_error_spotting
from apps.papers.sheet_code import InvalidSheetCodeError, Recipe, SavedCopy, decode

from .domain.adaptive_prep import (
    ExampleTally,
    PinnedTarget,
    WarmupSuggestion,
    WarmupTarget,
    effective_warmup,
    pin,
    pins_digest,
    suggest_warmup,
)
from .domain.calendar_engine import Closure, Plan, Slot, Term, allocate, parse_terms, sessions
from .domain.check_items import item_stem, option_text, period_items, reserve_exit
from .domain.deck import ExampleClip, content_digest, deck_key_of, school_key
from .domain.feedback import ClassOutcome, Decision, decide
from .domain.guardian_report import Answer
from .domain.lesson_package import LessonPackage, compose_package
from .domain.non_lesson import KINDS as NON_LESSON_KINDS
from .domain.non_lesson import NonLessonPrep, build_non_lesson, check_non_lesson
from .domain.objective_text import digest as text_digest
from .domain.objective_text import shared_digest
from .domain.plan_periods import PlanPeriod
from .domain.plan_periods import plan_periods as derive_plan_periods
from .domain.prep import (
    PeriodPrep,
    build_prep,
    lesson_blooms,
    lesson_examples,
    lesson_quiz_depths,
    recall_for,
    stage_options,
)
from .domain.prep import allocate as allocate_examples
from .domain.prep_checks import CheckResult, check_lesson, check_prep
from .domain.prep_override import LessonOverride, OverrideError, parse_override
from .domain.prep_sheet import PrepSheet, non_lesson_sheet, prep_sheet
from .domain.readiness import Cell, Tally, readiness
from .domain.review_plan import MIDTERM as REVIEW_MIDTERM
from .domain.review_plan import NO_EXAM_DATE, exam_boundary, review_days
from .domain.review_plan import review_plan as build_review_plan
from .domain.semester_plan import (
    TermPlan,
    check_catalog,
    ministry_slots,
    parse_term_plan,
    plan_items,
    term_for_plan,
    term_id,
)
from .domain.strategies import (
    DEFAULT_PERIOD_MINUTES,
    Flow,
    LessonProfile,
    build_flow,
    load_library,
)
from .example_clips import Piece, merge_groups, piece_sizes
from .models import (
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

PLAN_COURSE = GRADE10_SLUG  # المقرر الافتراضي للتخطيط: أول مقرر له خطة فصلية في الجداول


def profile_from_lesson(lesson: LessonIndex) -> LessonProfile:
    """بلوم من أهداف الدرس (غير المصنَّف لا يُحسب) وDOK من صفوف تحليل تمارينه؛ ما لم يُقرأ يبقى فارغًا فلا يُخمَّن."""
    return LessonProfile(
        bloom=lesson_blooms(lesson),
        dok=frozenset(row.dok for row in lesson.analysis),
    )


def _indexed_lesson(code: str, course: str) -> LessonIndex:
    lesson = lesson_index(course, code)
    if lesson is None:
        raise KeyError(f"درس غير موجود في فهرس المقرر {course}: {code}")
    return lesson


def lesson_profile(code: str, course: str = PLAN_COURSE) -> LessonProfile:
    return profile_from_lesson(_indexed_lesson(code, course))


def lesson_flow(
    code: str,
    period_minutes: int = DEFAULT_PERIOD_MINUTES,
    resources: Collection[str] = (),
    course: str = PLAN_COURSE,
) -> Flow:
    return build_flow(period_minutes, lesson_profile(code, course), resources=resources)


def lesson_codes(course: str = PLAN_COURSE) -> list[str]:
    return [lesson.lesson for lesson in course_index(course).lessons]


def outcome_records(owner: AbstractBaseUser, section: str | None = None) -> QuerySet[ClassOutcomeRecord]:
    rows = ClassOutcomeRecord.objects.filter(owner=owner).select_related("lesson")
    return rows.filter(section=section) if section else rows


def outcome_of(record: ClassOutcomeRecord) -> ClassOutcome:
    return ClassOutcome(
        record.lesson.code, record.attempted, record.correct, record.pace, frozenset(record.obstacles)
    )


def decision_of(record: ClassOutcomeRecord) -> Decision:
    """القرار يُشتق دائمًا من السجل بالعتبات الحالية ولا يُخزَّن، فتعديل العتبات يسري على النتائج المحفوظة."""
    return decide(outcome_of(record))


def run_reports(owner: AbstractBaseUser, section: str | None = None) -> QuerySet[LessonRunRecord]:
    rows = LessonRunRecord.objects.filter(owner=owner).select_related("lesson")
    return rows.filter(section=section) if section else rows


# ───── تشخيص الخطأ: نتيجة الطالب لكل بند (قرار المالك 2026-11-25) ─────


class SectionNotOwnedError(PermissionError):
    """الشعبة ليست من شعب المعلم: لا طالب له فيها. الرد واحد سواء وُجدت عند غيره أم لم توجد."""


class ResultsNotFoundError(LookupError):
    """لا درس بهذا الرمز في المقرر."""


def owned_sections(owner: AbstractBaseUser) -> list[str]:
    """شعب المعلم: ما له فيه طلاب."""
    rows = SectionStudent.objects.filter(owner=owner).order_by("section")
    return list(rows.values_list("section", flat=True).distinct())


def owned_roster(owner: AbstractBaseUser, section: str) -> tuple[str, QuerySet[SectionStudent]]:
    """شعبة المعلم وطلابها: `SectionNotOwnedError` لشعبة ليست له (لا طالب له فيها)."""
    section = section.strip()
    roster = SectionStudent.objects.filter(owner=owner, section=section)
    if not section or not roster.exists():
        raise SectionNotOwnedError(f"الشعبة {section} ليست من شعبك")
    return section, roster


def read_sheet_code(owner: AbstractBaseUser, code: str) -> Recipe:
    """وصفة رمز ورقة مطبوعة لمعلمها (M7.1): التوقيع ثم أن الطالب من طلاب المعلم نفسه، فالشعبة شعبته. رمز طالب معلم آخر
    أو صف حُذف يُرفض كالمختلق بـ `InvalidSheetCodeError` نفسها، فلا يكشف الرفض وجود الطالب.

    ونسخة الورقة المحفوظة (M7.1 ب2) تُقرأ ما دامت ورقتها للمعلم نفسه بنوعها، والنسخة التي تُبنى منها الآن (`copy_paper`
    نفسه الذي طبعها) ببصمة الرمز: الورقة المحذوفة أو المعدَّلة بعد الطباعة، أو النموذج ب الذي غيّر المولّد نسخته، تُرفض."""
    return read_sheet(owner, code)[0]


def read_sheet(owner: AbstractBaseUser, code: str) -> tuple[Recipe, dict | None]:
    """الوصفة كـ `read_sheet_code` ومعها النسخة المطبوعة التي طابقت بصمتها (لنسخ الأوراق المحفوظة، وإلا None): مصدر
    واحد لما يتحقق منه الرمز ولما يُصحَّح به (قارئ الكاميرا M7.2 ج)، فلا تُبنى النسخة مرتين."""
    recipe = decode(code)
    if not SectionStudent.objects.filter(pk=recipe.student, owner=owner).exists():
        raise InvalidSheetCodeError
    if not isinstance(recipe, SavedCopy):
        return recipe, None
    row = saved_paper(owner, recipe.paper)
    if row is None or row.kind != recipe.kind:
        raise InvalidSheetCodeError
    try:
        printed = copy_paper(row, recipe.form)
    except CopyError as error:
        raise InvalidSheetCodeError from error
    if copy_digest(printed) != recipe.digest:
        raise InvalidSheetCodeError
    return recipe, printed


def _owned_lesson(
    owner: AbstractBaseUser, course: str, lesson: str, section: str
) -> tuple[str, QuerySet[SectionStudent], Lesson]:
    """شعبة المعلم ودرسها: `SectionNotOwnedError` لشعبة ليست له قبل أي قراءة أخرى، و`ResultsNotFoundError` لدرس مجهول."""
    section, roster = owned_roster(owner, section)
    record = Lesson.objects.filter(course__slug=course, code=lesson).first()
    if record is None:
        raise ResultsNotFoundError(f"الدرس {lesson} غير موجود في المقرر {course}")
    return section, roster, record


def owned_section(owner: AbstractBaseUser, course: str, lesson: str, section: str) -> str:
    """اسم شعبة المعلم بعد التحقق من ملكيتها ووجود الدرس؛ `SectionNotOwnedError` و`ResultsNotFoundError` كاللوحة."""
    return _owned_lesson(owner, course, lesson, section)[0]


def misconception_board(owner: AbstractBaseUser, course: str, lesson: str, section: str) -> dict:
    """لوحة سوء الفهم لشعبة المعلم في درس: لكل نوع خطأ عدد الطلاب المختلفين الذين وقعوا فيه وقائمتهم والأمثلة التي ظهر
    فيها، تنازليًا بالعدد (والتساوي بترتيب `ERROR_KINDS`).

    الطالب الذي كرر النوع نفسه يُعدّ فيه مرة، ومن وقع في نوعين يظهر في كليهما. `correct` من أُدخلت نتائجهم بلا خطأ،
    و`missing` من لا نتيجة لهم في الدرس. ثلاثة استعلامات مجمَّعة مهما بلغ عدد الطلاب. الأخطاء كما في `section_results`."""
    section, roster, record = _owned_lesson(owner, course, lesson, section)
    in_lesson = Q(results__lesson=record)
    totals = roster.aggregate(
        students=Count("pk", distinct=True),
        entered=Count("pk", filter=in_lesson, distinct=True),
        mistaken=Count("pk", filter=in_lesson & Q(results__correct=False), distinct=True),
    )
    wrong = ItemResult.objects.filter(student__in=roster, lesson=record, correct=False)
    counts = dict(
        wrong.order_by().values_list("error_kind").annotate(students=Count("student_id", distinct=True))
    )
    members: dict[str, dict[int, dict]] = {kind: {} for kind in counts}
    rows = (
        wrong.order_by("student__enrollment_no", "example")
        .values_list(
            "error_kind",
            "student_id",
            "student__enrollment_no",
            "student__first_name",
            "student__last_name",
            "example",
        )
        .distinct()
    )
    for kind, student_id, enrollment_no, first_name, last_name, example in rows:
        student = members[kind].setdefault(
            student_id,
            {
                "enrollment_no": enrollment_no,
                "first_name": first_name,
                "last_name": last_name,
                "examples": [],
            },
        )
        student["examples"].append(example)
    order = {kind: index for index, kind in enumerate(ERROR_KINDS)}
    return {
        "course": course,
        "lesson": record.code,
        "section": section,
        "students": totals["students"],
        "entered": totals["entered"],
        "correct": totals["entered"] - totals["mistaken"],
        "missing": totals["students"] - totals["entered"],
        "kinds": [
            {
                "kind": kind,
                "label": ERROR_KINDS.get(kind, kind),
                "count": counts[kind],
                "examples": sorted({e for student in members[kind].values() for e in student["examples"]}),
                "students": list(members[kind].values()),
            }
            for kind in sorted(counts, key=lambda kind: (-counts[kind], order.get(kind, len(order))))
        ],
    }


def course_sections(owner: AbstractBaseUser, course: Course) -> list[str]:
    """شعب المعلم في مقرر (قرار المالك 2026-12-05): ما لها نتيجة بند واحدة على الأقل في دروسه، فلا تظهر في خريطة جدوله
    شعب مقرر آخر (`SectionStudent` بلا مقرر). الشعبة التي لم تُدخل لها نتيجة في المقرر بعد لا تظهر حتى تُدخل."""
    rows = ItemResult.objects.filter(student__owner=owner, lesson__course=course).order_by("student__section")
    return list(rows.values_list("student__section", flat=True).distinct())


def readiness_blueprints() -> list[Blueprint]:
    """جداول المواصفات كلها لصفحة الجاهزية (M4.3) بمقرراتها، مرتبة بالصف ثم ترتيب الجدول: الخريطة للقياس ولو لم تكتمل
    مولّدات دروس الجدول، وجاهزيته للتوليد تُحسب في طبقة المسار."""
    return list(
        Blueprint.objects.select_related("course").order_by(
            "course__grade", "course__slug", "-academic_year", "semester", "assessment", "slug"
        )
    )


def _blueprint(slug: str) -> Blueprint:
    record = Blueprint.objects.filter(slug=slug).select_related("course").first()
    if record is None:
        raise ResultsNotFoundError(f"لا جدول مواصفات بالمعرّف {slug}")
    return record


def _blueprint_cells(record: Blueprint) -> list[Cell]:
    return [
        Cell(i.question_number, i.position, i.lesson.code, i.kind, i.marks, i.level or None)
        for i in record.items.select_related("lesson").order_by("question_number", "position")
    ]


def _blueprint_readiness(
    owner: AbstractBaseUser, record: Blueprint, sections: Sequence[str], cells: Sequence[Cell] | None = None
) -> list:
    """قياس خانات الجدول بترتيبها في `sections` من نتائج المعلم وحده في مقرر الجدول (`domain.readiness`)."""
    cells = _blueprint_cells(record) if cells is None else cells
    rows = (
        ItemResult.objects.filter(student__owner=owner, lesson__course=record.course)
        .filter(lesson__code__in={c.lesson for c in cells}, student__section__in=sections)
        .values("student__section", "lesson__code", "level")
        .annotate(total=Count("id"), correct=Count("id", filter=Q(correct=True)))
        .order_by()
    )
    tallies = [
        Tally(r["student__section"], r["lesson__code"], r["level"], r["correct"], r["total"]) for r in rows
    ]
    return readiness(cells, tallies, sections)


def readiness_map(owner: AbstractBaseUser, blueprint: str) -> dict:
    """خريطة الجاهزية (M4.1): لكل خانة في جدول المواصفات ولكل شعبة من شعب المعلم في مقرر الجدول (`course_sections`) نسبة
    الصحيح من نتائج البنود بدرس الخانة ومستواها (`domain.readiness`)؛ الخانة بلا نتيجة في شعبة `rate: None` («لم تُقَس»)
    لا صفر. `ResultsNotFoundError` لجدول مجهول. لا تتقيد بالجداول المعروضة للتوليد: الخريطة للقياس ولو لم تكتمل مولّدات
    دروس الجدول. أعداد بلا أسماء."""
    record = _blueprint(blueprint)
    sections = course_sections(owner, record.course)
    return {
        "blueprint": record.slug,
        "title": record.title,
        "course": record.course.slug,
        "sections": sections,
        "lesson_titles": dict(record.items.values_list("lesson__code", "lesson__title").distinct()),
        "cells": [
            {
                "question": m.cell.question,
                "position": m.cell.position,
                "lesson": m.cell.lesson,
                "kind": m.cell.kind,
                "marks": m.cell.marks,
                "level": m.cell.level,
                "sections": {section: _reading(r) for section, r in m.sections.items()},
            }
            for m in _blueprint_readiness(owner, record, sections)
        ],
    }


def _reading(r) -> dict:
    """قراءة خانة في شعبة كما تعرضها الخريطة ولوحة المنسّق: النسبة (None «لم تُقَس») والأعداد وفئة الإتقان."""
    return {"rate": r.rate, "correct": r.correct, "total": r.total, "mastery": r.mastery}


class NotCoordinatorError(PermissionError):
    """الحساب ليس منسّق مادة في مدرسته: لا لوحة مقارنة له."""


def coordinator_school(user: AbstractBaseUser) -> School:
    """مدرسة منسّق المادة من عضويته في القاعدة (فيسري السحب فورًا)؛ `NotCoordinatorError` لغيره، ومنه المشرف العام."""
    membership = membership_of(user)
    if membership is None or not membership.is_coordinator:
        raise NotCoordinatorError("لوحة المقارنة لمنسّق المادة وحده")
    return membership.school


def teacher_label(user: AbstractBaseUser) -> str:
    """اسم المعلم المعروض في لوحة المنسّق: الاسم الأول والأخير، وإلا اسم الدخول."""
    return user.get_full_name().strip() or user.get_username()


def coordinator_board(coordinator: AbstractBaseUser, blueprint: str) -> dict:
    """لوحة مقارنة شعب المدرسة (M10.2، قرار المالك 2026-12-06): لكل معلم في مدرسة المنسّق (ومنهم المنسّق) شعبه في مقرر
    الجدول (`course_sections`) صفوفًا (المعلم باسمه المعروض، الشعبة)، فشعبتان بالاسم نفسه لمعلمين صفّان؛ وقراءة كل صف في
    كل خانة من خريطة جاهزية معلمه نفسها (`_blueprint_readiness`). معلم مدرسة أخرى لا يظهر. `NotCoordinatorError` قبل أي
    قراءة أخرى، و`ResultsNotFoundError` لجدول مجهول. أعداد بلا أسماء طلاب ولا أرقام قيد."""
    school = coordinator_school(coordinator)
    record = _blueprint(blueprint)
    cells = _blueprint_cells(record)
    rows: list[dict] = []
    columns: list[list[dict]] = [[] for _ in cells]
    teachers = 0
    for teacher in sorted(school_members(school), key=lambda user: (teacher_label(user), user.pk)):
        sections = course_sections(teacher, record.course)
        if not sections:
            continue
        teachers += 1
        rows += [{"teacher": teacher_label(teacher), "section": section} for section in sections]
        for column, measured in zip(
            columns, _blueprint_readiness(teacher, record, sections, cells), strict=True
        ):
            column += [_reading(measured.sections[section]) for section in sections]
    return {
        "blueprint": record.slug,
        "title": record.title,
        "course": record.course.slug,
        "school": school.name,
        "teachers": teachers,
        "rows": rows,
        "lesson_titles": dict(record.items.values_list("lesson__code", "lesson__title").distinct()),
        "cells": [
            {
                "question": cell.question,
                "position": cell.position,
                "lesson": cell.lesson,
                "kind": cell.kind,
                "marks": cell.marks,
                "level": cell.level,
                "readings": column,
            }
            for cell, column in zip(cells, columns, strict=True)
        ],
    }


def review_plan(
    owner: AbstractBaseUser, blueprint: str, section: str, today: date, periods: int | None = None
) -> dict:
    """خطة مراجعة شعبة المعلم قبل اختبار جدول المواصفات (M4.2، قرار المالك 2026-12-05، `domain.review_plan`): آخر `periods`
    أيام تدريس قبل الاختبار من تقويم فصل الجدول (بلا إغلاق ولا يوم فاقد في الخطة الفصلية)، وما قبل `today` منها يسقط؛
    `periods` افتراضيًا حصص مراجعة نطاق الاختبار في الخطة الفصلية (صفر بلا خطة). دقائقها موزعة على دروس الجدول بوزن درجة
    خاناتها وضعف الشعبة فيها. `SectionNotOwnedError` لشعبة ليست له قبل أي قراءة أخرى، و`ResultsNotFoundError` لجدول مجهول
    أو فصل بلا تقويم. أعداد بلا أسماء."""
    section = section.strip()
    if not section or not SectionStudent.objects.filter(owner=owner, section=section).exists():
        raise SectionNotOwnedError(f"الشعبة {section} ليست من شعبك")
    if periods is not None and periods < 0:
        raise ValueError("عدد حصص المراجعة سالب")
    record = _blueprint(blueprint)
    try:
        term = calendar_terms(record.academic_year)[term_id(record.semester)]
    except KeyError as exc:
        raise ResultsNotFoundError(f"لا تقويم لفصل الجدول {record.slug}") from exc
    try:
        plan = term_plan(record.course.slug)
    except KeyError:
        plan = None
    scope = REVIEW_MIDTERM if record.assessment == REVIEW_MIDTERM else "final"
    if periods is None:
        periods = plan.periods_of(f"review:{scope}") if plan else 0
    teaching = term_for_plan(term, plan) if plan else term
    lost = [Closure(d, d, "other", "يوم فاقد") for d in plan.lost_days] if plan else []
    before = exam_boundary(term, record.assessment)
    days = review_days(teaching, before, periods, today, lost) if before else ()
    readings = [(m.cell, m.sections[section]) for m in _blueprint_readiness(owner, record, [section])]
    built = build_review_plan(readings, days, periods, reason="" if before else NO_EXAM_DATE)
    return {
        "blueprint": record.slug,
        "title": record.title,
        "course": record.course.slug,
        "assessment": record.assessment,
        "section": section,
        "exam_before": before.isoformat() if before else None,
        "days": [d.isoformat() for d in built.days],
        "requested": built.requested,
        "shortfall": built.shortfall,
        "reason": built.reason or None,
        "periods": [
            {
                "date": p.day.isoformat(),
                "blocks": [{"lesson": b.lesson, "minutes": b.minutes} for b in p.blocks],
            }
            for p in built.periods
        ],
        "lessons": [
            {
                "lesson": share.lesson,
                "minutes": share.minutes,
                "weight": float(share.weight),
                "measured": share.measured,
                "cells": [
                    {
                        "question": c.cell.question,
                        "position": c.cell.position,
                        "kind": c.cell.kind,
                        "marks": c.cell.marks,
                        "level": c.cell.level,
                        "rate": c.reading.rate,
                        "weakness": float(c.weakness),
                    }
                    for c in share.cells
                ],
            }
            for share in built.lessons
        ],
    }


def section_results(owner: AbstractBaseUser, course: str, lesson: str, section: str) -> dict:
    """نتائج طلاب شعبة المعلم في بنود درس، وأعداد أخطائها بنوع الخطأ (`ERROR_KINDS`) للتشخيص.

    `SectionNotOwnedError` لشعبة ليست له قبل أي قراءة أخرى، و`ResultsNotFoundError` لدرس مجهول. الطالب بلا نتيجة في
    الدرس يظهر بقائمة فارغة."""
    section, roster, record = _owned_lesson(owner, course, lesson, section)
    students = roster.prefetch_related(
        Prefetch("results", queryset=ItemResult.objects.filter(lesson=record), to_attr="lesson_results")
    )
    rows, kinds, attempted, correct = [], Counter(), 0, 0
    for student in students:
        results = []
        for r in student.lesson_results:
            attempted += 1
            correct += r.correct
            kinds[r.error_kind] += not r.correct
            results.append(
                {
                    "example": r.example,
                    "seed": r.seed,
                    "choice": r.choice,
                    "correct": r.correct,
                    "error_kind": r.error_kind or None,
                    "misconception": ERROR_KINDS.get(r.error_kind),
                }
            )
        rows.append(
            {
                "enrollment_no": student.enrollment_no,
                "first_name": student.first_name,
                "last_name": student.last_name,
                "results": results,
            }
        )
    return {
        "course": course,
        "lesson": record.code,
        "section": section,
        "attempted": attempted,
        "correct": correct,
        "kinds": [
            {"kind": kind, "label": label, "count": kinds[kind]}
            for kind, label in ERROR_KINDS.items()
            if kinds[kind]
        ],
        "students": rows,
    }


class StudentNotFoundError(LookupError):
    """لا طالب بهذا رقم القيد في شعبة المعلم."""


def student_errors(
    owner: AbstractBaseUser, course: str, section: str, enrollment_no: str, lesson: str | None = None
) -> list[dict]:
    """أخطاء طالب في بنود مقرر (أو درس منه) للورقة العلاجية: الدرس والمثال ونوع الخطأ وبذرة البند، بلا اسم ولا رقم قيد.

    `SectionNotOwnedError` لشعبة ليست للمعلم قبل أي قراءة أخرى، و`StudentNotFoundError` لرقم قيد ليس فيها. الطالب بلا
    أخطاء قائمة فارغة."""
    section, roster = owned_roster(owner, section)
    student = roster.filter(enrollment_no=enrollment_no.strip()).first()
    if student is None:
        raise StudentNotFoundError(f"لا طالب بهذا رقم القيد في الشعبة {section}")
    rows = ItemResult.objects.filter(student=student, correct=False, lesson__course__slug=course)
    if lesson is not None:
        rows = rows.filter(lesson__code=lesson)
    return [
        {"lesson": code, "example": example, "error_kind": kind, "seed": seed, "variant": variant}
        for code, example, kind, seed, variant in rows.order_by(
            "lesson__code", "example", "seed"
        ).values_list("lesson__code", "example", "error_kind", "seed", "variant")
    ]


def class_errors(owner: AbstractBaseUser, course: str, lesson: str, section: str) -> list[dict]:
    """أخطاء كل طالب أخطأ في بنود درس من شعبة المعلم، بترتيب رقم القيد واستعلام واحد للأخطاء: هويته (رقم القيد والاسم
    ورقم صفه الداخلي لرمز ورقته) وأخطاؤه بشكل `student_errors`. للحزمة العلاجية وحدها؛ `SectionNotOwnedError`
    و`ResultsNotFoundError` كاللوحة."""
    _, roster, record = _owned_lesson(owner, course, lesson, section)
    rows = (
        ItemResult.objects.filter(student__in=roster, lesson=record, correct=False)
        .order_by("student__enrollment_no", "example", "seed")
        .values_list(
            "student_id",
            "student__enrollment_no",
            "student__first_name",
            "student__last_name",
            "example",
            "error_kind",
            "seed",
            "variant",
        )
    )
    students: dict[str, dict] = {}
    for pk, number, first, last, example, kind, seed, variant in rows:
        student = students.setdefault(
            number,
            {"student": pk, "enrollment_no": number, "first_name": first, "last_name": last, "errors": []},
        )
        student["errors"].append(
            {"lesson": record.code, "example": example, "error_kind": kind, "seed": seed, "variant": variant}
        )
    return list(students.values())


# ───── موافقة ولي الأمر (M9.1، قرار المالك 2026-12-05) ─────


class ConsentRequiredError(PermissionError):
    """لا موافقة سارية لولي أمر الطالب في العام: لا تقرير يُبنى له."""


def ensure_consent(student: SectionStudent, academic_year: str) -> GuardianConsent:
    """الحارس الواحد قبل أي تقرير لولي الأمر (M9.2): الموافقة السارية للطالب في العام، و`ConsentRequiredError` لطالب بلا
    موافقة أو بموافقة مسحوبة أو بموافقة عام آخر. الصلاحية هنا لا في الحذف: سنة بلا تقويم لا تنتهي في
    `purge_ended_results`، لكن موافقتها لا تصحّ لعام بعدها."""
    consent = GuardianConsent.objects.filter(
        student=student, academic_year=academic_year, withdrawn_on__isnull=True
    ).first()
    if consent is None:
        raise ConsentRequiredError(f"لا موافقة سارية لولي أمر الطالب في العام {academic_year}")
    return consent


def consented_students(owner: AbstractBaseUser, section: str, academic_year: str) -> QuerySet[SectionStudent]:
    """طلاب شعبة المعلم ذوو الموافقة السارية في العام، بترتيب رقم القيد: مصدر دفعة التقارير (M9.2)."""
    return SectionStudent.objects.filter(
        owner=owner,
        section=section.strip(),
        consents__academic_year=academic_year,
        consents__withdrawn_on__isnull=True,
    ).order_by("enrollment_no")


def roster_students(
    owner: AbstractBaseUser, section: str, enrollment_nos: Iterable[str]
) -> tuple[str, list[SectionStudent]]:
    """طلاب من شعبة المعلم بأرقام قيدهم: `SectionNotOwnedError` لشعبة ليست له قبل أي قراءة أخرى، و`StudentNotFoundError`
    لرقم قيد ليس فيها (الرسالة بلا رقم القيد)."""
    section, roster = owned_roster(owner, section)
    wanted = {number.strip() for number in enrollment_nos}
    students = list(roster.filter(enrollment_no__in=wanted))
    if not wanted or len(students) != len(wanted):
        raise StudentNotFoundError(f"رقم قيد ليس في الشعبة {section}")
    return section, students


def consent_year(course: str) -> str:
    """العام الدراسي لموافقة من مقرر المسار (`Course.academic_year`، الحقل الذي يحذف به `purge_ended_results`) لا من
    تاريخ اليوم؛ `ResultsNotFoundError` لمقرر مجهول."""
    year = (
        Course.objects.filter(slug=course).values_list("academic_year", flat=True).first() if course else None
    )
    if year is None:
        raise ResultsNotFoundError(f"المقرر غير موجود: {course}")
    return year


def year_courses(academic_year: str) -> list[str]:
    """مقررات العام الدراسي: نطاق ما يُحذف بسحب موافقة تصحّ للعام كله."""
    return list(Course.objects.filter(academic_year=academic_year).values_list("slug", flat=True))


@dataclass(frozen=True)
class WeekStudent:
    """طالب له موافقة سارية ونتائج في أسبوع التقرير: هويته وصفوف نتائجه."""

    student: SectionStudent
    answers: tuple[Answer, ...]


@dataclass(frozen=True)
class WeekResults:
    section: str
    academic_year: str
    consented: int  # طلاب الشعبة ذوو الموافقة السارية في العام
    students: tuple[WeekStudent, ...]  # من له منهم نتائج في الأسبوع، بترتيب رقم القيد
    titles: dict[str, str]  # عناوين دروس الأسبوع
    signature: list  # ما يتغير به التقرير: الموافقون وصفوف أسبوعهم بتاريخ تعديلها، بلا اسم


def week_results(owner: AbstractBaseUser, course: str, section: str, sunday: date) -> WeekResults:
    """نتائج أسبوع التقرير لطلاب شعبة المعلم ذوي الموافقة السارية في عام المقرر (M9.2): صفوف أُدخلت أول مرة بين الأحد
    00:00 والأحد التالي بتوقيت الخادم في دروس المقرر. `SectionNotOwnedError` لشعبة ليست له قبل أي قراءة أخرى،
    و`ResultsNotFoundError` لمقرر مجهول. الطالب بلا موافقة لا يُقرأ له صف."""
    section, _ = owned_roster(owner, section)
    year = consent_year(course)
    consented = list(consented_students(owner, section, year))
    start = timezone.make_aware(datetime.combine(sunday, time.min))
    rows = (
        ItemResult.objects.filter(
            student__in=consented,
            lesson__course__slug=course,
            created_at__gte=start,
            created_at__lt=start + timedelta(days=7),
        )
        .order_by("student__enrollment_no", "lesson__code", "example", "seed")
        .values_list(
            "student_id",
            "id",
            "updated_at",
            "lesson__code",
            "lesson__title",
            "example",
            "seed",
            "variant",
            "correct",
            "error_kind",
        )
    )
    answers: dict[int, list[Answer]] = {}
    titles: dict[str, str] = {}
    stamped: list = []
    for student_id, row_id, updated, code, title, example, seed, variant, correct, kind in rows:
        answers.setdefault(student_id, []).append(Answer(code, example, seed, variant, correct, kind))
        titles[code] = title
        stamped.append([student_id, row_id, updated.isoformat()])
    students = tuple(WeekStudent(s, tuple(answers[s.pk])) for s in consented if s.pk in answers)
    return WeekResults(
        section=section,
        academic_year=year,
        consented=len(consented),
        students=students,
        titles=titles,
        signature=[sunday.isoformat(), [s.pk for s in consented], stamped],
    )


def section_consents(owner: AbstractBaseUser, course: str, section: str) -> dict:
    """طلاب شعبة المعلم وحالة موافقة أولياء أمورهم في عام المقرر: `active` بتاريخ وصولها، و`withdrawn` بتاريخ سحبها،
    و`none`. `SectionNotOwnedError` لشعبة ليست له قبل أي قراءة أخرى، و`ResultsNotFoundError` لمقرر مجهول."""
    section, roster = owned_roster(owner, section)
    year = consent_year(course)
    students = roster.prefetch_related(
        Prefetch(
            "consents", queryset=GuardianConsent.objects.filter(academic_year=year), to_attr="year_consents"
        )
    )
    rows, consented = [], 0
    for student in students:
        consent = student.year_consents[0] if student.year_consents else None
        status = "none" if consent is None else "withdrawn" if consent.withdrawn_on else "active"
        consented += status == "active"
        rows.append(
            {
                "enrollment_no": student.enrollment_no,
                "first_name": student.first_name,
                "last_name": student.last_name,
                "status": status,
                "received_on": consent.received_on if consent else None,
                "withdrawn_on": consent.withdrawn_on if consent else None,
            }
        )
    return {
        "course": course,
        "academic_year": year,
        "section": section,
        "consented": consented,
        "students": rows,
    }


def adaptive_warmup(
    owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str
) -> WarmupSuggestion:
    """اقتراح سؤالي تهيئة الحصة `k` من درس لشعبة المعلم من أكثر أمثلتها خطأً (M5.1، `domain/adaptive_prep.py`).

    نافذة القرار (قرار المالك 2026-12-05): نتائج الشعبة في أمثلة الحصص التي قبل `k` من الدرس بتوزيع المعلم، ولأول حصة في
    الدرس نتائج الدرس السابق كلها؛ أول درس في الخطة بلا نافذة. أعداد لكل مثال وبصمات ما رآه الطلاب، باستعلام واحد للنتائج
    بلا أسماء ولا أرقام قيد. `SectionNotOwnedError` لشعبة ليست للمعلم قبل أي قراءة أخرى، و`ResultsNotFoundError` لدرس
    مجهول، و`PrepNotFoundError` لمقرر بلا خطة فصلية أو حصة ليست في خطته."""
    section, roster, record = _owned_lesson(owner, course, lesson, section)
    _plan_course(course)
    preps = [p.prep for p in owner_preps(course, owner) if p.prep.lesson == lesson]
    prep = next((p for p in preps if p.k == k), None)
    if prep is None:
        raise PrepNotFoundError(f"لا حصة {k} للدرس {lesson} في خطة {course}")
    window, rows = lesson, ItemResult.objects.none()
    if k > 1:
        taught = {e.n for p in preps if p.k < k for e in p.examples}
        rows = ItemResult.objects.filter(student__in=roster, lesson=record, example__in=taught)
    elif prep.earlier_lessons:
        window = prep.earlier_lessons[-1]
        rows = ItemResult.objects.filter(student__in=roster, lesson__course__slug=course, lesson__code=window)
    correct: Counter[int] = Counter()
    total: Counter[int] = Counter()
    kinds: dict[int, Counter[str]] = {}
    items: set[tuple[int, int, str | None]] = set()
    for example, right, kind, seed, variant in rows.order_by().values_list(
        "example", "correct", "error_kind", "seed", "variant"
    ):
        total[example] += 1
        correct[example] += right
        if not right:
            kinds.setdefault(example, Counter())[kind] += 1
        items.add((example, seed, variant))
    tallies = [ExampleTally(window, n, correct[n], total[n], dict(kinds.get(n, {}))) for n in sorted(total)]
    # بصمات البنود التي رآها طلاب الشعبة: البند المقترح يخالفها (الصيغة المحذوفة لا بصمة لها)
    seen = original_fingerprints(
        course, (StudentError(window, n, "", seed, variant) for n, seed, variant in sorted(items, key=str))
    )
    return suggest_warmup(prep, tallies, section=section, seen=seen)


# ───── اعتماد التهيئة المتكيّفة (M5.2، قرار المالك 2026-12-05) ─────


def _decision_row(owner: AbstractBaseUser, section: str, record: Lesson, k: int) -> WarmupDecision | None:
    return WarmupDecision.objects.filter(owner=owner, section=section, lesson=record, k=k).first()


def decision_pins(row: WarmupDecision | None) -> tuple[PinnedTarget, ...]:
    """لقطة الأهداف المعتمدة؛ فارغة بلا قرار أو برفض."""
    if row is None or row.status != WarmupDecision.Status.APPROVED:
        return ()
    return tuple(PinnedTarget(**target) for target in row.targets)


def warmup_decision(
    owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str
) -> tuple[str, Lesson, WarmupDecision | None]:
    """شعبة المعلم ودرسها وقراره في تهيئة الحصة `k` لها (None بلا قرار). `SectionNotOwnedError` لشعبة ليست له قبل أي
    قراءة أخرى، و`ResultsNotFoundError` لدرس مجهول."""
    section, _, record = _owned_lesson(owner, course, lesson, section)
    return section, record, _decision_row(owner, section, record, k)


def warmup_pins(
    owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str
) -> tuple[PinnedTarget, ...]:
    """أهداف التهيئة المعتمدة لشعبة المعلم في الحصة `k`: منها عرضها وورقة تحضيرها، وفارغة بلا قرار أو برفض."""
    return decision_pins(warmup_decision(owner, course, lesson, k, section)[2])


def section_pins(
    owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str
) -> tuple[PinnedTarget, ...]:
    """أهداف تهيئة الشعبة المعتمدة لباقة الحصة (M5.2): `SectionNotOwnedError` لشعبة ليست للمعلم قبل أي قراءة أخرى، وفارغة
    بلا قرار معتمد أو لحصة غير الدرس (لا درس برمزها) فتبقى الباقة كما هي، لا 404 كـ `warmup_pins`."""
    section, _ = owned_roster(owner, section)
    record = Lesson.objects.filter(course__slug=course, code=lesson).first()
    return decision_pins(_decision_row(owner, section, record, k)) if record is not None else ()


def _warmup_target(course: str, target: WarmupTarget | PinnedTarget, item: Item) -> dict:
    """هدف تهيئة للعرض على المعلم: مثاله وصفحته وأعداد سببه (بلا أسماء)، وبنده كما يظهر على الشريحة."""
    return {
        "position": target.position,
        "lesson": target.lesson,
        "example": target.example,
        "page": example_page(course, target.lesson, target.example),
        "kind": target.kind,
        "misconception": ERROR_KINDS.get(target.kind) if target.kind else None,
        "correct": target.correct,
        "total": target.total,
        "stem": item_stem(item),
        "options": [option_text(option.text) for option in item.options],
        "graph": item.graph,
        "option_graphs": list(item.option_graphs),
    }


def warmup_state(owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str) -> dict:
    """حال تهيئة الحصة `k` لشعبة المعلم: قراره (None أو approved أو rejected)، والاقتراح الحالي حين لا قرار وحده
    (`adaptive_warmup`)، وأهدافه بأعدادها وبنودها كما تُعرض. بنود المعتمد من `effective_warmup` نفسه الذي يبني العرض
    وWord، والمرفوض بلا اقتراح ولا أهداف ولو جاءت نتائج جديدة. و`digest` بصمة الأهداف المعروضة (`pins_digest`، أساس لاحقة
    مفتاح العرض): يرسلها الاعتماد فيُرفض إن تغيّر الاقتراح بعد عرضه. أعداد بلا أسماء؛ الأخطاء كـ `adaptive_warmup`."""
    section, _, row = warmup_decision(owner, course, lesson, k, section)
    reason, pins = None, ()
    if row is None:
        suggestion = adaptive_warmup(owner, course, lesson, k, section)
        shown = [(t, suggestion.warmup[t.position]) for t in suggestion.targets]
        reason, pins = suggestion.reason, pin(suggestion)
    elif row.status == WarmupDecision.Status.REJECTED:
        shown = []
    else:
        pins = decision_pins(row)
        warmup = effective_warmup(period_item(course, lesson, k, owner).prep, pins)
        shown = [(p, warmup[p.position]) for p in pins if p.position < len(warmup)]
    return {
        "course": course,
        "lesson": lesson,
        "k": k,
        "section": section,
        "decision": None if row is None else row.status,
        "decided_at": None if row is None else row.decided_at,
        "suggested": row is None and bool(shown),
        "reason": reason,
        "digest": pins_digest(pins),
        "targets": [_warmup_target(course, target, item) for target, item in shown],
    }


def _course_plan(course: str) -> tuple[Course, TermPlan]:
    row, raw = term_plan_data(course)
    plan = parse_term_plan(raw, row.semester)
    check_catalog(plan, list(lessons(row).values_list("code", flat=True)), example_numbers(course))
    return row, plan


def term_plan(course: str = PLAN_COURSE) -> TermPlan:
    """خطة الوزارة الفصلية للمقرر من جداولها، بعد مطابقة دروسها على جدول دروسه وأمثلتها الإثرائية على أمثلته المحمَّلة (فهرس مشتق أو معرفة بصياغتنا). `KeyError` بلا خطة."""
    return _course_plan(course)[1]


def plan_periods(course: str = PLAN_COURSE) -> tuple[PlanPeriod, ...]:
    """حصص الخطة الفصلية للمقرر مرقّمة: `k` من `n` لكل بند عبر الأسابيع، ورقمها في الفصل وأسبوعها. `KeyError` بلا خطة."""
    return derive_plan_periods(course, term_plan(course))


def calendar_terms(year: str) -> dict[str, Term]:
    """فصول تقويم السنة الأكاديمية من جداوله بمعرّفاتها «t1» و«t2»."""
    return parse_terms(calendar_data(year))


def term1_schedule(
    slots: Collection[Slot] | None = None, course: str = PLAN_COURSE
) -> tuple[TermPlan, list, Plan]:
    """توزيع بنود الوزارة على حصص شعبة (الافتراضي خمس حصص أسبوعيًا): الخطة والبنود وما وضعه المحرك."""
    row, plan = _course_plan(course)
    term = term_for_plan(calendar_terms(row.academic_year)[plan.term_id], plan)
    lost = [Closure(d, d, "other", "يوم فاقد") for d in plan.lost_days]
    free = sessions(term, slots or ministry_slots(), lost)
    items = plan_items(plan)
    return plan, items, allocate(items, free)


# ───── عروض الحصص من تحضيرها ومقاطع الأصول المنشورة (المرحلة 4) ─────
PPTX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def deck_assets(course_slug: str, lesson_code: str, numbers: Collection[int]) -> list[Asset]:
    """مقاطع أمثلة الحصة المنشورة (أرقامها `numbers`) ومقاطع «حاول أن تحل» لها إن نُشرت، بترتيب النوع فالمثال فتتمته."""
    return list(
        Asset.objects.filter(
            course__slug=course_slug,
            lesson__code=lesson_code,
            kind__in=(Asset.Kind.EXAMPLE, Asset.Kind.PRACTICE),
            number__in=numbers,
        ).order_by("kind", "number", "part")
    )


def deck_key(prep: PeriodPrep, assets: Sequence[Asset]) -> str:
    """مفتاح عرض الحصة من فهرس الأصول وحده (تجزئة كل مقطع مخزَّنة معه) فلا تُقرأ الصور لمعرفة الحالة."""

    def digests(kind: str):
        return (
            (a.number, a.part + 1, content_digest(a.sha256, a.cuts, a.cut_rule))
            for a in assets
            if a.kind == kind
        )

    return deck_key_of(prep, digests(Asset.Kind.EXAMPLE), digests(Asset.Kind.PRACTICE))


def deck_school(owner: AbstractBaseUser | None) -> str:
    """اسم المدرسة على غلاف عرض المعلم من ملف طباعته؛ البناء المسبق للمقرر (بلا معلم) بلا اسم."""
    return "" if owner is None else print_profile(owner)["school"].strip()


def clips_of(assets: Sequence[Asset], storage: Storage | None = None) -> tuple[ExampleClip, ...]:
    """مقاطع المخزن كمدخلات عرض: الأصل part=0 يصير جزءًا 1 وتتمته 2 فما فوق."""
    return tuple(
        ExampleClip(
            n=a.number,
            png=asset_bytes(a, storage),
            width_px=a.width,
            height_px=a.height,
            part=a.part + 1,
            kind=a.kind,
            cuts=tuple(a.cuts or ()),
            rule=a.cut_rule,
        )
        for a in assets
    )


@dataclass(frozen=True)
class PreparedPeriod:
    """تحضير حصة من حصص الخطة مع نتائج معاييرها (معايير الحصة ثم معايير درسها)."""

    period: PlanPeriod
    prep: PeriodPrep
    checks: tuple[CheckResult, ...]
    allocation: tuple[tuple[int, ...], ...] = ()  # أمثلة كل حصة من حصص الدرس كما بُني التحضير
    default_allocation: tuple[tuple[int, ...], ...] = ()  # توزيع `allocate` المشتق
    override: str = "none"  # none | active | invalid (تعديل محفوظ لم يعد يطابق الدرس فأُهمل)
    example_pages: Mapping[int, int] = field(default_factory=dict)  # أمثلة الدرس المعروفة صفحاتها
    exercise_pages: Mapping[int, int] = field(default_factory=dict)  # تمارين الدرس كلها، ومنها المحذوفة


def _example_clips(course: str) -> dict[str, dict[int, list[list[Piece]]]] | None:
    """لكل مثال مقاطعه (الأصل فتتماته بترتيبها)، ولكل مقطع أجزاؤه بعد قصّه بقاعدته، من فهرس الأصول؛ None إن لم يُنشر للمقرر أصل بعد (فالمقطع معلَّق لا مفقود)."""
    rows = Asset.objects.filter(course__slug=course, kind=Asset.Kind.EXAMPLE).order_by("part")
    if not rows.exists():
        return None
    clips: dict[str, dict[int, list[list[Piece]]]] = {}
    fields = ("lesson__code", "number", "width", "height", "cuts", "cut_rule")
    for code, number, width, height, cuts, rule in rows.values_list(*fields):
        clips.setdefault(code, {}).setdefault(number, []).append(piece_sizes(width, height, cuts, rule))
    return clips


def lesson_preps(
    course: str = PLAN_COURSE, overrides: Mapping[str, object] | None = None, *, strict: bool = False
) -> tuple[PreparedPeriod, ...]:
    """تحضير كل حصة دروس في الخطة الفصلية بترتيبها، مشتقًّا من الفهرس والخطة والمكتبة، مع معاييره T1 إلى T13.

    `overrides` تعديل معلم واحد لكل درس (رمزه → الشكل المحفوظ، `domain/prep_override.py`) يدخل الاشتقاق نفسه. المحفوظ الذي لم
    يعد يطابق الدرس (تغيّر الفهرس أو المكتبة) يُهمل وتُعلَّم حصصه `invalid`؛ و`strict` يرفعه `OverrideError` (للحفظ)."""
    from apps.papers.domain.generators import SKILL_EXAMPLES

    plan = term_plan(course)
    periods = [p for p in plan_periods(course) if p.kind == "lesson"]
    index = {lesson.lesson: lesson for lesson in course_index(course).lessons}
    library = load_library()
    by_slug = {s.slug: s for s in library}
    clips = _example_clips(course)
    terms = lesson_terms(course)
    generators: dict[str, set[int]] = {}
    for (c, code, _), number in SKILL_EXAMPLES.items():
        if c == course:
            generators.setdefault(code, set()).add(number)
    error_spotting = bool(lessons_offering_error_spotting(course))

    order = plan.lessons()
    titles = dict(Lesson.objects.filter(course__slug=course).values_list("code", "title"))
    out: list[PreparedPeriod] = []
    for position, code in enumerate(order):
        lesson = index[code]
        rows = [p for p in periods if p.lesson == code]
        enrichment = plan.enrichment_examples.get(code, ())
        sizes = None if clips is None else clips.get(code, {})
        examples = lesson_examples(
            lesson,
            course,
            enrichment=enrichment,
            generators=generators.get(code, ()),
            clips=None if sizes is None else {n: len(parts) for n, parts in sizes.items()},
            slides=None
            if sizes is None
            else {n: len(merge_groups([s for part in parts for s in part])) for n, parts in sizes.items()},
        )
        default_groups = allocate_examples([(e.n, e.weight) for e in examples], len(rows))
        edit, state = LessonOverride(), "none"
        if overrides and code in overrides:
            try:
                edit = parse_override(
                    overrides[code], examples=[e.n for e in examples], n=len(rows), library=library
                )
                state = "active"
            except OverrideError:
                if strict:
                    raise
                state = "invalid"
        groups = edit.groups(default_groups)
        unit = unit_prep(course, lesson.unit)
        previous_lesson = order[position - 1] if position else None
        built = []
        for i, period in enumerate(rows):
            after_break = i > 0 and (
                rows[i - 1].week != period.week or rows[i - 1].number != period.number - 1
            )
            prep = build_prep(
                course=course,
                lesson=lesson,
                examples=examples,
                groups=groups,
                k=period.k,
                recall=recall_for(period.k, previous_lesson, after_break),
                library=library,
                unit_status=None if unit is None else unit.status,
                authored=None if unit is None else unit.objectives(code),
                audience=None if unit is None else unit.audience,
                teacher=edit.edit_for(period.k, default_groups),
                error_spotting=error_spotting,
            )
            prep = reserve_exit(prep)
            prep = replace(prep, lesson_title=titles.get(code, ""), terms=terms.get(code, ()))
            if position:
                prep = replace(prep, earlier_lessons=tuple(order[:position]))
            checks = check_prep(
                prep,
                by_slug,
                previous_lesson=previous_lesson,
                after_break=after_break,
                quiz_depths=lesson_quiz_depths(lesson, examples),
            )
            built.append((period, prep, checks))
        lesson_checks = check_lesson(
            [p for _, p, _ in built], [e.n for e in examples], lesson.standards, enrichment
        )
        out += [
            PreparedPeriod(
                period,
                prep,
                checks + lesson_checks,
                groups,
                tuple(map(tuple, default_groups)),
                state,
                {e.n: e.page for e in examples if e.page},
                page_map(lesson.exercise_pages),
            )
            for period, prep, checks in built
        ]
    return tuple(out)


class PrepNotFoundError(LookupError):
    """لا مقرر ولا حصة دروس بهذا الرمز في خطته الفصلية."""


def _plan_course(course: str) -> Course:
    found = Course.objects.filter(slug=course, term_plan__isnull=False).first()
    if found is None:
        raise PrepNotFoundError(f"لا خطة فصلية للمقرر {course}")
    try:
        course_index(course)  # التحضير يُشتق من فهرس المقرر نفسه، ولا يستعير فهرس مقرر آخر
    except KeyError as error:
        raise PrepNotFoundError(f"لا فهرس للمقرر {course}") from error
    return found


def prep_overrides(course: str, owner: AbstractBaseUser | None) -> dict[str, object]:
    """تعديلات المعلم المحفوظة لدروس المقرر: رمز الدرس → الشكل المحفوظ. بلا معلم: لا تعديل (التحضير المشترك)."""
    if owner is None:
        return {}
    rows = PeriodPrepOverride.objects.filter(owner=owner, lesson__course__slug=course)
    return dict(rows.values_list("lesson__code", "data"))


def owner_preps(course: str, owner: AbstractBaseUser | None) -> tuple[PreparedPeriod, ...]:
    """حصص الدروس بتحضير المعلم: المشترك وعليه تعديله إن وُجد."""
    return lesson_preps(course, prep_overrides(course, owner))


def _period_rows(course: str, owner: AbstractBaseUser | None = None) -> list[tuple[PreparedPeriod, dict]]:
    found = _plan_course(course)
    titles = dict(lessons(found).values_list("code", "title"))
    out = []
    for item in owner_preps(course, owner):
        statuses = {c.status for c in item.checks if c.blocking}
        row = {
            "lesson": item.prep.lesson,
            "title": titles.get(item.prep.lesson, ""),
            "unit": item.prep.unit,
            "k": item.prep.k,
            "n": item.prep.n,
            "week": item.period.week,
            "status": "fail" if "fail" in statuses else "pending" if "pending" in statuses else "pass",
            "customized": item.override == "active",
            "kind": "lesson",
        }
        out.append((item, row))
    return out


def _status(checks: Sequence[CheckResult]) -> str:
    statuses = {c.status for c in checks if c.blocking}
    return "fail" if "fail" in statuses else "pending" if "pending" in statuses else "pass"


@dataclass(frozen=True)
class NonLessonPeriod:
    """حصة غير درس من الخطة بتحضيرها ومعاييرها N1 إلى N3."""

    period: PlanPeriod
    prep: NonLessonPrep
    checks: tuple[CheckResult, ...]


def _exam_blueprints(found: Course) -> dict[str, tuple[str, str, tuple[str, ...]]]:
    """جدول مواصفات جاهز لكل نوع اختبار في سنة المقرر وفصله (للفصل كاملًا): النوع → (المعرّف، العنوان، دروسه)."""
    from apps.papers.services import ready_blueprints

    out: dict[str, tuple[str, str, tuple[str, ...]]] = {}
    for row in ready_blueprints():
        if (
            row.course_id == found.pk
            and row.academic_year == found.academic_year
            and row.semester == found.semester
            and row.scope == "full"
        ):
            codes = tuple(dict.fromkeys(item.lesson.code for item in row.items.all()))
            out.setdefault(row.assessment, (row.slug, row.title, codes))
    return out


def non_lesson_preps(course: str = PLAN_COURSE) -> tuple[NonLessonPeriod, ...]:
    """تحضير كل حصة غير درس في الخطة بترتيبها (`domain/non_lesson.py`): مشترك للمقرر، بلا تعديل معلم."""
    found = _plan_course(course)
    periods = plan_periods(course)
    unit_of = {lesson.lesson: lesson.unit for lesson in course_index(course).lessons}
    blueprints = _exam_blueprints(found)
    out = []
    for period in periods:
        if period.kind not in NON_LESSON_KINDS:
            continue
        prep = build_non_lesson(course, period, periods, unit_of=unit_of, blueprints=blueprints)
        out.append(NonLessonPeriod(period, prep, check_non_lesson(prep)))
    return tuple(out)


def prep_periods(course: str, owner: AbstractBaseUser | None = None) -> list[dict]:
    """حصص الخطة كلها بترتيبها مع حالة معاييرها: حصص الدروس بتحضير المعلم، وحصص غير الدروس بتحضيرها المشترك."""
    rows = [(item.period.number, row) for item, row in _period_rows(course, owner)]
    for item in non_lesson_preps(course):
        rows.append(
            (
                item.period.number,
                {
                    "lesson": item.prep.slug,
                    "title": item.prep.title,
                    "unit": item.prep.unit,
                    "k": item.prep.k,
                    "n": item.prep.n,
                    "week": item.period.week,
                    "status": _status(item.checks),
                    "customized": False,
                    "kind": item.prep.kind,
                },
            )
        )
    return [row for _, row in sorted(rows, key=lambda pair: pair[0])]


def deck_periods(course: str, owner: AbstractBaseUser | None = None) -> list[dict]:
    """حصص الدروس بترتيب الخطة لصفحة العروض بتحضير المعلم: حالة معاييرها وعدد أمثلتها، و`clips` صادقة حين نُشر مقطع لكل
    مثال فيها، و`stale` صادقة حين يخالف آخر عرض طلبه المعلم للحصة مفتاحَ تحضيره الحالي (عدّل تحضيره بعده)."""
    by_lesson: dict[str, list[Asset]] = {}
    rows = Asset.objects.filter(
        course__slug=course, kind__in=(Asset.Kind.EXAMPLE, Asset.Kind.PRACTICE)
    ).order_by("kind", "number", "part")
    for asset in rows.select_related("lesson"):
        by_lesson.setdefault(asset.lesson.code, []).append(asset)
    built: dict[tuple[str, int], str] = {}
    if owner is not None:
        builds = DeckBuild.objects.filter(owner=owner, lesson__course__slug=course, section="")
        built = {(code, k): key for code, k, key in builds.values_list("lesson__code", "k", "key")}
    out = []
    school = deck_school(owner)
    for item, row in _period_rows(course, owner):
        numbers = {e.n for e in item.prep.examples}
        assets = [a for a in by_lesson.get(item.prep.lesson, []) if a.number in numbers]
        last = built.get((item.prep.lesson, item.prep.k))
        out.append(
            {
                **row,
                "examples": len(numbers),
                "clips": numbers <= {a.number for a in assets if a.kind == Asset.Kind.EXAMPLE},
                "stale": last is not None and last != school_key(deck_key(item.prep, assets), school),
            }
        )
    return out


def period_item(
    course: str,
    lesson: str,
    k: int,
    owner: AbstractBaseUser | None = None,
    *,
    preps: Sequence[PreparedPeriod] | None = None,
) -> PreparedPeriod:
    """حصة واحدة (الدرس ورقمها فيه) بتحضيرها ومعاييره: المشترك، أو تحضير المعلم بتعديله إن أُعطي. `preps`: حصص
    المعلم نفسه (`owner_preps`) إن بُنيت في الطلب فلا تُبنى الخطة ثانية."""
    _plan_course(course)
    preps = owner_preps(course, owner) if preps is None else preps
    item = next((p for p in preps if p.prep.lesson == lesson and p.prep.k == k), None)
    if item is None:
        raise PrepNotFoundError(f"لا حصة {k} للدرس {lesson} في خطة {course}")
    return item


def entry_items(owner: AbstractBaseUser, course: str, lesson: str) -> dict:
    """بنود بطاقات الخروج لدرس كما عُرضت على طلاب المعلم: لكل حصة بندها بمثاله وبذرته من `period_items` نفسه الذي يبني
    العرض والتحضير (بتعديل المعلم إن وُجد)، بنص السؤال والخيارات بترتيبها وبلا أي دلالة على الصحيح ولا نوع الخطأ.

    الحصة بلا بطاقة خروج أو بلا بند موضوعي يصلح للشريحة لا بند لها. `PrepNotFoundError` لمقرر بلا خطة أو درس ليس فيها."""
    _plan_course(course)
    preps = [p.prep for p in owner_preps(course, owner) if p.prep.lesson == lesson]
    if not preps:
        raise PrepNotFoundError(f"لا حصص للدرس {lesson} في خطة {course}")
    rows = []
    for prep in preps:
        items = period_items(prep)
        if items.exit is None or items.exit_seed is None or prep.exit_ticket is None:
            continue
        rows.append(
            {
                "k": prep.k,
                "n": prep.n,
                "example": prep.exit_ticket.example,
                "page": prep.pages.get(prep.exit_ticket.example),
                "seed": items.exit_seed,
                "stem": item_stem(items.exit),
                "options": [option_text(option.text) for option in items.exit.options],
                "graph": items.exit.graph,
                "option_graphs": list(items.exit.option_graphs),
            }
        )
    return {"course": course, "lesson": lesson, "items": rows}


def exit_variants(owner: AbstractBaseUser, course: str, lesson: str) -> dict[tuple[int, int], str]:
    """صيغة بند كل بطاقة خروج في درس: (المثال، البذرة) -> اسم الصيغة، من `period_items` نفسه الذي عُرض (بتعديل المعلم إن
    وُجد). يشتقه الخادم عند حفظ النتائج لا العميل؛ البند الذي لا حصة له غائب فيعامل بالصيغة الأولى."""
    found: dict[tuple[int, int], str] = {}
    for p in owner_preps(course, owner):
        if p.prep.lesson != lesson or p.prep.exit_ticket is None:
            continue
        items = period_items(p.prep)
        if items.exit_seed is not None and items.exit_variant is not None:
            found.setdefault((p.prep.exit_ticket.example, items.exit_seed), items.exit_variant)
    return found


def _week_dates(course: str, week: int) -> tuple[date, date]:
    """تاريخا بداية أسبوع الخطة الفصلية ونهايته."""
    found = next(w for w in term_plan(course).weeks if w.n == week)
    return found.start, found.end


def plan_marks(course: str, lesson: str, week: int) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """مفاتيح الكفايات والقيم من صفوف الدرس في أسبوع الحصة من الخطة الفصلية."""
    found = next(w for w in term_plan(course).weeks if w.n == week)
    rows = [e for e in found.entries if e.kind == "lesson" and e.lesson == lesson]
    return (
        tuple(dict.fromkeys(key for e in rows for key in e.competencies)),
        tuple(dict.fromkeys(key for e in rows for key in e.core_values)),
    )


def _render(
    course: str, item: PreparedPeriod, prep: PeriodPrep, warmup: Sequence[Item] | None = None
) -> PrepSheet:
    found = _plan_course(course)
    title = lessons(found).filter(code=prep.lesson).values_list("title", flat=True).first() or ""
    competencies, core_values = plan_marks(course, prep.lesson, item.period.week)
    return prep_sheet(
        prep,
        item.checks,
        {s.slug: s for s in load_library()},
        lesson_title=title,
        week=item.period.week,
        week_dates=_week_dates(course, item.period.week),
        number=item.period.number,
        year=found.academic_year,
        semester=found.semester,
        grade=grade_label(found.grade, found.track),
        standard_texts=approved_standards(course),
        competencies=competencies,
        core_values=core_values,
        warmup=warmup,
    )


def period_sheet(course: str, lesson: str, k: int) -> PrepSheet:
    """ورقة تحضير حصة واحدة بنصوصها المعتمدة ومعاييرها (بلا نسخة معلم)."""
    item = period_item(course, lesson, k)
    return _render(course, item, item.prep)


def non_lesson_sheet_of(course: str, slug: str, k: int) -> PrepSheet | None:
    """ورقة حصة غير درس بمفتاح بندها («quiz-u1») ورقمها فيه؛ None إن لم يكن المفتاح بند غير درس."""
    if slug.split("-", 1)[0] not in NON_LESSON_KINDS:
        return None
    found = _plan_course(course)
    item = next((p for p in non_lesson_preps(course) if p.prep.slug == slug and p.prep.k == k), None)
    if item is None:
        raise PrepNotFoundError(f"لا حصة {k} للبند {slug} في خطة {course}")
    return non_lesson_sheet(
        item.prep,
        item.checks,
        week=item.period.week,
        week_dates=_week_dates(course, item.period.week),
        number=item.period.number,
        year=found.academic_year,
        semester=found.semester,
        grade=grade_label(found.grade, found.track),
    )


# ───── مراجعة المعلم لأهداف حصته (docs/teacher_objective_review_plan.md) ─────


@dataclass(frozen=True)
class ObjectiveState:
    """حال هدف مثال عند معلم: النص المعتمد، ونسخته إن عدّل، وقِدمها، وآخر اقتراح له."""

    example: int
    shared: dict | None  # السلوك والشرط والمعيار المعتمدة؛ None قبل اعتماد الوحدة
    mine: dict | None  # الشرط والمعيار في نسخة المعلم
    stale: bool
    editable: bool
    suggestion: dict | None


@dataclass(frozen=True)
class TeacherSheet:
    sheet: PrepSheet
    objectives: dict[int, ObjectiveState]
    review: dict | None
    edit: dict = field(default_factory=dict)


def prep_edit(item: PreparedPeriod, stored: object) -> dict:
    """ما تحتاجه واجهة تعديل الحصة: توزيع الدرس الحالي والمشتق، وبدائل كل مرحلة واختيار المعلم، وتمارين الحصة وما حذفه."""
    library = load_library()
    period = {}
    if item.override == "active" and isinstance(stored, dict):
        period = stored.get("periods", {}).get(str(item.prep.k), {})
    exercises = sorted({x for e in item.prep.practice_examples for _, ex in e.all_rows for x in ex})
    return {
        "state": item.override,
        "allocation": [list(g) for g in item.allocation],
        "example_pages": dict(item.example_pages),
        "default_allocation": [list(g) for g in item.default_allocation],
        "stages": [
            {
                "name": stage.name,
                "current": stage.strategy,
                "chosen": period.get("strategies", {}).get(stage.name),
                "options": [{"slug": o.slug, "title": o.title} for o in stage_options(library, stage.name)],
            }
            for stage in item.prep.stages
            if stage.strategy is not None
        ],
        "exercises": exercises,
        "exercise_pages": {x: item.exercise_pages[x] for x in exercises if x in item.exercise_pages},
        "removed": sorted(period.get("removed", [])),
    }


def sheet_digest(sheet: PrepSheet) -> str:
    """بصمة نصوص أهداف الحصة كما تظهر للمعلم: علامة المراجعة تحتاج تجديدًا إن تغيّرت."""
    return text_digest(row.text for row in sheet.objectives)


def _suggestion_view(row: ObjectiveSuggestion, shared: tuple[str | None, str | None]) -> dict:
    applied = row.decision == ObjectiveSuggestion.ACCEPTED and (row.condition, row.criterion) == shared
    return {
        "status": "applied" if applied else row.decision,
        "condition": row.condition,
        "criterion": row.criterion,
        "note": row.decision_note,
        "created_at": row.created_at,
    }


def teacher_sheet(
    course: str,
    lesson: str,
    k: int,
    owner: AbstractBaseUser,
    section: str = "",
    *,
    preps: Sequence[PreparedPeriod] | None = None,
) -> TeacherSheet:
    """ورقة الحصة بنسخة المعلم: الشرط والمعيار من نسخته حين تختلف عن المعتمد، والمعايير T1 إلى T13 كما هي
    (السلوك وفعله وعمقه لا تتغير). الوحدة غير المعتمدة لا تُعدَّل فتظهر كما هي. حصة غير الدرس مشتركة بلا تعديل.

    `section` شعبة من شعب المعلم (M5.2): سؤالا التهيئة من تهيئتها المعتمدة (`effective_warmup`، كعرضها)، وبلا قرار معتمد
    كما هي؛ `SectionNotOwnedError` لشعبة ليست له قبل أي قراءة أخرى. `preps`: حصص المعلم نفسه (`owner_preps`) إن
    بُنيت في الطلب."""
    if section:
        section, _ = owned_roster(owner, section)
    other = non_lesson_sheet_of(course, lesson, k)
    if other is not None:
        return TeacherSheet(other, {}, None)
    stored = prep_overrides(course, owner)
    _plan_course(course)
    preps = lesson_preps(course, stored) if preps is None else preps
    item = next((p for p in preps if p.prep.lesson == lesson and p.prep.k == k), None)
    if item is None:
        raise PrepNotFoundError(f"لا حصة {k} للدرس {lesson} في خطة {course}")
    prep = item.prep
    editable = prep.unit_status == "approved"
    record = Lesson.objects.filter(course__slug=course, code=lesson).first()
    numbers = [o.example for o in prep.objectives]
    overrides: dict[int, ObjectiveOverride] = {}
    suggestions: dict[int, ObjectiveSuggestion] = {}
    if editable and record is not None:
        overrides = {
            o.example: o
            for o in ObjectiveOverride.objects.filter(owner=owner, lesson=record, example__in=numbers)
        }
        for row in ObjectiveSuggestion.objects.filter(
            owner=owner, lesson=record, example__in=numbers
        ).order_by("created_at", "id"):
            suggestions[row.example] = row  # الأحدث يغلب
    states: dict[int, ObjectiveState] = {}
    personal = []
    for objective in prep.objectives:
        shared_pair = (objective.condition, objective.criterion)
        override = overrides.get(objective.example)
        mine = override if override and (override.condition, override.criterion) != shared_pair else None
        if mine is not None:
            objective = replace(
                objective, condition=mine.condition, criterion=mine.criterion, source="teacher"
            )
        personal.append(objective)
        original = next(o for o in prep.objectives if o.example == objective.example)
        states[objective.example] = ObjectiveState(
            example=objective.example,
            shared=(
                {
                    "behavior": original.behavior,
                    "condition": original.condition,
                    "criterion": original.criterion,
                }
                if editable
                else None
            ),
            mine=None if mine is None else {"condition": mine.condition, "criterion": mine.criterion},
            stale=mine is not None and mine.base_digest != shared_digest(original),
            editable=editable,
            suggestion=(
                _suggestion_view(suggestions[objective.example], shared_pair)
                if objective.example in suggestions
                else None
            ),
        )
    pins = decision_pins(_decision_row(owner, section, record, k)) if section and record is not None else ()
    warmup = effective_warmup(prep, pins) if pins else None
    sheet = _render(course, item, replace(prep, objectives=tuple(personal)), warmup)
    review = None
    if record is not None:
        mark = PrepReview.objects.filter(owner=owner, lesson=record, k=k).first()
        if mark is not None:
            review = {"reviewed_at": mark.reviewed_at, "stale": mark.digest != sheet_digest(sheet)}
    return TeacherSheet(
        sheet=sheet, objectives=states, review=review, edit=prep_edit(item, stored.get(lesson))
    )


@dataclass(frozen=True)
class SuggestionReview:
    """ما يحتاجه المالك ليقرّر اقتراحًا: النص المعتمد الحالي بجوار المقترح، وحالته المشتقة."""

    shared: (
        tuple[str, str, str] | None
    )  # السلوك والشرط والمعيار المعتمدة الآن، أو None إن غاب الهدف من ملف الوحدة
    status: str  # pending أو accepted أو rejected أو applied
    stale: bool  # تغيّر المعتمد بعد كتابة الاقتراح


def suggestion_review(row: ObjectiveSuggestion) -> SuggestionReview:
    """النص المعتمد لهدف الاقتراح من ملف وحدته، و«مُطبَّق» حين يساوي المقبولُ المعتمدَ الحالي."""
    unit = unit_prep(row.lesson.course.slug, row.lesson.unit)
    authored = unit.objectives(row.lesson.code).get(row.example) if unit is not None else None
    if authored is None:
        return SuggestionReview(shared=None, status=row.decision, stale=True)
    shared = (authored.behavior, authored.condition, authored.criterion)
    view = _suggestion_view(row, shared[1:])
    return SuggestionReview(
        shared=shared, status=view["status"], stale=text_digest(shared) != row.base_digest
    )


def blocked_exercises(course: str, lesson: str) -> frozenset[int]:
    """تمارين الدرس التي ربطها آلي لم يُعتمد: لا تدخل ورقة طالب (docs/hybrid_practice_plan.md، قرار 4)."""
    rows = BookExerciseLink.objects.filter(
        lesson__course__slug=course,
        lesson__code=lesson,
        provenance=BookExerciseLink.Provenance.AI_UNREVIEWED,
        reviewed_at__isnull=True,
    )
    return frozenset(rows.values_list("number", flat=True))


def period_package(item: PreparedPeriod, lesson_periods: Iterable[PreparedPeriod]) -> LessonPackage:
    """باقة حصة من تحضيرها. `lesson_periods` حصص الدرس نفسه: منها أهداف أمثلته للحصة الأخيرة."""
    objectives = {
        o.example: " ".join(filter(None, (o.behavior, o.condition)))
        for period in lesson_periods
        for o in period.prep.objectives
    }
    return compose_package(
        item.prep,
        period_items(item.prep),
        objectives=objectives,
        blocked=blocked_exercises(item.prep.course, item.prep.lesson),
    )
