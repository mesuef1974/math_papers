"""عرض الحصة من تحضيرها (المرحلة 4 من `docs/lesson_prep_plan.md`): نموذج شرائح حتمي بلا Django ولا نص دليل.

المدخل الوحيد تحضير حصة ومقاطع أمثلتها: لكل شريحة مرحلتها من مراحل التحضير ودقائقها وملاحظات المتحدث، وكل نص فيها من
قوالب `PERIOD_TEXT` أو من سلوك هدف مؤلَّف معتمد. صور الأمثلة المقصوصة من كتاب الطالب تأتي من طبقة الأصول الخاصة ولا تدخل
المستودع. الناقص لا يُخمَّن: مثال بلا مقطع أو مقطع خارج الحصة خطأ لا تجاهل. معايير النموذج في `deck_checks.py`، والتصدير
ومعايير الملف (S7 وS8 وS12) في `pptx_export.py` و`pptx_checks.py`.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace

from apps.papers.domain.bidi import isolate_number_ranges
from apps.papers.domain.book_source import book_ref, number_list, numbers_with_pages

from .adaptive_prep import PinnedTarget, pins_digest
from .calendar_engine import PlanningError
from .check_items import (
    OPTION_LETTERS,
    OpenQuestion,
    PeriodItems,
    book_exercise,
    lettered_options,
    option_layout,
    period_items,
    question_parts,
    split_check_questions,
)
from .graph_alt import GRAPH_ALT_TEXT, graph_alt
from .plain_math import plain_math
from .prep import (
    GENERATED_HOMEWORK_TEXT,
    GENERATED_TIERS_TEXT,
    QUIZ_STAGE,
    PeriodPrep,
    PrepExample,
    generated_text,
    prep_digest,
)
from .prep_sheet import STAGE_LABELS, recall_label, split_minutes
from .slide_math import display, isolate_outside_math

REPRESENTATION_LABELS = {
    "بياني": "بياني",
    "جبري": "جبري",
    "سياق": "سياق حياتي",
    "جدولي": "جدولي",
    "لفظي": "لفظي",
}


class DeckError(PlanningError):
    """مدخل لا يصلح لبناء عرض."""


LEGACY_CUT_RULE = (
    1  # القاعدة الأولى: يُقص المقطع الأطول من 1.13 من عرضه، والتتمة القصيرة دون حد S7 تُضمّ إلى ما قبلها
)
CUT_RULE = (
    2  # خطوات بعرض منطقة المحتوى (قرار المالك 2026-12-11)؛ ما حُسب بالأولى يُعرض بها حتى يُعاد قصّه عند النشر
)
# كل تغيير في `example_clips.find_cuts` أو هندسة `STEP_BOX` بعد نشر الأصول قاعدةٌ جديدة: رقم جديد هنا يعيد `publish_assets` قصّ
# ما حُسب بغيره، وتُقرَّر معه طريقة عرض القاعدة السابقة (التحقق في `ExampleClip` و`pptx_export.is_step` يعرف القاعدتين وحدهما).


@dataclass(frozen=True)
class ExampleClip:
    """مثال مقصوص من صفحة الكتاب: صورة PNG بأبعادها ورقم المثال في الدرس. `part` 1 للمثال و2 فما فوق لتتمته («تابع المثال»)."""

    n: int
    png: bytes
    width_px: int
    height_px: int
    part: int = 1
    kind: str = "example"  # example | practice («حاول أن تحل» لمثال: مقطع التدريب من كتاب الطالب)
    cuts: tuple[int, ...] = ()  # صفوف قص المقطع الطويل (`example_clips.find_cuts`)؛ فارغ: يُعرض كما هو
    rule: int = CUT_RULE  # القاعدة التي حُسبت بها `cuts`، ومنها ضمّ الأجزاء وتخطيط شريحتها وحد S7

    def __post_init__(self) -> None:
        if self.kind not in ("example", "practice"):
            raise DeckError(f"نوع مقطع غير معروف: {self.kind}")
        if self.part < 1:
            raise DeckError(f"جزء المثال {self.n} غير صالح")
        if self.rule not in (LEGACY_CUT_RULE, CUT_RULE):
            raise DeckError(f"قاعدة قص غير معروفة للمثال {self.n}: {self.rule}")
        if self.width_px <= 0 or self.height_px <= 0:
            raise DeckError(f"أبعاد صورة المثال {self.n} غير صالحة")
        if not self.png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise DeckError(f"صورة المثال {self.n} ليست PNG")


# ---- عرض الحصة من تحضيرها ----

# الإعداد: أرقام التصميم في مكان واحد (افتراضات تُراجع بعد أول تجربة في الصف)
PERIOD_DECK_FORMAT = 31  # 31: مؤقت الشريحة تحت شريط العنوان يتناقص بدقائقها ولا تقفزه نقرة الكشف (قرار المالك 2026-12-12)؛ 30: اختبار الدرس في الممارسة المستقلة بعد التحقّق لا في الغلق، في كل حصة أخيرة (قرار المالك 2026-12-12)؛ 29: شارة دقائق الوحدة متعددة الشرائح وملاحظتها بمجموعها وموضع الشريحة فيها «8 د • 2 من 3» (قرار المالك 2026-12-12)؛ 28: دقائق كل شريحة بحد أدنى لنوعها، وخطوات المثال الواحد وحدة زمن واحدة بدقائقها، والتحقّق في الممارسة المستقلة، والحصة بلا مثال كورقة التحضير (قرار المالك 2026-12-11)؛ 27:البدائل شبكة 2×2 بخط أكبر والطويلة صفوف بقياس PowerPoint للرموز الطويلة، وإطار الإجابة يظهر بالنقر وسطر «اختر ثم برّر» في التذكّر والتحقّق، وشريحة تقييم ذاتي بالأهداف بعد بطاقة الخروج (قرار المالك 2026-12-11)؛ 26: مثال الكتاب خطوات بعرض منطقة المحتوى تحت شريط أرق بلا صف المراحل، وS7 هندسي (قرار المالك 2026-12-11)؛ 25: المصطلح الإنجليزي عبارة لا معادلة، والمعادلة التي يسعها سطر مربعها لا تنكسر بين سطرين (قرار المالك 2026-12-10)؛ 24: سطر الحقوق «© قسم الرياضيات» (قرار المالك 2026-12-09)؛ 23: بطاقة الخروج بصيغة الرسم أولًا وبقياس السؤال فوق الرسم، وصيغة البنائي غير صيغتها دائمًا؛ 22: الرسم أولًا في بنود التقييم البنائي وسؤال التهيئة، والسؤال بعرض الشريحة فوق الرسم؛ 21: «اختر الرسم الصحيح» بشبكة خيارات 2×2، و«مثّل بيانيًا» سؤالًا مفتوحًا بشبكته؛ 20: بنود الرسم المعطى تدخل شرائح البنود (فُتحت البوابة)؛ 19:نص البند ببدائل «أيّ مما يأتي …؟» (الصياغة من المولّد لا من التحضير، فلا يتغير المفتاح بتغيرها وحدها)؛ 18: صيغ الرسم في بنك العاشر؛ 17: تمرين محجوز لبطاقة الخروج؛ 16: قالب المالك (شعار الوزارة واسم المدرسة، وتذييل بلا رقم الجوال)؛ 15: شريحة المصطلحات؛ 14: سؤال محدد في التقييم البنائي والخروج؛ 13: سؤالا تهيئة بشريحتين؛ 12: المقطع الطويل يُقص عند فراغ أبيض؛ 11: سؤال التحقق من صيغة غير صيغة بطاقة الخروج؛ 10: اسم الدرس على الغلاف وبلا شريحة «حل المثال»؛ 9: صيغ الشرائح معادلات PowerPoint أصلية؛ 8: لا يُعزل المدى داخل تعبير رياضي؛ 7:صيغ LaTeX رموزًا مقروءة في البنود (6: شريط المراحل ودقائق المرحلة على الشريحة (5: بند الاسترجاع المتباعد في شريحة التذكّر؛ 4: بنود البنك في التحقق والخروج؛ 3: تخطيطات الماستر ورقم الشريحة)
MINUTES_PER_SLIDE = 2
TITLE_PT, BODY_PT = 36, 28
MIN_TITLE_PT, MIN_BODY_PT = 32, 24
MAX_BULLETS = 6
MAX_LINES = 2
LINE_CHARS = 60  # حروف السطر بخط 24pt في منطقة محتوى 16:9 (تقدير محافظ)

# لكل نوع شريحة مرحلته من مراحل التحضير
SLIDE_PHASE = {
    "title": "warmup",
    "recall": "warmup",
    "objectives": "objectives",
    "terms": "objectives",
    "example": "direct",
    "try": "guided",
    "classwork": "guided",
    "differentiation": "independent",
    "check": "independent",  # كعمود «التحقق من الفهم» في ورقة التحضير (قرار المالك 2026-12-11)
    "exit": "closing",
    "selfcheck": "closing",
    "quiz": QUIZ_STAGE,
    "homework": "closing",
}
# الحصة بلا مثال (الأخيرة: مراجعة الدرس) كصفها في ورقة التحضير (قرار المالك 2026-12-11): المراجعة بالمسارين في زمن التعليم
# المباشر، ومتابعة الأداء بالتحقّق في زمن الممارسة الموجهة؛ واختبار الدرس في مرحلته `QUIZ_STAGE` كغيرها من الحصص الأخيرة
REVIEW_PHASE = {"differentiation": "direct", "check": "guided"}
# الحد الأدنى لدقائق كل نوع شريحة (قرار المالك 2026-12-11): لكل خطوة في شرائح المقاطع، ولكل سؤال في اختبار الدرس، ولكل وحدة
# زمن في غيرهما. وما يفضل في المرحلة بعد حدودها يذهب إلى نشاطها (`ELASTIC_KINDS`) بالتساوي، أو إلى شرائحها كلها إن لم يكن فيها
# نشاط؛ والمرحلة التي لا تسع حدودها تُوزَّع ما أمكن وينبّه S5 باسمها، ولا تستعير من غيرها
MIN_MINUTES = {
    "title": 1,
    "recall": 2,
    "objectives": 1,
    "terms": 1,
    "example": 1,
    "try": 1,
    "classwork": 3,
    "differentiation": 3,
    "check": 2,
    "exit": 3,
    "selfcheck": 1,
    "quiz": 2,
    "homework": 1,
}
ELASTIC_KINDS = frozenset({"example", "try", "classwork", "differentiation"})
# شريط المراحل على كل شريحة بعد العنوان: اسم قصير لكل مرحلة، وشارة دقائق المرحلة الحالية (قرار المالك 2026-11-24: شارة ثابتة بلا
# برمجة؛ جانب الوقت في الملاحظات يبقى كما هو). ومعها مؤقت يتناقص بدقائق الشريحة بمؤثر بلا ماكرو (قرار المالك 2026-12-12،
# `pptx_export._timer`): تقريبي يبدأ من جديد مع كل عرض للشريحة، والعدّ التنازلي الدقيق للحصة كلها في وضع الحصة
STAGE_SHORT = {
    "warmup": "التهيئة",
    "objectives": "الأهداف",
    "direct": "التعليم",
    "guided": "الموجَّهة",
    "independent": "المستقلة",
    "closing": "الغلق",
}
MINUTES_BADGE = "{minutes} د"
# شرائح وحدة الزمن الواحدة (خطوات المثال، المصطلحات المتتالية) بدقائقها كلها وموضع الشريحة فيها، لا بدقائقها مكررة على كل
# شريحة فتبدو أضعافها (قرار المالك 2026-12-12). الموضع بكلمة «من» لا بشرطة مائلة: «2/3» تُقرأ كسرًا وتنقلب في فقرة RTL.
# والفاصل «•» لا «·»: الثانية رمز ضرب في `slide_math` فتُكتب مع الرقم بعدها معادلة.
MINUTES_STEP_BADGE = "{minutes} د • {step} من {steps}"
CLIP_KINDS = frozenset({"example", "try"})
ITEM_KINDS = frozenset({"recall", "check", "exit"})  # شرائح البنود: فيها وحدها رسم البند (S16)
# المحور 2 (قرار المالك 2026-12-11): إطار الإجابة الصحيحة يظهر بالنقر، وسطر «اختر ثم برّر» ظاهر تحت السؤال، في التذكّر
# والتحقّق وحدهما؛ بطاقة الخروج يجيب عنها الطالب في بطاقته الورقية وتُدخل نتائجها، فلا إجابة لها على الشاشة ولا سطر.
REVEAL_KINDS = frozenset({"recall", "check"})
PROMPT_KINDS = frozenset({"recall", "check"})
# سلّم التقييم الذاتي في شريحة الغلق: ثلاثة أصابع من الأعلى (قرار المالك 2026-12-11)
SELF_LEVELS = (3, 2, 1)

# قوالب كل نص في العرض (الشريحة والنص البديل والملاحظات)؛ S13 يقيس كلمات العرض بكلماتها
PERIOD_TEXT = {
    "title": "الدرس {lesson}",
    "period": "الحصة {k} من {n}",
    "standards": "المعايير: {codes}",
    "book_pages": "كتاب الطالب: ص {pages}",
    "recall_title": "تذكّر",
    "objectives_title": "أهداف الحصة",
    "terms_title": "المصطلحات",
    "term": "{ar} ({en})",
    "objective_pending": "{ref}: نص الهدف معلَّق",
    "objective_note": "{ref}: الشرط: {condition} · المعيار: {criterion}",
    "example_title": "{ref}",
    "continued_title": "تابع {ref}",
    "try_title": "حاول أن تحل: {ref}",
    "alt": "{ref} من كتاب الطالب",
    "try_continued_title": "تابع حاول أن تحل: {ref}",
    "try_alt": "حاول أن تحل: {ref} من كتاب الطالب",
    **GRAPH_ALT_TEXT,  # النص البديل لرسم البند (`graph_alt.py`، يشاركه ملف التحضير)
    "classwork_title": "تدريب صفي: {ref}",
    "exercises": "حلّ تمارين الكتاب: {numbers}",
    "independent_title": "الممارسة المستقلة",
    "basic": "المسار الأساسي: تمارين الكتاب {numbers}",
    "advanced": "المسار المتقدم: تمارين الكتاب {numbers}",
    "check_title": "تحقّق من فهمك",
    "skill_question": "سؤال من مهارة {ref}",
    "open_note": "{ref}: الإجابة: {answer}",
    "book_question": "حلّ {exercise} من كتاب الطالب (مهارة {ref})",
    "book_note": "{exercise}: راجع إجابته في دليل المعلم",
    "exit_title": "بطاقة الخروج",
    "option_letters": "أ ب ج د",
    "answer_note": "الإجابة الصحيحة: {letter}",
    "distractor_note": "الخيار {letter}: {misconception}",
    "choose_justify_note": "اختر ثم برّر: يختار الطالب وحده قبل التفاعل ثم يكتب مبرره فرديًا بعده",
    "justify_prompt": "اختر وحدك، ثم برّر اختيارك",
    "reveal_note": "النقرة التالية تُظهر إطار الإجابة الصحيحة: انقر بعد أن يختار كل طالب ويبرّر",
    "selfcheck_title": "قيّم تعلّمك",
    "selfcheck_prompt": "ارفع أصابعك عند كل هدف",
    "level_3": "أستطيع وحدي",
    "level_2": "أستطيع بمساعدة",
    "level_1": "لم أتمكن بعد",
    "selfcheck_note": "اقرأ كل هدف وحده ليرفع كل طالب أصابعه: 3 أستطيع وحدي، 2 بمساعدة، 1 لم أتمكن بعد؛ ومن يرفع واحدًا يُتابَع في الحصة التالية",
    "quiz_title": "اختبار الدرس",
    "quiz_count": "عدد الأسئلة {count}",
    "homework_title": "الواجب",
    "phase_note": "الطور: {phase}",
    "minutes_note": "الدقائق: {minutes}",
    "minutes_example_note": "الدقائق: {minutes} للمثال، الخطوة {step} من {steps}",
    "minutes_try_note": "الدقائق: {minutes} لـ«حاول أن تحل»، الخطوة {step} من {steps}",
    "minutes_terms_note": "الدقائق: {minutes} للمصطلحات، الشريحة {step} من {steps}",
    "representations_note": "التمثيلات: {labels}",
    "depth_note": "عمق التمارين: {depths}",
    "exercise_depth_note": "{ref}: DOK {dok}",
    # سطرا المسائل المولّدة (`prep.generated_text`، مصدرهما الواحد): هنا ليدخلا كلمات العرض المقرَّرة (S13)
    "generated_tiers": GENERATED_TIERS_TEXT,
    "generated_homework": GENERATED_HOMEWORK_TEXT,
    "generated_tiers_note": "مسائل {ref} المولّدة: DOK {dok}، الأساسي بأدنى مستوى في صيغه والمتقدم بأعلاه",
    "generated_homework_note": "مسألة {ref} المولّدة: DOK {dok}، بأدنى مستوى في صيغه",
    "differentiation_note": "الدعم بالمسار الأساسي لمن يحتاجه، والإثراء بالمسار المتقدم",
    "conceptual_note": "مثال مفاهيمي: أسئلة شفهية عن الاشتقاق بلا تدريب",
    "quiz_note": "أعماق الاختبار: {depths}",
}


@dataclass(frozen=True)
class PeriodSlide:
    """شريحة في عرض الحصة: نوعها ومرحلتها ودقائقها، و`refs` أرقام الأمثلة التي تخصها، والملاحظات للمعلم وحده."""

    kind: str
    phase: str
    title: str
    bullets: tuple[str, ...] = ()
    refs: tuple[int, ...] = ()
    clip: ExampleClip | None = None
    alt: str = ""
    minutes: int = 0  # دقائق وحدة زمنها (`time_units`): المثال بخطواته كلها
    step: int = 0  # موضع الشريحة في وحدة زمنها متعددة الشرائح من 1، و0 للشريحة المفردة
    steps: int = 0  # عدد شرائح وحدة زمنها حين تكون أكثر من واحدة، و0 للشريحة المفردة
    notes: tuple[str, ...] = ()
    title_pt: int = TITLE_PT
    body_pt: int = BODY_PT
    rtl: bool = True
    graph: dict | None = field(default=None, hash=False)  # رسم البند (`Item.graph`)؛ غير المقطع
    option_graphs: tuple[dict, ...] = field(default=(), hash=False)  # رسوم الخيارات بترتيب حروفها
    given_graph: bool = False  # شريحة بند برسم معطى (التحقق والتهيئة والخروج، لا «مثّل بيانيًا»): سؤاله بعرض الشريحة فوق الرسم وخياراته بجانبه
    prompt: str = ""  # سطر تعليمات ظاهر تحت السؤال (أو الأهداف) بلون الهوية
    answer: int | None = None  # موضع البديل الصحيح الذي يظهر إطاره بالنقر؛ `None` بلا كشف
    option_cols: int = 0  # تخطيط البدائل النصية (`check_items.option_layout`): أعمدتها، و0 بلا بدائل في خانات
    option_pt: int = 0  # خط البدائل في خاناتها
    levels: tuple[str, ...] = ()  # درجات التقييم الذاتي بترتيب `SELF_LEVELS` (شريحة الغلق)

    @property
    def options(self) -> tuple[str, ...]:
        """البدائل النصية بحروفها في خاناتها (بعد السؤال في النقاط)."""
        return self.bullets[1:] if self.option_cols else ()

    @property
    def texts(self) -> tuple[str, ...]:
        """نصوص الشريحة كما تُقرأ (النقاط تحمل `$...$` ليكتبها التصدير معادلات)."""
        raw = (
            self.title,
            *self.bullets,
            *((self.prompt,) if self.prompt else ()),
            *self.levels,
            *((self.alt,) if self.alt else ()),
            *self.notes,
        )
        return tuple(display(t) for t in raw)


@dataclass(frozen=True)
class PeriodDeck:
    key: str
    course: str
    lesson: str
    k: int
    n: int
    minutes: int
    slides: tuple[PeriodSlide, ...]


def _t(name: str, **values: object) -> str:
    return isolate_number_ranges(PERIOD_TEXT[name].format(**values))


def deck_key_of(
    prep: PeriodPrep,
    clip_digests: Iterable[tuple[int, int, str]],
    practice_digests: Iterable[tuple[int, int, str]] = (),
) -> str:
    """مفتاح ملف العرض من تجزئة التحضير وتجزئة SHA-256 لكل مقطع (المثال، الجزء، التجزئة): يكفي فهرس الأصول لحسابه
    دون قراءة الصور، وتغيّر التحضير أو مقطع أو صيغة الملف يعطي مفتاحًا جديدًا."""
    digest = hashlib.sha256(f"{PERIOD_DECK_FORMAT}|{prep_digest(prep)}".encode())
    for n, part, sha in sorted(clip_digests):
        digest.update(f"|{n}.{part}:{sha}".encode())
    for n, part, sha in sorted(practice_digests):  # لاحقة لا تمسّ مفتاح عرض بلا مقاطع تدريب
        digest.update(f"|t{n}.{part}:{sha}".encode())
    return f"decks/{prep.course}/{prep.lesson}-k{prep.k}of{prep.n}-p{prep.minutes}-{digest.hexdigest()[:16]}.pptx"


def school_key(key: str, school: str) -> str:
    """مفتاح ملف عرض يحمل غلافه اسم مدرسة؛ بلا اسم يبقى المفتاح المشترك."""
    if not school:
        return key
    return f"{key.removesuffix('.pptx')}-s{hashlib.sha256(school.encode()).hexdigest()[:8]}.pptx"


def warmup_key(key: str, pins: Iterable[PinnedTarget]) -> str:
    """مفتاح عرض شعبة اعتمد المعلم تهيئتها (M5.2): لاحقة أخيرة من بصمة أهدافها المعتمدة (`pins_digest`)؛ بلا أهداف يبقى
    المفتاح كما هو. اللاحقة في آخر الاسم فلا يتغير ما يقرؤه اسم الملف (`…-k2of3-…`)."""
    digest = pins_digest(pins)
    return f"{key.removesuffix('.pptx')}-w{digest}.pptx" if digest else key


def content_digest(sha256: str, cuts: Sequence[int] | None, rule: int = LEGACY_CUT_RULE) -> str:
    """تجزئة المقطع كما يُعرض: قصّه وقاعدته يغيّران الشرائح والملف نفسه لم يتغير، فيدخلان مفتاح العرض. القاعدة الأولى
    بتجزئتها القديمة، فلا يتغير بها إلا ما تغيّره `PERIOD_DECK_FORMAT`."""
    if rule != LEGACY_CUT_RULE:
        return f"{sha256}~r{rule}~{','.join(map(str, cuts or ()))}"
    return f"{sha256}~{','.join(map(str, cuts))}" if cuts else sha256


def _clip_digest(clip: ExampleClip) -> tuple[int, int, str]:
    return clip.n, clip.part, content_digest(hashlib.sha256(clip.png).hexdigest(), clip.cuts, clip.rule)


def period_deck_key(prep: PeriodPrep, clips: Sequence[ExampleClip]) -> str:
    """`clips` مقاطع الأمثلة ومقاطع التدريب معًا؛ يفرزها النوع."""
    return deck_key_of(
        prep,
        (_clip_digest(c) for c in clips if c.kind == "example"),
        (_clip_digest(c) for c in clips if c.kind == "practice"),
    )


def objective_bullet(prep: PeriodPrep, index: int) -> str:
    """الهدف على الشريحة: سلوكه المعتمد بفعله (الشرط والمعيار في الملاحظات)، و«معلَّق» قبل اعتماد وحدته."""
    objective = prep.objectives[index]
    if prep.unit_status == "approved" and objective.behavior:
        return isolate_number_ranges(objective.behavior)
    n = objective.example
    return _t("objective_pending", ref=book_ref("مثال", n, prep.pages.get(n)))


def example_title(kind: str, example: PrepExample) -> str:
    """عنوان شريحة المثال برقم صفحته في كتاب الطالب حين تُعرف (قرار المالك 2026-11-20)؛ صفحة التتمة صفحة بدء المثال."""
    word = "المثال" if kind == "continued" else "مثال"
    return _t(f"{kind}_title", ref=book_ref(word, example.n, example.page))


def example_alt(example: PrepExample) -> str:
    return _t("alt", ref=book_ref("مثال", example.n, example.page))


def _clip_groups(prep: PeriodPrep, clips: Sequence[ExampleClip]) -> dict[int, tuple[ExampleClip, ...]]:
    seen = [(c.n, c.part) for c in clips]
    if len(set(seen)) != len(seen):
        raise DeckError("مقطع مكرر")
    outside = sorted({c.n for c in clips} - {e.n for e in prep.examples})
    if outside:
        raise DeckError(f"مقاطع لأمثلة خارج الحصة: {outside}")
    groups: dict[int, tuple[ExampleClip, ...]] = {}
    for e in prep.examples:
        mine = tuple(sorted((c for c in clips if c.n == e.n), key=lambda c: c.part))
        if not mine:
            raise DeckError(f"لا مقطع للمثال {e.n}")
        if [c.part for c in mine] != list(range(1, len(mine) + 1)):
            raise DeckError(f"أجزاء المثال {e.n} غير متصلة")
        groups[e.n] = mine
    return groups


def _practice_groups(prep: PeriodPrep, clips: Sequence[ExampleClip]) -> dict[int, tuple[ExampleClip, ...]]:
    """مقاطع «حاول أن تحل» لكل مثال: اختيارية (لا مقطع لمثال يبقى تدريبه نصًّا)، لكن مقطعًا لمثال خارج الحصة أو مكررًا أو
    بأجزاء غير متصلة خطأ لا تخمين."""
    seen = [(c.n, c.part) for c in clips]
    if len(set(seen)) != len(seen):
        raise DeckError("مقطع تدريب مكرر")
    outside = sorted({c.n for c in clips} - {e.n for e in prep.examples})
    if outside:
        raise DeckError(f"مقاطع تدريب لأمثلة خارج الحصة: {outside}")
    groups: dict[int, tuple[ExampleClip, ...]] = {}
    for e in prep.examples:
        mine = tuple(sorted((c for c in clips if c.n == e.n), key=lambda c: c.part))
        if not mine:
            continue
        if [c.part for c in mine] != list(range(1, len(mine) + 1)):
            raise DeckError(f"أجزاء تدريب المثال {e.n} غير متصلة")
        groups[e.n] = mine
    return groups


def try_alt(example: PrepExample) -> str:
    return _t("try_alt", ref=book_ref("مثال", example.n, example.page))


def _period_example_notes(example: PrepExample) -> tuple[str, ...]:
    notes = []
    if example.representations:
        labels = "، ".join(REPRESENTATION_LABELS.get(r, r) for r in example.representations)
        notes.append(_t("representations_note", labels=labels))
    if example.max_dok:  # عمق المثال من مصدر التحضير نفسه (هدفه وT2)، فلا يختلفان
        notes.append(_t("depth_note", depths=f"DOK {example.max_dok}"))
    if example.conceptual:
        notes.append(_t("conceptual_note"))
    return tuple(notes)


def _generated_notes(prep: PeriodPrep, *, homework: bool) -> tuple[str, ...]:
    """عمق المسائل المولّدة ومستواها في ملاحظات الشريحة (S11): عمق مثالها؛ للمسارين أمثلة الحصة المعلنة، وللواجب
    كل مثال واجبه مولّد."""
    by_n = {e.n: e for e in prep.practice_examples}
    name = "generated_homework_note" if homework else "generated_tiers_note"
    return tuple(
        _t(name, ref=book_ref("المثال", n, by_n[n].page), dok=by_n[n].max_dok or 1)
        for n in (prep.homework_generated if homework else prep.generated_practice)
    )


def _exercise_notes(prep: PeriodPrep, exercises: Sequence[int]) -> tuple[str, ...]:
    out = []
    for x in exercises:
        dok = next((d for e in prep.practice_examples if (d := e.dok_of(x)) is not None), None)
        if dok is not None:
            ref = book_ref("التمرين", x, prep.exercise_pages.get(x))
            out.append(_t("exercise_depth_note", ref=ref, dok=dok))
    return tuple(out)


def item_bullets(item) -> tuple[str, ...]:
    """السؤال وخياراته الأربعة (أ-د) على الشريحة؛ المفتاح ونوع الخطأ في الملاحظات وحدها. الخيارات الرسومية صور بحروفها
    (`option_graphs`) لا نقاط."""
    if item.option_graphs:
        return (isolate_outside_math(item.stem),)
    return (
        isolate_outside_math(item.stem),
        *(isolate_outside_math(option) for option in lettered_options(item)),
    )


def item_notes(item) -> tuple[str, ...]:
    """جانب المعلم: مفتاح الإجابة، وسوء الفهم الذي يكشفه كل خيار خاطئ، وخطوة «اختر ثم برّر» بقيدها الفردي."""
    notes = [_t("answer_note", letter=OPTION_LETTERS[item.answer_index])]
    for i, option in enumerate(item.options):
        if not option.correct:
            notes.append(_t("distractor_note", letter=OPTION_LETTERS[i], misconception=option.misconception))
    notes.append(_t("choose_justify_note"))
    return tuple(notes)


def _open_texts(
    prep: PeriodPrep, n: int, question: OpenQuestion | None, *, exit: bool = False
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(بنود السؤال على الشريحة، ملاحظاته): سؤال مقالي بإجابته، وإلا تمرين الكتاب برقمه وصفحته، وإلا مرجع المثال."""
    ref = book_ref("المثال", n, prep.pages.get(n))
    if question is not None:
        parts = tuple(isolate_outside_math(part) for part in question_parts(question.problem))
        answer = isolate_number_ranges(plain_math(question.problem.answer))
        return parts, (_t("open_note", ref=ref, answer=answer),)
    book = book_question(prep, n, exit=exit)
    if book is None:
        return (_t("skill_question", ref=ref),), ()
    question, note = book
    return (question,), (note,)


def book_question(prep: PeriodPrep, n: int, *, exit: bool = False) -> tuple[str, str] | None:
    """(سؤال تمرين الكتاب على مهارة المثال، ملاحظته بمرجع إجابته) حين لا صيغة تولّد سؤال المثال؛ None لمثال بلا تمرين.
    المصدر الواحد لشريحة العرض ولسؤال وضع الحصة (`run_content.stage_questions`)."""
    number = book_exercise(prep, n, exit=exit)
    if number is None:
        return None
    ref = book_ref("المثال", n, prep.pages.get(n))
    exercise = book_ref("التمرين", number, prep.exercise_pages.get(number))
    return _t("book_question", exercise=exercise, ref=ref), _t("book_note", exercise=exercise)


def _slide(kind: str, title: str, **fields) -> PeriodSlide:
    return PeriodSlide(kind=kind, phase=SLIDE_PHASE[kind], title=title, **fields)


def _drawn_open(*questions: OpenQuestion | None) -> dict:
    """حقلا الشبكة الفارغة ونصها البديل لشريحة سؤال «مثّل بيانيًا»؛ رسم الإجابة لا يدخل العرض."""
    graph = next((q.problem.graph for q in questions if q and q.problem.answer_graph), None)
    return {} if graph is None else {"graph": graph, "alt": graph_alt(graph)}


def item_slide(kind: str, item, *, head: tuple[str, ...] = (), refs: tuple[int, ...] = ()) -> PeriodSlide:
    """شريحة بند (تذكّر أو تحقّق أو خروج): سؤاله وخياراته في خاناتها بتخطيطها ورسمه إن كان له رسم بنصه البديل، و`head`
    ملاحظات تسبق ملاحظات البند. في التذكّر والتحقّق سطر «اختر ثم برّر» وإطار الإجابة الذي يظهر بالنقر."""
    given = item.graph is not None and not item.option_graphs
    bullets = item_bullets(item)
    cols, pt = (0, 0) if item.option_graphs else option_layout(bullets[1:], given=given)
    reveal = kind in REVEAL_KINDS
    return _slide(
        kind,
        _t(f"{kind}_title"),
        bullets=bullets,
        notes=(*head, *item_notes(item), *((_t("reveal_note"),) if reveal else ())),
        refs=refs,
        graph=item.graph,
        alt="" if item.graph is None else graph_alt(item.graph),
        option_graphs=item.option_graphs,
        given_graph=given,
        prompt=_t("justify_prompt") if kind in PROMPT_KINDS else "",
        answer=item.answer_index if reveal else None,
        option_cols=cols,
        option_pt=pt,
    )


def selfcheck_slide(prep: PeriodPrep) -> PeriodSlide:
    """شريحة الغلق: أهداف الحصة كما في شريحتها، ويقيّم الطالب نفسه في كل هدف بأصابعه (قرار المالك 2026-12-11)."""
    return _slide(
        "selfcheck",
        _t("selfcheck_title"),
        bullets=tuple(objective_bullet(prep, i) for i in range(len(prep.objectives))),
        refs=tuple(o.example for o in prep.objectives),
        prompt=_t("selfcheck_prompt"),
        levels=tuple(_t(f"level_{level}") for level in SELF_LEVELS),
        notes=(_t("selfcheck_note"),),
    )


def _draft_slides(
    prep: PeriodPrep,
    groups: dict[int, tuple[ExampleClip, ...]],
    practice: dict[int, tuple[ExampleClip, ...]] | None = None,
    items: PeriodItems | None = None,
) -> list[PeriodSlide]:
    """الشرائح بترتيب المراحل بلا دقائق: العنوان والاستدعاء، الأهداف، ولكل مثال مقاطعه وتدريبه الصفي، ثم الممارسة
    المستقلة والفحص وبطاقة الخروج والتقييم الذاتي بالأهداف واختبار الدرس والواجب."""
    bullets = [_t("period", k=prep.k, n=prep.n)]
    if prep.standards:
        bullets.append(_t("standards", codes="، ".join(prep.standards)))
    pages = sorted({e.page for e in prep.examples if e.page})
    if pages:
        bullets.append(_t("book_pages", pages=number_list(pages)))
    items = items or period_items(prep)
    recall_text = isolate_number_ranges(recall_label(prep.recall))
    recalls = [
        item_slide("recall", item, head=(recall_text,) if i == 0 else ())
        for i, item in enumerate(items.warmup)
    ] or [_slide("recall", _t("recall_title"), bullets=(recall_text,))]
    if prep.lesson_title:
        bullets.insert(0, isolate_number_ranges(prep.lesson_title))
    slides = [_slide("title", _t("title", lesson=prep.lesson), bullets=tuple(bullets)), *recalls]
    terms = [_t("term", ar=ar, en=en) if en else ar for ar, en in prep.terms]
    if prep.objectives:
        notes = tuple(
            _t(
                "objective_note",
                ref=book_ref("مثال", o.example, prep.pages.get(o.example)),
                condition=o.condition,
                criterion=o.criterion,
            )
            for o in prep.objectives
            if o.condition and o.criterion
        )
        slides.append(
            _slide(
                "objectives",
                _t("objectives_title"),
                bullets=tuple(objective_bullet(prep, i) for i in range(len(prep.objectives))),
                refs=tuple(o.example for o in prep.objectives),
                notes=notes,
            )
        )
    for start in range(0, len(terms), MAX_BULLETS):
        chunk = tuple(terms[start : start + MAX_BULLETS])
        slides.append(_slide("terms", _t("terms_title"), bullets=chunk))
    classwork = {c.example: c for c in prep.classwork}
    for e in prep.examples:
        clips = groups[e.n]
        for clip in clips:
            title = example_title("example" if clip.part == 1 else "continued", e)
            notes = _period_example_notes(e) if clip.part == 1 else ()
            slides.append(_slide("example", title, refs=(e.n,), clip=clip, alt=example_alt(e), notes=notes))
        for clip in (practice or {}).get(e.n, ()):
            name = "try_title" if clip.part == 1 else "try_continued_title"
            title = _t(name, ref=book_ref("مثال", e.n, e.page))
            slides.append(_slide("try", title, refs=(e.n,), clip=clip, alt=try_alt(e)))
        if e.n in classwork:
            exercises = classwork[e.n].exercises
            slides.append(
                _slide(
                    "classwork",
                    _t("classwork_title", ref=book_ref("مثال", e.n, e.page)),
                    bullets=(
                        _t("exercises", numbers=numbers_with_pages(list(exercises), prep.exercise_pages)),
                    ),
                    refs=(e.n,),
                    notes=_exercise_notes(prep, exercises),
                )
            )
    if prep.basic or prep.advanced or prep.generated_practice:
        paths = []
        if prep.basic:
            paths.append(_t("basic", numbers=numbers_with_pages(list(prep.basic), prep.exercise_pages)))
        if prep.advanced:
            paths.append(_t("advanced", numbers=numbers_with_pages(list(prep.advanced), prep.exercise_pages)))
        if prep.generated_practice:
            paths.append(generated_text(prep))
        notes = (
            _t("differentiation_note"),
            *_exercise_notes(prep, [*prep.basic, *prep.advanced]),
            *_generated_notes(prep, homework=False),
        )
        slides.append(_slide("differentiation", _t("independent_title"), bullets=tuple(paths), notes=notes))
    with_item, as_open = split_check_questions(prep, items)
    slides.extend(item_slide("check", items.formative[n], refs=(n,)) for n in with_item)
    if as_open:
        questions, notes = [], []
        for n in as_open:
            parts, note = _open_texts(prep, n, items.open.get(n))
            questions.extend(parts)
            notes.extend(note)
        drawn = _drawn_open(*(items.open.get(n) for n in as_open))
        slides.append(
            _slide(
                "check",
                _t("check_title"),
                bullets=tuple(questions),
                refs=as_open,
                notes=tuple(notes),
                **drawn,
            )
        )
    if prep.quiz:  # بعد التحقّق في مرحلته (`QUIZ_STAGE`)، قبل الغلق
        counts = Counter(prep.quiz)
        depths = "، ".join(f"DOK {d} × {counts[d]}" for d in sorted(counts))
        slides.append(
            _slide(
                "quiz",
                _t("quiz_title"),
                bullets=(_t("quiz_count", count=len(prep.quiz)),),
                notes=(_t("quiz_note", depths=depths),),
            )
        )
    if prep.exit_ticket:
        n, dok = prep.exit_ticket.example, prep.exit_ticket.dok
        depth = _t("depth_note", depths=f"DOK {dok}")
        if items.exit is None:
            parts, note = _open_texts(prep, n, items.exit_open, exit=True)
            drawn = _drawn_open(items.exit_open)
            notes = (depth, *note)
            slides.append(_slide("exit", _t("exit_title"), bullets=parts, refs=(n,), notes=notes, **drawn))
        else:
            slides.append(item_slide("exit", items.exit, head=(depth,), refs=(n,)))
    if prep.objectives and any(stage.name == "closing" for stage in prep.stages):
        slides.append(selfcheck_slide(prep))
    if prep.has_homework:
        work = []
        if prep.homework:
            work.append(_t("exercises", numbers=numbers_with_pages(list(prep.homework), prep.exercise_pages)))
        if prep.homework_generated:
            work.append(generated_text(prep, homework=True))
        slides.append(
            _slide(
                "homework",
                _t("homework_title"),
                bullets=tuple(work),
                notes=(*_exercise_notes(prep, prep.homework), *_generated_notes(prep, homework=True)),
            )
        )
    if not prep.examples:
        slides = [replace(s, phase=slide_phase(prep, s.kind)) for s in slides]
    return slides


def slide_phase(prep: PeriodPrep, kind: str) -> str:
    """مرحلة شريحة النوع `kind` في الحصة: مرحلة نوعها (`SLIDE_PHASE`)، وفي الحصة بلا مثال مرحلتها في المراجعة (`REVIEW_PHASE`)."""
    return REVIEW_PHASE.get(kind, SLIDE_PHASE[kind]) if not prep.examples else SLIDE_PHASE[kind]


def continues(previous: PeriodSlide, slide: PeriodSlide) -> bool:
    """`slide` تُتمّ ما قبلها في الزمن فتُعدّ معها وحدةً واحدة: خطوة تالية من مقطع المثال نفسه (القاعدة الجديدة؛ تتمات القاعدة
    الأولى شرائح تُعدّ)، أو شريحة مصطلحات تالية."""
    if slide.kind == "terms":
        return previous.kind == "terms"
    a, b = previous.clip, slide.clip
    return (
        a is not None
        and b is not None
        and b.rule != LEGACY_CUT_RULE
        and (a.kind, a.n, a.rule) == (b.kind, b.n, b.rule)
        and b.part == a.part + 1
    )


def time_units(slides: Sequence[PeriodSlide]) -> tuple[tuple[PeriodSlide, ...], ...]:
    """الشرائح وحداتِ زمن بترتيبها: كل شريحة ومعها ما يُتمّها (`continues`). المصدر الواحد لتوزيع الدقائق وعدّ S5."""
    units: list[list[PeriodSlide]] = []
    for s in slides:
        if units and continues(units[-1][-1], s):
            units[-1].append(s)
        else:
            units.append([s])
    return tuple(tuple(u) for u in units)


def unit_floor(prep: PeriodPrep, unit: Sequence[PeriodSlide]) -> int:
    """الحد الأدنى لدقائق وحدة زمن (`MIN_MINUTES`): لكل خطوة في شرائح المقاطع، ولكل سؤال في اختبار الدرس."""
    kind = unit[0].kind
    if kind in CLIP_KINDS:
        count = len(unit)
    elif kind == "quiz":
        count = len(prep.quiz)
    else:
        count = 1
    return MIN_MINUTES[kind] * max(count, 1)


def _stage_split(total: int, floors: Sequence[int], elastic: Sequence[bool]) -> list[int]:
    """دقائق المرحلة `total` على وحداتها: كل وحدة حدها، والفاضل بالتساوي على النشاط (`elastic`) أو على الوحدات كلها بلا نشاط،
    والزيادة للأولى. وإن لم تسع المرحلة حدودها: دقيقة لكل وحدة ثم الباقي بنسبة ما فوق الدقيقة من حدها بأكبر الباقي."""
    count = len(floors)
    if sum(floors) <= total:
        out = list(floors)
        targets = [i for i in range(count) if elastic[i]] or list(range(count))
        for i, extra in zip(targets, split_minutes(total - sum(floors), len(targets)), strict=True):
            out[i] += extra
        return out
    if total < count:
        return split_minutes(total, count)
    rest, weights = total - count, [f - 1 for f in floors]
    whole = sum(weights)
    if not whole:
        return [1 + m for m in split_minutes(rest, count)]
    out = [1 + rest * w // whole for w in weights]
    order = sorted(range(count), key=lambda i: (-(rest * weights[i] % whole), i))
    for i in order[: total - sum(out)]:
        out[i] += 1
    return out


def minutes_badge(slide: PeriodSlide) -> str:
    """نص شارة دقائق الشريحة: دقائق وحدة زمنها، ومعها موضعها في الوحدة متعددة الشرائح. المصدر الواحد للتصدير وحارسه."""
    if slide.steps:
        return isolate_number_ranges(
            MINUTES_STEP_BADGE.format(minutes=slide.minutes, step=slide.step, steps=slide.steps)
        )
    return isolate_number_ranges(MINUTES_BADGE.format(minutes=slide.minutes))


def minutes_note(slide: PeriodSlide) -> str:
    """سطر الدقائق في ملاحظات المتحدث بقاعدة الشارة نفسها (`minutes_badge`): المصدر الواحد لبنائه وفحصه في S5."""
    if slide.steps:
        return _t(f"minutes_{slide.kind}_note", minutes=slide.minutes, step=slide.step, steps=slide.steps)
    return _t("minutes_note", minutes=slide.minutes)


def _timed(prep: PeriodPrep, slides: Sequence[PeriodSlide]) -> tuple[PeriodSlide, ...]:
    """دقائق كل مرحلة على وحدات الزمن فيها بحدودها (`_stage_split`)، وكل شريحة بدقائق وحدتها وموضعها في الوحدة متعددة الشرائح،
    وتُكتب مع اسم الطور أولَ ملاحظات المتحدث. مجموع وحدات كل مرحلة ذات شرائح دقائقُها في التحضير."""
    stages = {stage.name: stage.minutes for stage in prep.stages}
    units = time_units(slides)
    minutes: dict[int, int] = {}
    for name, total in stages.items():
        mine = [i for i, u in enumerate(units) if u[0].phase == name]
        split = _stage_split(
            total,
            [unit_floor(prep, units[i]) for i in mine],
            [units[i][0].kind in ELASTIC_KINDS for i in mine],
        )
        minutes.update(zip(mine, split, strict=True))
    out = []
    for i, unit in enumerate(units):
        many = len(unit) > 1
        for j, s in enumerate(unit, 1):
            if s.phase not in stages:
                raise DeckError(f"مرحلة {s.phase} ليست في التحضير")
            s = replace(s, minutes=minutes[i], step=j if many else 0, steps=len(unit) if many else 0)
            head = (_t("phase_note", phase=STAGE_LABELS[s.phase]), minutes_note(s))
            out.append(replace(s, notes=(*head, *s.notes)))
    return tuple(out)


def build_period_deck(
    prep: PeriodPrep,
    clips: Sequence[ExampleClip],
    shown: Sequence[ExampleClip] | None = None,
    items: PeriodItems | None = None,
) -> PeriodDeck:
    """عرض الحصة من تحضيرها ومقاطع أمثلتها. مقطع لمثال خارج الحصة، أو مثال بلا مقطع، أو أجزاء غير متصلة: خطأ لا تخمين.

    `shown` المقاطع كما تُرسم حين تخالف المصدر (تتمة قصيرة ضُمّت إلى ما قبلها في طبقة المقاطع): الشرائح منها، والمفتاح
    من `clips` المصدر دائمًا فيبقى محسوبًا من فهرس الأصول وحده. `items` بنود الحصة حين تخالف `period_items` (تهيئة شعبة
    معتمدة، `adaptive_prep.effective_items`)، ولاحقة مفتاحها `warmup_key` على من يطلبها."""
    groups = _clip_groups(prep, [c for c in clips if c.kind == "example"])
    if shown is not None:
        groups = _clip_groups(prep, [c for c in shown if c.kind == "example"])
    drawn = clips if shown is None else shown
    practice = _practice_groups(prep, [c for c in drawn if c.kind == "practice"])
    slides = _timed(prep, _draft_slides(prep, groups, practice, items or period_items(prep)))
    return PeriodDeck(
        key=period_deck_key(prep, clips),
        course=prep.course,
        lesson=prep.lesson,
        k=prep.k,
        n=prep.n,
        minutes=prep.minutes,
        slides=slides,
    )
