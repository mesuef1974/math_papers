"""ملف تقارير الأسبوع لأولياء الأمور (M9.2، قرار المالك 2026-12-05): PDF واحد لشعبة المعلم في مقرر، صفحات كل طالب
متتالية (التقرير ثم ورقته الخمسية ثم مفتاحها)، يطبعه المعلم ويحمله الطالب ورقًا؛ لا شيء يُرسل من المنصة.

التقرير لطالب له موافقة سارية في عام المقرر ونتائج في الأسبوع وحده (`selectors.week_results`، و`ensure_consent` لكل طالب
عند البناء). الملف ثابت المفتاح للنطاق (المعلم، المقرر، الشعبة)، وكل أسبوع جديد يستبدله؛ وختمه الأسبوع وبصمة المدخلات
(الموافقون وصفوف أسبوعهم بتاريخ تعديلها) فالحالة ready لأسبوع لا تقدّم ملف أسبوع آخر، وتغيّر المدخلات يجعله stale.
القفل والحالة الجارية والتشغيل من `package_build`، والمجلد والحذف من `services` (يحذفه سحب الموافقة والمحو السنوي).

كل طالب يبدأ ورقة جديدة إذا طُبع الملف على الوجهين (قرار المالك 2026-12-05)، فلا تقع صفحة طالب خلف صفحة غيره فتذهب
إلى بيت آخر: Chromium لا يدرج صفحة فارغة بـ `break-before: recto`، فيُطبع كل طالب منفردًا أولًا لعدّ صفحاته
(`paginate`) وتُضاف صفحة «فارغة عمدًا» بعد كل طالب صفحاته فردية، ويُرفض الملف الذي لا يطابق عدد صفحاته المنتظر.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractBaseUser
from django.utils import timezone

from apps.assets.storage import Storage, get_storage
from apps.core.services import record_audit
from apps.curriculum.courses import grade_label
from apps.curriculum.selectors import course_by_slug
from apps.papers import pdf
from apps.papers import services as papers
from apps.papers.domain.generators import generator_version
from apps.papers.selectors import print_profile

from . import package_build, selectors, services
from .domain.calendar_engine import PlanningError
from .domain.guardian_report import check_week, lesson_lines, week_end, week_recipe

MAX_REPORT_STUDENTS = 40  # 40 طالبًا 235 صفحة في 35 ثانية محليًا مع عدّ صفحات كل طالب (مقيس 2026-12-05)
REPORT_LAYOUT = 1  # يُرفع حين يتغير شكل الملف فيصير المبني قبله «قديمًا»
BUSY = "تقارير الأسبوع قيد البناء"
FAILED = "تعذّر بناء تقارير الأسبوع"
NO_REPORTS = "لا تقرير يُبنى: لا نتائج في هذا الأسبوع لطالب له موافقة سارية"
WITHDRAWN = "سُحبت موافقة أثناء البناء فحُذف الملف: أعد الطلب"
WEEK_TITLE = "تدريب الأسبوع"
PAGINATION = "تعذّر ترتيب صفحات الطلاب للطباعة على الوجهين: أعد الطلب"


@dataclass(frozen=True)
class ReportScope:
    """نطاق ملف التقارير وأسبوعه: المجلد للنطاق وحده، والحالة الجارية للأسبوع (`package_build.BuildScope`)."""

    owner_id: int
    course: str
    section: str
    week: date

    @property
    def folder(self) -> str:
        return services.guardian_folder(self.owner_id, self.course, self.section)

    @property
    def state_key(self) -> str:
        return f"guardian-report-state:{self.folder}:{self.week.isoformat()}"

    @property
    def target(self) -> str:
        return f"{services.consent_target(self.course, self.section)}/{self.week.isoformat()}"

    @property
    def busy(self) -> str:
        return BUSY

    @property
    def failed(self) -> str:
        return FAILED


@dataclass(frozen=True)
class ReportView:
    """ما يعرضه التطبيق قبل التنزيل: النطاق والأعداد وبصمة المدخلات."""

    scope: ReportScope
    results: selectors.WeekResults
    profile: dict  # ترويسة المعلم كما تُطبع

    @property
    def stamp(self) -> dict:
        """الأسبوع وبصمة كل ما يُطبع: النتائج والموافقون، وأسماؤهم، وترويسة المعلم، وإصدار المولّدات وشكل الملف."""
        names = [
            [row.student.enrollment_no, row.student.first_name, row.student.last_name]
            for row in self.results.students
        ]
        return {
            "week": self.scope.week.isoformat(),
            "signature": services._digest(
                [
                    REPORT_LAYOUT,
                    self.results.signature,
                    names,
                    self.profile,
                    generator_version(self.scope.course),
                ]
            ),
        }

    @property
    def reports(self) -> int:
        return len(self.results.students)


def view(
    owner: AbstractBaseUser, course: str, section: str, week: date, today: date | None = None
) -> ReportView:
    """التقارير دون بناء. `WeekError` لأسبوع ليس أحدًا أو لم يبدأ، و`SectionNotOwnedError` لشعبة ليست للمعلم،
    و`ResultsNotFoundError` لمقرر مجهول."""
    check_week(week, today or timezone.localdate())
    results = selectors.week_results(owner, course, section, week)
    return ReportView(ReportScope(owner.pk, course, results.section, week), results, print_profile(owner))


def _stamp(storage: Storage, scope: ReportScope) -> dict:
    key = f"{scope.folder}/{services.GUARDIAN_STAMP}"
    if not storage.exists(key):
        return {}
    try:
        return json.loads(storage.get(key).decode("utf-8"))
    except ValueError:
        return {}


def state(current: ReportView, storage: Storage | None = None) -> tuple[str, str]:
    """(idle | pending | ready | stale | failed، السبب): الجاري والفاشل من الكاش للأسبوع، والجاهز والقديم من ختم الملف
    إن كان لهذا الأسبوع؛ ملف أسبوع آخر حالته idle."""
    running = package_build.cached_state(current.scope)
    if running is not None:
        return running
    storage = storage or get_storage()
    stamp = _stamp(storage, current.scope)
    if stamp.get("week") != current.scope.week.isoformat():
        return "idle", ""
    if not storage.exists(f"{current.scope.folder}/{services.GUARDIAN_FILE}"):
        return "idle", ""
    return ("ready" if stamp == current.stamp else "stale"), ""


def _seed(course: str, section: str, enrollment_no: str, week: date) -> int:
    return (
        int(services._digest([course, section, enrollment_no, week.isoformat()])[:12], 16) % papers.MAX_SEED
    )


def payload(current: ReportView, date_text: str = "") -> dict:
    """حمولة الطباعة: لكل طالب سطور دروسه وورقته الخمسية (أو لا ورقة إن لم تصلح مسألة)، بترتيب رقم القيد. الحارس الواحد
    `ensure_consent` قبل كل تقرير. حتمية من مدخلاتها."""
    scope, results = current.scope, current.results
    reports = []
    for row in results.students:
        student = row.student
        try:
            selectors.ensure_consent(student, results.academic_year)
        except selectors.ConsentRequiredError as error:
            raise PlanningError(WITHDRAWN) from error
        recipe = week_recipe(
            scope.course, row.answers, _seed(scope.course, scope.section, student.enrollment_no, scope.week)
        )
        lines = lesson_lines(row.answers, results.titles)
        reports.append(
            {
                "student": f"{student.first_name} {student.last_name}",
                "enrollment_no": student.enrollment_no,
                "lessons": [
                    {
                        "code": line.lesson,
                        "title": line.title,
                        "level": line.level,
                        "label": line.label,
                        "error": line.error,
                    }
                    for line in lines
                ],
                "paper": None if recipe.empty else papers.remedial_paper(recipe, title=WEEK_TITLE),
            }
        )
    row = course_by_slug(scope.course)
    return {
        "guardian": {
            "grade": grade_label(row.grade, row.track),
            "week_start": scope.week.isoformat(),
            "week_end": week_end(scope.week).isoformat(),
            "section": scope.section,
            "reports": reports,
        },
        "papers": [],
        "profile": current.profile,
        "date": date_text,
        "section": scope.section,
        "show_key": True,
        "bubble": False,
    }


def paginate(data: dict) -> int:
    """يضع `blank_after` لكل تقرير في الحمولة: بعد كل طالب صفحاته فردية عدا الأخير، فيبدأ كل طالب صفحة فردية. الصفحات
    من طباعة كل طالب منفردًا في متصفح واحد (`pdf.render_payloads`)، وكل طالب يبدأ صفحة جديدة فعدده منفردًا عدده في
    الملف. يعيد عدد صفحات الملف الكامل المنتظر."""
    guardian = data["guardian"]
    reports = guardian["reports"]
    singles = pdf.render_payloads(
        [{**data, "guardian": {**guardian, "reports": [report]}} for report in reports]
    )
    total = 0
    for index, (report, single) in enumerate(zip(reports, singles, strict=True)):
        pages = pdf.count_pages(single)
        if not pages:
            raise PlanningError(PAGINATION)
        report["blank_after"] = bool(pages % 2) and index < len(reports) - 1
        total += pages + report["blank_after"]
    return total


def build(scope: ReportScope, *, storage: Storage | None = None) -> str:
    """يبني ملف التقارير ويضعه في التخزين ويعيد مفتاحه. idempotent: الختم نفسه لا يعيد بنائه. بعد الكتابة يُعاد فحص
    الموافقات: سحب وقع أثناء البناء يحذف الملف (`WITHDRAWN`). السجل عدد التقارير وحده."""
    storage = storage or get_storage()
    with package_build.locked(f"guardian-report:{scope.folder}", scope.busy):
        owner = get_user_model().objects.get(pk=scope.owner_id)
        current = view(owner, scope.course, scope.section, scope.week)
        if not current.reports:
            raise PlanningError(NO_REPORTS)
        if current.reports > MAX_REPORT_STUDENTS:
            raise PlanningError(f"ملف التقارير يتسع لـ {MAX_REPORT_STUDENTS} طالبًا")
        key = f"{scope.folder}/{services.GUARDIAN_FILE}"
        stamp = f"{scope.folder}/{services.GUARDIAN_STAMP}"
        if _stamp(storage, scope) == current.stamp and storage.exists(key):
            return key
        with package_build.stage("عدّ صفحات كل طالب"):
            printable = payload(current)
            expected = paginate(printable)
        with package_build.stage("طباعة التقارير"):
            data = pdf.render_payload(printable)
        if pdf.count_pages(data) != expected:
            raise PlanningError(PAGINATION)
        with package_build.stage("حفظ الملف"):
            # الختم يُزال قبل الملف ويُكتب بعده: موت العامل بينهما يعيد البناء ولا يُقدَّم ملف بلا ختم
            storage.delete(stamp)
            storage.put(key, data, services.PDF_CONTENT_TYPE)
            storage.put(stamp, json.dumps(current.stamp).encode("utf-8"), "application/json")
        built = {row.student.pk for row in current.results.students}
        still = set(
            selectors.consented_students(owner, scope.section, current.results.academic_year).values_list(
                "pk", flat=True
            )
        )
        if built - still:
            services.delete_guardian_reports([(scope.owner_id, scope.course, scope.section)], storage)
            raise PlanningError(WITHDRAWN)
    record_audit(
        action="guardian.build", actor=owner, target=scope.target, payload={"reports": current.reports}
    )
    return key


def run(scope: ReportScope) -> str:
    """البناء وتسجيل نتيجته في الكاش كباقة الحصة (`package_build.run`)."""
    return package_build.run(scope, build)


def file(current: ReportView, storage: Storage | None = None) -> bytes | None:
    """الملف الجاهز لهذا الأسبوع بمدخلاته الحالية وحده؛ القديم أو ملف أسبوع آخر لا يُقدَّم فيُعاد طلبه."""
    storage = storage or get_storage()
    if state(current, storage)[0] != "ready":
        return None
    return storage.get(f"{current.scope.folder}/{services.GUARDIAN_FILE}")
