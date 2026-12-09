"""لكل مثال له صيغة صيغةٌ مقالية (قرار المالك 2026-12-09): الباقة لا تأخذ من صيغ المثال إلا ما يصلح للمقالي، فمثال
صيغه كلها موضوعية فقط يسقط من ورقتي التمايز والواجب واختبار الدرس بملاحظة «لا صيغة تعطي مسألة» (4.1/1 و7.4/5 في
الثاني عشر ف2)."""

import pytest

from apps.knowledge.domain.contract import COURSES_DIR, TERM_PLAN
from apps.papers.domain.generators import REGISTRY, skill_example, variant_profile
from apps.planning.selectors import lesson_preps, period_package

TERM_PLAN_COURSES = sorted(p.name for p in COURSES_DIR.iterdir() if (p / TERM_PLAN).is_file())
G12_S2 = "g12-sci-s2"


@pytest.mark.parametrize("course", TERM_PLAN_COURSES)
def test_every_example_with_a_form_has_an_essay_form(course, loaded_courses):
    missing = []
    for row in lesson_preps(course):
        prep = row.prep
        for example in prep.practice_examples:
            if not example.has_generator or example.conceptual:
                continue
            essay = [
                fn
                for fn in REGISTRY[(course, prep.lesson)]
                if skill_example(course, prep.lesson, fn.__name__) == example.n and variant_profile(fn)[2]
            ]
            if not essay:
                missing.append(f"{course} {prep.lesson}/{example.n}")
    assert sorted(set(missing)) == [], "أمثلة بلا صيغة مقالية"


@pytest.mark.parametrize("lesson", ["4.1", "7.4"])
def test_no_period_package_of_the_lesson_lacks_a_form(lesson, loaded_courses):
    rows = lesson_preps(G12_S2)
    lesson_rows = [r for r in rows if r.prep.lesson == lesson]
    assert lesson_rows
    for row in lesson_rows:
        package = period_package(row, lesson_rows)
        stuck = [n.message for n in package.notes if n.code == "no_form"]
        assert stuck == [], (lesson, row.prep.k, stuck)
