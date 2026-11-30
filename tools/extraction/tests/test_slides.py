"""مستخرج الشرائح النصية: قواميس مختلقة للمحلّل، وPDF يولّده الاختبار للقارئ والأمر. لا نص من مصدر حقيقي."""

import json
from pathlib import Path

import pytest

from tools.extraction import slides
from tools.extraction.slides import main, parse

W, H = 960, 540
MARK = "Zyqmark"


def ln(text, x, y, size=20, width=300, word2=None):
    line = {"text": text, "bbox": [x, y, x + width, y + size * 1.2], "size": size, "bold": False}
    if word2 is not None:
        line["word2"] = [word2, word2 + 8]
    return line


def page(*lines, cover=0.0, chars=None):
    total = sum(len("".join(line["text"].split())) for line in lines)
    return {
        "width": W,
        "height": H,
        "lines": list(lines),
        "images": int(cover > 0),
        "cover": cover,
        "chars": total if chars is None else chars,
    }


def one(*lines, options=None, **kw):
    return parse([page(*lines, **kw)], options)["slides"][0]


# ── المحلّل ──


def test_title_is_largest_font_in_top_band():
    slide = one(ln("small header", 40, 10, 14), ln("Big Title", 40, 60, 40), ln("huge body", 40, 300, 60))
    assert slide["title"] == "Big Title"
    assert [item["text"] for item in slide["items"]] == ["small header", "huge body"]


def test_wrapped_title_is_joined():
    slide = one(ln("A rather long", 40, 40, 40), ln("title here", 40, 90, 40), ln("body", 40, 250))
    assert slide["title"] == "A rather long title here"
    assert len(slide["items"]) == 1


def test_no_candidate_gives_null_title():
    slide = one(ln("body only", 40, 300))
    assert slide["title"] is None and slide["kind"] == "content"


def test_wrapped_line_joins_its_item_and_bullet_starts_another():
    slide = one(
        ln("• first item that", 60, 250, word2=80),
        ln("wraps around", 80, 275),
        ln("• second", 60, 300, word2=80),
        ln("plain far below", 80, 400),
    )
    assert [item["text"] for item in slide["items"]] == [
        "first item that wraps around",
        "second",
        "plain far below",
    ]


@pytest.mark.parametrize("direction", ["ltr", "rtl"])
def test_three_offsets_give_three_levels(direction):
    offsets = [60, 100, 140]
    lines = [
        ln(f"• level {i}", x if direction == "ltr" else W - x - 300, 200 + 60 * i)
        for i, x in enumerate(offsets)
    ]
    slide = one(*lines, options={"direction": direction})
    assert [item["level"] for item in slide["items"]] == [1, 2, 3]


def test_direction_is_inferred_and_reading_starts_from_its_side():
    parsed = parse([page(ln("يمين", 600, 300), ln("يسار", 40, 300))])
    assert parsed["direction"] == "rtl"
    assert [item["text"] for item in parsed["slides"][0]["items"]] == ["يمين", "يسار"]
    assert parse([page(ln("left", 40, 300))])["direction"] == "ltr"


@pytest.mark.parametrize(
    ("raw", "marker", "text"),
    [
        ("• alpha", "bullet", "alpha"),
        ("▪alpha", "bullet", "alpha"),
        ("◦ alpha", "bullet", "alpha"),
        ("– alpha", "bullet", "alpha"),
        ("§ alpha", "bullet", "alpha"),
        (" alpha", "bullet", "alpha"),
        ("1. alpha", "number", "alpha"),
        ("a) alpha", "number", "alpha"),
        ("(2) alpha", "number", "alpha"),
        ("1.5 alpha", "none", "1.5 alpha"),
        ("-5 alpha", "none", "-5 alpha"),
    ],
)
def test_markers_are_stripped(raw, marker, text):
    slide = one(ln(raw, 60, 300))
    assert slide["items"] == [{"level": 1, "marker": marker, "text": text}]
    assert slide["coverage"] == 1.0


def test_lone_bullet_line_joins_its_row():
    slide = one(ln("•", 60, 300, width=8), ln("after the glyph", 80, 300), ln("wrapped", 80, 325))
    assert slide["items"] == [{"level": 1, "marker": "bullet", "text": "after the glyph wrapped"}]
    assert slide["coverage"] == 1.0


def test_repeated_header_footer_and_printed_number():
    pages = [
        page(
            ln("Course header", 40, 5, 12),
            ln(f"Topic {word}", 40, 60, 36),
            ln(f"body {word}", 60, 250),
            ln(f"Lecture 7 page {n}", 40, 510, 10),
            ln(str(n), 900, 510, 10, width=20),
        )
        for n, word in enumerate(["red", "green", "blue"], start=1)
    ]
    result = parse(pages)["slides"]
    for n, slide in enumerate(result, start=1):
        assert (slide["furniture"], slide["printed"], len(slide["items"])) == (3, n, 1)
        assert slide["coverage"] == 1.0 and slide["status"] == "ok"


def test_single_page_has_no_repeated_furniture():
    assert one(ln("alone", 40, 300))["furniture"] == 0


def test_kinds():
    assert one(ln("Only a title", 40, 60, 40))["kind"] == "title"
    assert one(ln("Title", 40, 60, 40), cover=0.5)["kind"] == "figure"
    assert one(ln("Title", 40, 60, 40), ln("body", 40, 300), cover=0.1)["kind"] == "content"


def test_low_coverage_is_review():
    slide = one(ln("abcd", 40, 300), chars=8)
    assert (slide["coverage"], slide["status"]) == (0.5, "review")


def test_ok_slide_accounts_for_every_char():
    lines = [ln("Title", 40, 60, 40), ln("1. one", 60, 300), ln("9", 900, 510, 10)]
    slide = one(*lines)
    assert slide["status"] == "ok" and slide["chars"] == len("Title1.one9")
    assert slide["coverage"] == 1.0


# ── الأمر (لا يلزمه pymupdf) ──


def test_out_inside_repo_and_path_without_pdf(tmp_path, capsys):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")
    inside = Path(slides.__file__).parent / "_slides_out"
    assert main([str(pdf), "--out", str(inside)]) == 2
    assert not inside.exists()
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main([str(empty), "--out", str(tmp_path / "out")]) == 2
    assert "تعذّر" in capsys.readouterr().err


def test_unknown_option_key_is_an_error(tmp_path, capsys):
    out = tmp_path / "out"
    out.mkdir()
    (out / "slides.yaml").write_text("titel_band: 0.2\n", encoding="utf-8")
    (tmp_path / "a.pdf").write_bytes(b"x")
    assert main([str(tmp_path / "a.pdf"), "--out", str(out)]) == 2
    assert "titel_band" in capsys.readouterr().err


# ── القارئ والأمر بملف مولَّد ──


def make_pdf(path: Path, titles=("Alpha", "Bravo", "Charlie"), mark=MARK):
    pymupdf = pytest.importorskip("pymupdf")
    document = pymupdf.open()
    for n, title in enumerate(titles, start=1):
        sheet = document.new_page(width=W, height=H)
        sheet.insert_text((60, 80), f"{title} {mark}", fontsize=36)
        sheet.insert_text((60, 220), f"- point {title} {mark}", fontsize=20)
        sheet.insert_text((100, 270), f"1. nested {title}", fontsize=18)
        sheet.insert_text((900, 520), str(n), fontsize=10)
    document.save(path)
    document.close()
    return path


def run(capsys, *args):
    code = main([str(a) for a in args])
    captured = capsys.readouterr()
    assert MARK not in captured.out + captured.err
    return code, captured.out, captured.err


def outputs(out: Path):
    return {p.name: p.read_bytes() for p in sorted(out.iterdir())}


def test_extraction_schema_and_coverage(tmp_path, capsys):
    pymupdf = pytest.importorskip("pymupdf")
    pdf = make_pdf(tmp_path / "Chapter 5 Notes.pdf")
    out = tmp_path / "out"
    code, stdout, _ = run(capsys, pdf, "--out", out)
    assert code == 0 and stdout.count("\n") == 1
    summary = json.loads(stdout)
    with pymupdf.open(pdf) as document:
        expected = [len("".join(sheet.get_text().split())) for sheet in document]
    assert summary["per_file"] == [{"file": pdf.name, "chars": expected}]
    assert {k: v for k, v in summary.items() if k != "per_file"} == {
        "files": 1,
        "written": 1,
        "skipped": 0,
        "pages": 3,
        "slides": 3,
        "titled": 3,
        "untitled": 0,
        "items": 6,
        "chars": sum(expected),
        "review": 0,
    }
    data = json.loads((out / "chapter_5_notes.slides.json").read_text(encoding="utf-8"))
    assert list(data) == ["schema_version", "source", "chapter", "direction", "options", "slides"]
    assert list(data["source"]) == ["file", "sha256", "pages"]
    assert (data["chapter"], data["direction"], data["options"]) == (5, "ltr", slides.DEFAULTS)
    for n, slide in enumerate(data["slides"], start=1):
        assert list(slide) == [
            "n",
            "printed",
            "kind",
            "title",
            "items",
            "furniture",
            "chars",
            "images",
            "cover",
            "coverage",
            "status",
        ]
        assert (slide["n"], slide["printed"], slide["coverage"], slide["status"]) == (n, n, 1.0, "ok")
        assert [(i["level"], i["marker"]) for i in slide["items"]] == [(1, "bullet"), (2, "number")]
    index_text = (out / "slides_index.json").read_text(encoding="utf-8")
    assert MARK not in index_text
    assert list(json.loads(index_text)["files"][0]) == [
        "file",
        "sha256",
        "chapter",
        "pages",
        "slides",
        "titled",
        "items",
        "chars",
        "review",
    ]


def test_idempotence_force_and_changes(tmp_path, capsys):
    pdf = make_pdf(tmp_path / "a.pdf")
    out = tmp_path / "out"

    def counts(*extra):
        code, stdout, _ = run(capsys, pdf, "--out", out, *extra)
        assert code == 0
        summary = json.loads(stdout)
        return summary["written"], summary["skipped"]

    assert counts() == (1, 0)
    first = outputs(out)
    assert counts() == (0, 1) and outputs(out) == first
    assert counts("--force") == (1, 0) and outputs(out) == first
    make_pdf(pdf, titles=("Delta", "Echo"))
    assert counts() == (1, 0) and outputs(out) != first
    (out / "slides.yaml").write_text("title_band: 0.3\n", encoding="utf-8")
    assert counts() == (1, 0)
    assert counts() == (0, 1)


def test_check_reports_without_writing(tmp_path, capsys):
    folder = tmp_path / "src"
    folder.mkdir()
    make_pdf(folder / "one 1.pdf")
    make_pdf(folder / "two 2.pdf", titles=("Delta", "Echo"))
    out = tmp_path / "out"
    assert run(capsys, folder, "--out", out, "--check")[0] == 1 and not out.exists()
    code, stdout, _ = run(capsys, folder, "--out", out)
    assert code == 0 and json.loads(stdout)["written"] == 2
    assert sorted(outputs(out)) == ["one_1.slides.json", "slides_index.json", "two_2.slides.json"]
    assert len(json.loads((out / "slides_index.json").read_text(encoding="utf-8"))["files"]) == 2
    assert run(capsys, folder, "--out", out, "--check")[:2] == (0, "مطابق\n")
    (out / "two_2.slides.json").unlink()
    before = outputs(out)
    code, stdout, _ = run(capsys, folder, "--out", out, "--check")
    assert code == 1 and stdout.startswith("فروق: 1 ") and "ناتج غائب" in stdout
    assert outputs(out) == before
    make_pdf(folder / "one 1.pdf", titles=("Golf",))
    assert "تجزئة مختلفة" in run(capsys, folder, "--out", out, "--check")[1]


def test_failures_leak_no_text(tmp_path, capsys):
    pymupdf = pytest.importorskip("pymupdf")
    folder = tmp_path / "src"
    folder.mkdir()
    make_pdf(folder / "a.pdf")
    blank = pymupdf.open()
    blank.new_page(width=W, height=H)
    blank.save(folder / "b.pdf")
    blank.close()
    out = tmp_path / "out"
    code, _, stderr = run(capsys, folder, "--out", out)
    assert code == 2 and "b.pdf" in stderr and not out.exists()
    (folder / "b.pdf").write_bytes(MARK.encode())
    assert run(capsys, folder, "--out", out)[0] == 2
