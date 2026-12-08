"""الواجب في كل حصة دروس (قرار المالك 2026-12-08): المثال الذي بقي في حصته بلا تمرين واجب من الكتاب وله صيغة واجبه مسألة
مولّدة (`generated_homework`)، فلا حصة دروس بلا واجب إلا حصة لا مثال فيها له صيغة. ويصل الواجب صفحة التحضير وملف Word
والعرض وباقة الحصة وسير الحصة، في كل مقرر له خطة فصلية."""

import io
import re
import zipfile

import pytest

from apps.knowledge.domain.contract import COURSES_DIR, TERM_PLAN
from apps.papers.domain.generators import REGISTRY, skill_example, variant_profile
from apps.planning.domain.check_items import period_items
from apps.planning.domain.deck import build_period_deck
from apps.planning.domain.lesson_package import HOMEWORK, LOW_LEVELS, GeneratedEntry, package_problems
from apps.planning.domain.prep import generated_text, homework_gaps
from apps.planning.domain.run_sheet import mentioned_kinds
from apps.planning.prep_word import prep_docx
from apps.planning.selectors import blocked_exercises, lesson_preps, period_package, period_sheet

from .test_period_deck import fake_clips

TERM_PLAN_COURSES = sorted(p.name for p in COURSES_DIR.iterdir() if (p / TERM_PLAN).is_file())


def _docx_text(data: bytes) -> str:
    xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf-8")
    return "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))


def _squeeze(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _lowest(course: str, lesson: str, n: int) -> str:
    """أدنى مستوى في صيغ المثال التي تصلح للباقة (موضوعية)، بترتيب `LOW_LEVELS`."""
    levels = {
        level
        for fn in REGISTRY[(course, lesson)]
        if skill_example(course, lesson, fn.__name__) == n and variant_profile(fn)[2]
        for level in variant_profile(fn)[0]
    }
    return next(level for level in LOW_LEVELS if level in levels)


@pytest.mark.parametrize("course", TERM_PLAN_COURSES)
def test_every_lesson_period_has_homework_in_every_output(course, loaded_courses):
    rows = lesson_preps(course)
    generated_periods = 0
    for row in rows:
        prep = row.prep
        key = (course, prep.lesson, prep.k)
        measurable = {e.n for e in prep.practice_examples if e.has_generator and not e.conceptual}
        gaps = homework_gaps(prep.practice_examples, prep.homework)
        assert [n for n in gaps if n in measurable and n not in prep.homework_generated] == [], key
        t9 = next(r for r in row.checks if r.code == "T9")
        warned = {int(n) for n in re.findall(r"المثال (\d+): بلا واجب", " ".join(t9.details))}
        assert not warned & measurable, (key, t9.details)
        assert prep.has_homework or not measurable, key
        if not prep.generated_homework:  # واجب الكتاب في المخرجات تحرسه اختبارات التحضير والعرض والباقة
            continue

        # المخرجات الأربعة وسير الحصة للحصص التي واجبها مولّد (`period_sheet` يعيد اشتقاق المقرر، فلا يُبنى لكل حصة)
        generated_periods += 1
        sheet = period_sheet(course, prep.lesson, prep.k)
        slide = next(
            (s for s in build_period_deck(prep, fake_clips(prep)).slides if s.kind == "homework"), None
        )
        assert slide is not None, key
        package = period_package(row, [r for r in rows if r.prep.lesson == prep.lesson])
        homework = package.sheet(HOMEWORK)
        assert homework is not None, key
        drawn = [e for e in homework.entries if isinstance(e, GeneratedEntry)]
        line = generated_text(prep, homework=True)
        assert line in sheet.homework and line in slide.bullets, key
        assert HOMEWORK in mentioned_kinds(sheet), key
        assert _squeeze(line) in _squeeze(_docx_text(prep_docx(sheet, "معلم"))), key
        for n in prep.generated_homework:  # مسألة واحدة للمثال بأدنى مستوى في صيغه الموضوعية
            (entry,) = [e for e in drawn if e.example == n]
            assert entry.problem.level == _lowest(course, prep.lesson, n), (key, n)
        problems = package_problems(prep, period_items(prep), package, blocked_exercises(course, prep.lesson))
        assert not any(problems.values()), (key, problems)
    assert rows and generated_periods, course
