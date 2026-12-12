"""العقد القانوني لمعرفة المقرر (رقم النسخة 1): الصيغة الوحيدة التي يقرؤها المحمِّل.

مقرر = بيانات المقرر وقائمة دروسه (رمز وعنوان ووحدة) وملف معرفة لكل درس ووحدات ومبادئ تربوية.
المصدر مجلد لكل مقرر `apps/knowledge/data/courses/<المقرر>/`، ووجود `course.json` فيه هو ما يسجّل المقرر: إضافة كتاب
مجلدٌ جديد بلا تعديل شيفرة. في المجلد:
- `course.json` (إلزامي): بيانات المقرر وقائمة دروسه؛
- `lessons/lesson_*.json` و`units.json` و`pedagogy.json` (اختيارية): معرفة بصياغتنا؛
- `index.json` (اختياري): فهرس مشتق عدديًا من خط الاستخراج (`course_index.py`)، بلا نص دليل، فحقول دروسه النصية فارغة؛
- `blueprints.json` (اختياري): جداول مواصفات المقرر للاختبارات الأربعة في السنة (منتصف كل فصل ونهايته ونطاقه)،
  أرقام فقط (سؤال وموضع ودرس ونوع ودرجة ومستوى)، بلا نص من وثيقة؛
- `sources.json` (اختياري): الملفات المصدرية خارج المستودع بتجزئاتها، وإليها يشير كل ما اشتُق منها بمعرّفها؛
- `term_plan.json` (اختياري): الخطة الفصلية للوزارة (أسابيع وبنود وحصص وإثرائي)؛
- `past_exams.json` و`coverage.json` (اختياريان): اختبارات سابقة مسقَطة على الدروس، وتغطية المذكرات والحلول، أعدادًا فقط.
التقويم الأكاديمي مشترك بين المقررات: ملف لكل سنة في `apps/knowledge/data/calendars/`.
الدرس الواحد له مصدر واحد: ملف بصياغتنا أو سجل في الفهرس المشتق، لا كلاهما.
تجزئة المحتوى (`content_hash`) تُحسب من العقد بعد التحقق، فهي واحدة أيًّا كان شكل المصدر. مقرر بلا جداول تجزئته كما كانت
قبل دخول الجداول العقد.
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from apps.core import listing

from .course_index import CourseIndex, LessonIndex
from .schemas import (
    GROUP_KINDS,
    LESSON_CODE,
    MAX_UNIT,
    ExampleData,
    ExerciseGroupData,
    LessonData,
    ObjectiveData,
    PedagogyData,
    TermData,
    UnitData,
)
from .sources import (
    BLUEPRINT_ASSESSMENTS,
    SCOPES,
    YEAR,
    BlueprintSlotData,
    CalendarData,
    CoverageData,
    PastExamData,
    SourceData,
    TermPlanData,
    repeated_slots,
)

SCHEMA_VERSION = 1
COURSES_DIR = Path(__file__).resolve().parents[1] / "data" / "courses"
CALENDARS_DIR = Path(__file__).resolve().parents[1] / "data" / "calendars"
MANIFEST = "course.json"
INDEX = "index.json"
# أسماء مصطلحات دروس مقرر الفهرس المشتق (قرار المالك 2026-11-28): الاسم بالعربية والإنجليزية وحده، بلا تعريف ولا نص دليل
TERMS = "terms.json"
BLUEPRINTS = "blueprints.json"
SOURCES = "sources.json"
TERM_PLAN = "term_plan.json"
PAST_EXAMS = "past_exams.json"
COVERAGE = "coverage.json"
# أقسام العقد الاختيارية: الفارغ منها خارج التجزئة، فدخول قسم جديد العقدَ لا يُصدر إصدارًا لمقرر لا يملكه
OPTIONAL = ("blueprints", "sources", "term_plan", "past_exams", "coverage", "targets", "exercise_provenance")
LANGUAGES = ("ar", "en")
PROVENANCES = ("teacher", "ai_unreviewed", "derived", "guide")
SLUG = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CourseMeta(_Strict):
    slug: str = Field(pattern=SLUG, max_length=48)
    title: str = Field(min_length=1, max_length=160)
    grade: int = Field(ge=1, le=12)
    track: str = Field(default="", max_length=60)
    semester: int = Field(ge=1, le=3)
    academic_year: str = Field(pattern=YEAR)
    edition: str = Field(default="", max_length=32)
    language: Literal[*LANGUAGES] = "ar"  # type: ignore[valid-type]


class LessonRef(_Strict):
    code: str = Field(pattern=LESSON_CODE)
    title: str = Field(min_length=1, max_length=120)
    unit: int = Field(ge=1, le=MAX_UNIT)
    examinable: bool = True


BlueprintItemData = BlueprintSlotData  # اسم قديم: خانة جدول المواصفات


class BlueprintData(_Strict):
    slug: str = Field(pattern=SLUG, max_length=64)
    title: str = Field(min_length=1, max_length=160)
    academic_year: str = Field(pattern=r"^\d{4}-\d{4}$")
    semester: int = Field(ge=1, le=3)
    assessment: Literal[*BLUEPRINT_ASSESSMENTS] = "final"  # type: ignore[valid-type]
    scope: Literal[*SCOPES] = "full"  # type: ignore[valid-type]
    total_marks: int = Field(ge=1, le=200)
    is_forecast: bool
    source: str | None = None  # معرّف ملفه في sources.json
    items: list[BlueprintSlotData] = Field(min_length=1)

    def model_post_init(self, __context: object) -> None:
        repeated = repeated_slots(self.items)
        if repeated:
            raise ValueError(f"خانة مكررة في جدول المواصفات {self.slug}: {repeated}")
        grouped = {bool(item.group) for item in self.items}
        if len(grouped) > 1:
            raise ValueError(f"الجدول {self.slug}: المجموعة لكل الخانات أو لا لأي منها")
        groups = [
            {item.group for item in self.items if item.question_number == q}
            for q in {i.question_number for i in self.items}
        ]
        if any(len(g) > 1 for g in groups):
            raise ValueError(f"الجدول {self.slug}: فروع السؤال الواحد في مجموعة واحدة")
        total = sum(item.marks for item in self.items)
        if total != self.total_marks:
            raise ValueError(f"درجات بنود الجدول {self.slug} مجموعها {total} والمعلن {self.total_marks}")


class ExampleTargetData(_Strict):
    """هدف مثال ومعاييره من ملف وحدة معتمد (`prep/unit-<n>.json`، والملف مصدر الحقيقة)."""

    lesson: str = Field(pattern=LESSON_CODE)
    example: int = Field(ge=1, le=40)
    dok: int = Field(ge=1, le=4)
    verb: str
    behavior: str
    condition: str
    criterion: str
    standards: list[str] = Field(default_factory=list)


class CourseKnowledge(_Strict):
    schema_version: Literal[1] = SCHEMA_VERSION
    course: CourseMeta
    lessons: list[LessonRef]
    profiles: list[LessonData] = Field(default_factory=list)
    units: list[UnitData] = Field(default_factory=list)
    pedagogy: list[PedagogyData] = Field(default_factory=list)
    blueprints: list[BlueprintData] = Field(default_factory=list)
    sources: list[SourceData] = Field(default_factory=list)
    term_plan: TermPlanData | None = None
    past_exams: list[PastExamData] = Field(default_factory=list)
    coverage: list[CoverageData] = Field(default_factory=list)
    targets: list[ExampleTargetData] = Field(default_factory=list)
    # مصدر ربط تمارين الكتاب بأمثلتها لكل نوع؛ غير المذكور: الفهرس المشتق من الدليل، وسواه آلي لم يُراجَع
    exercise_provenance: dict[Literal[*GROUP_KINDS], Literal[*PROVENANCES]] = Field(default_factory=dict)  # type: ignore[valid-type]

    def model_post_init(self, __context: object) -> None:
        codes = [lesson.code for lesson in self.lessons]
        if len(codes) != len(set(codes)):
            raise ValueError("رمز درس مكرر في قائمة الدروس")
        mismatched = sorted(ref.code for ref in self.lessons if int(ref.code.split(".")[0]) != ref.unit)
        if mismatched:
            raise ValueError(f"وحدة الدرس لا تطابق رمزه: {', '.join(mismatched)}")
        profiled = [p.lesson for p in self.profiles]
        if len(profiled) != len(set(profiled)):
            raise ValueError("أكثر من ملف معرفة للدرس الواحد")
        orphans = sorted(set(profiled) - set(codes))
        if orphans:
            raise ValueError(f"ملف معرفة لدرس غير مذكور في قائمة الدروس: {', '.join(orphans)}")
        units = [unit.unit for unit in self.units]
        if len(units) != len(set(units)):
            raise ValueError("رقم وحدة مكرر")
        slugs = [note.slug for note in self.pedagogy]
        if len(slugs) != len(set(slugs)):
            raise ValueError("معرّف مبدأ تربوي مكرر")
        self._check_blueprints()
        self._check_sources()
        self._check_term_plan()
        self._check_evidence()
        self._check_targets()

    def _check_targets(self) -> None:
        """هدف المثال لمثال من أمثلة درسه، ومعاييره من معايير الدرس."""
        profiles = {p.lesson: p for p in self.profiles}
        seen = set()
        for target in self.targets:
            where = f"هدف المثال {target.example} في الدرس {target.lesson}"
            profile = profiles.get(target.lesson)
            if profile is None or target.example not in {e.number for e in profile.examples}:
                raise ValueError(f"{where}: لا مثال بهذا الرقم")
            if (target.lesson, target.example) in seen:
                raise ValueError(f"{where}: مكرر")
            seen.add((target.lesson, target.example))
            outside = sorted(set(target.standards) - set(profile.standards))
            if outside:
                raise ValueError(f"{where}: معيار ليس من معايير الدرس {outside}")

    def _check_blueprints(self) -> None:
        """بند الجدول لدرس من المقرر يدخل الاختبار: الدرس الإثرائي (`examinable: false`) لا يُسأل عنه."""
        names = [blueprint.slug for blueprint in self.blueprints]
        if len(names) != len(set(names)):
            raise ValueError("معرّف جدول مواصفات مكرر")
        examinable = {ref.code: ref.examinable for ref in self.lessons}
        for blueprint in self.blueprints:
            asked = {item.lesson for item in blueprint.items}
            unknown = sorted(asked - set(examinable))
            if unknown:
                raise ValueError(f"الجدول {blueprint.slug} يسأل عن درس خارج المقرر: {', '.join(unknown)}")
            excluded = sorted(code for code in asked if not examinable[code])
            if excluded:
                raise ValueError(f"الجدول {blueprint.slug} يسأل عن درس غير اختباري: {', '.join(excluded)}")

    def _check_sources(self) -> None:
        """كل إشارة إلى ملف مصدر تسمّي ملفًا مذكورًا في sources.json من النوع الصحيح، والملف لا يُسجَّل مرتين."""
        slugs = [source.slug for source in self.sources]
        if len(slugs) != len(set(slugs)):
            raise ValueError("معرّف ملف مصدر مكرر")
        hashes = [source.sha256 for source in self.sources]
        if len(hashes) != len(set(hashes)):
            raise ValueError("ملف مصدر مسجَّل مرتين بتجزئة واحدة")
        kinds = {source.slug: source.kind for source in self.sources}
        refs = [(b.source, ("blueprint",), f"جدول {b.slug}") for b in self.blueprints]
        refs += [(e.source, ("past_exam",), f"اختبار {e.slug}") for e in self.past_exams]
        refs += [(c.source, ("notes", "solutions"), "تغطية") for c in self.coverage]
        if self.term_plan is not None:
            refs.append((self.term_plan.source, ("term_plan",), "الخطة الفصلية"))
        for slug, allowed, owner in refs:
            if slug is None:
                continue
            if slug not in kinds:
                raise ValueError(f"{owner} يشير إلى ملف غير مذكور في sources.json: {slug}")
            if kinds[slug] not in allowed:
                raise ValueError(
                    f"{owner} يشير إلى ملف من نوع {kinds[slug]}، والمطلوب {' أو '.join(allowed)}"
                )

    def _check_term_plan(self) -> None:
        """الخطة تتحقق بمحرك التخطيط، ودروسها وأمثلتها الإثرائية من المقرر، والدرس الإثرائي غير اختباري."""
        if self.term_plan is None:
            return
        from apps.planning.domain.semester_plan import check_catalog

        plan = self.term_plan.to_domain(self.course.semester)
        examples = {p.lesson: [e.number for e in p.examples] for p in self.profiles}
        check_catalog(plan, [ref.code for ref in self.lessons], examples)
        examinable = {ref.code: ref.examinable for ref in self.lessons}
        wrong = sorted(code for code in plan.enrichment_lessons if examinable[code])
        if wrong:
            raise ValueError(f"درس إثرائي في الخطة مُعلَّم اختباريًا في قائمة الدروس: {', '.join(wrong)}")

    def _check_evidence(self) -> None:
        codes = {ref.code for ref in self.lessons}
        names = [exam.slug for exam in self.past_exams]
        if len(names) != len(set(names)):
            raise ValueError("معرّف اختبار سابق مكرر")
        for exam in self.past_exams:
            unknown = sorted({item.lesson for item in exam.items} - codes)
            if unknown:
                raise ValueError(f"الاختبار {exam.slug} مسقَط على درس خارج المقرر: {', '.join(unknown)}")
        sources = [c.source for c in self.coverage]
        if len(sources) != len(set(sources)):
            raise ValueError("تغطية مكررة للملف الواحد")
        for cover in self.coverage:
            unknown = sorted({row.lesson for row in cover.lessons} - codes)
            if unknown:
                raise ValueError(f"تغطية {cover.source} لدرس خارج المقرر: {', '.join(unknown)}")

    def content_hash(self) -> str:
        """sha256 للمحتوى المعيَّر: لا يتأثر بترتيب المفاتيح ولا بأسطر الملف ولا بمصدره."""
        payload = self.model_dump(mode="json")
        for key in OPTIONAL:
            if not payload[key]:
                # القسم الفارغ خارج التجزئة: دخول الحقل العقدَ لا يُصدر إصدارًا جديدًا لمقرر لا يملكه
                del payload[key]
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def profile_from_index(lesson: LessonIndex, terms: list[dict] | None = None) -> LessonData:
    """سجل فهرس مشتق → ملف معرفة الدرس. لا نص: الأهداف بلوم فقط وحقول النص فارغة."""
    return LessonData(
        lesson=lesson.lesson,
        source="extracted",
        status="reviewed",  # الفهرس لا يُودَع قبل مطابقته للمعيار الذهبي
        standards=lesson.standards,
        practices=lesson.practices,
        objectives=[ObjectiveData(bloom=b) for b in lesson.objectives_bloom],
        examples=[
            ExampleData(number=e.n, page=e.page, representations=list(e.representations))
            for e in lesson.examples
        ],
        exercise_groups=[
            ExerciseGroupData(example=a.example, dok=a.dok, exercises=list(a.exercises), kind=a.kind)
            for a in lesson.analysis
        ],
        task_basic=lesson.task_guide.basic if lesson.task_guide else "",
        task_advanced=lesson.task_guide.advanced if lesson.task_guide else "",
        quiz_depths=list(lesson.quiz_depths),
        exercises_total=lesson.exercises_total,
        vocab_new=lesson.vocabulary.new,
        vocab_review=lesson.vocabulary.review,
        exercise_pages=list(lesson.exercise_pages),
        terms=[TermData(**t) for t in terms or []],
    )


def read_index(directory: Path) -> CourseIndex | None:
    path = directory / INDEX
    return CourseIndex(**_read(path)) if path.is_file() else None


def read_terms(directory: Path) -> dict[str, list[dict]]:
    path = directory / TERMS
    return _read(path)["lessons"] if path.is_file() else {}


def _read_targets(directory: Path) -> list[ExampleTargetData]:
    """أهداف الأمثلة من ملفات الوحدات المعتمدة وحدها؛ المسودة لا تدخل القاعدة."""
    from .unit_prep import PREP_DIR, UnitPrep  # يستورد COURSES_DIR من هذا الملف

    targets = []
    for path in listing.files(directory / PREP_DIR, "unit-*.json"):
        unit = UnitPrep.model_validate(_read(path))
        if unit.status != "approved":
            continue
        targets += [
            ExampleTargetData(lesson=entry.lesson, **objective.model_dump(mode="json"))
            for entry in unit.lessons
            for objective in entry.objectives
        ]
    return targets


def read_course_dir(directory: Path) -> CourseKnowledge:
    manifest = _read(directory / MANIFEST)
    profiles = [LessonData(**_read(p)) for p in listing.files(directory / "lessons", "lesson_*.json")]
    index = read_index(directory)
    if index is not None:
        terms = read_terms(directory)
        unknown = sorted(set(terms) - {lesson.lesson for lesson in index.lessons})
        if unknown:
            raise ValueError(f"مصطلحات لدرس خارج الفهرس: {', '.join(unknown)}")
        profiles += [profile_from_index(lesson, terms.get(lesson.lesson)) for lesson in index.lessons]
    units = directory / "units.json"
    pedagogy = directory / "pedagogy.json"
    blueprints = directory / BLUEPRINTS
    optional = {
        name: _read(directory / name)
        for name in (SOURCES, TERM_PLAN, PAST_EXAMS, COVERAGE)
        if (directory / name).is_file()
    }
    knowledge = CourseKnowledge(
        schema_version=manifest["schema_version"],
        course=manifest["course"],
        lessons=manifest["lessons"],
        profiles=profiles,
        units=[UnitData(**u) for u in _read(units)] if units.is_file() else [],
        pedagogy=[PedagogyData(**n) for n in _read(pedagogy)] if pedagogy.is_file() else [],
        blueprints=[BlueprintData(**b) for b in _read(blueprints)] if blueprints.is_file() else [],
        sources=[SourceData(**x) for x in optional.get(SOURCES, [])],
        term_plan=TermPlanData(**optional[TERM_PLAN]) if TERM_PLAN in optional else None,
        past_exams=[PastExamData(**x) for x in optional.get(PAST_EXAMS, [])],
        coverage=[CoverageData(**x) for x in optional.get(COVERAGE, [])],
        targets=_read_targets(directory),
        exercise_provenance=manifest.get("exercise_provenance", {}),
    )
    if knowledge.course.slug != directory.name:
        raise ValueError(f"اسم المجلد {directory.name} لا يطابق معرّف المقرر {knowledge.course.slug}")
    return knowledge


def source_slugs(root: Path | None = None) -> list[str]:
    """المقررات ذات المصدر: كل مجلد فيه `course.json`، بترتيب ثابت."""
    root = root or COURSES_DIR
    return [p.name for p in listing.marked_dirs(root, MANIFEST)]


def course_dir(slug: str, root: Path | None = None) -> Path:
    root = root or COURSES_DIR
    if slug not in source_slugs(root):
        raise KeyError(f"لا مصدر معرفة للمقرر {slug}؛ المتاح: {', '.join(source_slugs(root))}")
    return root / slug


def read_source(slug: str, root: Path | None = None) -> CourseKnowledge:
    return read_course_dir(course_dir(slug, root))


def _signature(directory: Path) -> tuple:
    files = listing.tree(directory, "*.json")
    return tuple((str(f), f.stat().st_size, f.stat().st_mtime_ns) for f in files)


@lru_cache(maxsize=64)
def _hash_for(directory: str, signature: tuple) -> str:
    return read_course_dir(Path(directory)).content_hash()


def source_hash(slug: str, root: Path | None = None) -> str:
    """تجزئة مصدر المقرر الحالية على القرص. يُخزَّن حسابها بتوقيع الملفات (المسار والحجم والتعديل)."""
    directory = course_dir(slug, root)
    return _hash_for(str(directory), _signature(directory))


@lru_cache(maxsize=64)
def _index_for(directory: str, signature: tuple) -> CourseIndex | None:
    return read_index(Path(directory))


def source_index(slug: str, root: Path | None = None) -> CourseIndex | None:
    """الفهرس المشتق لمقرر كما في ملفه (None لمقرر بلا فهرس مشتق)؛ يُعاد التحقق منه حين يتغير الملف فقط."""
    directory = course_dir(slug, root)
    return _index_for(str(directory), _signature(directory))


def read_calendars(root: Path | None = None) -> list[CalendarData]:
    """تقاويم السنوات الأكاديمية بترتيب السنة: ملف `<السنة>.json` لكل سنة، واسمه يطابق سنته."""
    root = root or CALENDARS_DIR
    calendars = []
    for path in listing.files(root, "*.json"):
        calendar = CalendarData(**_read(path))
        if calendar.year != path.stem:
            raise ValueError(f"اسم ملف التقويم {path.name} لا يطابق سنته {calendar.year}")
        calendars.append(calendar)
    return calendars
