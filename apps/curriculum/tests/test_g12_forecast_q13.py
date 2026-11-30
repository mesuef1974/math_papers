"""توقع الثاني عشر بعد 0021: السؤال 13 بخمس خانات من الرسمية وحدها، ومستوى السؤالين 2 و7 متوسط."""

from collections import Counter
from importlib import import_module

import pytest
from django.apps import apps

from apps.curriculum.models import Blueprint, BlueprintItem
from apps.papers import services

SLUG = "g12-sci-s1-2026-27-forecast"
MIGRATION = import_module("apps.curriculum.migrations.0021_g12_forecast_q13_official")
SIX_Q13 = [
    (1, "2.1", 1, "A", True),
    (2, "2.5", 1, "A", False),
    (3, "3.1", 2, "A", False),
    (4, "3.2", 2, "R", True),
    (5, "3.3", 2, "A", False),
    (6, "3.5", 2, "R", False),
]
OFFICIAL_Q13 = [
    (1, "2.1", 1, "A", True),
    (2, "3.1", 2, "A", False),
    (3, "3.2", 2, "R", True),
    (4, "3.3", 3, "A", False),
    (5, "3.5", 2, "R", False),
]


def items():
    return BlueprintItem.objects.filter(blueprint__slug=SLUG).select_related("lesson__course")


def question_13():
    return [
        (i.position, i.lesson.code, i.marks, i.level, i.needs_graph)
        for i in items().filter(question_number=13).order_by("position")
    ]


def snapshot():
    return list(
        items()
        .order_by("question_number", "position")
        .values_list(
            "question_number", "position", "lesson_id", "kind", "marks", "level", "needs_graph", "group"
        )
    )


def lesson_marks():
    marks: Counter = Counter()
    for item in items():
        marks[item.lesson.code] += item.marks
    return marks


@pytest.mark.django_db
def test_forecast_slots_after_migration():
    blueprint = Blueprint.objects.get(slug=SLUG)
    assert question_13() == OFFICIAL_Q13
    assert {(i.kind, i.lesson.course_id) for i in items().filter(question_number=13)} == {
        ("essay", blueprint.course_id)
    }
    levels = {i.question_number: (i.lesson.code, i.level) for i in items().filter(question_number__in=[2, 7])}
    assert levels == {2: ("1.2", "A"), 7: ("3.1", "A")}
    marks = lesson_marks()
    assert sum(marks.values()) == blueprint.total_marks == 40
    assert (marks["2.5"], marks["3.3"]) == (1, 4)
    assert items().filter(needs_graph=True).count() == 5


@pytest.mark.django_db
def test_migration_is_repeatable_and_reversible():
    after = snapshot()
    MIGRATION.forward(apps, None)
    assert snapshot() == after

    MIGRATION.backward(apps, None)
    assert question_13() == SIX_Q13
    assert dict(items().filter(question_number__in=[2, 7]).values_list("question_number", "level")) == {
        2: "A",
        7: "A",
    }
    MIGRATION.forward(apps, None)
    assert snapshot() == after


@pytest.mark.django_db
@pytest.mark.parametrize("seed", range(10))
def test_exam_follows_forecast(seed):
    paper = services.build_exam(SLUG, seed)
    marks: Counter = Counter()
    graphs = 0
    for question in paper["questions"]:
        for part in question["parts"]:
            marks[part["lesson"]] += part["marks"]
            graphs += bool(part["graph"] or part["option_graphs"])
    assert marks == lesson_marks()
    assert paper["level_marks"] == {"K": 3, "A": 28, "R": 9}
    # الصيغة قد ترسم دون أن تطلب الخانة رسمًا، فخمس خانات الرسم حد أدنى للأجزاء المرسومة
    assert graphs >= 5
    assert len(paper["questions"][12]["parts"]) == 5
