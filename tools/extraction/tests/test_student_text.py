"""مرحلة student_text: قواميس مختلقة بلا pymupdf (القارئ وحده يُتخطى بدونه)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tools.extraction import student_text
from tools.extraction.__main__ import main
from tools.extraction.config import Book

from .conftest import make_book

WHITE = 0xFFFFFF
BLUE = 0x0000FF
SECRET = "كلمةمزروعة"
CFG: dict[str, Any] = {
    "offset": 8,
    "set": {},
    "badge_colors": [WHITE],
    "marker": "حاول أن تحل",
    "cap": 60,
    "max_example": 9,
    "columns": "auto",
    "column_pages": {},
    "gutter": {"band": [0.35, 0.65], "max_cross": 2, "min_fill": 0.25},
}


def line(text: str, y: float, x: float = 400, color: int = WHITE, w: float = 100) -> dict[str, Any]:
    return {"text": text, "bbox": [x, y, x + w, y + 20], "size": 10.0, "colors": [color]}


def page(*lines: dict[str, Any]) -> dict[str, Any]:
    return {"width": 600.0, "height": 800.0, "lines": list(lines)}


def tries(text: str) -> dict[str, Any]:
    return line(text, 0, color=BLUE, w=200)


def layout(*spans: tuple[str, int, int]) -> dict[str, Any]:
    return {"lessons": [{"id": i, "pages_pdf": [a, z]} for i, a, z in spans]}


def guide_pages(*counts: int) -> list[dict[str, Any]]:
    return [page(*(line(f"{k} مثال", 100 + 40 * k) for k in range(1, n + 1))) for n in counts]


def student_one_lesson() -> list[dict[str, Any]]:
    return [
        page(
            line("1 مثال", 100),
            line("حاول أن تحل التمرين 1", 200, color=BLUE, w=200),
            line("مثال 2", 300),
            line("حاول أن تحل التمرينين 3 و4", 400, color=BLUE, w=200),
        )
    ]


def test_badge_counts_both_orders_and_only_white() -> None:
    assert student_text.badge_number(line("1 مثال", 0), CFG) == 1
    assert student_text.badge_number(line("مثال 1", 0), CFG) == 1
    assert student_text.badge_number(line("12 مثال", 0), CFG) is None  # فوق examples.max
    assert student_text.badge_number(line("مثال 1", 0, color=BLUE), CFG) is None
    assert student_text.badge_number(line("مثال", 0), CFG) is None
    assert student_text.badge_number(line("مثال مثال", 0), CFG) is None
    assert student_text.badge_number(line("هذا مثال 1", 0), CFG) is None


def test_try_numbers_come_from_the_text_even_if_an_image_is_passed() -> None:
    pages = student_one_lesson()
    pages[0]["lines"][3]["image"] = object()  # لا قصّ ولا تعرّف
    got = student_text.parse(pages, CFG, layout(("4.1", 1, 1)), guide_pages(2))
    rows = got["lessons"]["4.1"]["try"]["value"]
    assert [r["exercises"] for r in rows] == [[1], [3, 4]]
    assert [r["example"] for r in rows] == [1, 2]
    assert got["lessons"]["4.1"]["unread"] == 0


def test_two_lessons_restart_from_one_and_rows_have_the_try_schema() -> None:
    pages = [
        *student_one_lesson(),
        page(line("1 مثال", 100), line("حاول أن تحل التمرين 5", 200, color=BLUE, w=200)),
    ]
    got = student_text.parse(pages, CFG, layout(("4.1", 1, 1), ("4.2", 2, 2)), guide_pages(2, 1))
    assert list(got["lessons"]) == ["4.1", "4.2"]
    second = got["lessons"]["4.2"]
    assert second["try"] == {
        "value": [{"example": 1, "exercises": [5], "pages": [2 - 8]}],
        "source": "derived",
        "status": "review",
    }
    assert second["examples"] == [{"number": 1, "student_page": 2, "printed_page": -6}]
    assert second["guide_badges"] == 1
    assert got["summary"] == {
        "lessons": 2,
        "examples": 3,
        "tries": 3,
        "unread": 0,
        "lessons_not_monotone": 0,
    }


def test_two_column_page_is_read_from_the_right() -> None:
    wide = {"text": "x", "size": 10.0, "colors": [BLUE]}
    right = [
        line("1 مثال", 300, x=400),
        line("حاول أن تحل التمرين 1", 500, x=360, color=BLUE, w=200),
        {**wide, "bbox": [360, 20, 580, 260]},
    ]
    left = [
        line("2 مثال", 100, x=100),
        line("حاول أن تحل التمرين 2", 200, x=40, color=BLUE, w=200),
        {**wide, "bbox": [40, 300, 250, 560]},
    ]
    got = student_text.parse([page(*left, *right)], CFG, layout(("4.1", 1, 1)), guide_pages(2))
    lesson = got["lessons"]["4.1"]
    assert [e["number"] for e in lesson["examples"]] == [1, 2]
    assert [r["exercises"] for r in lesson["try"]["value"]] == [[1], [2]]


def test_unreadable_try_line_is_counted() -> None:
    pages = [page(line("1 مثال", 100), line("حاول أن تحل التمرين", 200, color=BLUE, w=200))]
    got = student_text.parse(pages, CFG, layout(("4.1", 1, 1)), guide_pages(1))
    assert got["lessons"]["4.1"]["unread"] == 1
    assert got["summary"]["unread"] == 1


def test_lesson_count_mismatch_is_exit_six() -> None:
    with pytest.raises(student_text.StudentTextError) as caught:
        student_text.parse(student_one_lesson(), CFG, layout(("4.1", 1, 1), ("4.2", 2, 2)), guide_pages(2, 1))
    assert caught.value.code == 6
    assert "1" in str(caught.value) and "2" in str(caught.value)


def test_badge_count_mismatch_names_lesson_and_both_counts() -> None:
    with pytest.raises(student_text.StudentTextError) as caught:
        student_text.parse(student_one_lesson(), CFG, layout(("4.1", 1, 1)), guide_pages(3))
    assert caught.value.code == 6
    message = str(caught.value)
    assert "4.1" in message and "2" in message and "3" in message


def test_printed_page_from_offset_and_set_wins() -> None:
    pages = [page(line("1 مثال", 100), line("حاول أن تحل التمرين 1", 200, color=BLUE, w=200))] * 1
    cfg = {**CFG, "set": {1: 99}}
    got = student_text.parse(pages, cfg, layout(("4.1", 1, 1)), guide_pages(1))
    assert got["lessons"]["4.1"]["examples"][0]["printed_page"] == 99
    assert got["lessons"]["4.1"]["try"]["value"][0]["pages"] == [99]
    got = student_text.parse(pages, {**CFG, "offset": 0}, layout(("4.1", 1, 1)), guide_pages(1))
    assert got["lessons"]["4.1"]["examples"][0]["printed_page"] == 1


def test_no_offset_and_no_set_is_exit_two() -> None:
    with pytest.raises(student_text.StudentTextError) as caught:
        student_text.parse(
            student_one_lesson(), {**CFG, "offset": None}, layout(("4.1", 1, 1)), guide_pages(2)
        )
    assert caught.value.code == 2


def test_unknown_key_in_config_is_an_error(tmp_path: Path) -> None:
    assert student_text.errors({"student_text": {"offset": 8, "colour": 1}}) == [
        "student_text.colour: مفتاح مجهول"
    ]
    assert student_text.errors({"student_text": {"offset": "8"}})
    assert student_text.errors({"student_text": {"badge_colors": []}})
    assert student_text.errors({"student_text": {"offset": 8, "set": {"3": 5}}}) == []
    assert student_text.errors({}) == []
    with pytest.raises(ValueError, match="student_text"):
        make_book(tmp_path, {1: "x"}, student_text={"colour": 1})


# ── الأمر كاملًا بقارئ مزيَّف ──


def patch_reads(
    monkeypatch: pytest.MonkeyPatch, student: list[dict[str, Any]], guide: list[dict[str, Any]]
) -> None:
    reads = {"student.pdf": student, "guide.pdf": guide}
    monkeypatch.setattr(student_text, "read_pdf", lambda path: reads[path.name])


def setup_book(
    tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
    student: list[dict[str, Any]],
    guide: list[dict[str, Any]],
    **cfg: Any,
) -> Book:
    (tmp / "student.pdf").write_bytes(b"student")
    (tmp / "guide.pdf").write_bytes(b"guide")
    (tmp / "layout.json").write_text(json.dumps(layout(("4.1", 1, 1))), encoding="utf-8")
    book = make_book(
        tmp,
        {1: "x"},
        student_pdf={"dir": ".", "pattern": "student*.pdf"},
        pdf={"dir": ".", "pattern": "guide*.pdf"},
        student_text=cfg.get("student_text", {"offset": 8}),
    )
    patch_reads(monkeypatch, student, guide)
    return book


def test_two_runs_are_byte_identical_and_second_is_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    setup_book(tmp_path, monkeypatch, student_one_lesson(), guide_pages(2))
    assert main([str(tmp_path), "student_text"]) == 0
    first = (tmp_path / "student_text.json").read_bytes()
    out = capsys.readouterr().out
    assert '"examples": 2' in out
    data = json.loads(first)
    assert data["schema_version"] == 1 and data["book"] == "toy" and data["offset"] == 8
    assert data["source"]["pages"] == 1 and len(data["source"]["sha256"]) == 64
    assert data["lessons"]["4.1"]["try"]["status"] == "review"
    (tmp_path / "student_text.json").write_bytes(first)
    assert main([str(tmp_path), "student_text"]) == 0
    assert "تُخطيت" in capsys.readouterr().out
    assert main([str(tmp_path), "student_text", "--force"]) == 0
    assert (tmp_path / "student_text.json").read_bytes() == first


def test_mismatch_through_the_command_is_six_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    setup_book(tmp_path, monkeypatch, student_one_lesson(), guide_pages(3))
    assert main([str(tmp_path), "student_text"]) == 6
    assert not (tmp_path / "student_text.json").exists()
    assert "4.1" in capsys.readouterr().err


def test_missing_offset_through_the_command_is_two(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    setup_book(tmp_path, monkeypatch, student_one_lesson(), guide_pages(2), student_text={"set": {}})
    assert main([str(tmp_path), "student_text"]) == 2
    assert not (tmp_path / "student_text.json").exists()


def test_no_book_text_reaches_output_or_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    student = student_one_lesson()
    student[0]["lines"][1]["text"] += f" {SECRET}"
    student[0]["lines"].append(line(f"{SECRET} متن", 600, color=BLUE))
    setup_book(tmp_path, monkeypatch, student, guide_pages(2))
    assert main([str(tmp_path), "student_text"]) == 0
    captured = capsys.readouterr()
    assert SECRET not in captured.out + captured.err
    assert SECRET not in (tmp_path / "student_text.json").read_text(encoding="utf-8")
    bad = student_one_lesson()
    bad[0]["lines"][1]["text"] += f" {SECRET}"
    bad[0]["lines"].append(line("3 مثال", 650))
    patch_reads(monkeypatch, bad, guide_pages(2))
    assert main([str(tmp_path), "student_text", "--force"]) == 6
    assert SECRET not in "".join(capsys.readouterr())


def test_pymupdf_reader_returns_plain_dicts(tmp_path: Path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    path = tmp_path / "doc.pdf"
    with pymupdf.open() as document:
        sheet = document.new_page(width=659, height=830)
        sheet.insert_text((60, 100), "ABC 1", fontsize=10, color=(1, 1, 1))
        document.save(path)
    pages = student_text.read_pdf(path)
    assert pages[0]["width"] == 659.0 and pages[0]["height"] == 830.0
    only = pages[0]["lines"][0]
    assert only["text"] == "ABC 1" and only["size"] == 10.0 and only["colors"] == [WHITE]
    assert len(only["bbox"]) == 4
