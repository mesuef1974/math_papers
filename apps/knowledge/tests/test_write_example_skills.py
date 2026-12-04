"""أمر `write_example_skills`: مقرر مختلق في مجلد مقررات مؤقت وملف مهارات مختلق."""

import json
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.knowledge.domain.contract import read_course_dir
from apps.knowledge.management.commands.init_course_lessons import _dump
from apps.knowledge.services import load_contract

from .fabricated_course import FAKE, write_fake_course

SECRET = "كلمة-مزروعة-لا-تظهر"


@pytest.fixture
def courses(tmp_path):
    root = tmp_path / "courses"
    folder = write_fake_course(root)
    manifest = json.loads((folder / "course.json").read_text(encoding="utf-8"))
    manifest["lessons"].append({"code": "4.2", "title": "درس ثانٍ", "unit": 4, "examinable": True})
    (folder / "course.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    second = {
        "lesson": "4.2",
        "source": "extracted",
        "status": "draft",
        "examples": [{"number": 1, "page": 9}],
    }
    (folder / "lessons" / "lesson_4_2.json").write_text(json.dumps(second), encoding="utf-8")
    lesson = folder / "lessons" / "lesson_4_1.json"
    data = json.loads(lesson.read_text(encoding="utf-8"))
    data["exercise_groups"].append({"example": 1, "dok": 1, "exercises": [8], "kind": "practice"})
    lesson.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return root


def document(**over):
    data = {
        "schema_version": 1,
        "course": FAKE,
        "status": "approved",
        "approved": "اعتمده المالك",
        "lessons": {
            "4.1": {
                "1": {"skill": " يحسب مساحة ", "representations": ["جبري", "بياني"]},
                "2": {"skill": "يجد قيمة", "representations": []},
            }
        },
    }
    data.update(over)
    return data


def entry(skill=SECRET, representations=("جبري",), **extra):
    return {"4.1": {"1": {"skill": skill, "representations": list(representations), **extra}}}


def run(courses, tmp_path, data):
    path = tmp_path / "skills.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    out, err = StringIO(), StringIO()
    call_command(
        "write_example_skills",
        FAKE,
        skills_file=str(path),
        courses_dir=str(courses),
        stdout=out,
        stderr=err,
    )
    return out.getvalue(), err.getvalue()


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def lesson(courses, name="lesson_4_1.json"):
    return json.loads((courses / FAKE / "lessons" / name).read_text(encoding="utf-8"))


@pytest.mark.django_db
def test_writes_skill_and_representations_only(courses, tmp_path):
    before, files = lesson(courses), snapshot(courses)
    out, _ = run(courses, tmp_path, document())
    got = lesson(courses)
    assert got["examples"] == [
        {"number": 1, "page": 5, "skill": "يحسب مساحة", "representations": ["جبري", "بياني"]},
        {"number": 2, "page": 6, "skill": "يجد قيمة", "representations": []},
    ]
    assert {k: v for k, v in got.items() if k != "examples"} == {
        k: v for k, v in before.items() if k != "examples"
    }
    changed = {name for name, raw in snapshot(courses).items() if files[name] != raw}
    assert changed == {f"{FAKE}/lessons/lesson_4_1.json"}
    assert "دروس محدَّثة 1، بلا تغيير 0" in out and "أمثلة كُتبت 2، بلا تغيير 0" in out
    load_contract(read_course_dir(courses / FAKE))


def test_second_run_changes_nothing(courses, tmp_path):
    run(courses, tmp_path, document())
    before = snapshot(courses)
    out, _ = run(courses, tmp_path, document())
    assert snapshot(courses) == before
    assert "دروس محدَّثة 0، بلا تغيير 1" in out and "أمثلة كُتبت 0، بلا تغيير 2" in out


@pytest.mark.parametrize(
    "over, drop",
    [
        ({"extra": 1}, None),
        ({}, "approved"),
        ({}, "status"),
        ({"schema_version": 2}, None),
        ({"schema_version": True}, None),
        ({"course": "g1-other"}, None),
        ({"status": "draft"}, None),
        ({"approved": "  "}, None),
        ({"lessons": []}, None),
        ({"lessons": {"9.9": entry()["4.1"]}}, None),
        ({"lessons": {SECRET: {}}}, None),
        ({"lessons": {"4.1": {"7": entry()["4.1"]["1"]}}}, None),
        ({"lessons": {"4.1": {"01": entry()["4.1"]["1"]}}}, None),
        ({"lessons": entry(extra=SECRET)}, None),
        ({"lessons": {"4.1": {"1": {"skill": SECRET}}}}, None),
        ({"lessons": entry(skill="  ")}, None),
        ({"lessons": entry(skill=5)}, None),
        ({"lessons": entry(skill=SECRET * 10)}, None),
        ({"lessons": entry(skill=f"{SECRET} صفحة 12")}, None),
        ({"lessons": entry(representations=[SECRET])}, None),
        ({"lessons": entry(representations=["جبري", "جبري"])}, None),
        ({"lessons": {**entry(), "4.2": {"1": {"skill": "", "representations": []}}}}, None),
    ],
)
def test_bad_file_writes_nothing_and_never_echoes_a_skill(courses, tmp_path, over, drop):
    data = document(**{"lessons": entry(), **over})
    if drop:
        del data[drop]
    before = snapshot(courses)
    with pytest.raises(CommandError) as info:
        run(courses, tmp_path, data)
    assert snapshot(courses) == before
    assert SECRET[:8] not in str(info.value)


def test_unchanged_lesson_keeps_its_bytes_on_the_first_run(courses, tmp_path):
    """درس كتبه `init_course_lessons` وقيمه مطابقة للملف لا يُعاد كتابته، فبايتاته كما هي من أول تشغيل."""
    path = courses / FAKE / "lessons" / "lesson_4_1.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["examples"] = [
        {**data["examples"][0], "skill": "يحسب مساحة", "representations": ["جبري", "بياني"]},
        {**data["examples"][1], "skill": "يجد قيمة", "representations": []},
    ]
    path.write_bytes(_dump(data, 1))
    before = snapshot(courses)
    out, _ = run(courses, tmp_path, document())
    assert snapshot(courses) == before
    assert "دروس محدَّثة 0، بلا تغيير 1" in out and "أمثلة كُتبت 0، بلا تغيير 2" in out


@pytest.mark.parametrize(
    "broken",
    [{"source": "extracted", "examples": []}, [], {"lesson": "4.2", "examples": [{"page": 9}]}],
)
def test_malformed_lesson_file_is_a_command_error(courses, tmp_path, broken):
    (courses / FAKE / "lessons" / "lesson_4_2.json").write_text(json.dumps(broken), encoding="utf-8")
    before = snapshot(courses)
    with pytest.raises(CommandError, match="lesson_4_2.json") as info:
        run(courses, tmp_path, document(lessons=entry()))
    assert snapshot(courses) == before
    assert SECRET[:8] not in str(info.value)


def test_missing_file_writes_nothing(courses, tmp_path):
    before = snapshot(courses)
    with pytest.raises(CommandError, match="absent.json") as info:
        call_command(
            "write_example_skills",
            FAKE,
            skills_file=str(tmp_path / "absent.json"),
            courses_dir=str(courses),
        )
    assert snapshot(courses) == before
    assert SECRET[:8] not in str(info.value)


def test_skill_never_reaches_output(courses, tmp_path, capsys):
    out, err = run(courses, tmp_path, document(lessons=entry()))
    streams = capsys.readouterr()
    assert SECRET not in out + err + streams.out + streams.err
    assert lesson(courses)["examples"][0]["skill"] == SECRET
