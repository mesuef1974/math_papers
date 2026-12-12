"""الفاصل بين معادلتين في Word (قرار المالك 2026-12-12): النص الذي لا حرف فيه ولا رقم يُكتب rtl في الفقرة rtl وإلا
نقله Word عن موضعه («$f(x)=x^2$ $6$ وحدات» تظهر «6f(x)=x²»)."""

import random
import re

from docx import Document

from apps.papers.domain.generators import REGISTRY
from apps.papers.word.builder import rich, split_math

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
SAMPLES = (
    "$f(x)=x^2$ $6$ وحدات",
    "$a=1$ $b=2$",
    "$a=1$, $b=2$",
    "$p$ ($q$) $r$",
    "$a=1$ = $b=2$",
)


def run_text(run) -> str:
    return "".join(t.text or "" for t in run.iter(f"{W}t"))


def neutral_gaps(paragraph) -> list:
    """التشغيلات التي بلا حرف ولا رقم وبين معادلتين متتاليتين (عنصرا m:oMath في الفقرة)."""
    children = list(paragraph._p)
    gaps = []
    for i, child in enumerate(children):
        if child.tag != f"{M}oMath":
            continue
        j = i + 1
        run = []
        while j < len(children) and children[j].tag == f"{W}r":
            run.append(children[j])
            j += 1
        if j < len(children) and children[j].tag == f"{M}oMath":
            gaps += [r for r in run if not any(ch.isalnum() for ch in run_text(r))]
    return gaps


def write(texts, rtl=True):
    doc = Document()
    paragraphs = [rich(doc, text, room_cm=17.0, rtl=rtl) for text in texts]
    return paragraphs


def is_rtl(run) -> bool:
    return run.find(f"{W}rPr/{W}rtl") is not None


def generated_pairs() -> list[str]:
    out = set()
    for fns in REGISTRY.values():
        for fn in fns:
            problem = fn(random.Random(1))
            for text in (problem.stem, problem.answer, *problem.wrong, *problem.steps):
                parts = split_math(text)
                for before, middle, after in zip(parts, parts[1:], parts[2:], strict=False):
                    if (
                        before[0]
                        and after[0]
                        and not middle[0]
                        and not any(ch.isalnum() for ch in middle[2])
                        and re.search(r"\S|\s", middle[2])
                    ):
                        out.add(text)
    return sorted(out)


def test_neutral_gap_between_equations_is_rtl():
    texts = [*SAMPLES, *generated_pairs()]
    assert len(texts) > len(SAMPLES)
    gaps = 0
    for paragraph in write(texts):
        for run in neutral_gaps(paragraph):
            gaps += 1
            assert is_rtl(run), run_text(run)
    assert gaps >= len(SAMPLES)


def test_ltr_paragraph_and_surrounding_text_are_unchanged():
    for paragraph in write(SAMPLES, rtl=False):
        assert all(not is_rtl(r) for r in neutral_gaps(paragraph))
    point, word = write(["$y=4$.", "العدد ($x=3$)"])
    assert [(run_text(r), is_rtl(r)) for r in point._p.findall(f"{W}r")] == [(".", False)]
    assert [(run_text(r), is_rtl(r)) for r in word._p.findall(f"{W}r")] == [("العدد (", True), (")", False)]
