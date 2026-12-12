"""الفترة برموز الكتاب في كل المخرجات (قرار المالك 2026-12-12): القوسان بـ \\left و\\right، فلا يكون «]» العاري ذرة
إغلاق في TeX تجعل الشرطة بعده طرحًا بمسافتيه في KaTeX وWord وPowerPoint. المصدر الواحد `interval()`."""

import random
import re
from functools import cache

import pytest

from apps.papers.domain.generators import REGISTRY
from apps.papers.domain.grade10_problems import interval
from apps.papers.word.builder import split_math
from apps.papers.word.omml import to_omml
from apps.planning.domain.check_items import text_lines
from apps.planning.domain.plain_math import plain_math

SEEDS = range(4)
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
# القوس المسبوق بـ \left أو \right وجذر \sqrt[n] لا يُعدّان عاريين
_BRACKET = re.compile(r"\\(?:left|right)\s*[\[\]]|\\sqrt\s*\[|[\[\]]")


def bare_intervals(latex: str) -> list[str]:
    """الأقواس المربعة العارية المتجاورة التي بينها فاصلة واحدة بطرفين غير فارغين، وفاتحها «]» أو مغلقها «[»."""
    found = [(m.group(), m.start(), m.end()) for m in _BRACKET.finditer(latex) if m.group() in "[]"]
    bad = []
    for (first, _, end), (second, start, _) in zip(found, found[1:], strict=False):
        between = latex[end:start]
        sides = between.split(",")
        if len(sides) == 2 and all(side.strip() for side in sides) and (first == "]" or second == "["):
            bad.append(first + between + second)
    return bad


def test_the_detector_catches_bare_intervals_only():
    assert bare_intervals("]-4,2[") == ["]-4,2["]
    assert bare_intervals("[-3,5[") == ["[-3,5["]
    assert bare_intervals(r"\left]-4,2\right[") == []
    assert bare_intervals("[0,1], [2,3]") == []
    assert bare_intervals(r"\left[F\right]_{1}^{3}") == []
    assert bare_intervals(r"\sqrt[3]{x}") == []


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ((-4, 2), r"\left]-4,2\right["),
        ((-3, 5, True, False), r"\left[-3,5\right["),
        ((-3, 5, True, True), r"\left[-3,5\right]"),
        ((-3, 5, False, True), r"\left]-3,5\right]"),
    ],
)
def test_interval_is_written_with_left_and_right(args, expected):
    assert interval(*args) == expected


def test_interval_word_math_keeps_the_dash_as_a_sign():
    from lxml import etree

    math = etree.fromstring(to_omml(interval(-4, 2)))
    delim = math.find(f".//{M}d")
    props = delim.find(f"{M}dPr")
    assert props.find(f"{M}begChr").get(f"{M}val") == "]"
    assert props.find(f"{M}endChr").get(f"{M}val") == "["
    first = "".join(delim.find(f"{M}e").itertext()).strip()
    assert first.startswith("−")


@cache
def generated_texts() -> tuple[tuple[str, str, int, str], ...]:
    out = []
    for (course, lesson), fns in sorted(REGISTRY.items()):
        for fn in fns:
            for seed in SEEDS:
                problem = fn(random.Random(seed))
                texts = (
                    problem.stem,
                    problem.stem_for("mcq"),
                    problem.answer,
                    *problem.wrong,
                    *problem.steps,
                )
                out.extend((f"{course}/{lesson}", fn.__name__, seed, t) for t in texts)
    return tuple(out)


def test_no_formula_writes_an_interval_with_bare_brackets():
    failures = []
    for where, name, seed, text in generated_texts():
        for _, _, math in (p for p in split_math(text) if p[0]):
            failures += [(where, name, seed, found, text) for found in bare_intervals(math)]
    assert not failures, f"{len(failures)}: {failures[:3]}"


def test_slide_measure_ignores_left_and_right():
    """قياس الشرائح لا يتغير: النص الجديد يساوي نصه بعد حذف \\left و\\right منه."""
    seen = 0
    for _, _, _, text in generated_texts():
        if not re.search(r"\\left\s*[\[\]]|\\right\s*[\[\]]", text):
            continue
        bare = re.sub(r"\\(?:left|right)\s*", "", text)
        assert plain_math(text) == plain_math(bare), text
        for chars in (24, 40):
            assert text_lines(text, chars) == text_lines(bare, chars), text
        seen += 1
    assert seen > 20
