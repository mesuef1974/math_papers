"""طبقة قوالب السياق (M8.1): القالب يلبس مسألة صيغة مجرّدة قائمة سياقًا محليًا أصليًا بأعدادها نفسها.

القالب لا يولّد أعدادًا ولا يحسب جوابًا: يقرأ أعداد المسألة من `check` ويعيد صياغة السؤال وحده، فالجواب والبدائل
وأنواع أخطائها والمستوى والفحص وخطوات الحل كما هي حرفيًا، وتسبق الخطواتِ خطوةُ نمذجة تربط السياق بالرياضيات
(قرار المالك 2026-12-05). حدود أعداد كل قالب معلنة فيه، وهي وحدها ما يقرّر صلاحيته لمسألة: صيغة أعدادها خارجها لا
يُلبسها القالب. السجل CONTEXTS مستقل عن سجل الصيغ REGISTRY، فلا يغيّر اختيار الصيغ ولا ورقة ولا بند حصة، وكل قالب
مسودة (approved=False) حتى يعتمد المالك صياغته، فلا يظهر منها شيء للمعلمين قبل M8.2.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from .generators import ExhaustedError, LevelUnavailableError, Problem, candidates

# المحاولات قبل إعلان النفاد: أضيق القوالب يقبل نحو مسألة من ثماني، فاحتمال النفاد دون 1e-10.
CONTEXT_ATTEMPTS = 200

Numbers = Mapping[str, int | None]


@dataclass(frozen=True)
class Dressing:
    """صياغة القالب: نص السؤال، ونصه الموضوعي إن كان النص إنشائيًا (وإلا فارغ)، وخطوة النمذجة."""

    stem: str
    mcq_stem: str
    step: str


@dataclass(frozen=True)
class Context:
    name: str
    course: str
    lesson: str
    variant: str  # اسم الصيغة التي يلبسها القالب
    bounds: Mapping[str, tuple[int, int]]  # المدى الواقعي لكل عدد يقرؤه القالب، طرفاه داخله
    numbers: Callable[[Mapping[str, Any]], Numbers]  # أعداد المسألة من check، وNone لعدد لا يصلح
    phrase: Callable[[Numbers, Problem, random.Random], Dressing]
    approved: bool = False


CONTEXTS: dict[str, Context] = {}


def register(context: Context) -> Context:
    if context.name in CONTEXTS:
        raise ValueError(f"قالب مكرر: {context.name}")
    CONTEXTS[context.name] = context
    return context


def within(found: Numbers, bounds: Mapping[str, tuple[int, int]]) -> bool:
    return all(
        found.get(name) is not None and low <= found[name] <= high for name, (low, high) in bounds.items()
    )


def dress(context: Context, problem: Problem, rng: random.Random) -> Problem | None:
    """المسألة بسياق القالب، أو None حين تخرج أعدادها عن حدوده. لا يمسّ إلا نص السؤال وأول الخطوات."""
    if problem.variant != context.variant:
        raise ValueError(f"القالب {context.name} للصيغة {context.variant} لا {problem.variant or 'بلا اسم'}")
    found = context.numbers(problem.check)
    if not within(found, context.bounds):
        return None
    dressing = context.phrase(found, problem, rng)
    return replace(
        problem, stem=dressing.stem, mcq_stem=dressing.mcq_stem, steps=(dressing.step, *problem.steps)
    )


def generate_in(context: Context, rng: random.Random, kind: str = "essay") -> Problem:
    """مسألة بسياق القالب: تُولَّد الصيغة حتى تقع أعدادها في حدوده، حتميًا بالبذرة."""
    pool = candidates(context.lesson, kind, variant_name=context.variant, course=context.course)
    if not pool:
        raise LevelUnavailableError(f"{context.lesson}/{kind}/{context.variant}")
    fn = pool[0]
    for _ in range(CONTEXT_ATTEMPTS):
        dressed = dress(context, replace(fn(rng), variant=fn.__name__), rng)
        if dressed is not None and (dressed.mcq_ok if kind == "mcq" else dressed.essay_ok):
            return dressed
    raise ExhaustedError(f"تعذر توليد مسألة تصلح للقالب {context.name}")


from . import grade10_contexts  # noqa: E402, F401, I001
