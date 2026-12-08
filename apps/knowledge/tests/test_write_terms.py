"""أمر `write_terms`: مقرر مختلق في مجلد مقررات مؤقت ومصدر مختلق (سجلات `lessons/` فيه مصطلحات مختلقة)."""

import json
import shutil
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.knowledge.domain import contract
from apps.knowledge.domain.contract import read_course_dir
from apps.knowledge.services import load_contract

from .fabricated_course import FAKE, write_fake_course

SECRET = "كلمة-مزروعة-لا-تظهر"
OK_PAIRS = [{"ar": "دالة", "en": "function"}, {"ar": "اشتقاق", "en": "derivative"}]
HELD = {"ar": SECRET, "en": "held"}
CORRECTED = {"ar": "مكاملة", "en": "integration"}  # مصطلح المراجعة بهجاء اعتمده المالك


def record(value, held=()):
    return {"vocabulary": {"value": value, "terms_review": list(held), "status": "review"}}


@pytest.fixture
def courses(tmp_path):
    root = tmp_path / "courses"
    folder = write_fake_course(root)
    manifest = json.loads((folder / "course.json").read_text(encoding="utf-8"))
    for code in ("4.2", "4.3"):
        manifest["lessons"].append({"code": code, "title": f"درس {code}", "unit": 4, "examinable": True})
        data = {
            "lesson": code,
            "source": "extracted",
            "status": "draft",
            "examples": [{"number": 1, "page": 9}],
        }
        (folder / "lessons" / f"lesson_{code.replace('.', '_')}.json").write_text(
            json.dumps(data), encoding="utf-8"
        )
    (folder / "course.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return root


@pytest.fixture
def source(tmp_path):
    folder = tmp_path / "book" / "lessons"
    folder.mkdir(parents=True)
    # 4.1: مصطلحان ok ومصطلح review؛ 4.2: review وحده؛ 4.3: بلا سجل
    (folder / "lesson_4_1.json").write_text(
        json.dumps(record([*OK_PAIRS, HELD], [SECRET]), ensure_ascii=False), encoding="utf-8"
    )
    (folder / "lesson_4_2.json").write_text(
        json.dumps(record([HELD], [SECRET]), ensure_ascii=False), encoding="utf-8"
    )
    return tmp_path / "book"


def run(courses, source, ours=None, course=FAKE):
    out = StringIO()
    call_command(
        "write_terms", course, source=str(source), ours_file=ours, courses_dir=str(courses), stdout=out
    )
    return out.getvalue()


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def lesson(courses, code="4.1"):
    name = f"lesson_{code.replace('.', '_')}.json"
    return json.loads((courses / FAKE / "lessons" / name).read_text(encoding="utf-8"))


def ours_file(tmp_path, **over):
    data = {
        "schema_version": 1,
        "course": FAKE,
        "status": "approved",
        "approved": "اعتمده المالك",
        # 4.2: مصطلح المراجعة الوحيد بهجائه المعتمد؛ 4.3 بلا سجل في الكتاب: صياغتنا
        "lessons": {
            "4.2": [CORRECTED],
            "4.3": [{"ar": "تكامل", "en": "integral"}, {"ar": "مساحة", "en": "area"}],
        },
    }
    data.update(over)
    path = tmp_path / "terms_ours.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(path)


@pytest.mark.django_db
def test_writes_ok_terms_only_and_touches_no_other_field(courses, source):
    before, files = lesson(courses), snapshot(courses)
    out = run(courses, source)
    got = lesson(courses)
    assert got["terms"] == OK_PAIRS  # مصطلح review لا يدخل
    assert {k: v for k, v in got.items() if k != "terms"} == before
    assert {n for n, raw in snapshot(courses).items() if files[n] != raw} == {
        f"{FAKE}/lessons/lesson_4_1.json"
    }
    assert "terms" not in lesson(courses, "4.2") and "terms" not in lesson(courses, "4.3")
    assert "دروس 1 (من الكتاب 1، من الملف المعتمد 0)، مصطلحات 2" in out
    assert "دروس محدَّثة 1، بلا تغيير 0" in out and "بلا مصطلح ok: 2 (4.2، 4.3)" in out
    assert SECRET not in out and "دالة" not in out
    load_contract(read_course_dir(courses / FAKE))


def test_second_run_changes_nothing(courses, source):
    run(courses, source)
    before = snapshot(courses)
    out = run(courses, source)
    assert snapshot(courses) == before
    assert "دروس محدَّثة 0، بلا تغيير 1" in out


def test_no_ok_terms_anywhere_is_an_error_and_writes_nothing(courses, tmp_path):
    folder = tmp_path / "empty" / "lessons"
    folder.mkdir(parents=True)
    (folder / "lesson_4_1.json").write_text(json.dumps(record([HELD], [SECRET])), encoding="utf-8")
    before = snapshot(courses)
    with pytest.raises(CommandError, match="لا مصطلحات في المصدر"):
        run(courses, tmp_path / "empty")
    assert snapshot(courses) == before


def test_invalid_lesson_file_fails_before_writing(courses, source):
    path = courses / FAKE / "lessons" / "lesson_4_2.json"
    path.write_text(json.dumps({"lesson": "4.2", "source": "extracted", "unknown": 1}), encoding="utf-8")
    before = snapshot(courses)
    with pytest.raises(CommandError):
        run(courses, source)
    assert snapshot(courses) == before


def test_derived_index_course_is_byte_identical_and_keeps_every_term(tmp_path, source):
    """مقرر الفهرس المشتق: `terms.json` كما كان بايتًا ببايت، بكل المصطلحات حتى ما في terms_review."""
    root = tmp_path / "real"
    shutil.copytree(contract.COURSES_DIR / "g10-s1", root / "g10-s1")
    code = json.loads((root / "g10-s1" / "index.json").read_text(encoding="utf-8"))["lessons"][0]["lesson"]
    (source / "lessons" / f"lesson_{code.replace('.', '_')}.json").write_text(
        json.dumps(record([*OK_PAIRS, HELD], [SECRET]), ensure_ascii=False), encoding="utf-8"
    )
    expected = {"schema_version": 1, "lessons": {code: [*OK_PAIRS, HELD]}}
    out = run(root, source, course="g10-s1")
    assert (root / "g10-s1" / "terms.json").read_bytes() == (
        json.dumps(expected, ensure_ascii=False, indent=1) + "\n"
    ).encode("utf-8")
    assert out.strip() == "g10-s1: 1 درسًا، 3 مصطلحًا"
    with pytest.raises(CommandError, match="--ours"):
        run(root, source, ours="x.json", course="g10-s1")


@pytest.mark.django_db
def test_approved_file_adds_review_terms_and_fills_lessons_without_book_terms(courses, source, tmp_path):
    out = run(courses, source, ours_file(tmp_path))
    assert lesson(courses)["terms"] == OK_PAIRS
    assert lesson(courses, "4.2")["terms"] == [CORRECTED]
    assert lesson(courses, "4.3")["terms"] == [
        {"ar": "تكامل", "en": "integral"},
        {"ar": "مساحة", "en": "area"},
    ]
    assert "دروس 3 (من الكتاب 1، من الملف المعتمد 2)" in out and "بلا مصطلح ok: 0" in out
    assert "تكامل" not in out and "مكاملة" not in out
    before = snapshot(courses)
    assert "دروس محدَّثة 0، بلا تغيير 3" in run(courses, source, ours_file(tmp_path))
    assert snapshot(courses) == before
    load_contract(read_course_dir(courses / FAKE))


@pytest.mark.django_db
def test_approved_review_term_follows_the_book_terms_of_its_lesson(courses, source, tmp_path):
    run(courses, source, ours_file(tmp_path, lessons={"4.1": [CORRECTED]}))
    assert lesson(courses)["terms"] == [*OK_PAIRS, CORRECTED]


def test_lesson_whose_book_terms_are_all_ok_takes_nothing_from_the_file(courses, source, tmp_path):
    (source / "lessons" / "lesson_4_1.json").write_text(
        json.dumps(record(OK_PAIRS), ensure_ascii=False), encoding="utf-8"
    )
    before = snapshot(courses)
    with pytest.raises(CommandError, match="0 على الأكثر"):
        run(courses, source, ours_file(tmp_path, lessons={"4.1": [CORRECTED]}))
    assert snapshot(courses) == before


BAD = {
    "not_approved": ({"status": "draft"}, "لم يُعتمد"),
    "no_approval_text": ({"approved": "  "}, "بلا نص اعتماد"),
    "other_course": ({"course": "g1-other"}, "لمقرر آخر"),
    "extra_key": ({"note": "x"}, "مفاتيح"),
    "missing_key": ({"approved": None}, "مفاتيح"),
    "version": ({"schema_version": 2}, "إصدار"),
    "lessons_not_dict": ({"lessons": []}, "قاموس دروس"),
    "bad_code": ({"lessons": {SECRET: [{"ar": "أ", "en": "a"}]}}, "رمز درس"),
    "unknown_lesson": ({"lessons": {"9.9": [{"ar": "أ", "en": "a"}]}}, "ليس من دروس المقرر"),
    "version_float": ({"schema_version": 1.0}, "إصدار"),
    "more_than_review_terms": (
        {"lessons": {"4.1": [{"ar": "أ", "en": "a"}, {"ar": "ب", "en": "b"}]}},
        "مصطلحات المراجعة",
    ),
    "duplicate_of_book_term": (
        {"lessons": {"4.1": [{"ar": "دالة", "en": "function"}]}},
        "مكرر مع مصطلحات الكتاب",
    ),
    "empty_list": ({"lessons": {"4.2": []}}, "قائمة غير فارغة"),
    "empty_ar": ({"lessons": {"4.2": [{"ar": " ", "en": "a"}]}}, "مصطلح فارغ"),
    "empty_en": ({"lessons": {"4.2": [{"ar": "أ", "en": ""}]}}, "مصطلح فارغ"),
    "entry_keys": ({"lessons": {"4.2": [{"ar": "أ", "en": "a", "def": "x"}]}}, "ar وen وحدهما"),
    "not_text": ({"lessons": {"4.2": [{"ar": 1, "en": "a"}]}}, "نصان"),
    "unsafe": ({"lessons": {"4.2": [{"ar": "أ", "en": "see Savvas book"}]}}, "الكتاب الخام"),
    "duplicate": ({"lessons": {"4.2": [{"ar": "أ", "en": "a"}, {"ar": "أ", "en": "b"}]}}, "مكرر"),
}


@pytest.mark.parametrize("name", list(BAD))
def test_ours_rejections_write_nothing_and_never_echo_values(courses, source, tmp_path, name):
    over, reason = BAD[name]
    data = {
        "schema_version": 1,
        "course": FAKE,
        "status": "approved",
        "approved": "اعتمده المالك",
        "lessons": {"4.2": [{"ar": "تكامل", "en": "integral"}]},
    }
    data.update(over)
    data = {k: v for k, v in data.items() if v is not None}
    path = tmp_path / "terms_ours.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    before = snapshot(courses)
    with pytest.raises(CommandError) as error:
        run(courses, source, str(path))
    assert reason in str(error.value) and SECRET not in str(error.value)
    assert snapshot(courses) == before


def test_ours_file_missing_or_not_json_is_rejected(courses, source, tmp_path):
    before = snapshot(courses)
    with pytest.raises(CommandError):
        run(courses, source, str(tmp_path / "absent.json"))
    garbage = tmp_path / "garbage.json"
    garbage.write_text("{", encoding="utf-8")
    with pytest.raises(CommandError):
        run(courses, source, str(garbage))
    assert snapshot(courses) == before
