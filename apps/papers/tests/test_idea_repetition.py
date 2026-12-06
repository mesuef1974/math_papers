"""حارس تكرار فكرة السؤال في الاختبار الواحد (`domain/ideas.py`، قرار المالك 2026-12-01).

قبل خطة الأفكار كانت الصيغة نفسها تأتي موضوعيةً ثم مقاليةً في 53 من 60 اختبارًا لجدول الثاني عشر، وفي 27 و43 من 60
لجدولَي العاشر. الحارس يولّد لكل جدول معروض للتوليد اختبارات على بذور متعددة وللنموذجين، ويفشل باسم الجدول
والبذرة والخانتين والفكرة؛ ومعه ما يثبت أنه يفشل فعلًا حين تُعطَّل الخطة.
"""

import json
import random

import pytest

from apps.curriculum.courses import DEFAULT_COURSE, GRADE10_SLUG
from apps.curriculum.models import Blueprint
from apps.papers import services
from apps.papers.domain.generators import (
    REGISTRY,
    SKILL_EXAMPLES,
    Problem,
    available_lessons,
    generate,
    skill_example,
    variants,
)
from apps.papers.domain.ideas import Allowed, IdeaPlan, IdeaSlot, Stage, example_idea, form_idea, repeats

G12 = "g12-sci-s1-2026-27-forecast"
G12_S2 = "g12-sci-s2-2026-27-forecast"
FINAL = "g10-s1-2026-27-final"
MAKEUP = "g10-s1-2026-27-makeup"
READY = (G12, G12_S2, FINAL, MAKEUP)
SEEDS = range(20)
# درس خانتاه بمستوى لا يحمله في الدرس إلا مثال واحد: المثال مشترك بصيغتين مختلفتين، ولا بديل إلا مخالفة مستوى الجدول
ONE_EXAMPLE = {(G12, "3.2"), (MAKEUP, "2.9")}


def idea_faults(slug: str, course: str, paper: dict) -> list[str]:
    """ما يخالف القاعدة في ورقة: صيغة في خانتين، أو مثال كتاب في خانتين من درس له مثال آخر بمستواهما."""
    where = f"الجدول {slug}، البذرة {paper['seed']}، النموذج {paper['form']}"
    same_form = repeats(course, paper, "form")
    taken = {(repeat.first, repeat.second) for repeat in same_form}
    faults = [
        f"{where}: الخانتان {repeat.first} و{repeat.second} بالصيغة نفسها {repeat.idea}"
        for repeat in same_form
    ]
    for repeat in repeats(course, paper, "example"):
        lesson = repeat.idea.split(":")[0]
        if (repeat.first, repeat.second) not in taken and (slug, lesson) not in ONE_EXAMPLE:
            faults.append(
                f"{where}: الخانتان {repeat.first} و{repeat.second} بمثال الكتاب نفسه {repeat.idea}"
            )
    return faults


def assert_no_repeated_idea(slug: str, seeds=SEEDS) -> None:
    """الحارس: اختبارات الجدول على البذور كلها وللنموذجين بلا فكرة مكررة."""
    course = Blueprint.objects.get(slug=slug).course.slug
    faults = [
        fault
        for seed in seeds
        for form in services.FORMS
        for fault in idea_faults(slug, course, services.build_exam(slug, seed, form))
    ]
    assert not faults, "\n".join(faults)


# ---------- الحارس ----------


def test_the_guard_covers_every_blueprint_offered_for_generation(loaded_courses):
    """جدول جديد يُعرض للتوليد يدخل الحارس: يُضاف إلى READY فتُولَّد اختباراته هنا."""
    assert {blueprint.slug for blueprint in services.ready_blueprints()} == set(READY)


@pytest.mark.parametrize("slug", READY)
def test_no_exam_repeats_a_question_idea(slug, loaded_courses):
    assert_no_repeated_idea(slug)


@pytest.mark.parametrize("slug", READY)
def test_the_guard_fails_when_the_idea_plan_is_disabled(slug, loaded_courses, monkeypatch):
    """بتعطيل الخطة يعود الاختيار خانةً خانةً، فيفشل الحارس في كل جدول باسم الجدول والبذرة والخانتين والفكرة."""
    monkeypatch.setattr(IdeaPlan, "allowed", IdeaPlan.unplanned)
    message = (
        rf"الجدول {slug}، البذرة \d+، النموذج [AB]: الخانتان \d+[A-H]? و\d+[A-H]? بالصيغة نفسها \d+\.\d+:\w+"
    )
    with pytest.raises(AssertionError, match=message):
        assert_no_repeated_idea(slug)


def test_the_guard_reports_a_repeated_form_and_an_avoidable_repeated_example():
    def part(label, lesson, variant, kind):
        return {"label": label, "lesson": lesson, "variant": variant, "slot": {"kind": kind}}

    paper = {
        "seed": 5,
        "form": "A",
        "questions": [
            {"number": 3, "parts": [part("", "2.1", "average_rate", "mcq")]},
            {"number": 4, "parts": [part("", "2.2", "derivative_as_limit_h", "mcq")]},
            {
                "number": 13,
                "parts": [
                    part("A", "2.1", "average_rate", "essay"),
                    part("B", "2.2", "derivative_as_limit_x", "essay"),
                ],
            },
        ],
    }
    assert idea_faults(G12, DEFAULT_COURSE, paper) == [
        f"الجدول {G12}، البذرة 5، النموذج A: الخانتان 3 و13A بالصيغة نفسها 2.1:average_rate",
        f"الجدول {G12}، البذرة 5، النموذج A: الخانتان 4 و13B بمثال الكتاب نفسه 2.2:مثال 1",
    ]


def test_lessons_allowed_a_shared_example_have_no_other_example_at_their_slots(loaded_courses):
    """الاستثناء لا يُخفي عيبًا: كل درس فيه خاناته كلها بمستوى يحمله مثال واحد. صيغة على مثال آخر تُسقطه من القائمة."""
    for slug, lesson in sorted(ONE_EXAMPLE):
        blueprint = Blueprint.objects.get(slug=slug)
        course = blueprint.course.slug
        items = [item for item in blueprint.items.all() if item.lesson.code == lesson]
        assert len(items) > 1, (slug, lesson)
        examples = {
            skill_example(course, lesson, fn.__name__)
            for item in items
            for fn in variants(lesson, item.kind, item.level or None, item.needs_graph, course)
        }
        assert len(examples) == 1, (slug, lesson, examples)


# ---------- الاختبار القصير ----------


def most_distinct(course: str, lesson: str, mcq: int, essay: int) -> int:
    """أكثر ما تناله خانات الدرس من صيغ متمايزة، محسوبًا من أعداد صيغه بنوعيها لا من الخطة (شرط هول لصنفين)."""
    objective = {fn.__name__ for fn in variants(lesson, "mcq", course=course)}
    written = {fn.__name__ for fn in variants(lesson, "essay", course=course)}
    return min(min(mcq, len(objective)) + min(essay, len(written)), len(objective | written))


def numeric(code: str) -> list[int]:
    return [int(piece) for piece in code.split(".")]


@pytest.mark.parametrize("course", [DEFAULT_COURSE, GRADE10_SLUG])
def test_single_lesson_quiz_repeats_a_form_only_when_the_lesson_runs_out(course, loaded_courses):
    """ست خانات من درس واحد: صيغة من مستوى آخر قبل التكرار، ولا تكرار إلا بقدر نقص صيغ الدرس عن الست."""
    kinds = [kind for kind, _, _ in services.QUIZ_SLOTS]
    for lesson in sorted(available_lessons(course), key=numeric):
        missing = len(kinds) - most_distinct(course, lesson, kinds.count("mcq"), kinds.count("essay"))
        paper = services.build_quiz([lesson], 3, course=course)
        for form in (paper, services.build_form_b(paper, course)):
            found = repeats(course, form, "form")
            assert len(found) == missing, (course, lesson, form["form"], found)


@pytest.mark.parametrize("course", [DEFAULT_COURSE, GRADE10_SLUG])
def test_two_lesson_quiz_never_repeats_a_form(course, loaded_courses):
    lessons = sorted(available_lessons(course), key=numeric)
    for first, second in zip(lessons, lessons[1:], strict=False):
        assert min(most_distinct(course, code, 2, 1) for code in (first, second)) == 3, (first, second)
        paper = services.build_quiz([first, second], 3, course=course)
        for form in (paper, services.build_form_b(paper, course)):
            assert repeats(course, form, "form") == [], (course, first, second, form["form"])


# ---------- استبدال الجزء ----------


def test_replacement_avoids_the_ideas_of_the_parts_that_stay(loaded_courses):
    slot = services.PartSlot("", "2.4", "", "mcq", 1, "A")
    pool = [fn.__name__ for fn in variants("2.4", "mcq", "A")]
    assert len(pool) >= 3
    present = [("2.4", name) for name in pool[1:]] + [("2.5", pool[0])]  # اسم الصيغة في درس آخر لا يحجزها
    free = {services.replacement_part("2.4", slot, set(), seed)["variant"] for seed in range(20)}
    kept = {
        services.replacement_part("2.4", slot, set(), seed, present=present)["variant"] for seed in range(20)
    }
    assert len(free) > 1 and kept == {pool[0]}


def test_replacement_repeats_the_least_used_form_when_every_form_is_taken(loaded_courses):
    slot = services.PartSlot("", "2.4", "", "mcq", 1, "A")
    pool = [fn.__name__ for fn in variants("2.4", "mcq", "A")]
    wide = {fn.__name__ for fn in variants("2.4", "mcq")}
    present = [("2.4", name) for name in wide for _ in range(1 if name == pool[-1] else 2)]
    for seed in range(8):
        part = services.replacement_part("2.4", slot, set(), seed, present=present)
        assert (part["variant"], part["level"]) == (pool[-1], "A")


def test_replace_part_endpoint_takes_the_present_parts(client, loaded_courses):
    exam = client.get("/api/v1/papers/exam", {"blueprint": G12, "seed": 7}).json()
    parts = [part for question in exam["questions"] for part in question["parts"]]
    old = next(part for part in parts if part["lesson"] == "2.4" and part["slot"]["kind"] == "mcq")
    others = [part for part in parts if part is not old]
    body = {
        "lesson": old["lesson"],
        "label": old["label"],
        "marks": old["marks"],
        "slot": old["slot"],
        "exclude": [part["fingerprint"] for part in parts],
        "present": [{"lesson": part["lesson"], "variant": part["variant"]} for part in others],
    }
    taken = {part["variant"] for part in others if part["lesson"] == "2.4"}
    for seed in range(12):
        response = client.post(
            "/api/v1/papers/replace-part", json.dumps({**body, "seed": seed}), content_type="application/json"
        )
        assert response.status_code == 200, response.content
        assert response.json()["variant"] not in taken


# ---------- الجدول الناقص ----------


def test_blueprint_with_more_slots_than_forms_is_hidden_and_names_the_lesson(
    client, loaded_courses, monkeypatch
):
    """درس 2.1 في جدول الثاني عشر بخانتين: بحذف صيغتيه الأخريين تبقى للخانتين صيغة واحدة، فيُحجب الجدول برسالة."""
    blueprint = Blueprint.objects.get(slug=G12)
    assert services.blueprint_ready(blueprint) and services.blueprint_shortage(blueprint) == []
    only = [fn for fn in REGISTRY[(DEFAULT_COURSE, "2.1")] if fn.__name__ == "tangent_slope_from_graph"]
    monkeypatch.setitem(REGISTRY, (DEFAULT_COURSE, "2.1"), only)
    assert services.blueprint_shortage(blueprint) == ["الدرس 2.1 (الأسئلة 3 و13)"]
    assert not services.blueprint_ready(blueprint)
    assert G12 not in {row.slug for row in services.ready_blueprints()}
    with pytest.raises(services.BlueprintShortError, match="الدرس 2.1"):
        services.build_exam(G12, 1)
    response = client.get("/api/v1/papers/exam", {"blueprint": G12, "seed": 1})
    assert response.status_code == 409
    assert "الدرس 2.1 (الأسئلة 3 و13)" in response.json()["detail"]


# ---------- خطة الأفكار (منطق نقي) ----------

COURSE = "idea-test"
LESSON = "1.1"


def fake(name: str, level: str = "A", *, mcq: bool = True, essay: bool = True):
    def build(rng: random.Random) -> Problem:
        return Problem(
            LESSON,
            f"{name} {rng.random()}",
            "1",
            ("2", "3", "4"),
            ("خطوة",),
            level,
            mcq_ok=mcq,
            essay_ok=essay,
        )

    build.__name__ = name
    return build


@pytest.fixture
def forms(monkeypatch):
    """يسجّل صيغًا تجريبية لدرس في مقرر تجريبي: كل صيغة (دالة، رقم مثالها)."""

    def register(*rows):
        monkeypatch.setitem(REGISTRY, (COURSE, LESSON), [fn for fn, _ in rows])
        for fn, example in rows:
            monkeypatch.setitem(SKILL_EXAMPLES, (COURSE, LESSON, fn.__name__), example)

    return register


def slot(kind: str, level: str = "A") -> IdeaSlot:
    return IdeaSlot(LESSON, kind, services.slot_stages(level))


def test_idea_is_the_form_then_the_book_example(forms):
    forms((fake("first"), 2), (fake("second"), 2))
    assert form_idea(LESSON, "first") == "1.1:first" != form_idea("1.2", "first")
    assert example_idea(COURSE, LESSON, "first") == example_idea(COURSE, LESSON, "second") == "1.1:مثال 2"
    assert example_idea(COURSE, LESSON, "undeclared") == "1.1:undeclared"


def test_plan_keeps_the_only_form_of_a_later_slot_for_it(forms):
    """الموضوعي قبل المقالي في الورقة، وللمقالي صيغة واحدة تصلح للنوعين: لا يأخذها الموضوعي."""
    forms((fake("objective_only", essay=False), 1), (fake("both"), 2))
    plan = IdeaPlan(COURSE, [slot("mcq"), slot("essay")])
    assert plan.allowed(0) == Allowed(Stage("A"), frozenset({"objective_only"}))
    assert not plan.take(0, "objective_only")
    assert plan.allowed(1).names == {"both"}
    assert plan.cost() == (0, 0, 0)


def test_plan_prefers_another_example_then_another_form_of_the_same_example(forms):
    forms((fake("a1"), 1), (fake("a2"), 1), (fake("b"), 2))
    plan = IdeaPlan(COURSE, [slot("mcq"), slot("essay"), slot("essay")])
    plan.take(0, "a1")
    assert plan.allowed(1).names == {
        "a2",
        "b",
    }  # أيهما أُخذ بقي للأخيرة الآخر، والمثال المشترك مرة لا مفر منها
    plan.take(1, "b")
    assert plan.allowed(2).names == {"a2"}
    assert IdeaPlan(COURSE, [slot("mcq")], taken=[(LESSON, "a1")]).allowed(0).names == {"b"}


def test_plan_leaves_the_level_before_repeating_and_repeats_the_least_used(forms):
    forms((fake("easy", "K"), 1), (fake("hard", "R"), 2))
    plan = IdeaPlan(COURSE, [slot("mcq", "K"), slot("mcq", "K"), slot("mcq", "K")])
    assert plan.short() == [(LESSON, (0, 1, 2))] and plan.cost()[:2] == (1, 1)
    # خانتان بمستواهما: الثانية تأخذ صيغة جديدة من مستوى آخر ولا تكرر «easy»
    pair = IdeaPlan(COURSE, [slot("mcq", "K"), slot("mcq", "K")])
    assert pair.allowed(0) == Allowed(Stage("K"), frozenset({"easy"}))
    pair.take(0, "easy")
    assert pair.allowed(1) == Allowed(Stage(), frozenset({"hard"}))
    assert not pair.take(1, "hard")
    # ثلاث خانات وصيغتان: تكرار واحد لا مفر منه، بمستوى الخانة، والصيغة الأخرى تبقى لخانة
    assert plan.allowed(0).names == {"easy"}
    plan.take(0, "easy")
    assert plan.allowed(1) == Allowed(Stage("K"), frozenset({"easy"}))
    assert plan.take(1, "easy")
    assert plan.allowed(2) == Allowed(Stage(), frozenset({"hard"}))
    assert not plan.take(2, "hard")


def test_worksheet_plan_and_a_disabled_plan_restrict_nothing(forms):
    forms((fake("one"), 1), (fake("two"), 2))
    plan = IdeaPlan(COURSE, [slot("essay"), slot("essay")], taken=[(LESSON, "one")], distinct=False)
    assert plan.allowed(0) == plan.unplanned(0) == Allowed(Stage("A"), None)
    missing = IdeaPlan(COURSE, [slot("essay", "R")])
    assert missing.unplanned(0) == Allowed(Stage(), None)  # لا صيغة بمستوى الخانة: المرحلة التالية بلا قيد


def test_a_form_that_gives_nothing_new_leaves_the_slot_choices(forms):
    forms((fake("one"), 1), (fake("two"), 2))
    plan = IdeaPlan(COURSE, [slot("essay")], taken=[(LESSON, "one")])
    first = plan.allowed(0)
    assert first.names == {"two"}
    assert plan.exhausted(0, first) and plan.allowed(0).names == {"one"}
    assert not plan.exhausted(0, plan.allowed(0))


def test_generate_keeps_the_seed_choice_unless_the_plan_forbids_it(forms):
    forms((fake("one"), 1), (fake("two"), 2), (fake("three"), 3))
    for seed in range(30):
        free = generate(LESSON, random.Random(seed), course=COURSE)
        same = generate(
            LESSON, random.Random(seed), course=COURSE, allowed=frozenset({"one", "two", "three"})
        )
        narrowed = generate(LESSON, random.Random(seed), course=COURSE, allowed=frozenset({"one", "two"}))
        assert same == free and same.variant == free.variant
        assert narrowed.variant in {"one", "two"}
        if free.variant != "three":
            assert narrowed == free
