"""أمر `init_course_lessons`: ملفات دروس عددية من `student_text.json` بكتاب مختلق ومجلد مقررات مؤقت، وعناوين من ملف معتمد."""

import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from apps.knowledge.domain.contract import MANIFEST, CourseMeta, read_course_dir
from apps.knowledge.domain.course_manifest import TitleCounts, merge_lessons, open_manifest
from apps.knowledge.models import BookExerciseLink
from apps.knowledge.services import load_contract

SLUG = "g98-fab-s2"
META = {"title": "مقرر مختلق", "grade": 12, "semester": 2, "academic_year": "2026-2027", "track": "علمي"}
SECRET = "كلمة-مزروعة-لا-تظهر"


def _entry(examples, rows, monotone=True):
    return {
        "examples": [{"number": n, "student_page": 10 + n, "printed_page": 100 + n} for n in examples],
        "try": {"value": rows, "source": "derived", "status": "review"},
        "monotone": monotone,
    }


def _record(*standards):
    return {"standards": {"value": list(standards), "source": "guide", "status": "ok"}}


@pytest.fixture
def book(tmp_path):
    folder = tmp_path / "book"
    (folder / "lessons").mkdir(parents=True)
    text = {
        "schema_version": 1,
        "lessons": {
            "4.1": _entry([1, 2], [{"example": 1, "exercises": [3, 1], "pages": [111]}]),
            "4.2": _entry([1], [], monotone=False),
        },
    }
    (folder / "student_text.json").write_text(json.dumps(text), encoding="utf-8")
    for code, standards in (("4_1", ("12A.4.1", "10.2.2")), ("4_2", ("12A.4.2",))):
        (folder / "lessons" / f"lesson_{code}.json").write_text(
            json.dumps(_record(*standards)), encoding="utf-8"
        )
    return folder


@pytest.fixture
def courses(tmp_path):
    return tmp_path / "courses"


def titles_file(tmp_path, drop=(), **over):
    data = {
        "schema_version": 1,
        "course": SLUG,
        "status": "approved",
        "approved": "اعتمده المالك",
        "lessons": {"4.1": "عنوان أول", "4.2": "عنوان ثانٍ"},
    }
    data.update(over)
    for key in drop:
        data.pop(key)
    path = tmp_path / "titles.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def run(book, courses, *extra, **over):
    out, err = StringIO(), StringIO()
    options = {**META, "source": str(book), "courses_dir": str(courses), **over}
    call_command("init_course_lessons", SLUG, *extra, stdout=out, stderr=err, **options)
    return out.getvalue(), err.getvalue()


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_new_course_is_valid_and_loads_with_guide_provenance(book, courses):
    out, _ = run(book, courses)
    target = courses / SLUG
    knowledge = read_course_dir(target)
    assert [ref.title for ref in knowledge.lessons] == ["الدرس 4.1", "الدرس 4.2"]
    assert all(ref.examinable and ref.unit == 4 for ref in knowledge.lessons)
    first = json.loads((target / "lessons/lesson_4_1.json").read_text(encoding="utf-8"))
    assert first["source"] == "extracted" and first["status"] == "draft"
    assert first["standards"] == ["12A.4.1"]  # معيار صف آخر سقط
    assert first["examples"] == [{"number": 1, "page": 101}, {"number": 2, "page": 102}]
    assert first["exercise_groups"] == [{"example": 1, "dok": 2, "exercises": [1, 3]}]
    assert "جديدة 2" in out and "4.2" in out  # الدرس غير الرتيب يُطبع رمزه
    assert "exercise_provenance" not in json.loads((target / "course.json").read_text(encoding="utf-8"))
    assert not list(target.glob("*.tmp")) and not list((target / "lessons").glob("*.tmp"))


@pytest.mark.django_db
def test_loader_writes_links_as_guide_and_unreviewed(book, courses):
    run(book, courses)
    load_contract(read_course_dir(courses / SLUG))
    links = BookExerciseLink.objects.filter(lesson__course__slug=SLUG)
    assert sorted(link.number for link in links) == [1, 3]
    assert {link.provenance for link in links} == {"guide"}
    assert all(link.reviewed_at is None for link in links)


def test_second_run_changes_nothing(book, courses, tmp_path):
    run(book, courses)
    before = snapshot(courses)
    out, _ = run(book, courses)
    assert snapshot(courses) == before
    assert "جديدة 0، محدَّثة 0، بلا تغيير 2" in out


def test_titles_replace_placeholders_and_keep_manual_edits(book, courses, tmp_path):
    run(book, courses)
    manifest_path = courses / SLUG / "course.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["lessons"][1]["title"] = "عنوان يدوي"
    manifest["lessons"][1]["examinable"] = False
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    out, _ = run(book, courses, titles_file=str(titles_file(tmp_path)))
    got = {r["code"]: r for r in json.loads(manifest_path.read_text(encoding="utf-8"))["lessons"]}
    assert got["4.1"]["title"] == "عنوان أول"
    assert got["4.2"]["title"] == "عنوان يدوي" and got["4.2"]["examinable"] is False
    assert "عناوين كُتبت 1، أُبقيت 1" in out
    assert "عنوان أول" not in out


def test_titles_on_new_course(book, courses, tmp_path):
    out, _ = run(book, courses, titles_file=str(titles_file(tmp_path)))
    titles = [r.title for r in read_course_dir(courses / SLUG).lessons]
    assert titles == ["عنوان أول", "عنوان ثانٍ"]
    assert "عناوين كُتبت 2، أُبقيت 0" in out


def test_rerun_with_same_titles_counts_nothing(book, courses, tmp_path):
    """العنوان القائم المطابق للمعتمد ليس «مُبقًى»: «أُبقيت» للمعدَّل يدويًا وحده."""
    path = str(titles_file(tmp_path))
    run(book, courses, titles_file=path)
    out, _ = run(book, courses, titles_file=path)
    assert "عناوين كُتبت 0، أُبقيت 0" in out


PLANTED = {"4.1": SECRET, "4.2": "ب"}


@pytest.mark.parametrize(
    "over, drop",
    [
        ({"status": "draft"}, ()),
        ({"course": "g1-other"}, ()),
        ({"schema_version": 2}, ()),
        ({"schema_version": True}, ()),
        ({"extra": 1}, ()),
        ({}, ("approved",)),
        ({"approved": "  "}, ()),
        ({"lessons": {"4.1": SECRET}}, ()),
        ({"lessons": {"4.1": SECRET, "4.2": "ب", "4.3": "ج"}}, ()),
        ({"lessons": {"4.1": SECRET, "4.2": "   "}}, ()),
        ({"lessons": {"4.1": "أ", "4.2": SECRET * 10}}, ()),
        ({"lessons": {"4.1": SECRET, "4.2": 5}}, ()),
    ],
)
def test_bad_titles_file_writes_nothing_and_never_echoes_a_title(book, courses, tmp_path, over, drop):
    over = {"lessons": PLANTED, **over}
    with pytest.raises(CommandError) as info:
        run(book, courses, titles_file=str(titles_file(tmp_path, drop=drop, **over)))
    assert not courses.exists()
    assert SECRET not in str(info.value)


def test_validation_errors_never_echo_a_title(book, courses):
    """`str(ValidationError)` يحمل قيمة المدخل (`input_value`، يقصّ الطويل فيُظهر أوله): عنوان المقرر الطويل، وعنوان درس
    يدوي طويل في `course.json` القائم. الرسالة سبب وموضع فقط، فلا يظهر حتى أول العنوان."""

    def clean(message):
        return "input_value" not in message and SECRET[:8] not in message

    with pytest.raises(CommandError) as info:
        run(book, courses, title=SECRET * 10)
    assert clean(str(info.value)) and "title" in str(info.value) and not courses.exists()
    run(book, courses)
    manifest_path = courses / SLUG / "course.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["lessons"][0]["title"] = SECRET * 10
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(CommandError) as info:
        run(book, courses)
    assert clean(str(info.value))


def test_missing_titles_file_writes_nothing(book, courses, tmp_path):
    with pytest.raises(CommandError):
        run(book, courses, titles_file=str(tmp_path / "absent.json"))
    assert not courses.exists()


def test_title_never_reaches_output_or_errors(book, courses, tmp_path):
    path = titles_file(tmp_path, lessons={"4.1": SECRET, "4.2": "ب"})
    out, err = run(book, courses, titles_file=str(path))
    assert SECRET not in out + err
    bad = titles_file(tmp_path, status="draft", lessons={"4.1": SECRET, "4.2": "ب"})
    with pytest.raises(CommandError) as info:
        run(book, courses, titles_file=str(bad))
    assert SECRET not in str(info.value)


def test_existing_lesson_file_keeps_text_and_practice_and_updates_numbers(book, courses):
    run(book, courses)
    path = courses / SLUG / "lessons/lesson_4_1.json"
    lesson = json.loads(path.read_text(encoding="utf-8"))
    lesson["objective"] = "هدف بصياغتنا"
    lesson["examples"] = [{"number": 1, "page": 7, "skill": "مهارة"}]  # المثال 2 غائب وصفحة 1 قديمة
    lesson["exercise_groups"] = [
        {"example": 1, "dok": 2, "exercises": [9]},
        {"example": 1, "dok": 2, "exercises": [20], "kind": "practice"},
    ]
    lesson["standards"] = ["12A.9.9"]
    path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    out, _ = run(book, courses)
    got = json.loads(path.read_text(encoding="utf-8"))
    assert got["objective"] == "هدف بصياغتنا" and got["standards"] == ["12A.9.9"]
    assert got["examples"] == [{"number": 1, "page": 101, "skill": "مهارة"}, {"number": 2, "page": 102}]
    assert {"example": 1, "dok": 2, "exercises": [1, 3]} in got["exercise_groups"]
    assert {"example": 1, "dok": 2, "exercises": [20], "kind": "practice"} in got["exercise_groups"]
    assert not any(row["exercises"] == [9] for row in got["exercise_groups"])
    assert "محدَّثة 1" in out


def test_stale_try_rows_drop_and_practice_rows_stay_byte_for_byte(book, courses):
    """درس بلا صفوف try في المصدر (4.2) يفقد صفوف try القديمة؛ وصف practice يبقى كما هو ولو تقاطع مع تمارين try."""
    run(book, courses)
    practice41 = {"example": 2, "dok": 1, "exercises": [3, 20], "kind": "practice"}  # 3 من صفوف try في 4.1
    practice42 = {"example": 1, "dok": 3, "exercises": [7], "kind": "practice"}
    for name, rows in (
        ("lesson_4_1.json", [{"example": 1, "dok": 2, "exercises": [1, 3]}, practice41]),
        ("lesson_4_2.json", [{"example": 1, "dok": 2, "exercises": [4]}, practice42]),
    ):
        path = courses / SLUG / "lessons" / name
        lesson = json.loads(path.read_text(encoding="utf-8"))
        lesson["exercise_groups"] = rows
        path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    run(book, courses)
    assert _lesson(courses, "lesson_4_1.json")["exercise_groups"] == [
        {"example": 1, "dok": 2, "exercises": [1, 3]},
        practice41,
    ]
    assert _lesson(courses, "lesson_4_2.json")["exercise_groups"] == [practice42]
    before = snapshot(courses)
    run(book, courses)
    assert snapshot(courses) == before


def test_lesson_whose_try_rows_vanish_loses_them(book, courses):
    run(book, courses)
    _edit_text(book, lambda lessons: lessons["4.1"]["try"].update(value=[]))
    run(book, courses)
    assert _lesson(courses, "lesson_4_1.json")["exercise_groups"] == []
    profiles = read_course_dir(courses / SLUG).profiles
    assert all(not p.exercise_groups for p in profiles if p.lesson == "4.1")


def _lesson(courses, name):
    return json.loads((courses / SLUG / "lessons" / name).read_text(encoding="utf-8"))


def test_shared_manifest_logic_rewrites_committed_courses_byte_for_byte():
    """منطق `course.json` المشترك (`build_course_index` و`init_course_lessons`) لا يغيّر بايتًا من ملفات المقررات المودَعة
    حين لا درس جديد ولا عنوان معتمد: الاستخراج من `build_course_index` لم يغيّر مخرجه. الجذر من مسار هذا الملف."""
    root = Path(__file__).resolve().parents[3] / "apps" / "knowledge" / "data" / "courses"
    files = sorted(root.glob(f"*/{MANIFEST}"))
    assert files
    for path in files:
        raw = path.read_bytes()
        existing = json.loads(raw)
        manifest = open_manifest(path.parent.name, existing, {})
        merged, counts = merge_lessons(
            manifest, CourseMeta(**manifest["course"]), [(r["code"], r["unit"]) for r in existing["lessons"]]
        )
        assert (json.dumps(merged, ensure_ascii=False, indent=2) + "\n").encode("utf-8") == raw, (
            path.parent.name
        )
        assert counts == TitleCounts()


def test_standard_from_other_grade_is_dropped_and_empty_existing_filled(book, courses):
    run(book, courses)
    path = courses / SLUG / "lessons/lesson_4_1.json"
    lesson = json.loads(path.read_text(encoding="utf-8"))
    lesson["standards"] = []
    path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    run(book, courses)
    assert json.loads(path.read_text(encoding="utf-8"))["standards"] == ["12A.4.1"]


def test_lesson_without_guide_record_fails(book, courses):
    (book / "lessons" / "lesson_4_2.json").unlink()
    with pytest.raises(CommandError, match="4.2"):
        run(book, courses)
    assert not courses.exists()


def _edit_text(book, change):
    path = book / "student_text.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data["lessons"])
    path.write_text(json.dumps(data), encoding="utf-8")


def test_example_without_printed_page_fails(book, courses):
    _edit_text(book, lambda lessons: lessons["4.1"]["examples"][1].update(printed_page=None))
    with pytest.raises(CommandError, match="4.1"):
        run(book, courses)
    assert not courses.exists()


def test_try_row_with_foreign_example_fails(book, courses):
    _edit_text(book, lambda lessons: lessons["4.2"]["try"]["value"].append({"example": 5, "exercises": [1]}))
    with pytest.raises(CommandError, match="4.2"):
        run(book, courses)
    assert not courses.exists()


@pytest.mark.parametrize(
    "row",
    [
        {"example": True, "exercises": [1]},  # True == 1 في بايثون
        {"example": 1, "exercises": [True]},
        {"example": 1, "exercises": ["3"]},
        {"example": 1, "exercises": [0]},
        {"example": 1, "exercises": "3"},
    ],
)
def test_try_row_with_non_integer_numbers_fails(book, courses, row):
    _edit_text(book, lambda lessons: lessons["4.1"]["try"]["value"].append(row))
    with pytest.raises(CommandError, match="4.1"):
        run(book, courses)
    assert not courses.exists()


def test_try_row_above_example_limit_fails(book, courses):
    def change(lessons):
        lessons["4.2"]["examples"].append({"number": 21, "student_page": 30, "printed_page": 121})
        lessons["4.2"]["try"]["value"].append({"example": 21, "exercises": [1]})

    _edit_text(book, change)
    with pytest.raises(CommandError, match="4.2"):
        run(book, courses)
    assert not courses.exists()


def test_bad_lesson_code_fails(book, courses):
    _edit_text(book, lambda lessons: lessons.update({"x.y": lessons.pop("4.2")}))
    with pytest.raises(CommandError, match="x.y"):
        run(book, courses)
    assert not courses.exists()


def test_contract_failure_writes_nothing_to_real_folder(book, courses):
    run(book, courses)
    orphan = courses / SLUG / "lessons" / "lesson_9_1.json"  # ملف معرفة لدرس خارج course.json: العقد يرفضه
    orphan.write_text(
        json.dumps({"lesson": "9.1", "source": "extracted", "status": "draft"}), encoding="utf-8"
    )
    _edit_text(
        book,
        lambda lessons: lessons["4.1"]["examples"].append(
            {"number": 3, "student_page": 20, "printed_page": 120}
        ),
    )
    before = snapshot(courses)
    with pytest.raises(CommandError):
        run(book, courses)
    assert snapshot(courses) == before


def test_written_lessons_have_no_text_fields(book, courses):
    run(book, courses)
    for path in (courses / SLUG / "lessons").glob("lesson_*.json"):
        lesson = json.loads(path.read_text(encoding="utf-8"))
        assert "exercises_total" not in lesson and "title_en" not in lesson
        for key in ("objective", "rationale", "motivation", "terms", "items", "templates", "objectives"):
            assert not lesson.get(key)
        assert all(set(e) <= {"number", "page"} for e in lesson["examples"])
