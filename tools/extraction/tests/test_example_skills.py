"""مرحلة `example_skills`: كتاب مختلق بمقاطع صغيرة و`ask` مختلق، بلا نموذج ولا خادم."""

from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path

import pytest

from apps.knowledge.domain.schemas import REPRESENTATIONS
from tools.extraction import example_skills, llama, reps, vision
from tools.extraction.__main__ import main

from .conftest import make_book

SECRET = "كلمة-مزروعة-لا-تظهر"
CLIPS = (
    "4.1_m1_p10.png",
    "4.1_m1_p11_cont.png",
    "4.1_m2_p12.png",
    "4.1_m10_p13.png",
    "4.2_m1_p20.png",
    "notes.png",
)


def toy(tmp_path: Path, **over):
    over.setdefault("example_skills", {"course": "g99-test-s2"})
    over.setdefault("dirs", {"examples_student": "clips"})
    book = make_book(tmp_path, {1: "غلاف"}, **over)
    (tmp_path / "clips").mkdir(exist_ok=True)
    for name in CLIPS:
        (tmp_path / "clips" / name).write_bytes(b"\x89PNG")
    return book


class Ask:
    """المهارة من `skill`؛ «جدول» أغلبية لا (نعم مرة من ثلاث)، و«جبري» أغلبية نعم، والبقية لا."""

    def __init__(self, skill: object = "يحسب مساحة تحت منحنى"):
        self.skill = skill
        self.calls: list[tuple[str, str]] = []

    def __call__(self, image, question, fmt):
        self.calls.append((image.name, question))
        if fmt == example_skills.SKILL:
            return {"skill": self.skill}
        seen = self.calls.count((image.name, question))
        if question == reps.QUESTIONS["table"]:
            return {"yes": seen % 3 == 1}
        if question == reps.QUESTIONS["base_algebra"]:
            return {"yes": seen % 3 != 1}
        return {"yes": False}


def go(book, ask, lessons=None, force=False):
    return example_skills.run(book, ask, example_skills.prepare(book, lessons, force))


def read(book):
    return json.loads(book.output("example_skills").read_text(encoding="utf-8"))


def test_first_clip_only_and_draft_shape(tmp_path):
    book = toy(tmp_path)
    ask = Ask()
    done = go(book, ask)
    assert {name for name, _ in ask.calls} == {
        "4.1_m1_p10.png",
        "4.1_m2_p12.png",
        "4.1_m10_p13.png",
        "4.2_m1_p20.png",
    }
    got = read(book)
    assert {k: got[k] for k in ("schema_version", "course", "status", "approved")} == {
        "schema_version": 1,
        "course": "g99-test-s2",
        "status": "draft",
        "approved": "",
    }
    assert list(got["lessons"]) == ["4.1", "4.2"] and list(got["lessons"]["4.1"]) == ["1", "2", "10"]
    assert got["lessons"]["4.1"]["1"] == {"skill": "يحسب مساحة تحت منحنى", "representations": ["جبري"]}
    assert done == {
        "lessons": 2,
        "asked": 4,
        "skipped": 0,
        "empty": 0,
        "representations": {"جدول": 0, "بياني": 0, "جبري": 4, "سياق": 0},
    }
    assert not list(tmp_path.glob("*.tmp"))


def test_every_representation_has_a_question():
    assert set(example_skills.REPRESENTATION_QUESTIONS) == set(REPRESENTATIONS)
    assert set(example_skills.REPRESENTATION_QUESTIONS.values()) <= set(reps.QUESTIONS)
    assert vision.MODEL_FOR["example_skills"] == "large"


def test_question_override(tmp_path):
    book = toy(tmp_path, example_skills={"course": "g99-test-s2", "questions": {"skill": "سؤال بديل"}})
    ask = Ask()
    go(book, ask)
    assert ("4.1_m1_p10.png", "سؤال بديل") in ask.calls


def test_second_run_asks_nothing_and_lessons_keeps_others(tmp_path):
    book = toy(tmp_path)
    go(book, Ask())
    before = book.output("example_skills").read_bytes()
    again = Ask("يجد قيمة")
    assert go(book, again)["skipped"] == 4
    assert again.calls == [] and book.output("example_skills").read_bytes() == before
    go(book, Ask("يجد قيمة"), lessons=["4.2"], force=True)
    got = read(book)["lessons"]
    assert got["4.2"]["1"]["skill"] == "يجد قيمة"
    assert got["4.1"]["1"]["skill"] == "يحسب مساحة تحت منحنى"


def test_approved_file_is_refused_and_force_returns_it_to_draft(tmp_path):
    book = toy(tmp_path)
    go(book, Ask())
    path = book.output("example_skills")
    path.write_text(json.dumps({**read(book), "status": "approved", "approved": "نعم"}), encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(example_skills.ExampleSkillsError):
        example_skills.prepare(book)
    assert path.read_bytes() == before
    go(book, Ask(), force=True)
    assert read(book)["status"] == "draft" and read(book)["approved"] == ""


@pytest.mark.parametrize("answer", ["", "   ", "ي" * 161, "يحل كما في صفحة 12", None, 5])
def test_bad_skill_is_empty_and_counted(tmp_path, answer):
    book = toy(tmp_path)
    done = go(book, Ask(answer), lessons=["4.2"])
    assert done["empty"] == 1
    assert read(book)["lessons"]["4.2"]["1"]["skill"] == ""


def _fake_server(monkeypatch, ask):
    started = []

    @contextmanager
    def serve(book, size):
        started.append(size)
        yield None

    monkeypatch.setattr(llama, "serve", serve)
    monkeypatch.setattr(llama, "asker", lambda server: ask)
    return started


def test_cli_prints_counts_only(tmp_path, monkeypatch, capsys):
    book = toy(tmp_path)
    started = _fake_server(monkeypatch, Ask(f"يحسب {SECRET}"))
    assert main([str(tmp_path), "example_skills", "--lessons", "4.1"]) == 0
    assert started == ["large"]
    out, err = capsys.readouterr()
    assert SECRET not in out + err and '"asked": 3' in out
    assert SECRET in book.output("example_skills").read_text(encoding="utf-8")
    assert list(read(book)["lessons"]) == ["4.1"]


def test_cli_refuses_before_starting_the_server(tmp_path, monkeypatch, capsys):
    book = toy(tmp_path)
    go(book, Ask(SECRET))
    book.output("example_skills").write_text(
        json.dumps({**read(book), "status": "approved"}), encoding="utf-8"
    )
    started = _fake_server(monkeypatch, Ask())
    assert main([str(tmp_path), "example_skills"]) == 8
    out, err = capsys.readouterr()
    assert started == [] and SECRET not in out + err


@pytest.mark.parametrize(
    "lessons",
    [
        [],
        [["4.1", {}]],
        {SECRET: {}},
        {"4.1": []},
        {"4.1": {SECRET: {"skill": "", "representations": []}}},
        {"4.1": {"01": {"skill": "", "representations": []}}},
        {"4.1": {"1": {"skill": SECRET}}},
        {"4.1": {"1": {"skill": 5, "representations": []}}},
        {"4.1": {"1": {"skill": "", "representations": [SECRET]}}},
        {"4.1": {"1": {"skill": "", "representations": ["جبري", "جبري"]}}},
    ],
)
def test_malformed_existing_file_is_refused_before_the_server(tmp_path, monkeypatch, capsys, lessons):
    book = toy(tmp_path)
    path = book.output("example_skills")
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "course": "g99-test-s2",
                "status": "draft",
                "approved": "",
                "lessons": lessons,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    before = path.read_bytes()
    started = _fake_server(monkeypatch, Ask())
    assert main([str(tmp_path), "example_skills"]) == 8
    out, err = capsys.readouterr()
    assert started == [] and path.read_bytes() == before
    assert "غير صالح" in err and SECRET not in out + err


def test_missing_course_is_a_clear_error(tmp_path, monkeypatch, capsys):
    toy(tmp_path, example_skills={})
    started = _fake_server(monkeypatch, Ask())
    assert main([str(tmp_path), "example_skills"]) == 8
    assert started == [] and "example_skills.course" in capsys.readouterr().err
