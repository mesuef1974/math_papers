"""معايير عرض الحصة على نموذج الشرائح قبل التصدير (`docs/lesson_prep_plan.md`، «معايير العرض»): حتمية، بلا Django.

هنا S1 إلى S6 وS9 إلى S11 وS13 وS16 (رسم البند في النموذج) وS17 (تفاعل البند في النموذج). S7 (وضوح المقطع) وS8 (الهوية) وS12 (فتح الملف وحتميته)
وS15 (المعادلات الأصلية) وS16 (صورة الرسم) وS17 (ظهور إطار الإجابة بالنقر) على ملف PPTX الناتج في `apps/planning/pptx_checks.py`، وS14 يدوي. الحاجب الفاشل يمنع التصدير (`blocking_failures`)، والتنبيه (S5 وS11) يظهر للمعلم ولا يمنع.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence

from apps.knowledge.domain.course_index import REPRESENTATIONS
from apps.papers.domain.bidi import LRM, NB_HYPHEN, RLM, isolate_number_ranges, range_matches, strip_isolation
from apps.papers.domain.item_bank import OPTION_COUNT

from .check_items import (
    OPTION_LETTERS,
    PeriodItems,
    bullet_widths,
    item_words_source,
    option_fits,
    period_items,
)
from .deck import (
    CLIP_KINDS,
    ITEM_KINDS,
    LINE_CHARS,
    MAX_BULLETS,
    MAX_LINES,
    MIN_BODY_PT,
    MIN_TITLE_PT,
    MINUTES_PER_SLIDE,
    PERIOD_TEXT,
    PROMPT_KINDS,
    REPRESENTATION_LABELS,
    REVEAL_KINDS,
    SELF_LEVELS,
    ExampleClip,
    PeriodDeck,
    PeriodSlide,
    example_alt,
    minutes_note,
    objective_bullet,
    period_deck_key,
    time_units,
    try_alt,
    unit_floor,
)
from .deck_phases import SLIDE_PHASE, has_differentiation, slide_phase
from .plain_math import linear_math, plain_math
from .prep import STAGE_NAMES, PeriodPrep, Recall
from .prep_checks import PASS, CheckResult, _result, blocking_failures
from .prep_sheet import STAGE_LABELS, recall_label
from .slide_math import display

KEY_PATTERN = re.compile(r"^decks/[\w-]+/[\w.]+-k\d+of\d+-p\d+-[0-9a-f]{16}\.pptx$")
# رمز لكل نوع شريحة، والترتيب (S3): العنوان، الاستدعاء، الأهداف، ثم لكل مثال مقاطعه و«حاول أن تحل» والتدريب الصفي،
# ثم الممارسة المستقلة والفحص واختبار الدرس (قرار المالك 2026-12-12) وبطاقة الخروج والتقييم الذاتي والواجب
KIND_CODE = {
    "title": "T",
    "recall": "R",
    "terms": "V",
    "objectives": "O",
    "example": "E",
    "try": "Y",
    "classwork": "C",
    "differentiation": "D",
    "check": "K",
    "exit": "X",
    "selfcheck": "S",
    "quiz": "Q",
    "homework": "H",
}
ORDER = re.compile(r"^TR{1,2}O?V*(E+Y*C?)*D?K*Q?X?S?H?$")
TEACHER_MARKERS = ("DOK", "الطور", "الدقائق")
WORD = re.compile(r"[^\W\d_]+")


def _phase_note(slide) -> tuple[str, str]:
    return (
        isolate_number_ranges(
            PERIOD_TEXT["phase_note"].format(phase=STAGE_LABELS.get(slide.phase, slide.phase))
        ),
        minutes_note(slide),
    )


def s1_input(
    deck: PeriodDeck, prep: PeriodPrep, clips: Sequence[ExampleClip], prep_results: Iterable[CheckResult]
):
    """عرض لكل حصة: مدخله تحضير بلا معيار حاجب فاشل ووحدته معتمدة، ومفتاحه من الحصة وزمنها وتجزئة تحضيرها ومقاطعها."""
    results = tuple(prep_results)
    problems = [f"معيار التحضير {r.code} فاشل" for r in blocking_failures(results)]
    approval = next((r for r in results if r.code == "T2c"), None)
    if approval is None or approval.status != PASS:
        problems.append("وحدة الحصة غير معتمدة (T2c)")
    if (deck.course, deck.lesson, deck.k, deck.n, deck.minutes) != (
        prep.course,
        prep.lesson,
        prep.k,
        prep.n,
        prep.minutes,
    ):
        problems.append("هوية العرض لا تطابق الحصة")
    if not KEY_PATTERN.match(deck.key):
        problems.append(f"مفتاح بغير الصيغة: {deck.key}")
    elif deck.key != period_deck_key(prep, clips):
        problems.append("المفتاح لا يطابق تجزئة التحضير والمقاطع")
    return _result("S1", problems)


def s2_examples(deck: PeriodDeck, prep: PeriodPrep) -> CheckResult:
    """شريحة مثال لكل مثال في التحضير وتتماته بعده بأجزاء متصلة، ولا مقطع لمثال خارج الحصة."""
    problems = []
    own = [e.n for e in prep.examples]
    shown: dict[int, list[int]] = {}
    for s in deck.slides:
        if s.kind == "example" and s.clip is not None:
            shown.setdefault(s.clip.n, []).append(s.clip.part)
    for s in deck.slides:
        if s.clip is not None and s.clip.n not in own:
            problems.append(f"مقطع المثال {s.clip.n} خارج الحصة")
    for e in prep.examples:
        parts = shown.get(e.n, [])
        if not parts:
            problems.append(f"المثال {e.n} بلا شريحة")
        elif parts != list(range(1, len(parts) + 1)):
            problems.append(f"المثال {e.n}: أجزاؤه {parts} غير متصلة")
        elif e.continuations is not None and len(parts) != e.continuations:
            problems.append(f"المثال {e.n}: {len(parts)} شرائح ومقاطعه {e.continuations}")
    order = list(dict.fromkeys(s.refs[0] for s in deck.slides if s.kind == "example" and s.refs))
    if order != [n for n in own if n in shown]:
        problems.append(f"ترتيب الأمثلة {order} لا يطابق التحضير {own}")
    return _result("S2", problems)


def s3b_phases(deck: PeriodDeck, prep: PeriodPrep) -> CheckResult:
    """كل شريحة في مرحلة واحدة من مراحل التحضير هي مرحلة نوعها في الحصة (`slide_phase`)، ولكل محتوى في التحضير شريحة نوعه
    (فلا تخفيه شرائح نوع آخر في مرحلته)."""
    problems = []
    stages = {s.name for s in prep.stages}
    for i, s in enumerate(deck.slides, 1):
        if s.phase not in STAGE_NAMES or s.phase not in stages:
            problems.append(f"الشريحة {i}: مرحلة {s.phase} ليست في التحضير")
        elif s.kind not in SLIDE_PHASE or slide_phase(prep, s.kind) != s.phase:
            problems.append(f"الشريحة {i}: النوع {s.kind} ليس في مرحلة {s.phase}")
    content = {
        "recall": True,
        "objectives": bool(prep.objectives),
        "example": bool(prep.examples),
        "classwork": bool(prep.classwork),
        "differentiation": has_differentiation(prep),
        "check": bool(prep.formative),
        "exit": bool(prep.exit_ticket),
        "quiz": bool(prep.quiz),
        "homework": bool(prep.has_homework),
    }
    present = {s.kind for s in deck.slides}
    problems += [
        f"مرحلة {slide_phase(prep, kind)} ذات محتوى بلا شريحة {kind}"
        for kind, has in content.items()
        if has and kind not in present
    ]
    return _result("S3b", problems)


def s3_order(deck: PeriodDeck, prep: PeriodPrep) -> CheckResult:
    """الترتيب يتبع المراحل، وكتلة كل مثال (مقاطعه وتدريبه) متصلة وتخصه وحده."""
    problems = []
    unknown = sorted({s.kind for s in deck.slides} - set(KIND_CODE))
    if unknown:
        return _result("S3", [f"نوع شريحة غير معروف: {unknown}"])
    sequence = "".join(KIND_CODE[s.kind] for s in deck.slides)
    if not ORDER.match(sequence):
        problems.append(f"ترتيب الشرائح {sequence} لا يتبع المراحل")
    block: int | None = None
    for s in deck.slides:
        if s.kind == "example":
            if s.clip is not None and s.clip.part == 1:
                block = s.refs[0] if s.refs else None
        elif s.kind in ("try", "classwork"):
            if s.refs != (block,):
                problems.append(f"شريحة {s.kind} للمثال {s.refs} داخل كتلة المثال {block}")
        else:
            block = None
    classwork = {c.example for c in prep.classwork}
    blocks = [s.refs[0] for s in deck.slides if s.kind == "classwork" and s.refs]
    if blocks != [e.n for e in prep.examples if e.n in classwork]:
        problems.append("شرائح التدريب الصفي لا تطابق تدريبات التحضير")
    return _result("S3", problems)


def _objectives_problems(slide: PeriodSlide, prep: PeriodPrep, name: str) -> list[str]:
    expected = tuple(o.example for o in prep.objectives)
    own = {e.n for e in prep.examples}
    problems = []
    if slide.refs != expected:
        problems.append(f"{name}: أهداف الأمثلة {slide.refs} بدل {expected}")
    problems += [f"{name}: هدف لمثال خارج الحصة: {n}" for n in slide.refs if n not in own]
    bullets = tuple(objective_bullet(prep, i) for i in range(len(prep.objectives)))
    if slide.bullets != bullets:
        problems.append(f"{name}: نصوص الأهداف لا تطابق أهداف الحصة")
    return problems


def s4_objectives(deck: PeriodDeck, prep: PeriodPrep) -> CheckResult:
    """شريحة الأهداف وشريحة التقييم الذاتي في الغلق تحملان أهداف الحصة بترتيبها ونصوصها، لا أهداف الدرس: واحدة لكل منهما
    لحصة ذات أهداف، ولا شيء لحصة بلا أهداف."""
    problems = []
    closing = any(stage.name == "closing" for stage in prep.stages)
    for kind, name in (("objectives", "شريحة الأهداف"), ("selfcheck", "شريحة التقييم الذاتي")):
        slides = [s for s in deck.slides if s.kind == kind]
        if not prep.objectives or (kind == "selfcheck" and not closing):
            if slides:
                problems.append(f"{name} لحصة بلا أهداف أو بلا غلق")
        elif len(slides) != 1:
            problems.append(f"{len(slides)} من {name} بدل واحدة")
        else:
            problems += _objectives_problems(slides[0], prep, name)
    return _result("S4", problems)


def s5_pace(deck: PeriodDeck, prep: PeriodPrep) -> CheckResult:
    """عدد وحدات الزمن (`time_units`: خطوات مقطع المثال الواحد وشرائح المصطلحات المتتالية وحدة) لا يتجاوز دقائق الحصة ÷ 2،
    ولكل شريحة طورها ودقائق وحدتها في ملاحظات المتحدث، وشرائح الوحدة بدقائق واحدة وكل منها بموضعها فيها (`step` من
    `steps`، قرار المالك 2026-12-12) فلا تُقرأ دقائق الوحدة مكررة على كل شريحة. ومجموع وحدات كل مرحلة دقائقها في التحضير،
    وكل مرحلة تسع الحد الأدنى لشرائحها (`MIN_MINUTES`، قرار المالك 2026-12-11): المرحلة الضيقة تنبيه باسمها."""
    problems = []
    limit = prep.minutes // MINUTES_PER_SLIDE
    units = time_units(deck.slides)
    if len(units) > limit:
        problems.append(f"{len(units)} شريحة والحد {limit}")
    for i, s in enumerate(deck.slides, 1):
        if s.minutes < 1:
            problems.append(f"الشريحة {i} بلا دقائق")
        if s.notes[:2] != _phase_note(s):
            problems.append(f"الشريحة {i}: الطور والدقائق ليسا أول الملاحظات")
    problems += [
        f"شرائح {u[0].kind} المتتالية بدقائق مختلفة" for u in units if len({s.minutes for s in u}) > 1
    ]
    problems += [
        f"شرائح {u[0].kind} المتتالية بلا موضع كل منها في وحدتها"
        for u in units
        if [(s.step, s.steps) for s in u]
        != ([(j, len(u)) for j in range(1, len(u) + 1)] if len(u) > 1 else [(0, 0)])
    ]
    for stage in prep.stages:
        mine = [u for u in units if u[0].phase == stage.name]
        if not mine:
            continue
        used = sum(u[0].minutes for u in mine)
        least = sum(unit_floor(prep, u) for u in mine)
        label = STAGE_LABELS.get(stage.name, stage.name)
        if used != stage.minutes:
            problems.append(f"{label}: مجموع دقائق شرائحها {used} وفي التحضير {stage.minutes}")
        if least > stage.minutes:
            problems.append(f"{label}: الحد الأدنى لشرائحها {least} دقيقة وزمنها {stage.minutes}")
    total = sum(u[0].minutes for u in units)
    if total > prep.minutes:
        problems.append(f"مجموع الدقائق {total} أكثر من {prep.minutes}")
    return _result("S5", problems)


def _lines(text: str, width: int = LINE_CHARS) -> int:
    return math.ceil(len(strip_isolation(display(text))) / width)


def s6_density(deck: PeriodDeck) -> CheckResult:
    """ست نقاط على الأكثر وكل نقطة سطران على الأكثر، وكل بديل في أسطر خانته بتخطيطه، والعنوان سطر واحد، وخط النص
    والبدائل 24pt فأكثر والعنوان 32pt فأكثر."""
    problems = []
    for i, s in enumerate(deck.slides, 1):
        if len(s.bullets) > MAX_BULLETS:
            problems.append(f"الشريحة {i}: {len(s.bullets)} نقاط")
        # نص شريحة الرسم أضيق، إلا فوق شبكة الخيارات الرسومية وسؤال البند ذي الرسم المعطى فبعرض الشريحة
        widths = bullet_widths(
            len(s.bullets),
            graph=s.graph is not None,
            option_graphs=bool(s.option_graphs),
            given=s.given_graph,
        )
        problems += [
            f"الشريحة {i}: نقطة أطول من {MAX_LINES} سطرين"
            for b, width in zip(s.bullets, widths, strict=True)
            if _lines(b, width) > MAX_LINES
        ]
        if s.option_cols and not option_fits(s.options, (s.option_cols, s.option_pt), given=s.given_graph):
            problems.append(f"الشريحة {i}: بديل لا تسعه خانته بتخطيط {s.option_cols} × {s.option_pt}pt")
        if s.option_cols and s.option_pt < MIN_BODY_PT:
            problems.append(f"الشريحة {i}: خط البدائل {s.option_pt}pt")
        if _lines(s.title) > 1:
            problems.append(f"الشريحة {i}: العنوان أطول من سطر")
        if s.body_pt < MIN_BODY_PT:
            problems.append(f"الشريحة {i}: خط النص {s.body_pt}pt")
        if s.title_pt < MIN_TITLE_PT:
            problems.append(f"الشريحة {i}: خط العنوان {s.title_pt}pt")
    return _result("S6", problems)


def _ranges_isolated(text: str) -> bool:
    """كل مدى رقمي في النص بين LRM وRLM: بعزل المدى نفسه، أو داخل مقطع رياضي `plain_math` (له LRM وRLM حوله)."""
    wrapped = [m.group(1) for m in re.finditer(f"{LRM}(.*?){RLM}", text)]
    for m in range_matches(strip_isolation(text)):
        isolated = f"{LRM}{m.group(0).replace('-', NB_HYPHEN)}{RLM}"
        if isolated not in text and not any(m.group(0) in w for w in wrapped):
            return False
    return True


def s9_direction(deck: PeriodDeck) -> CheckResult:
    """كل شريحة من اليمين إلى اليسار، وكل مدى رقمي في نصوصها معزول بـ `isolate_number_ranges`."""
    problems = []
    for i, s in enumerate(deck.slides, 1):
        if not s.rtl:
            problems.append(f"الشريحة {i} ليست من اليمين")
        problems += [
            f"الشريحة {i}: مدى غير معزول في {strip_isolation(t)!r}"
            for t in s.texts
            if not _ranges_isolated(t)
        ]
    return _result("S9", problems)


def s10_accessibility(deck: PeriodDeck, prep: PeriodPrep) -> CheckResult:
    """عنوان لكل شريحة، ولكل صورة نص بديل برقم المثال وصفحته، والصورة في شرائح الأمثلة وحدها وتخص مثالها."""
    problems = []
    examples = {e.n: e for e in prep.examples}
    for i, s in enumerate(deck.slides, 1):
        if not s.title.strip():
            problems.append(f"الشريحة {i} بلا عنوان")
        if any(not b.strip() for b in s.bullets):
            problems.append(f"الشريحة {i}: نقطة فارغة")
        if (s.clip is not None) != (s.kind in CLIP_KINDS):
            problems.append(f"الشريحة {i}: صورة في غير موضعها ({s.kind})")
        if s.clip is None:
            continue
        e = examples.get(s.clip.n)
        if s.refs != (s.clip.n,):
            problems.append(f"الشريحة {i}: الصورة للمثال {s.clip.n} والشريحة لـ {s.refs}")
        if e is None or s.alt != (try_alt(e) if s.kind == "try" else example_alt(e)):
            problems.append(f"الشريحة {i}: نص بديل ناقص للمثال {s.clip.n}")
    return _result("S10", problems)


def s11_notes(deck: PeriodDeck) -> CheckResult:
    """جانب المعلم في الملاحظات: الطور والدقائق، وعمق كل تمرين في شرائح التمارين، ولا شيء منه على الشريحة."""
    problems = []
    for i, s in enumerate(deck.slides, 1):
        if s.notes[:2] != _phase_note(s):
            problems.append(f"الشريحة {i}: الطور والدقائق ليسا في الملاحظات")
        if s.kind in ("classwork", "differentiation", "homework") and not any("DOK" in n for n in s.notes):
            problems.append(f"الشريحة {i}: عمق التمارين ليس في الملاحظات")
        problems += [
            f"الشريحة {i}: «{m}» على الشريحة"
            for m in TEACHER_MARKERS
            if any(m in t for t in (s.title, *s.bullets, s.prompt, *s.levels))
        ]
    return _result("S11", problems)


def _words(texts: Iterable[str | None]) -> set[str]:
    return {w for t in texts if t for w in WORD.findall(t)}


def allowed_words(prep: PeriodPrep, items: PeriodItems | None = None) -> frozenset[str]:
    """كلمات العرض المقرَّرة: قوالبه وتسميات المراحل والتمثيلات والاستدعاء، ورموز المعايير، ونصوص الأهداف المؤلَّفة، ونصوص
    بنوده (`items` حين تخالف `period_items`: تهيئة شعبة معتمدة)."""
    templates = [re.sub(r"\{[^}]*\}", " ", t) for t in PERIOD_TEXT.values()]
    recalls = [
        recall_label(Recall(kind, "0", 1)) for kind in ("previous_lesson", "previous_period", "exit_review")
    ]
    recalls.append(recall_label(Recall("prior_knowledge")))
    authored = [p for o in prep.objectives if o.source == "authored" for p in o.parts]
    items = items or period_items(prep)
    shown = (
        *items.formative.values(),
        *([items.exit] if items.exit else []),
        *items.warmup,
    )
    bank_texts = [t for item in shown for t in item_words_source(item)]
    opened = [*items.open.values(), *([items.exit_open] if items.exit_open else [])]
    bank_texts += [plain_math(linear_math(t)) for q in opened for t in (q.problem.stem, q.problem.answer)]
    return frozenset(
        _words(
            [
                *templates,
                "مثال المثال التمرين ص",  # كلمات `book_ref` التي تدخل القوالب
                *STAGE_LABELS.values(),
                *REPRESENTATION_LABELS.values(),
                *REPRESENTATIONS,
                *recalls,
                *prep.standards,
                prep.lesson_title,
                *(text for term in prep.terms for text in term),
                *authored,
                *bank_texts,
            ]
        )
    )


def s13_no_guide_text(deck: PeriodDeck, prep: PeriodPrep, items: PeriodItems | None = None) -> CheckResult:
    """لا نص دليل: كل كلمة في العرض من قوالبه أو من نص هدف مؤلَّف، ولا مقطع إلا لأمثلة الحصة في شرائح الأمثلة."""
    problems = []
    allowed = allowed_words(prep, items)
    own = {e.n for e in prep.examples}
    for i, s in enumerate(deck.slides, 1):
        foreign = sorted(_words(s.texts) - allowed)
        if foreign:
            problems.append(f"الشريحة {i}: كلمات من خارج القوالب {foreign[:5]}")
        if s.clip is not None and (s.kind not in CLIP_KINDS or s.clip.n not in own):
            problems.append(f"الشريحة {i}: مقطع خارج أمثلة الحصة")
    return _result("S13", problems)


def s16_item_graph(deck: PeriodDeck) -> CheckResult:
    """رسم البند في شرائح البنود وحدها، ولا يجتمع مع مقطع، وله نص بديل (صورته في الملف: `pptx_checks`)."""
    problems = []
    for i, s in enumerate(deck.slides, 1):
        if s.graph is None and not s.option_graphs:
            continue
        if s.option_graphs and len(s.option_graphs) != OPTION_COUNT:
            problems.append(f"الشريحة {i}: رسوم الخيارات {len(s.option_graphs)}")
        if s.clip is not None:
            problems.append(f"الشريحة {i}: رسم ومقطع معًا")
        if s.kind not in ITEM_KINDS:
            problems.append(f"الشريحة {i}: رسم في غير شريحة بند ({s.kind})")
        if s.graph is not None and not s.alt.strip():
            problems.append(f"الشريحة {i}: رسم بلا نص بديل")
    return _result("S16", problems)


def _is_item(slide: PeriodSlide) -> bool:
    """شريحة بند موضوعي: بدائله في خانات (نصية أو رسومية)."""
    return bool(slide.option_cols or slide.option_graphs)


def s17_item_interaction(deck: PeriodDeck) -> CheckResult:
    """تفاعل البند (قرار المالك 2026-12-11): كل بند موضوعي بدائله في خانات؛ وفي التذكّر والتحقّق وحدهما سطر «اختر ثم برّر»
    وإطار الإجابة الذي يظهر بالنقر على البديل نفسه الذي في ملاحظات المتحدث؛ وسلّم التقييم الذاتي في شريحته وحدها."""
    problems = []
    justify = PERIOD_TEXT["justify_prompt"]
    levels = tuple(PERIOD_TEXT[f"level_{level}"] for level in SELF_LEVELS)
    keys = {PERIOD_TEXT["answer_note"].format(letter=letter) for letter in OPTION_LETTERS}
    for i, s in enumerate(deck.slides, 1):
        item = _is_item(s)
        if not item and any(n in keys for n in s.notes):  # بند موضوعي (مفتاحه في الملاحظات) بدائله نقاط
            problems.append(f"الشريحة {i}: بدائل بند بلا خانات")
        reveal = item and s.kind in REVEAL_KINDS
        if reveal != (s.answer is not None):
            problems.append(f"الشريحة {i}: كشف الإجابة في غير موضعه ({s.kind})")
        if s.answer is not None:
            if not 0 <= s.answer < len(OPTION_LETTERS):
                problems.append(f"الشريحة {i}: موضع إجابة غير صالح {s.answer}")
            elif PERIOD_TEXT["answer_note"].format(letter=OPTION_LETTERS[s.answer]) not in s.notes:
                problems.append(f"الشريحة {i}: إطار الإجابة على غير البديل الذي في الملاحظات")
        if s.kind == "selfcheck":
            if s.prompt != PERIOD_TEXT["selfcheck_prompt"] or s.levels != levels:
                problems.append(f"الشريحة {i}: سلّم التقييم الذاتي ناقص")
        else:
            expected = justify if item and s.kind in PROMPT_KINDS else ""
            if s.prompt != expected:
                problems.append(f"الشريحة {i}: سطر «اختر ثم برّر» في غير موضعه ({s.kind})")
            if s.levels:
                problems.append(f"الشريحة {i}: سلّم تقييم ذاتي في غير شريحته")
    return _result("S17", problems)


def check_deck(
    deck: PeriodDeck,
    prep: PeriodPrep,
    clips: Sequence[ExampleClip],
    prep_results: Iterable[CheckResult],
    items: PeriodItems | None = None,
) -> tuple[CheckResult, ...]:
    """معايير العرض الآلية على النموذج بترتيب رموزها؛ `items` بنود العرض حين تخالف `period_items` كما بُني بها."""
    return (
        s1_input(deck, prep, clips, prep_results),
        s2_examples(deck, prep),
        s3b_phases(deck, prep),
        s3_order(deck, prep),
        s4_objectives(deck, prep),
        s5_pace(deck, prep),
        s6_density(deck),
        s9_direction(deck),
        s10_accessibility(deck, prep),
        s11_notes(deck),
        s13_no_guide_text(deck, prep, items),
        s16_item_graph(deck),
        s17_item_interaction(deck),
    )
