"""مرحلة كل نوع شريحة في الحصة وحدّه الأدنى من الدقائق: المصدر الواحد للعرض (`deck`) ومعاييره (`deck_checks`) وتقسيم
أسئلة التحقّق (`check_items.split_check_questions`) ووضع الحصة. لا يستورد من وحدات العرض ولا البنود فيستوردانه كلاهما.
"""

from __future__ import annotations

from dataclasses import dataclass

from .prep import QUIZ_STAGE, PeriodPrep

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


def slide_phase(prep: PeriodPrep, kind: str) -> str:
    """مرحلة شريحة النوع `kind` في الحصة: مرحلة نوعها (`SLIDE_PHASE`)، وفي الحصة بلا مثال مرحلتها في المراجعة (`REVIEW_PHASE`)."""
    return REVIEW_PHASE.get(kind, SLIDE_PHASE[kind]) if not prep.examples else SLIDE_PHASE[kind]


def has_differentiation(prep: PeriodPrep) -> bool:
    """للحصة شريحة الممارسة المتمايزة: مسار من تمارين الكتاب أو مسائل مولّدة (`generated_practice`)."""
    return bool(prep.basic or prep.advanced or prep.generated_practice)


def kind_floor(prep: PeriodPrep, kind: str, steps: int = 1) -> int:
    """الحد الأدنى لدقائق وحدة زمن من النوع `kind` (`MIN_MINUTES`): لكل خطوة من `steps` في شرائح المقاطع، ولكل سؤال في اختبار
    الدرس، ومرة لغيرهما."""
    count = len(prep.quiz) if kind == "quiz" else steps
    return MIN_MINUTES[kind] * max(count, 1)


@dataclass(frozen=True)
class CheckRoom:
    """ما تتسع له مرحلة التحقّق: دقائقها في التحضير، وحدود ما يشاركه فيها من الشرائح، وعدد شرائح التحقّق بحدّها."""

    stage: str
    minutes: int
    shared: int
    slots: int


def check_room(prep: PeriodPrep) -> CheckRoom:
    """شرائح التحقّق التي تتسع لها دقائق مرحلته (`slide_phase`) بعد حدود ما يشاركه فيها: التمايز واختبار الدرس في الممارسة
    المستقلة (قرار المالك 2026-12-12). حارسه أن المطروح هنا حدود وحدات غير التحقّق في مرحلته من العرض المبني نفسه."""
    stage = slide_phase(prep, "check")
    minutes = next((st.minutes for st in prep.stages if st.name == stage), 0)
    present = {"differentiation": has_differentiation(prep), "quiz": bool(prep.quiz)}
    shared = sum(
        kind_floor(prep, kind) for kind, has in present.items() if has and slide_phase(prep, kind) == stage
    )
    return CheckRoom(stage, minutes, shared, max(minutes - shared, 0) // MIN_MINUTES["check"])
