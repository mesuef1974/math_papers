"""بنك الأسئلة التشخيصية: بنود موضوعية بمشتتات موسومة بنوع الخطأ، وبطاقة الخروج، واسترجاع متباعد متناوب.

منطق نقي بلا Django: يقرأ مولّدات `generators.REGISTRY` ولا يخترع مسائل. كل مشتتّ يحمل نوع الخطأ الذي ولّده
(`Problem.wrong_kinds` الموسوم داخل المولّد)، فاختيار الطالب لخيار خاطئ يكشف سوء فهمه بلا تصنيف آلي بعدي.
حتمي من (المقرر، الدرس، الصيغة، البذرة): البند نفسه يعود نفسه، وتتبدل الأعداد بتبدّل البذرة.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass, replace

from .answer_positions import balanced_positions
from .generators import (
    ERROR_KINDS,
    REGISTRY,
    Generator,
    Problem,
    skill_example,
    variant_profile,
)
from .prerequisites import LESSON as PREREQUISITE_LESSON
from .prerequisites import PREREQUISITES

OPTION_COUNT = 4  # الصحيح وثلاثة مشتتات


class ItemBankError(LookupError):
    """لا بند يطابق الطلب."""


@dataclass(frozen=True)
class Option:
    text: str
    correct: bool
    kind: str | None  # مفتاح من ERROR_KINDS للمشتتّ، وNone للصحيح
    graph: dict | None = None  # رسم الخيار («اختر الرسم الصحيح»)، ونصه حينها فارغ

    @property
    def misconception(self) -> str | None:
        return ERROR_KINDS[self.kind] if self.kind else None


@dataclass(frozen=True)
class Item:
    course: str
    lesson: str
    variant: str
    example: int | None  # مثال الكتاب الذي تقيس مهارته الصيغة
    level: str
    stem: str
    options: tuple[Option, ...]
    steps: tuple[str, ...]
    fingerprint: str
    graph: dict | None = None

    @property
    def option_graphs(self) -> tuple[dict, ...]:
        """رسوم الخيارات بترتيبها؛ فارغة لبند نصّي الخيارات."""
        return tuple(option.graph for option in self.options if option.graph is not None)

    @property
    def answer_index(self) -> int:
        return next(i for i, option in enumerate(self.options) if option.correct)

    def diagnose(self, index: int) -> str | None:
        """سوء الفهم الذي يكشفه اختيار هذا الخيار، أو None إن كان صحيحًا."""
        return self.options[index].misconception


def usable(fn: Generator) -> bool:
    """صيغة تعطي بندًا موضوعيًا: خياراته نصوص أو رسوم، ولو برسم معطى (مستوى أو خط أعداد أو شكل هندسي)."""
    _, mcq_ok, _, _ = variant_profile(fn)
    return mcq_ok


def _rng(course: str, lesson: str, name: str, seed: int, index: int) -> random.Random:
    return random.Random(f"{course}|{lesson}|{name}|{seed}|{index}")  # noqa: S311 — بذور ثابتة لا أمنية


def build_item(
    problem: Problem, *, course: str, example: int | None, position: int, rng: random.Random
) -> Item:
    """يحوّل مسألة موسومة إلى بند، والصحيح في الموضع `position` والمشتتات مخلوطة في الباقي."""
    if not problem.wrong:
        raise ItemBankError(f"{problem.lesson}/{problem.variant}: لا خيارات")
    if len(problem.wrong_kinds) != len(problem.wrong):
        raise ItemBankError(f"{problem.lesson}/{problem.variant}: مشتتات بلا وسم")
    # «اختر الرسم الصحيح»: أول الرسوم هو الصحيح، والرسم يلازم خياره في الخلط ونصه فارغ
    graphs = problem.option_graphs or (None,) * (len(problem.wrong) + 1)
    texts = ("",) * len(graphs) if problem.option_graphs else (problem.answer, *problem.wrong)
    wrong = [
        Option(text, False, kind, graph)
        for text, kind, graph in zip(texts[1:], problem.wrong_kinds, graphs[1:], strict=True)
    ]
    rng.shuffle(wrong)
    options = [*wrong]
    options.insert(position, Option(texts[0], True, None, graphs[0]))
    return Item(
        course=course,
        lesson=problem.lesson,
        variant=problem.variant,
        example=example,
        level=problem.level,
        stem=problem.stem_for("mcq"),
        options=tuple(options),
        steps=problem.steps,
        fingerprint=problem.fingerprint,
        graph=problem.graph,
    )


def _generate(course: str, lesson: str, fn: Generator, seed: int, index: int) -> Problem:
    return replace(fn(_rng(course, lesson, fn.__name__, seed, index)), variant=fn.__name__)


def _items(course: str, picks: Sequence[tuple[str, Generator, int]], seed: int) -> list[Item]:
    """يبني بنودًا من (درس، صيغة، رقم) بمواضع صحيح متوازنة لا تتكدس على رمز واحد."""
    positions = balanced_positions(len(picks), OPTION_COUNT, random.Random(f"{course}|pos|{seed}"))  # noqa: S311
    items = []
    for (lesson, fn, index), position in zip(picks, positions, strict=True):
        problem = _generate(course, lesson, fn, seed, index)
        rng = _rng(course, lesson, fn.__name__, seed, index + 10_000)
        example = skill_example(course, lesson, fn.__name__)
        items.append(build_item(problem, course=course, example=example, position=position, rng=rng))
    return items


def _distinct(course: str, lesson: str, fn: Generator, seed: int, count: int) -> list[int]:
    """أرقام توليد تعطي مسائل مختلفة النص، حتى لا يتكرر البند في البنك."""
    seen: set[str] = set()
    indexes: list[int] = []
    for index in range(count * 8):
        problem = _generate(course, lesson, fn, seed, index)
        if problem.key not in seen:
            seen.add(problem.key)
            indexes.append(index)
        if len(indexes) == count:
            break
    return indexes


def bank(course: str, lesson: str, *, per_variant: int = 3, seed: int = 0) -> list[Item]:
    """بنك الدرس: لكل صيغة موضوعية `per_variant` بنودًا مختلفة، بمواضع إجابة متوازنة."""
    fns = [fn for fn in REGISTRY.get((course, lesson), []) if usable(fn)]
    if not fns:
        raise ItemBankError(f"لا صيغ موضوعية للدرس {lesson} في {course}")
    picks = [(lesson, fn, i) for fn in fns for i in _distinct(course, lesson, fn, seed, per_variant)]
    return _items(course, picks, seed)


def exit_ticket(course: str, lesson: str, example: int, *, seed: int = 0, variant: int = 0) -> Item:
    """بند بطاقة الخروج لمهارة مثال بعينه من الدرس: الصيغة رقم `variant` بين صيغه الموضوعية (دائريًّا).

    الافتراضي (الأولى) لا يتغيّر: النتائج المحفوظة تعيد بناء بندها من المثال والبذرة. غيرها لبند لا يُحفظ (التقييم البنائي)
    فلا يطابق شكل بطاقة الخروج حين يملك المثال صيغتين."""
    pool = _example_pool(course, lesson, example)
    return _exit_item(course, lesson, example, pool[variant % len(pool)], seed)


def _example_pool(course: str, lesson: str, example: int) -> list[Generator]:
    pool = [
        fn
        for fn in REGISTRY.get((course, lesson), [])
        if usable(fn) and skill_example(course, lesson, fn.__name__) == example
    ]
    if not pool:
        raise ItemBankError(f"لا صيغة موضوعية للمثال {example} في الدرس {lesson}")
    return pool


def _exit_item(course: str, lesson: str, example: int, fn: Generator, seed: int) -> Item:
    return _items(course, [(lesson, fn, _distinct(course, lesson, fn, seed, 1)[0])], seed)[0]


def exit_ticket_named(
    course: str, lesson: str, example: int, *, seed: int, variant: str | None = None
) -> Item:
    """بند بطاقة الخروج باسم دالة صيغته (`Item.variant`) كما تحفظه النتيجة؛ الفارغ الصيغة الأولى كما قبل حفظ الصيغة.

    بالاسم لا بالرقم: ترتيب الصيغ قد يتغير بإضافة صيغة، فالنتيجة المحفوظة تبقى على بندها. صيغة حُذفت أو لم تعد تقيس
    المثال: `ItemBankError`."""
    pool = _example_pool(course, lesson, example)
    if not variant:
        return _exit_item(course, lesson, example, pool[0], seed)
    fn = next((f for f in pool if f.__name__ == variant), None)
    if fn is None:
        raise ItemBankError(f"لا صيغة {variant} للمثال {example} في الدرس {lesson}")
    return _exit_item(course, lesson, example, fn, seed)


def example_variants(course: str, lesson: str, example: int) -> int:
    """عدد الصيغ الموضوعية لمهارة المثال بترتيب تسجيلها: مجال `variant` في `exit_ticket`."""
    return sum(
        1
        for fn in REGISTRY.get((course, lesson), [])
        if usable(fn) and skill_example(course, lesson, fn.__name__) == example
    )


def skill_examples(course: str, lesson: str) -> list[int]:
    """أمثلة الدرس ذات الصيغ الموضوعية من الأخير إلى الأول (الأخير مهارة بطاقة خروجه)."""
    found = {
        skill_example(course, lesson, fn.__name__) for fn in REGISTRY.get((course, lesson), []) if usable(fn)
    }
    return sorted((n for n in found if n is not None), reverse=True)


def prerequisite(course: str, index: int, *, seed: int = 0) -> Item:
    """بند المتطلب السابق رقم `index` للمقرر (دائريًّا)."""
    pool = PREREQUISITES.get(course)
    if not pool:
        raise ItemBankError(f"لا متطلب سابق للمقرر {course}")
    fn = pool[index % len(pool)]
    rng = _rng(course, PREREQUISITE_LESSON, fn.__name__, seed, index)
    problem = replace(fn(rng), variant=fn.__name__)
    return build_item(problem, course=course, example=None, position=rng.randrange(OPTION_COUNT), rng=rng)


def open_problems(course: str, lesson: str, example: int, *, seed: str, attempts: int = 24):
    """مسائل مقالية لمهارة المثال بالترتيب: (المسألة، بذرتها النصية). سؤال يُجاب بلا خيارات، حتمي بالبذرة.

    بلا رسم معطى؛ و«مثّل بيانيًا» منها (رسمها شبكة فارغة، ورسم إجابتها `answer_graph`)."""
    pool = [
        fn
        for fn in REGISTRY.get((course, lesson), [])
        if skill_example(course, lesson, fn.__name__) == example and variant_profile(fn)[2]
    ]
    for attempt in range(attempts):
        for fn in pool:
            used = f"{seed}|{fn.__name__}|{attempt}"
            problem = replace(fn(random.Random(used)), variant=fn.__name__)  # noqa: S311 — بذرة ثابتة
            if not problem.option_graphs and (problem.graph is None or problem.answer_graph is not None):
                yield problem, used


def retrieval(course: str, earlier: Sequence[str], *, count: int = 3, seed: int = 0) -> list[Item]:
    """استرجاع متباعد متناوب من دروس سابقة: بند من كل درس بالتناوب، والدرس نفسه لا يتكرر متتاليًا ما أمكن.

    الدروس بترتيبها المعطى، وفي الدرس الواحد تدور الصيغ فلا تتكرر قبل أن تُستنفد.
    """
    pools = {lesson: [fn for fn in REGISTRY.get((course, lesson), []) if usable(fn)] for lesson in earlier}
    lessons = [lesson for lesson in earlier if pools[lesson]]
    if not lessons:
        raise ItemBankError("لا دروس سابقة بصيغ موضوعية")
    turn = dict.fromkeys(lessons, 0)
    picks: list[tuple[str, Generator, int]] = []
    while len(picks) < count:
        for lesson in lessons:
            if len(picks) == count:
                break
            pool = pools[lesson]
            fn = pool[turn[lesson] % len(pool)]
            round_ = turn[lesson] // len(pool) + 1
            picks.append((lesson, fn, _distinct(course, lesson, fn, seed, round_)[-1]))
            turn[lesson] += 1
    return _items(course, picks, seed)
