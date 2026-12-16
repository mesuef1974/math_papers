"""بنود التقييم البنائي وبطاقة الخروج من بنك الأسئلة (`apps/papers/domain/item_bank.py`): نقي حتمي بلا قراءة قاعدة.

لكل مثال في `prep.formative` بند، ولبطاقة الخروج بند لمثالها، ببذرة مشتقة من هوية الحصة فيبقى التحضير والعرض حتميين.
مثال بلا بند موضوعي (لا صيغة موضوعية أو نص أطول من سطرين) يبقى «سؤالًا من مهارة المثال» كما كان.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache

from apps.papers.domain.bidi import isolate_number_ranges, strip_isolation
from apps.papers.domain.generators import ERROR_KINDS, Problem
from apps.papers.domain.item_bank import (
    Item,
    ItemBankError,
    example_variants,
    exit_ticket,
    open_problems,
    prerequisite,
    retrieval,
    skill_examples,
)

from .deck_phases import check_room
from .plain_math import convertible, linear_math, plain_math
from .prep import PeriodPrep, prep_digest

OPTION_LETTERS = ("أ", "ب", "ج", "د")
MAX_ITEM_LINES = 2
WARMUP_QUESTIONS = 2
SEED_TRIES = 8
ITEM_LINE_CHARS = 60  # كـ `deck.LINE_CHARS`: حروف السطر بخط 24pt
MAX_BULLETS = 6  # نقاط الشريحة على الأكثر (S6): المصدر الواحد للعرض ومعياره وتقسيم أسئلة التحقّق
# حروف السطر في شريحة بند برسم: صندوق نصها هذه النسبة من عرض المحتوى والصورة في الباقي (S6 وتخطيط الشريحة)
GRAPH_LINE_CHARS = 36
ITEMS_CACHE_SIZE = 512  # حصص تُحفظ بنودها في العملية: مقرران كاملان وزيادة


@dataclass(frozen=True)
class OpenQuestion:
    """سؤال محدد بإجابته بلا خيارات: لما لا بند موضوعي له أو لا تتسع دقائق مرحلة التحقّق لشريحة بنده (قرار المالك 2026-11-28 و2026-12-12)."""

    example: int
    seed: str
    problem: Problem


@dataclass(frozen=True)
class PeriodItems:
    formative: dict[int, Item]  # مثال -> بنده، والغائب يبقى سؤالًا نصيًّا
    exit: Item | None
    warmup: tuple[Item, ...] = ()  # سؤالا التهيئة: من الحصة أو الدرس السابق، ثم استرجاع من أقدم
    open: dict[int, OpenQuestion] = field(default_factory=dict)  # مثال التقييم البنائي -> سؤاله المقالي
    exit_open: OpenQuestion | None = None  # سؤال الخروج حين لا بند موضوعي له
    exit_seed: int | None = (
        None  # البذرة التي ولّدت `exit` فعلًا: بها يُعاد البند نفسه عند إدخال النتائج وتصحيحها
    )

    @property
    def exit_variant(self) -> str | None:
        """اسم صيغة بند الخروج: مع `exit_seed` يعيد بناء البند نفسه (`item_bank.exit_ticket_named`)."""
        return None if self.exit is None else self.exit.variant


def items_seed(prep: PeriodPrep) -> int:
    """بذرة الحصة: من مقررها ودرسها ورقمها، لا من الوقت ولا من ترتيب الاستدعاء."""
    digest = hashlib.sha256(f"items|{prep.course}|{prep.lesson}|{prep.k}|{prep.n}".encode()).digest()
    return int.from_bytes(digest[:4], "big") % 1_000_000


def lettered_options(item: Item) -> tuple[str, ...]:
    """خيارات البند بحروفها كما تظهر على شريحته: مصدر واحد لنقاط الشريحة (`deck`) ولقياسها (`fits_slide`)."""
    return tuple(f"{OPTION_LETTERS[i]}) {o.text}" for i, o in enumerate(item.options))


def fits_slide(item: Item, *, stem_above: bool = True) -> bool:
    """بند يصلح للشريحة: سؤاله وكل خيار منه بحرفه في سطرين على الأكثر، كما يقيسه S6، وبدائله النصية يسعها تخطيط من
    قائمتها (`options_fit`). السؤال في البند ذي الرسم المعطى بعرض الشريحة فوق الرسم، وخياراته بجانب صورته فأضيق
    (`GRAPH_LINE_CHARS`)؛ والخيارات الرسومية شبكة تحت سؤال بعرض الشريحة. `stem_above=False` القياس القديم (السؤال أيضًا
    بجانب الرسم)، وكل بنود الحصة اليوم بالجديد."""
    if item.option_graphs:
        return _fits(
            (item.stem,), bullet_widths(1, graph=item.graph is not None, option_graphs=True, given=stem_above)
        )
    texts = (item.stem, *lettered_options(item))
    widths = bullet_widths(len(texts), graph=item.graph is not None, option_graphs=False, given=stem_above)
    return _fits(texts, widths) and options_fit(texts[1:], given=item.graph is not None)


def bullet_widths(count: int, *, graph: bool, option_graphs: bool, given: bool) -> tuple[int, ...]:
    """حروف سطر كل نقطة من `count` نقطة في شريحة: المصدر الواحد لـ `fits_slide` وS6 وتخطيط التصدير. بلا رسم أو فوق
    شبكة الخيارات الرسومية بعرض الشريحة؛ وفي شريحة بند برسم معطى (`given`) السؤال (الأولى) بعرضها فوق الرسم والخيارات
    بجانبه؛ وفي سؤال «مثّل بيانيًا» المفتوح كل النقاط بجانب شبكته."""
    if not graph or option_graphs:
        return (ITEM_LINE_CHARS,) * count
    if given:
        return ((ITEM_LINE_CHARS,) + (GRAPH_LINE_CHARS,) * count)[:count]
    return (GRAPH_LINE_CHARS,) * count


# تخطيط البدائل على شريحة البند (قرار المالك 2026-12-11، المحور 2): شبكة 2×2 بخط أكبر ما وسع كل بديل بحرفه أسطرَ خانته،
# وإلا أربعة صفوف بعرض الشريحة؛ وبجانب الرسم المعطى صفوف دائمًا بعرض نصه. (أعمدة، خط، أسطر الخانة) بترتيب التفضيل، وحروف
# السطر تتناسب عكسًا مع الخط من `ITEM_LINE_CHARS` بخط 24pt. البديل الذي فيه كسر داخل أس أو داخل كسر أطول من سطر صفٍّ
# (معاينة PowerPoint: تداخل الصفوف بخط 28)، فبدائله شبكة دائمًا بأسطر أكثر. والسطر الذي فيه كسر أو تكامل أو مجموع أو نهاية
# (`TALL_MATH`) أطول من سطر النص بنحو النصف (قياس PowerPoint لكل شرائح البنود)، فيُعدّ `TALL_LINE` سطر، وصف الخط 28 يسع
# سطرًا منه؛ والكسر داخل قوسين متداخلين يمتدان بطوله (`NESTED_DELIMITERS`، الصورة القطبية بسعة سالبة) سطران. والبند الذي
# لا يسع تخطيطٌ بدائله لا تأخذه الحصة (`fits_slide`)، فكل بند تختاره يسعه.
OPTION_BASE_PT = 24
TALL_LINE, NESTED_LINE = 1.5, 2
OPTION_LAYOUTS = ((2, 36, 2), (2, 32, 2), (1, 28, TALL_LINE), (1, 24, 2))
TALL_OPTION_LAYOUTS = ((2, 36, 2), (2, 32, 2), (2, 28, 3), (2, 24, 4))
GIVEN_OPTION_LAYOUTS = ((1, 32, 1), (1, 28, TALL_LINE), (1, 24, 2))
NESTED_FRACTION = re.compile(r"\^\{[^{}]*\\[dt]?frac|\\[dt]?frac\{[^{}]*\\[dt]?frac")
TALL_MATH = re.compile(r"\\[dt]?frac|\\int|\\sum|\\prod|\\lim")
NESTED_DELIMITERS = re.compile(r"\\left.[^{}]*\\left.[^{}]*\\[dt]?frac")


def text_lines(text: str, chars: int) -> float:
    """أسطر النص بعرض `chars` حرفًا، والسطر الذي فيه رمز طويل (`TALL_MATH`) بـ `TALL_LINE` وكسر بين قوسين متداخلين بـ
    `NESTED_LINE`: المصدر الواحد لخانات البدائل وصندوق السؤال فوقها."""
    lines = math.ceil(len(strip_isolation(plain_math(text))) / chars)
    if NESTED_DELIMITERS.search(text):
        return lines * NESTED_LINE
    return lines * TALL_LINE if TALL_MATH.search(text) else lines


def _layouts(options: Sequence[str], *, given: bool) -> tuple[tuple[int, int, float], ...]:
    if given:
        return GIVEN_OPTION_LAYOUTS
    return TALL_OPTION_LAYOUTS if any(NESTED_FRACTION.search(o) for o in options) else OPTION_LAYOUTS


def option_chars(cols: int, pt: int, *, given: bool) -> int:
    """حروف سطر البديل في خانته: عرض البند (أو نص الرسم المعطى) مقسومًا على الأعمدة، بخط `pt`."""
    width = GRAPH_LINE_CHARS if given else ITEM_LINE_CHARS // cols
    return width * OPTION_BASE_PT // pt


def option_fits(options: Sequence[str], layout: tuple[int, int], *, given: bool) -> bool:
    """كل بديل بحرفه في أسطر خانته على الأكثر، والتخطيط من قائمة بدائله: المصدر الواحد لاختيار التخطيط وS6."""
    lines = next((n for cols, pt, n in _layouts(options, given=given) if (cols, pt) == layout), None)
    if lines is None:
        return False
    chars = option_chars(*layout, given=given)
    return all(text_lines(t, chars) <= lines for t in options)


def options_fit(options: Sequence[str], *, given: bool) -> bool:
    """تخطيط من قائمة البدائل يسعها كلها: شرط `fits_slide`، فلا تأخذ الحصة بندًا يقع على آخر القائمة ولا يسعه (S6)."""
    return any(
        option_fits(options, (cols, pt), given=given) for cols, pt, _ in _layouts(options, given=given)
    )


def _whole_equations(options: Sequence[str], chars: int) -> bool:
    """كل بديل هو معادلة وحدها (بعد حرفه) في سطر واحد: المعادلة التي تنكسر في خانتها تترك حدًّا وحده في سطر (معاينة
    PowerPoint: «+1» تحت بقية المعادلة)."""
    for t in options:
        body = t.split(") ", 1)[-1].strip()
        if body.startswith("$") and body.endswith("$") and body.count("$") == 2:
            if math.ceil(len(strip_isolation(plain_math(t))) / chars) > 1:
                return False
    return True


def option_layout(options: Sequence[str], *, given: bool) -> tuple[int, int]:
    """(أعمدة، خط) أول تخطيط من قائمة البدائل يسعها كلها ولا تنكسر فيه معادلة بديل، ثم أول تخطيط يسعها؛ وإلا آخر القائمة،
    وS6 يكشف ما لا يسعه."""
    layouts = _layouts(options, given=given)
    fitting = [(cols, pt) for cols, pt, _ in layouts if option_fits(options, (cols, pt), given=given)]
    whole = [layout for layout in fitting if _whole_equations(options, option_chars(*layout, given=given))]
    cols, pt = (whole or fitting or [layouts[-1][:2]])[0]
    return cols, pt


def line_chars(graph: dict | None) -> int:
    """حروف سطر السؤال المفتوح على الشريحة: أضيق حين تجاوره شبكته."""
    return ITEM_LINE_CHARS if graph is None else GRAPH_LINE_CHARS


def _fits(texts: tuple[str, ...], widths: int | tuple[int, ...] = ITEM_LINE_CHARS) -> bool:
    """كل نص في سطرين على الأكثر بعرض سطره: عرض واحد للكل أو عرض لكل نص."""
    if isinstance(widths, int):
        widths = (widths,) * len(texts)
    if not all(convertible(t) for t in texts):  # مصفوفة أو أمر بلا تحويل مقروء: يبقى سؤالًا نصيًّا
        return False
    return all(
        math.ceil(len(strip_isolation(plain_math(t))) / width) <= MAX_ITEM_LINES
        for t, width in zip(texts, widths, strict=True)
    )


def _seeded_item(
    prep: PeriodPrep,
    example: int,
    seed: int,
    variant: int = 0,
    lesson: str | None = None,
    *,
    stem_above: bool = True,
) -> tuple[Item, int] | None:
    """أول بند يصلح للشريحة من بذور متتالية (السؤال الطويل يقصر ببذرة أخرى) مع بذرته الفعلية؛ None إن لم يصلح أيّ منها."""
    for attempt in range(SEED_TRIES):
        used = seed + attempt * 2
        try:
            item = exit_ticket(prep.course, lesson or prep.lesson, example, seed=used, variant=variant)
        except ItemBankError:
            return None
        if fits_slide(item, stem_above=stem_above):
            return item, used
    return None


def drawn(item: Item) -> bool:
    """بند برسم معطى أو بخيارات رسومية."""
    return item.graph is not None or bool(item.option_graphs)


def _example_item(
    prep: PeriodPrep,
    example: int,
    seed: int,
    *,
    lesson: str | None = None,
    skip: str | None = None,
    fallback: tuple[int, ...] = (0,),
) -> tuple[Item, int] | None:
    """بند مثال بصيغة الرسم أولًا (قرار المالك 2026-12-02): أول صيغة موضوعية برسم تصلح للشريحة بترتيب تسجيل الصيغ،
    بأول بذرة تصلح، ما عدا الصيغة `skip`؛ وإلا أول `fallback` يصلح (السلوك قبل الرسم أولًا). بذرته الفعلية معه."""
    at = lesson or prep.lesson
    for variant in range(example_variants(prep.course, at, example)):
        found = _seeded_item(prep, example, seed, variant, at)
        if found is not None and drawn(found[0]) and found[0].variant != skip:
            return found
    first = None
    for variant in fallback:
        found = _seeded_item(prep, example, seed, variant, at)
        if found is None:
            continue
        if found[0].variant != skip:
            return found
        first = first or found  # مثال بصيغة واحدة: لا غير صيغة الخروج فتبقى هي
    return first


def _item(prep: PeriodPrep, example: int, seed: int, ticket: Item | None = None) -> Item | None:
    """بند التحقق: صيغة الرسم أولًا غير صيغة بطاقة الخروج `ticket` (إن كان مثاله مثالها)، وإلا صيغة المثال الثانية (غير
    صيغة الخروج الأولى) إن وُجدت وصلحت، وإلا الأولى؛ ومثال الصيغة الواحدة ببذرة أخرى إن وقع على سؤال البطاقة نفسه."""
    rest = range(
        2, example_variants(prep.course, prep.lesson, example)
    )  # بعد (1, 0): كل صيغة غير صيغة الخروج
    skip = ticket.variant if ticket else None
    found = _example_item(prep, example, seed, skip=skip, fallback=(1, 0, *rest))
    if found and ticket and found[0].fingerprint == ticket.fingerprint:
        found = _example_item(prep, example, seed + 2 * SEED_TRIES, skip=skip, fallback=(1, 0, *rest))
    return None if found is None else found[0]


def _fitting(seed: int, build: Callable[[int], Item]) -> Item | None:
    for attempt in range(SEED_TRIES):
        try:
            item = build(seed + attempt * 2)
        except ItemBankError:
            return None
        if fits_slide(item):
            return item
    return None


def _previous_item(prep: PeriodPrep, seed: int) -> Item | None:
    """مهارة من الحصة السابقة (آخر أمثلتها أولًا: مهارة بطاقة خروجها)، وإلا من أقرب درس سابق."""
    for n in reversed(prep.previous_examples):
        found = _example_item(prep, n, seed)
        if found is not None:
            return found[0]
    for lesson in reversed(prep.earlier_lessons):
        for n in skill_examples(prep.course, lesson):
            found = _example_item(prep, n, seed, lesson=lesson)
            if found is not None:
                return found[0]
    return None


def _older_item(prep: PeriodPrep, seed: int, previous: Item | None) -> Item | None:
    """استرجاع من درس أقدم من درس السؤال الأول، بترتيب يُدار ببذرة الحصة فلا يقع دائمًا على أول درس."""
    if previous is None:
        return None
    earlier = prep.earlier_lessons
    older = earlier[: earlier.index(previous.lesson)] if previous.lesson in earlier else earlier
    turn = seed % len(older) if older else 0
    for lesson in (*older[turn:], *older[:turn]):
        item = _fitting(seed, lambda s, at=lesson: retrieval(prep.course, [at], count=1, seed=s)[0])
        if item is not None:
            return item
    return None


def _warmup_items(prep: PeriodPrep, seed: int) -> tuple[Item, ...]:
    """سؤالا التهيئة؛ ما لا مصدر سابقًا له يكمله مولّد المتطلب السابق للمقرر (مقرر بلا مولّد يبقى بما وُجد)."""
    previous = _previous_item(prep, seed)
    found = [item for item in (previous, _older_item(prep, seed + 1, previous)) if item is not None]
    for index in range(WARMUP_QUESTIONS - len(found)):
        item = _fitting(seed + 3, lambda s, i=index: prerequisite(prep.course, i, seed=s))
        if item is not None:
            found.append(item)
    return tuple(found)


def split_stem(stem: str, width: int = ITEM_LINE_CHARS) -> tuple[str, ...]:
    """نص السؤال في بند واحد، أو بندين كلٌّ منهما سطران (S6) يُقطع عند فراغ خارج الصيغة، والأولى بعد نقطة أو فاصلة؛
    الفارغ لما لا يتسع."""
    if _fits((stem,), width):
        return (stem,)
    cuts = [i for i, c in enumerate(stem) if c == " " and stem[:i].count("$") % 2 == 0]
    cuts.sort(key=lambda i: (stem[i - 1] not in ".،؛؟:", abs(len(stem) - 2 * i)))
    for i in cuts:
        parts = (stem[:i], stem[i + 1 :])
        if all(_fits((part,), width) for part in parts):
            return parts
    return ()


def _free_exercise(prep: PeriodPrep, example: int) -> int | None:
    """أول تمرين من صفوف المثال لم تأخذه تدريبات الحصة ولا الواجب."""
    taken = {x for c in prep.classwork for x in c.exercises} | {*prep.basic, *prep.advanced, *prep.homework}
    return next((x for x in _own_exercises(prep, example) if x not in taken), None)


def _own_exercises(prep: PeriodPrep, example: int) -> list[int]:
    found = next((e for e in prep.practice_examples if e.n == example), None)
    return [] if found is None else [x for _, exercises in found.all_rows for x in exercises]


def book_exercise(prep: PeriodPrep, example: int, *, exit: bool = False) -> int | None:
    """تمرين الكتاب لمثال لا صيغة تعطي له سؤالًا يُعرض: أول تمرين من صفوفه لم تأخذه
    تدريبات الحصة ولا الواجب، وإلا أول تمارينه. التقييم البنائي لمثال بطاقة الخروج متابعة تدريبه الصفي، فيبقى الحر للخروج."""
    if not exit and prep.exit_ticket and prep.exit_ticket.example == example:
        work = next((c for c in prep.classwork if c.example == example), None)
        if work:
            return work.exercises[0]
    free = _free_exercise(prep, example)
    if free is not None:
        return free
    own = _own_exercises(prep, example)
    return own[0] if own else None


def reserve_exit(prep: PeriodPrep) -> PeriodPrep:
    """بطاقة خروج بلا سؤال مولَّد ولا تمرين حر: يُسحب آخر تمرين من تدريب مثالها الصفي ويُحجز لها (قرار المالك 2026-11-29)،
    ما دام يبقى للتدريب تمرين."""
    if prep.exit_ticket is None:
        return prep
    n = prep.exit_ticket.example
    work = next((c for c in prep.classwork if c.example == n), None)
    if work is None or len(work.exercises) < 2 or _free_exercise(prep, n) is not None:
        return prep
    items = period_items(prep)
    if items.exit is not None or items.exit_open is not None:
        return prep
    kept = replace(work, exercises=work.exercises[:-1])
    return replace(prep, classwork=tuple(kept if c is work else c for c in prep.classwork))


def question_parts(problem: Problem) -> tuple[str, ...]:
    """نص السؤال المفتوح مقسومًا كما يُعرض؛ «مثّل بيانيًا» تجاوره شبكته فسطره أضيق."""
    return split_stem(linear_math(problem.stem), line_chars(problem.graph))


def _open_question(
    prep: PeriodPrep, example: int, kind: str, taken: set[str], *, drawn: bool = True
) -> OpenQuestion | None:
    """`drawn` يسمح بسؤال «مثّل بيانيًا»: لا يُسمح به إلا حين تنفرد شريحته بشبكته. والمسألة التي في نصها جدول أو دالة متعددة
    التعريف (تُعرض جملًا، `linear_math`) حين لا مسألة غيرها للمثال: سؤال محدد بإجابته بدل تمرين الكتاب المحلول في الصف."""
    seed = f"{items_seed(prep)}|{kind}|{example}"
    found = [
        (problem, used)
        for problem, used in open_problems(prep.course, prep.lesson, example, seed=seed)
        if problem.fingerprint not in taken
        and (drawn or problem.answer_graph is None)
        and question_parts(problem)
    ]
    if not found:
        return None
    found = [pair for pair in found if linear_math(pair[0].stem) == pair[0].stem] or found
    problem, used = min(found, key=lambda pair: len(question_parts(pair[0])))  # الأقصر أولًا، ثم ترتيب التوليد
    taken.add(problem.fingerprint)
    return OpenQuestion(example, used, problem)


def open_bullets(items: PeriodItems, n: int) -> int:
    """نقاط سؤال المثال `n` على الشريحة المقالية كما يبنيها `deck._open_texts`: أجزاء سؤاله المقالي، أو نقطة لتمرين الكتاب
    أو مرجع المثال."""
    question = items.open.get(n)
    return len(question_parts(question.problem)) if question is not None else 1


def split_check_questions(prep: PeriodPrep, items: PeriodItems) -> tuple[list[int], tuple[int, ...]]:
    """أمثلة التقييم البنائي بشريحة بند لكل منها، والباقي (بلا بند، أو فوق ما تتسع له دقائق مرحلة التحقّق بعد حدود ما يشاركه
    فيها: `deck_phases.check_room`، قرار المالك 2026-12-12) أسئلة مقالية في شريحة واحدة. والكثافة قبل الدقائق (قرار المالك
    2026-12-12): ما زادت الشريحة المقالية على `MAX_BULLETS` أخذ أول أمثلتها ذات البنود شريحة بنده، والمرحلة الضيقة تنبيه S5.
    المصدر الواحد للعرض وورقة التحضير ووضع الحصة."""
    slots = check_room(prep).slots
    with_item = [n for n in prep.formative if n in items.formative]
    as_open = [n for n in prep.formative if n not in items.formative]
    if len(with_item) + bool(as_open) > slots:
        keep = max(slots - 1, 0)
        as_open = [n for n in prep.formative if n not in with_item[:keep]]
        with_item = with_item[:keep]
    while sum(open_bullets(items, n) for n in as_open) > MAX_BULLETS:
        promoted = next((n for n in as_open if n in items.formative), None)
        if promoted is None:
            break
        as_open.remove(promoted)
        with_item = [n for n in prep.formative if n in with_item or n == promoted]
    return with_item, tuple(as_open)


class _PrepKey:
    """التحضير مفتاحًا للحفظ ببصمته: حقوله فيها قواميس فلا يُجزَّأ هو نفسه."""

    __slots__ = ("digest", "prep")

    def __init__(self, prep: PeriodPrep) -> None:
        self.prep = prep
        self.digest = prep_digest(prep)

    def __hash__(self) -> int:
        return hash(self.digest)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _PrepKey) and other.digest == self.digest


def period_items(prep: PeriodPrep) -> PeriodItems:
    """بنود الحصة، محفوظة ببصمة تحضيرها: التحضير والعرض ومعاييره وإدخال النتائج تطلبها للحصة نفسها مرات، وتوليدها
    (مئات المسائل بـ sympy للحصة) هو زمن البناء كله. النتيجة لا تُعدَّل بعد بنائها."""
    return _cached_items(_PrepKey(prep))


@lru_cache(maxsize=ITEMS_CACHE_SIZE)
def _cached_items(key: _PrepKey) -> PeriodItems:
    return _build_items(key.prep)


def _build_items(prep: PeriodPrep) -> PeriodItems:
    seed = items_seed(prep)
    # بطاقة الخروج بصيغة الرسم أولًا كالبنائي (قرار المالك 2026-12-02) وبقياسه (السؤال فوق الرسم)؛ صيغتها تُحفظ مع النتيجة
    found = _example_item(prep, prep.exit_ticket.example, seed + 1) if prep.exit_ticket else None
    ticket, ticket_seed = found or (None, None)
    formative = {}
    for n in prep.formative:
        shares = ticket is not None and n == prep.exit_ticket.example
        item = _item(prep, n, seed, ticket if shares else None)
        if item is not None:
            formative[n] = item
    warmup = _warmup_items(prep, seed + 2)
    shown = [*formative.values(), *warmup, *([ticket] if ticket else [])]
    taken = {item.fingerprint for item in shown}
    # أمثلة التقييم البنائي بلا شريحة بند تجتمع في شريحة واحدة: الشبكة لسؤال ينفرد بها
    _, as_open = split_check_questions(prep, PeriodItems(formative=formative, exit=ticket))
    opened = {
        n: q
        for n in prep.formative
        if (q := _open_question(prep, n, "formative", taken, drawn=as_open == (n,)))
    }
    exit_open = None
    if prep.exit_ticket and ticket is None:
        exit_open = _open_question(prep, prep.exit_ticket.example, "exit", taken)
    return PeriodItems(
        formative=formative,
        exit=ticket,
        warmup=warmup,
        exit_seed=ticket_seed,
        open=opened,
        exit_open=exit_open,
    )


def item_stem(item: Item | Problem) -> str:
    """نص السؤال كما يُعرض على الطلاب: في شريحة البند وفي جدول إدخال النتائج."""
    return isolate_number_ranges(plain_math(linear_math(item.stem)))


def option_text(text: str) -> str:
    """نص الخيار كما يُعرض على الطلاب، بلا حرفه."""
    return isolate_number_ranges(plain_math(text))


def option_label(index: int, text: str) -> str:
    return isolate_number_ranges(f"{OPTION_LETTERS[index]}) {plain_math(text)}")


def item_words_source(item: Item) -> list[str]:
    """نصوص البند التي تدخل العرض: السؤال والخيارات وأوصاف أخطاء مشتتاتها."""
    return [
        plain_math(item.stem),
        *(plain_math(o.text) for o in item.options),
        *(o.misconception or "" for o in item.options),
    ]


def all_misconceptions() -> list[str]:
    return list(ERROR_KINDS.values())
