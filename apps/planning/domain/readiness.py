"""خريطة الجاهزية (M4.1، قرار المالك 2026-12-05): لكل خانة في جدول المواصفات ولكل شعبة نسبة الصحيح من نتائج البنود.

نقي بلا Django ولا قاعدة. الخانة تُقاس بنتائج درسها ومستواها (K/A/R كما يولّده المولّد الذي يملأ خانات الاختبار، ويحفظه
`ItemResult.level`)، والخانة بلا مستوى تُقاس بنتائج درسها كلها. نتائج البنود اختيار من متعدد، وخانة المقالي تُقاس بها من
درسها ومستواها نفسيهما، ونوع الخانة في الخريطة. الخانة التي لا نتيجة لها في شعبة «لم تُقَس» (`rate is None`) لا صفر.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .feedback import mastery_level


@dataclass(frozen=True)
class Cell:
    """خانة جدول المواصفات كما في `BlueprintItem`: السؤال وموضعه ودرسه ونوعه ودرجته ومستواه (الفارغ أي مستوى)."""

    question: int
    position: int
    lesson: str
    kind: str
    marks: int
    level: str | None


@dataclass(frozen=True)
class Tally:
    """نتائج شعبة في درس بمستوى واحد: عدد ما أُدخل وعدد الصحيح منه. المستوى الفارغ صف لم يُملأ مستواه بعد."""

    section: str
    lesson: str
    level: str | None
    correct: int
    total: int


@dataclass(frozen=True)
class Reading:
    """قياس خانة في شعبة: النسبة من 0 إلى 1، أو `None` حين لم تُقَس (لا نتيجة)."""

    correct: int
    total: int

    @property
    def rate(self) -> float | None:
        return self.correct / self.total if self.total else None

    @property
    def mastery(self) -> str | None:
        """فئة الإتقان بعتبتي حلقة ما بعد الحصة (`feedback.mastery_level`)، أو `None` حين لم تُقَس."""
        rate = self.rate
        return None if rate is None else mastery_level(rate)


@dataclass(frozen=True)
class CellReadiness:
    cell: Cell
    sections: dict[str, Reading]


def _counts(cell: Cell, tallies: Iterable[Tally], section: str) -> Reading:
    matched = [
        t
        for t in tallies
        if t.section == section and t.lesson == cell.lesson and (cell.level is None or t.level == cell.level)
    ]
    return Reading(sum(t.correct for t in matched), sum(t.total for t in matched))


def readiness(
    cells: Sequence[Cell], tallies: Iterable[Tally], sections: Sequence[str]
) -> list[CellReadiness]:
    """لكل خانة بترتيبها قياسها في كل شعبة من `sections` (الشعبة بلا نتيجة في الخانة تظهر «لم تُقَس»)."""
    tallies = [t for t in tallies if t.total]
    return [
        CellReadiness(cell, {section: _counts(cell, tallies, section) for section in sections})
        for cell in cells
    ]
