"""صيغ الدروس 3.3 إلى 3.5 برسم معطى: ثبات الصيغ النصية بعد استخراج دوالها المشتركة."""

import hashlib
import math
import random
from dataclasses import replace

import pytest

from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import BlueprintItem
from apps.papers import services
from apps.papers.api import PartOut
from apps.papers.domain import grade10_problems
from apps.papers.domain.figure_layout import triangle_layout
from apps.papers.domain.generators import ERROR_SPOTTING, REGISTRY
from apps.papers.domain.grade10_graph_problems import segment_from_parallel_figure, solutions_read_from_graph
from apps.papers.domain.graphs import LABEL_CHAR_WIDTH, TRIANGLE_SIDE, Triangle, TriangleFigure
from apps.papers.domain.item_bank import bank, usable
from apps.papers.tests.test_answer_graph import drawings
from apps.papers.tests.test_docx import sample_payload
from apps.papers.word.builder import build_docx
from apps.papers.word.graph_png import render_graph

LESSONS = ("3.3", "3.4", "3.5")


def stable(value):
    """الأعداد العشرية بتسع منازل: آخر منزلة من الجيب وجيب التمام تختلف بين مكتبات الأنظمة."""
    if isinstance(value, float):
        return round(value, 9)
    if isinstance(value, dict):
        return {key: stable(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(stable(item) for item in value)
    if isinstance(value, list):
        return [stable(item) for item in value]
    return value


def text_digest(fn) -> int:
    """بصمة ناتج الصيغة على 50 بذرة (أول 64 بتًا رقمًا عشريًا: كاشف الأسرار يعدّ السداسي الطويل سرًّا)."""
    rows = []
    for seed in range(50):
        p = fn(random.Random(seed))
        extra = (p.wrong, p.wrong_kinds) if hasattr(p, "wrong_kinds") else (p.wrong_step, p.correct_step)
        rows.append(repr(stable((p.stem, p.answer, p.steps, p.level, p.check, extra))))
    joined = "\n".join(rows).encode("utf-8")
    return int(hashlib.sha1(joined, usedforsecurity=False).hexdigest()[:16], 16)


def text_variants():
    for registry in (REGISTRY, ERROR_SPOTTING):
        for lesson in LESSONS:
            for fn in registry[(GRADE10_SLUG, lesson)]:
                if fn.__module__.endswith("grade10_problems"):
                    yield fn


# حُسبت من الشيفرة قبل استخراج الدوال المشتركة. بصمة similarity_statement_with_altitude وحدها فيها أعداد
# عشرية (ساقا الزاوية)، فأُعيد حسابها بعد تقريبها في stable والناتج نفسه مطابق لما قبل الاستخراج.
PINNED = {
    "triangle_similarity_criterion": 6667787916216983593,
    "missing_side_in_similar_triangles": 7209129127007788403,
    "perimeter_of_similar_triangle": 14557771271790276186,
    # أُعيد قياسها بعد قرار معامل الواحد (2026-12-07): «$x=3$» بدل «$1x=3$» في خطوة الحل لست بذور، والباقي كما هو
    "side_from_similar_triangles_algebraic": 12086258205290405254,
    "height_from_shadows": 5951369037985700645,
    "similarity_statement_with_altitude": 13004567357929391971,
    "leg_from_projection": 7768208833900036463,
    "segment_from_similar_right_triangles": 8430802576274075155,
    "altitude_as_geometric_mean": 4972780565735096704,
    "altitude_from_two_legs": 6669851617663552922,
    "geometric_mean_in_context": 17889061519741327535,
    "segment_from_parallel_line": 15539763432974331661,
    "midsegment_length": 3917324640198883583,
    "parallel_line_with_whole_side": 12197648592796314149,
    "medial_triangle_perimeter": 15183693458659562360,
    "parallel_line_find_x": 191017939812888847,
    "parallel_lines_two_transversals": 12745729023625617774,
    "spot_error_in_perimeter_of_similar_triangle": 1324172468020087535,
    "spot_error_in_leg_from_projection": 11456775974854854761,
    "spot_error_in_side_cut_by_parallel": 15825988729091594864,
}


@pytest.mark.parametrize("fn", list(text_variants()), ids=lambda fn: fn.__name__)
def test_text_variants_are_unchanged(fn):
    assert text_digest(fn) == PINNED[fn.__name__]


def test_text_digest_ignores_the_last_digit_of_a_decimal(monkeypatch):
    """ساقا الزاوية من الجيب وجيب التمام: منزلتهما الأخيرة على Linux غيرها على Windows."""
    fn = grade10_problems.similarity_statement_with_altitude
    exact = grade10_problems.legs_for_angle
    monkeypatch.setattr(
        grade10_problems, "legs_for_angle", lambda *args: tuple(math.nextafter(v, 2) for v in exact(*args))
    )
    assert text_digest(fn) == PINNED[fn.__name__]


def figure_variants(lesson):
    return [fn for fn in REGISTRY[(GRADE10_SLUG, lesson)] if fn.__module__.endswith("grade10_graph_problems")]


def test_each_lesson_has_its_figure_variants_after_the_text_ones():
    assert [len(figure_variants(lesson)) for lesson in LESSONS] == [4, 3, 4]
    for lesson in LESSONS:
        pool = REGISTRY[(GRADE10_SLUG, lesson)]
        drawn = figure_variants(lesson)
        assert pool[-len(drawn) :] == drawn  # فلا يتغير بند بطاقة الخروج الافتراضي


@pytest.mark.parametrize("lesson", LESSONS)
def test_objective_figure_variants_enter_the_item_bank_with_their_figure(lesson):
    drawn = {fn.__name__ for fn in figure_variants(lesson) if usable(fn)}
    items = bank(GRADE10_SLUG, lesson)
    assert {item.variant for item in items if item.graph is not None} == drawn


def test_problems_that_differ_only_in_the_figure_have_different_fingerprints():
    first = segment_from_parallel_figure(random.Random(1))
    other = next(
        p
        for seed in range(2, 50)
        if (p := segment_from_parallel_figure(random.Random(seed))).stem == first.stem
    )
    assert other.graph["figure"] != first.graph["figure"]
    assert other.fingerprint != first.fingerprint and other.key != first.key
    assert replace(first, graph=other.graph).fingerprint == other.fingerprint


def test_problem_without_a_figure_keeps_its_old_key():
    problem = solutions_read_from_graph(random.Random(1))
    assert problem.key == f"{problem.stem}|{problem.graph['curves'][:1]}|{problem.graph['dots']}"


@pytest.mark.django_db
@pytest.mark.parametrize("lesson", LESSONS)
def test_paper_with_a_figure_question_passes_the_schema_and_builds_in_word(client, loaded_courses, lesson):
    generator = figure_variants(lesson)[-1]
    problem = replace(generator(random.Random(3)), variant=generator.__name__)
    slot = services.PartSlot(
        "", lesson, "درس", BlueprintItem.Kind.ESSAY, 4, problem.level, course=GRADE10_SLUG
    )
    part = PartOut.model_validate(services.render_part(problem, slot, random.Random(1))).dict()
    assert part["graph"]["figure"] == PartOut.model_validate(part).dict()["graph"]["figure"]
    payload = sample_payload(client, "worksheet", show_key=True)
    target = payload["papers"][0]["questions"][0]["parts"][0]
    target.update(part, graph=None)
    before = drawings(build_docx(payload))
    target["graph"] = part["graph"]
    assert drawings(build_docx(payload)) > before  # الورقة ومعها key_pages
    assert render_graph(part["graph"], compact=True)[0].startswith(b"\x89PNG")


@pytest.mark.parametrize("args", [("D", "B", 4), ("A", "D", 1), ("D", "D", 1), ("D", "C", 1)])
def test_part_ticks_reject_what_is_not_a_part_of_a_side(args):
    with pytest.raises(ValueError):
        nested().mark_part_congruent(*args)


def test_part_ticks_are_drawn_with_the_cuts():
    figure = nested().mark_part_congruent("D", "B", 2).as_dict()["figure"]
    assert figure["cuts"]["ticks"] == [{"side": ["D", "B"], "count": 2}]
    layout = triangle_layout(figure["triangles"], TRIANGLE_SIDE, LABEL_CHAR_WIDTH, figure["cuts"])
    assert len(layout["cuts"]["ticks"]) == 2


def nested() -> TriangleFigure:
    big = Triangle(("A", 0, 4), ("B", 0, 0), ("C", 6, 0))
    small = Triangle(("A", 0, 4), ("D", 0, 2), ("E", 3, 2))
    return TriangleFigure.nested(big, small)
