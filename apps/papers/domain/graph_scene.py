"""المصدر الواحد لبناء مشاهد الرسم المعطى في صيغ الثاني عشر العلمي ف2 (المستوى المركب والمتجهات في المستوى).

نافذة مربعة مقياسها واحد على المحورين، و`scene` تعيد None إن لم يتسع شيء أو لم تجد تسمية موضعًا (فيعيد `retry` البناء)،
و`draw_parallelogram` يرسم متوازي الأضلاع بسهمين من نقطة وضلعين متقطعين والقطر سهمًا ورؤوسه موسومة، و`finish` يجمع
المسألة برسمها وما يذكره سؤالها في `check` ليقرأ الاختبار المعطيات من الرسم نفسه. نقية بلا Django.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from .graphs import Graph, Window

if TYPE_CHECKING:  # لا استيراد وقت التشغيل: generators يستورد صيغ الرسم في آخره فيدور الاستيراد
    from .generators import Problem

ORIGIN = (0.0, 0.0)
MIN_EXTENT = 4  # أصغر نصف عرض للنافذة


def extent_for(*points: Sequence[Any]) -> int:
    """نصف عرض النافذة المربعة: أكبر قيمة مطلقة للإحداثيات ووحدة هامشًا، وأربع وحدات على الأقل."""
    return max(MIN_EXTENT, max(int(abs(part)) for point in points for part in point) + 1)


def scene(
    extent: int, draw: Callable[[Graph], None], axis_names: tuple[str, str] | None = None
) -> dict[str, Any] | None:
    """الرسم بنافذة مربعة مقياسها واحد وباسمي المحورين إن وُجدا؛ None إن لم يتسع شيء أو لم يجد موضعًا لتسمية."""
    return scene_in(Window(-extent, extent, -extent, extent), draw, axis_names)


def scene_in(
    window: Window, draw: Callable[[Graph], None], axis_names: tuple[str, str] | None = None
) -> dict[str, Any] | None:
    """الرسم بنافذة معطاة (غير مربعة كمنحنى كثافة التوزيع الطبيعي)؛ None إن لم يتسع شيء أو لم يجد موضعًا لتسمية."""
    graph = Graph(window, label="", axis_names=axis_names)
    try:
        draw(graph)
        return graph.as_dict()
    except ValueError:
        return None


def at(point: Sequence[Any]) -> tuple[float, float]:
    return float(point[0]), float(point[1])


def draw_parallelogram(
    g: Graph,
    start: Sequence[Any],
    first: Sequence[Any],
    second: Sequence[Any],
    vertex: Sequence[Any],
    names: tuple[str, str, str],
    start_name: str | None = None,
) -> None:
    """سهمان من `start` إلى `first` و`second`، وضلعان متقطعان يكملانه إلى `vertex`، والقطر سهمًا من `start`؛ والرؤوس
    موسومة بـ`names`، ونقطة البداية بـ`start_name` إن وُجد."""
    for point in (first, second):
        g.add_segment(at(start), at(point), arrow=True)
    g.add_segment(at(first), at(vertex), dashed=True)
    g.add_segment(at(second), at(vertex), dashed=True)
    g.add_segment(at(start), at(vertex), arrow=True)
    for name, point in zip(names, (first, second, vertex), strict=True):
        g.add_dot(*at(point), label=name)
    if start_name is not None:
        g.add_dot(*at(start), label=start_name)


def drawn_check(
    plain: Callable[[Any], Any],
    kind: str,
    value: Any,
    pairs: Iterable[tuple[str, Any]],
    digits: int | None = None,
    **given: Any,
) -> dict[str, Any]:
    """معطيات الفحص المستقل لصيغة برسم: نوعه والجواب ومشتتاته والمنزلة، وما يذكره السؤال؛ `plain` يحوّل قيمة الوحدة."""
    return {
        "type": kind,
        "value": plain(value),
        "wrongs": [plain(v) for _, v in pairs],
        "digits": digits,
        **{key: plain(v) for key, v in given.items()},
    }


def option_problem(
    plain: Callable[[Any], Any],
    lesson: str,
    stem: str,
    shown: Sequence[tuple[str, Any]],
    drawings: tuple[dict[str, Any], ...],
    steps: tuple[str, ...],
    level: str,
    kind: str,
    **given: Any,
) -> Problem:
    """«اختر الرسم الصحيح»: `shown[0]` الجواب (نوعه فارغ) والباقي مشتتات موسومة بنوع خطئها، ورسومها `drawings` الخيارات
    بالترتيب نفسه؛ والفحص يحمل الخيارات ونص السؤال وما يذكره السؤال (`given`) ليقرأ الاختبار منها المعطيات.
    المصدر الواحد لصيغ «اختر الرسم الصحيح» في ملفات الرسم كلها."""
    from .generators import Problem, tagged_wrongs  # noqa: PLC0415 — generators يستورد صيغ الرسم في آخره فيدور الاستيراد

    wrong, kinds = tagged_wrongs("graph:0", *((k, f"graph:{i}") for i, (k, _) in enumerate(shown) if i))
    return Problem(
        lesson,
        stem,
        "graph:0",
        wrong,
        steps,
        level,
        {
            **drawn_check(plain, kind, shown[0][1], shown[1:]),
            "stem": stem,
            **{k: plain(v) for k, v in given.items()},
            "options": list(drawings),
        },
        option_graphs=drawings,
        wrong_kinds=kinds,
        essay_ok=False,
    )


def finish(
    make: Callable[..., Problem],
    lesson: str,
    stem: str,
    made: Any,
    steps: tuple[str, ...],
    level: str,
    drawn: dict[str, Any],
    given: dict[str, Any],
    mcq_stem: str = "",
) -> Problem:
    """مسألة برسم معطى؛ `given` ما يذكره السؤال، والرسم نفسه في `check` ليقرأ الاختبار منه المعطيات."""
    return replace(
        make(lesson, stem, made, steps, level, {**given, "graph": drawn, "stem": stem}, mcq_stem=mcq_stem),
        graph=drawn,
    )
