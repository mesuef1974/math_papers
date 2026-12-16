"""رسم الإجابة لسؤال «مثّل بيانيًا»: السؤال بشبكة فارغة، ورسم الإجابة يرافق الجزء إلى المفتاح وحده (الشاشة وWord)، ولا يدخل ورقة الطالب ولا الشرائح (التي تعرض السؤال بشبكته)."""

import functools
import io
import random
from dataclasses import replace
from types import SimpleNamespace

import pytest
from docx import Document

from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import BlueprintItem
from apps.papers import services
from apps.papers.api import PartOut
from apps.papers.domain import grade10_graph_problems as drawn
from apps.papers.domain.generators import REGISTRY, skill_example
from apps.papers.domain.graphs import is_number_line
from apps.papers.domain.item_bank import open_problems
from apps.papers.tests.test_docx import M, W, sample_payload
from apps.papers.word.builder import build_docx
from apps.planning.domain import lesson_package
from apps.planning.domain.check_items import PeriodItems

DRAWINGS = (
    ("1.2", drawn.draw_vertex_form),
    ("1.3", drawn.draw_standard_form),
    ("2.1", drawn.solve_equation_by_graphing),
    ("2.2", drawn.draw_factored_form),
    ("2.8", drawn.solve_system_by_graphing),
    ("2.9", drawn.draw_solution_on_number_line),
    ("2.10", drawn.draw_circle_from_equation),
)


def essay_part(problem, lesson):
    slot = services.PartSlot("", lesson, "درس", BlueprintItem.Kind.ESSAY, 4, problem.level)
    return services.render_part(problem, slot, random.Random(1))


@pytest.mark.parametrize(("lesson", "generator"), DRAWINGS)
def test_drawing_variant_is_registered_asks_on_an_empty_grid_and_answers_with_a_graph(lesson, generator):
    assert generator in REGISTRY[(GRADE10_SLUG, lesson)]
    for seed in range(60):
        problem = generator(random.Random(seed))
        grid = problem.graph
        assert grid["window"] == problem.answer_graph["window"] and not grid["curves"] and not grid["dots"]
        assert not problem.option_graphs and not problem.wrong
        assert grid.get("kind") == problem.answer_graph.get("kind") and not grid.get("intervals")
        if is_number_line(problem.answer_graph):
            assert problem.answer_graph["intervals"]
        else:
            assert problem.answer_graph["curves"] and problem.answer_graph["dots"]
        assert not problem.mcq_ok and problem.essay_ok


@pytest.mark.django_db
def test_part_carries_the_answer_graph_only_when_the_problem_has_one(loaded_courses):
    problem = drawn.draw_vertex_form(random.Random(4))
    part = essay_part(problem, "1.2")
    assert part["graph"]["curves"] == [] and part["answer_graph"] == problem.answer_graph
    plain = essay_part(drawn.vertex_and_axis_from_graph(random.Random(4)), "1.3")
    assert "answer_graph" not in plain  # المفتاح يُضاف حين يوجد فقط: بصمات الأوراق القديمة لا تتغير


@pytest.mark.django_db
def test_part_schema_keeps_the_answer_graph_for_saving_and_printing(loaded_courses):
    problem = drawn.solve_system_by_graphing(random.Random(2))
    out = PartOut.model_validate(essay_part(problem, "2.8")).dict()
    assert out["graph"]["curves"] == [] and out["graph"]["dots"] == []
    assert len(out["answer_graph"]["curves"]) == 2
    assert [tuple(dot[:2]) for dot in out["answer_graph"]["dots"]] == [
        tuple(dot[:2]) for dot in problem.answer_graph["dots"]
    ]
    old = {k: v for k, v in essay_part(problem, "2.8").items() if k != "answer_graph"}
    assert PartOut.model_validate(old).dict()["answer_graph"] is None  # ورقة محفوظة قبل الحقل


@pytest.mark.parametrize(("lesson", "generator"), DRAWINGS)
def test_open_questions_take_a_drawing_but_not_a_given_graph(monkeypatch, lesson, generator):
    """«مثّل بيانيًا» سؤال مفتوح بشبكته؛ والسؤال ذو الرسم المعطى (بلا رسم إجابة) يبقى خارج الأسئلة المفتوحة."""
    example = skill_example(GRADE10_SLUG, lesson, generator.__name__)
    asked = [problem for problem, _ in open_problems(GRADE10_SLUG, lesson, example, seed="s")]
    assert generator.__name__ in {problem.variant for problem in asked}
    assert all(problem.graph is None or problem.answer_graph for problem in asked)

    @functools.wraps(generator)
    def given(rng):
        return replace(generator(rng), answer_graph=None)

    monkeypatch.setitem(REGISTRY, (GRADE10_SLUG, lesson), [given])
    assert not list(open_problems(GRADE10_SLUG, lesson, example, seed="s"))


def test_each_drawing_question_gets_its_own_blank_grid():
    first, second = (drawn.draw_vertex_form(random.Random(seed)) for seed in (1, 2))
    assert first.graph == second.graph and first.graph is not second.graph
    first.graph["curves"].append("x")
    assert second.graph["curves"] == []


@pytest.mark.parametrize(("lesson", "generator"), DRAWINGS)
def test_lesson_package_takes_a_question_that_needs_a_drawn_answer(monkeypatch, lesson, generator):
    """مفتاح الباقة يعرض رسم الإجابة (المرحلة 5)، فتدخلها الصيغة بشبكتها الفارغة."""
    monkeypatch.setitem(lesson_package.REGISTRY, (GRADE10_SLUG, lesson), [generator])
    monkeypatch.setattr(lesson_package, "items_seed", lambda prep: "s")
    monkeypatch.setattr(lesson_package, "split_check_questions", lambda prep, items: ([], ()))
    prep = SimpleNamespace(course=GRADE10_SLUG, lesson=lesson, practice_examples=())
    items = PeriodItems(formative={}, exit=None)
    composer = lesson_package._Composer(prep, items, ())
    n = skill_example(GRADE10_SLUG, lesson, generator.__name__)
    example = SimpleNamespace(n=n, page=None, conceptual=True)
    levels = lesson_package.LOW_LEVELS + lesson_package.HIGH_LEVELS
    entry = composer.generated(lesson_package.CLASSWORK, example, levels)
    assert entry.variant == generator.__name__ and entry.problem.answer_graph


def drawings(data: bytes) -> int:
    return len(Document(io.BytesIO(data)).element.body.findall(f".//{W}drawing"))


def test_word_key_draws_the_answer_graph_and_the_student_sheet_does_not(client):
    graph = drawn.draw_vertex_form(random.Random(4)).answer_graph
    payload = sample_payload(client, "worksheet", show_key=True)
    before = drawings(build_docx(payload))
    payload["papers"][0]["questions"][0]["parts"][0]["answer_graph"] = graph
    assert drawings(build_docx(payload)) == before + 1
    assert drawings(build_docx({**payload, "show_key": False})) == drawings(
        build_docx({**sample_payload(client, "worksheet"), "show_key": False})
    )


def test_word_question_with_an_empty_grid_has_no_function_caption(client):
    problem = drawn.draw_vertex_form(random.Random(4))
    payload = sample_payload(client, "worksheet")
    part = payload["papers"][0]["questions"][0]["parts"][0]
    part["graph"] = {**problem.graph, "label": "g"}
    named = Document(io.BytesIO(build_docx(payload))).element.body
    part["graph"] = problem.graph
    blank = Document(io.BytesIO(build_docx(payload))).element.body

    def math_text(body) -> str:
        return "".join(t.text or "" for t in body.iter(f"{M}t")).replace(" ", "")

    assert "y=g(x)" in math_text(named)
    assert "y=(x)" not in math_text(blank)
    assert len(blank.findall(f".//{W}drawing")) == len(named.findall(f".//{W}drawing"))


@pytest.mark.django_db
def test_part_schema_reads_a_graph_saved_before_number_lines_as_a_plane_graph(loaded_courses):
    part = essay_part(drawn.vertex_and_axis_from_graph(random.Random(4)), "1.3")
    assert "kind" not in part["graph"] and "intervals" not in part["graph"]
    out = PartOut.model_validate(part).dict()["graph"]
    assert out["kind"] == "plane" and out["intervals"] == []


@pytest.mark.django_db
def test_number_line_keys_survive_rendering_and_the_part_schema(loaded_courses):
    problem = drawn.draw_solution_on_number_line(random.Random(2))
    out = PartOut.model_validate(essay_part(problem, "2.9")).dict()
    assert out["graph"]["kind"] == out["answer_graph"]["kind"] == "number_line"
    assert out["graph"]["intervals"] == []
    assert [list(i) for i in out["answer_graph"]["intervals"]] == problem.answer_graph["intervals"]
    choice = drawn.number_line_of_quadratic_inequality(random.Random(2))
    slot = services.PartSlot("", "2.9", "درس", BlueprintItem.Kind.MCQ, 1, choice.level)
    shown = PartOut.model_validate(services.render_part(choice, slot, random.Random(1))).dict()
    assert {option["kind"] for option in shown["option_graphs"]} == {"number_line"}


def test_word_key_draws_the_number_line_answer_and_the_student_sheet_does_not(client):
    problem = drawn.draw_solution_on_number_line(random.Random(4))
    payload = sample_payload(client, "worksheet", show_key=True)
    part = payload["papers"][0]["questions"][0]["parts"][0]
    part["graph"], part["options"] = problem.graph, []
    sheet_only = drawings(build_docx({**payload, "show_key": False}))
    without_answer = drawings(build_docx(payload))
    part["answer_graph"] = problem.answer_graph
    assert drawings(build_docx(payload)) == without_answer + 1
    assert drawings(build_docx({**payload, "show_key": False})) == sheet_only
