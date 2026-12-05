"""التهيئة المتكيّفة (M5.1، قرار المالك 2026-12-05): اقتراح سؤالي تهيئة الحصة التالية لشعبة من أكثر أمثلتها خطأً.
نقي حتمي بلا Django ولا قاعدة.

المدخل أعداد نتائج الشعبة لكل مثال (`ExampleTally`، بلا أسماء ولا أرقام قيد)، يجمعها `selectors.adaptive_warmup` من نافذة
القرار: الدرس الجاري حتى الحصة السابقة، ولأول حصة في الدرس الدرس السابق. المثال الضعيف نسبة صوابه دون عتبة الإتقان
(`feedback.mastery_level` بقراءة `readiness.Reading`، فلا رقم جديد)، والأضعف أولًا ثم الأكثر نتائج خاطئة ثم رقم المثال.
السؤال الأول للأضعف، والثاني لثانيها إن كان ضعيفًا أيضًا، وإلا يبقى سؤال التهيئة الافتراضي الثاني (الاسترجاع المتباعد).
والموضع الذي سؤاله الافتراضي هو سؤال المثال نفسه بصيغته (كبطاقة خروج الأمس حين تكون الأضعف) يبقى كما هو ولا يُعدّ اقتراحًا.

بند المثال بصيغة بين مشتتاتها نوع الخطأ الأشيع للشعبة فيه، وإلا الرسم أولًا كالمعتاد، بأعداد تخالف ما رآه الطلاب وما في
الحصة، ببذرة من المقرر والدرس والحصة والشعبة. الاقتراح واحد للحصة ولا يغيّر `period_items`، وكل هدف يحمل صيغته وبذرته الفعلية
فيعيده `item_bank.exit_ticket_named` كما هو.

اعتماده (M5.2، قرار المالك 2026-12-05) لقطة أهدافه (`PinnedTarget`)، و`effective_warmup` المصدر الواحد لسؤالي التهيئة
المستعملين فعلًا في عرض الشعبة وتحضيرها في Word: الافتراضي وفي كل موضع معتمد بنده المعاد بناؤه.
"""

from __future__ import annotations

import hashlib
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from fractions import Fraction

from apps.papers.domain.generators import ERROR_KINDS
from apps.papers.domain.item_bank import (
    Item,
    ItemBankError,
    example_variants,
    exit_ticket,
    exit_ticket_named,
)

from .check_items import SEED_TRIES, WARMUP_QUESTIONS, PeriodItems, drawn, fits_slide, period_items
from .prep import PeriodPrep
from .readiness import Reading

NO_RESULTS = "no_results"  # لا نتيجة للشعبة في نافذة القرار
MASTERED = "mastered"  # كل مثال مقيس بلغ عتبة الإتقان
NO_ITEM = "no_item"  # أمثلة ضعيفة لا بند موضوعي يصلح للشريحة منها
COVERED = "covered"  # سؤالا التهيئة الافتراضيان هما سؤالا الأمثلة الضعيفة (المثال والصيغة) بأعداد أخرى

Target = tuple[str, int]  # (رمز الدرس، رقم المثال)


@dataclass(frozen=True)
class ExampleTally:
    """نتائج شعبة في مثال: عدد ما أُدخل وعدد الصحيح منه، وعدد النتائج الخاطئة بكل نوع خطأ."""

    lesson: str
    example: int
    correct: int
    total: int
    kinds: Mapping[str, int] = field(default_factory=dict)

    @property
    def reading(self) -> Reading:
        return Reading(self.correct, self.total)

    @property
    def weak(self) -> bool:
        return self.total > 0 and self.reading.mastery != "mastered"

    @property
    def top_kind(self) -> str | None:
        """نوع الخطأ الأشيع، والتساوي بترتيب `ERROR_KINDS`؛ None بلا خطأ موسوم."""
        order = {kind: index for index, kind in enumerate(ERROR_KINDS)}
        counted = [(kind, n) for kind, n in self.kinds.items() if n > 0]
        if not counted:
            return None
        return min(counted, key=lambda entry: (-entry[1], order.get(entry[0], len(order)), entry[0]))[0]


@dataclass(frozen=True)
class WarmupTarget:
    """سؤال تهيئة مقترح: موضعه (0 الأول، 1 الثاني) ومثاله وسببه، وصيغة بنده وبذرته الفعلية لإعادة بنائه."""

    position: int
    lesson: str
    example: int
    kind: str | None
    correct: int
    total: int
    variant: str
    seed: int


@dataclass(frozen=True)
class WarmupSuggestion:
    """اقتراح الحصة: أهدافه وسؤالا التهيئة بعده؛ بلا هدف يبقى الافتراضي ومعه سببه."""

    seed: int
    targets: tuple[WarmupTarget, ...]
    warmup: tuple[Item, ...]
    reason: str | None = None

    @property
    def suggested(self) -> bool:
        return bool(self.targets)


def adaptive_seed(prep: PeriodPrep, section: str) -> int:
    """بذرة الاقتراح: من المقرر والدرس والحصة والشعبة، لا من الوقت؛ فالاقتراح نفسه في كل استدعاء."""
    key = f"adaptive|{prep.course}|{prep.lesson}|{prep.k}|{prep.n}|{section}"
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], "big") % 1_000_000


def weak_examples(tallies: Iterable[ExampleTally]) -> tuple[ExampleTally, ...]:
    """الأمثلة الضعيفة، الأضعف أولًا (نسبة الصواب) ثم الأكثر نتائج خاطئة ثم الدرس ورقم المثال."""
    weak = [tally for tally in tallies if tally.weak]
    return tuple(
        sorted(
            weak,
            key=lambda t: (Fraction(t.correct, t.total), -(t.total - t.correct), t.lesson, t.example),
        )
    )


def target_item(
    prep: PeriodPrep, lesson: str, example: int, kind: str | None, seed: int, avoid: Collection[str] = ()
) -> tuple[Item, int] | None:
    """بند المثال ببذرته الفعلية: لكل صيغة موضوعية أول بذرة يصلح بندها للشريحة ولا تكون بصمته في `avoid`، ثم المفضَّل
    منها: ما بين مشتتاته `kind`، ثم ما برسم (الرسم أولًا)، ثم ترتيب تسجيل الصيغ. None إن لم يصلح بند."""
    found: list[tuple[int, Item, int]] = []
    for variant in range(example_variants(prep.course, lesson, example)):
        for attempt in range(SEED_TRIES):
            used = seed + attempt * 2
            try:
                item = exit_ticket(prep.course, lesson, example, seed=used, variant=variant)
            except ItemBankError:
                break
            if fits_slide(item) and item.fingerprint not in avoid:
                found.append((variant, item, used))
                break
    if not found:
        return None

    def rank(entry: tuple[int, Item, int]) -> tuple[bool, bool, int]:
        variant, item, _ = entry
        return kind not in {option.kind for option in item.options}, not drawn(item), variant

    _, item, used = min(found, key=rank)
    return item, used


def suggest_warmup(
    prep: PeriodPrep,
    tallies: Iterable[ExampleTally],
    *,
    section: str,
    seen: Mapping[Target, Collection[str]] | None = None,
) -> WarmupSuggestion:
    """اقتراح سؤالي تهيئة الحصة `prep` لشعبة من أعداد نتائجها في نافذة القرار.

    `seen` بصمات البنود التي أجاب عنها طلاب الشعبة لكل مثال: البند المقترح لا يكرر أيًّا منها ولا بندًا في الحصة."""
    base = period_items(prep)
    seed = adaptive_seed(prep, section)
    tallies = tuple(tallies)
    if not any(tally.total for tally in tallies):
        return WarmupSuggestion(seed, (), base.warmup, NO_RESULTS)
    weak = weak_examples(tallies)
    if not weak:
        return WarmupSuggestion(seed, (), base.warmup, MASTERED)
    shown = {
        item.fingerprint
        for item in (*base.formative.values(), *base.warmup, *([base.exit] if base.exit else []))
    }
    seen = seen or {}
    chosen: list[tuple[ExampleTally, Item, int]] = []
    for tally in weak:
        if len(chosen) == WARMUP_QUESTIONS:
            break
        avoid = shown | set(seen.get((tally.lesson, tally.example), ())) | {c[1].fingerprint for c in chosen}
        found = target_item(prep, tally.lesson, tally.example, tally.top_kind, seed, avoid)
        if found is not None:
            chosen.append((tally, *found))
    if not chosen:
        return WarmupSuggestion(seed, (), base.warmup, NO_ITEM)
    warmup = list(base.warmup)
    targets: list[WarmupTarget] = []
    for position, (tally, item, used) in enumerate(chosen):
        if position < len(warmup) and _same_question(warmup[position], item):
            continue  # سؤال الموضع الافتراضي هو هذا السؤال بأعداد أخرى: لا تعديل فيه
        targets.append(
            WarmupTarget(
                position=position,
                lesson=tally.lesson,
                example=tally.example,
                kind=tally.top_kind,
                correct=tally.correct,
                total=tally.total,
                variant=item.variant,
                seed=used,
            )
        )
        warmup[position : position + 1] = [item]
    if not targets:
        return WarmupSuggestion(seed, (), base.warmup, COVERED)
    return WarmupSuggestion(seed, tuple(targets), tuple(warmup))


def _same_question(default: Item, item: Item) -> bool:
    """البندان سؤال واحد: الدرس والمثال والصيغة نفسها (والأعداد وحدها تختلف)."""
    return (default.lesson, default.example, default.variant) == (item.lesson, item.example, item.variant)


# ───── اعتماد الاقتراح (M5.2، قرار المالك 2026-12-05) ─────


@dataclass(frozen=True)
class PinnedTarget:
    """هدف تهيئة معتمد كما حُفظ: موضعه ومثاله وصيغة بنده وبذرته وبصمته، وأعداد سببه حين اعتُمد (بلا أسماء)."""

    position: int
    lesson: str
    example: int
    variant: str
    seed: int
    fingerprint: str
    kind: str | None = None
    correct: int = 0
    total: int = 0

    @property
    def identity(self) -> str:
        """ما يعيّن البند وحده (لا أعداد السبب): منه لاحقة مفتاح عرض الشعبة."""
        return f"{self.position}:{self.lesson}:{self.example}:{self.variant}:{self.seed}:{self.fingerprint}"


def pin(suggestion: WarmupSuggestion) -> tuple[PinnedTarget, ...]:
    """لقطة أهداف الاقتراح للاعتماد: صيغة كل بند وبذرته وبصمته كما عُرض."""
    return tuple(
        PinnedTarget(
            position=t.position,
            lesson=t.lesson,
            example=t.example,
            variant=t.variant,
            seed=t.seed,
            fingerprint=suggestion.warmup[t.position].fingerprint,
            kind=t.kind,
            correct=t.correct,
            total=t.total,
        )
        for t in suggestion.targets
    )


def pins_digest(pins: Iterable[PinnedTarget]) -> str:
    """بصمة قصيرة لأهداف التهيئة من هوية بنودها (لا أعداد سببها): لاحقة مفتاح عرض الشعبة، وحارس اعتماد ما عُرض؛ فارغة
    بلا أهداف."""
    identities = sorted(p.identity for p in pins)
    return hashlib.sha256("|".join(identities).encode()).hexdigest()[:8] if identities else ""


def effective_warmup(prep: PeriodPrep, pins: Iterable[PinnedTarget]) -> tuple[Item, ...]:
    """سؤالا التهيئة المستعملان فعلًا: الافتراضي (`period_items`)، وفي كل موضع معتمد بنده من صيغته وبذرته كما يضعه
    `suggest_warmup`. الصيغة التي حُذفت (`ItemBankError`) يبقى موضعها على الافتراضي. بلا أهداف: الافتراضي نفسه."""
    default = period_items(prep).warmup
    warmup = list(default)
    for target in sorted(pins, key=lambda p: p.position):
        try:
            item = exit_ticket_named(
                prep.course, target.lesson, target.example, seed=target.seed, variant=target.variant
            )
        except ItemBankError:
            continue
        warmup[target.position : target.position + 1] = [item]
    return default if warmup == list(default) else tuple(warmup)


def effective_items(prep: PeriodPrep, pins: Iterable[PinnedTarget]) -> PeriodItems:
    """بنود الحصة بسؤالي التهيئة المستعملين فعلًا؛ نسخة لا تمسّ المحفوظ في `period_items`، وبلا أهداف هو نفسه."""
    base = period_items(prep)
    warmup = effective_warmup(prep, pins)
    return base if warmup is base.warmup else replace(base, warmup=warmup)
