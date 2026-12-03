"""بصمات ناتج بنك البنود وبنود الحصص، تُقارن بما قيس قبل فتح بوابة بنود الرسم (`gate_pins.py`).

من النصوص والأرقام وحدها لا إحداثيات الرسم (آخر منزلة منها تختلف بين الأنظمة). البصمة أول 64 بتًا رقمًا عشريًا: كاشف
الأسرار يعدّ السداسي الطويل سرًّا.
"""

import hashlib

from apps.papers.domain.item_bank import exit_ticket_named
from apps.planning.domain.check_items import period_items

SEEDS = range(10)
FIELDS = ("formative", "warmup", "exit", "open", "classwork")


def _digest(value: object) -> int:
    return int(hashlib.sha1(repr(value).encode("utf-8"), usedforsecurity=False).hexdigest()[:16], 16)


def _item(item):
    if item is None:
        return None
    options = tuple((o.text, o.correct, o.kind) for o in item.options)
    return item.lesson, item.example, item.variant, item.level, item.stem, options, item.graph is not None


def _question(question):
    if question is None:
        return None
    return question.example, question.seed, question.problem.stem, question.problem.answer


def ticket_digest(course: str, lesson: str, example: int) -> int:
    """ناتج بند صف بلا صيغة (الصيغة الأولى) للمثال على عشر بذور."""
    return _digest([_item(exit_ticket_named(course, lesson, example, seed=s)) for s in SEEDS])


def period_digests(prep) -> tuple[int, ...]:
    """بصمة لكل حقل من `FIELDS` للحصة: بنودها وأسئلتها وتمارين تدريبها الصفي بعد الحجز."""
    items = period_items(prep)
    return (
        _digest(sorted((n, _item(i)) for n, i in items.formative.items())),
        _digest([_item(i) for i in items.warmup]),
        _digest((_item(items.exit), items.exit_seed)),
        _digest((sorted((n, _question(q)) for n, q in items.open.items()), _question(items.exit_open))),
        _digest([(c.example, tuple(c.exercises)) for c in prep.classwork]),
    )
