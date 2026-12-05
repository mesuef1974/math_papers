"""طبقة قوالب السياق (M8.1): القالب يلبس مسألة صيغة مجرّدة قائمة سياقًا محليًا أصليًا بأعدادها نفسها.

القالب لا يولّد أعدادًا ولا يحسب جوابًا: يقرأ أعداد المسألة من `check` ويعيد صياغة السؤال وحده، فالجواب والبدائل
وأنواع أخطائها والمستوى والفحص وخطوات الحل كما هي حرفيًا، وتسبق الخطواتِ خطوةُ نمذجة تربط السياق بالرياضيات
(قرار المالك 2026-12-05). حدود أعداد كل قالب معلنة فيه، وهي وحدها ما يقرّر صلاحيته لمسألة: صيغة أعدادها خارجها لا
يُلبسها القالب. السجل CONTEXTS مستقل عن سجل الصيغ REGISTRY، فلا يغيّر اختيار الصيغ ولا ورقة ولا بند حصة.

مشاهد القالب معدودة (M8.2): كل صياغة تختلف بحسب الأعداد مشهد مستقل بشرطه (`fits`)، فنص المشهد بعد حجب الأعداد
والمعادلات واحد لكل نوع، وعيّنة واحدة لكل مشهد ونوع تعرض كل ما قد يراه الطالب. بصمة الصياغة (`wording_digest`) من
اسم الصيغة والحدود وهذه النصوص، والقالب معتمد حين يطابق سجلُّ اعتماد المالك (`context_approvals.APPROVALS`) بصمته
الحالية، فأي تعديل لنصه أو حدوده يعيده مسودة حتى يُعتمد من جديد (قرار المالك 2026-12-05).
"""

from __future__ import annotations

import hashlib
import random
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from .generators import ExhaustedError, LevelUnavailableError, Problem, candidates

# المحاولات قبل إعلان النفاد لمشهد بعينه: أضيق المشاهد يقبل نحو مسألة من خمسين، فاحتمال النفاد نحو 1e-9.
CONTEXT_ATTEMPTS = 1000
KINDS = ("essay", "mcq")

Numbers = Mapping[str, int | None]
_MATH = re.compile(r"\$[^$]*\$")
_DIGITS = re.compile(r"\d+")


@dataclass(frozen=True)
class Dressing:
    """صياغة القالب: نص السؤال، ونصه الموضوعي إن كان النص إنشائيًا (وإلا فارغ)، وخطوة النمذجة."""

    stem: str
    mcq_stem: str
    step: str


def everywhere(found: Numbers, scene: Any) -> bool:
    return True


@dataclass(frozen=True)
class Context:
    name: str
    course: str
    lesson: str
    variant: str  # اسم الصيغة التي يلبسها القالب
    bounds: Mapping[str, tuple[int, int]]  # المدى الواقعي لكل عدد يقرؤه القالب، طرفاه داخله
    numbers: Callable[[Problem], Numbers]  # أعداد المسألة من check (أو نصها)، وNone لعدد لا يصلح
    scenes: tuple[Any, ...]  # نصوص المشاهد؛ ما يختلف بحسب الأعداد مشهد مستقل بشرطه
    phrase: Callable[[Numbers, Problem, Any], Dressing]
    fits: Callable[[Numbers, Any], bool] = everywhere  # هل يصلح المشهد لهذه الأعداد


CONTEXTS: dict[str, Context] = {}


def register(context: Context) -> Context:
    if context.name in CONTEXTS:
        raise ValueError(f"قالب مكرر: {context.name}")
    if not context.scenes:
        raise ValueError(f"قالب بلا مشهد: {context.name}")
    CONTEXTS[context.name] = context
    return context


def within(found: Numbers, bounds: Mapping[str, tuple[int, int]]) -> bool:
    return all(
        found.get(name) is not None and low <= found[name] <= high for name, (low, high) in bounds.items()
    )


def dress(context: Context, problem: Problem, rng: random.Random, scene: int | None = None) -> Problem | None:
    """المسألة بسياق القالب، أو None حين تخرج أعدادها عن حدوده أو لا يصلح لها مشهد (أو المشهد المطلوب).

    لا يمسّ إلا نص السؤال وأول الخطوات."""
    if problem.variant != context.variant:
        raise ValueError(f"القالب {context.name} للصيغة {context.variant} لا {problem.variant or 'بلا اسم'}")
    found = context.numbers(problem)
    if not within(found, context.bounds):
        return None
    fitting = [i for i, text in enumerate(context.scenes) if context.fits(found, text)]
    if scene is not None:
        fitting = [scene] if scene in fitting else []
    if not fitting:
        return None
    dressing = context.phrase(found, problem, context.scenes[rng.choice(fitting)])
    return replace(
        problem, stem=dressing.stem, mcq_stem=dressing.mcq_stem, steps=(dressing.step, *problem.steps)
    )


def generate_in(
    context: Context, rng: random.Random, kind: str = "essay", scene: int | None = None
) -> Problem:
    """مسألة بسياق القالب (وبمشهد بعينه إن طُلب): تُولَّد الصيغة حتى تقع أعدادها في حدوده، حتميًا بالبذرة."""
    pool = candidates(context.lesson, kind, variant_name=context.variant, course=context.course)
    if not pool:
        raise LevelUnavailableError(f"{context.lesson}/{kind}/{context.variant}")
    fn = pool[0]
    for _ in range(CONTEXT_ATTEMPTS):
        dressed = dress(context, replace(fn(rng), variant=fn.__name__), rng, scene)
        if dressed is not None and (dressed.mcq_ok if kind == "mcq" else dressed.essay_ok):
            return dressed
    raise ExhaustedError(
        f"تعذر توليد مسألة تصلح للقالب {context.name}" + ("" if scene is None else f"/{scene}")
    )


def masked(text: str) -> str:
    """الصياغة بلا أعدادها: كل معادلة $…$ وكل رقم خارجها محجوب."""
    return _DIGITS.sub("#", _MATH.sub("$…$", text))


def scene_texts(problem: Problem, kind: str) -> tuple[str, str]:
    """(نص السؤال كما يُعرض في هذا النوع، خطوة النمذجة) محجوبَي الأعداد."""
    return masked(problem.stem_for(kind)), masked(problem.steps[0])


def specimen(context: Context, scene: int, kind: str) -> Problem:
    """عيّنة المشهد في النوع: أول مسألة تصلح له من البذرة صفر."""
    return generate_in(context, random.Random(0), kind, scene)  # noqa: S311 بذرة عيّنة لا سرّ


def wording(context: Context) -> tuple[str, ...]:
    """ما يعتمده المالك: الصيغة والحدود ونص كل مشهد بنوعيه وخطوة نمذجته بلا أعداد، بترتيبها."""
    lines = [
        context.variant,
        *(f"{name}:{low}..{high}" for name, (low, high) in sorted(context.bounds.items())),
    ]
    for scene in range(len(context.scenes)):
        for kind in KINDS:
            lines.extend(scene_texts(specimen(context, scene, kind), kind))
    return tuple(lines)


def wording_digest(context: Context) -> str:
    return hashlib.sha256("\n".join(wording(context)).encode()).hexdigest()[:16]


def is_approved(context: Context) -> bool:
    from .context_approvals import APPROVALS

    approval = APPROVALS.get(context.name)
    return approval is not None and approval.digest == wording_digest(context)


from . import grade10_contexts  # noqa: E402, F401, I001
