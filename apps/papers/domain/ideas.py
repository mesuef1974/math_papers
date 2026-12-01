"""فكرة السؤال: ما يُعدّ «الفكرة نفسها» في اختبار واحد، وخطة تختار صيغ خاناته فلا تتكرر. وحدة نقية لا تعرف Django.

الفكرة طبقتان: صيغة المولّد (الدالة المسجّلة بـ `variant`، وهي `Problem.variant`) ومثال الكتاب الذي تقيس مهارته
(`example=N`). اختيار الصيغة خانةً خانةً لا يرى ما اختير لخانة أخرى من الدرس نفسه، فكانت الصيغة نفسها تأتي موضوعيةً
ثم مقاليةً في الاختبار الواحد. الخطة تعرف خانات الورقة كلها: لكل خانة مراحل قيودها، وتسمح لها بالصيغ التي لا ترفع
أقل كلفة ممكنة لخانات درسها مجتمعة (`COST`)، فتحجز لخانة لاحقة صيغتها الوحيدة قبل أن تأخذها خانة سابقة.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .generators import candidates, skill_example

# ما يُتجنَّب في الاختبار الواحد مرتبًا من الأشد، والكلفة تُقارن بهذا الترتيب: تكرار الصيغة، ثم الخروج عن قيود الخانة
# (مستواها ورسمها وصيغة النموذج أ)، ثم تكرار مثال الكتاب. فلا تُكرَّر صيغة لتبقى خانة على قيدها، ولا تخرج خانة عن
# قيدها لتفادي مثال مكرر (قرار المالك 2026-12-01).
COST = ("form", "stage", "example")
STAGE = COST.index("stage")
Cost = tuple[int, ...]
NONE: Cost = (0,) * len(COST)


def form_idea(lesson: str, name: str) -> str:
    """الفكرة بصيغتها: الدرس واسم الصيغة. اسم الصيغة وحده يتكرر بين الدروس."""
    return f"{lesson}:{name}"


def example_idea(course: str, lesson: str, name: str) -> str:
    """الفكرة بمثال الكتاب الذي تقيس الصيغة مهارته؛ صيغة لم تصرّح بمثال فكرتها صيغتها."""
    number = skill_example(course, lesson, name)
    return form_idea(lesson, name) if number is None else f"{lesson}:مثال {number}"


@dataclass(frozen=True)
class Repeat:
    """فكرة في خانتين من ورقة واحدة."""

    idea: str
    first: str  # الخانة: رقم السؤال ورمز الفرع
    second: str
    kinds: tuple[str, str]


def repeats(course: str, paper: dict, by: str = "form") -> list[Repeat]:
    """الأفكار المكررة في ورقة: كل خانة مع أول خانة سبقتها بالفكرة نفسها. by: «form» أو «example» (`COST`)."""
    seen: dict[str, tuple[str, str]] = {}
    found = []
    for question in paper["questions"]:
        for part in question["parts"]:
            if part.get("spotting"):
                continue
            name = f"{question['number']}{part['label']}"
            kind = part["slot"]["kind"]
            idea = (
                form_idea(part["lesson"], part["variant"])
                if by == "form"
                else example_idea(course, part["lesson"], part["variant"])
            )
            if idea in seen:
                found.append(Repeat(idea, seen[idea][0], name, (seen[idea][1], kind)))
            else:
                seen[idea] = (name, kind)
    return found


@dataclass(frozen=True)
class Stage:
    """قيود مرحلة من مراحل اختيار صيغة الخانة: الأولى قيود الخانة، وما بعدها ما تُرخى إليه حين لا صيغة لها."""

    level: str | None = None
    graph: bool = False
    pinned: str | None = None  # صيغة بعينها: خانة النموذج ب الباقية على درسها تأخذ صيغة أ


@dataclass(frozen=True)
class IdeaSlot:
    lesson: str
    kind: str
    stages: tuple[Stage, ...]


@dataclass(frozen=True)
class Allowed:
    """ما تسمح به الخطة لخانة: المرحلة التي تُولَّد بقيودها، وأسماء صيغها المسموحة (None: بلا قيد من الخطة)."""

    stage: Stage
    names: frozenset[str] | None


def _add(left: Cost, right: Cost) -> Cost:
    return tuple(a + b for a, b in zip(left, right, strict=True))


class IdeaPlan:
    """خطة أفكار ورقة واحدة: تُسأل قبل توليد كل خانة عمّا يُسمح لها (`allowed`) وتُخبَر بما وُلِّد (`take`).

    taken صيغ في الورقة قبل الخطة (درس، اسم الصيغة): أجزاء الورقة الباقية عند استبدال جزء منها.
    distinct=False لورقة تكرر الصيغة عمدًا (ورقة العمل تدريب على الدرس): الخطة بلا قيد، والاختيار كما كان.
    """

    def __init__(
        self,
        course: str,
        slots: Sequence[IdeaSlot],
        taken: Iterable[tuple[str, str]] = (),
        *,
        distinct: bool = True,
    ) -> None:
        self.course = course
        self.slots = tuple(slots)
        self.distinct = distinct
        self._pools = [
            [
                tuple(
                    fn.__name__
                    for fn in candidates(
                        slot.lesson, slot.kind, stage.level, stage.graph, stage.pinned, course
                    )
                )
                for stage in slot.stages
            ]
            for slot in self.slots
        ]
        self._used: dict[str, list[str]] = defaultdict(list)
        for lesson, name in taken:
            self._used[lesson].append(name)
        self._filled: set[int] = set()
        self._banned: dict[int, set[str]] = defaultdict(set)
        self._closed: dict[int, int] = defaultdict(int)
        self._examples: dict[tuple[str, str], str] = {}
        self._memo: dict[tuple[tuple[int, ...], tuple[str, ...], bool], Cost] = {}

    def unplanned(self, index: int) -> Allowed:
        """بلا قيد من الخطة: أول مرحلة لها صيغ، وكل صيغها مسموحة. هكذا كان الاختيار قبل الخطة."""
        slot = self.slots[index]
        for position in range(self._closed[index], len(slot.stages)):
            if self._pools[index][position]:
                return Allowed(slot.stages[position], None)
        return Allowed(slot.stages[-1], None)

    def allowed(self, index: int) -> Allowed:
        """الصيغ التي لا ترفع أقل كلفة ممكنة لخانات الدرس الباقية، من أقرب مرحلة إلى قيود الخانة."""
        ranks, stages = self._options(index)
        if not self.distinct or not ranks:
            return self.unplanned(index)
        lesson = self.slots[index].lesson
        costs = self._choices((index, *self._open(lesson, skip=index)), tuple(sorted(self._used[lesson])))
        lowest = min(costs.values())
        cheapest = [name for name, cost in costs.items() if cost == lowest]
        nearest = min(ranks[name] for name in cheapest)
        return Allowed(stages[nearest], frozenset(name for name in cheapest if ranks[name] == nearest))

    def take(self, index: int, name: str) -> bool:
        """يسجّل صيغة الخانة بعد توليدها. يعيد True حين كانت في الورقة من قبل: تكرار لا بديل له."""
        lesson = self.slots[index].lesson
        again = name in self._used[lesson]
        self._used[lesson].append(name)
        self._filled.add(index)
        return again

    def exhausted(self, index: int, allowed: Allowed) -> bool:
        """ما سُمح به لم يعطِ مسألة جديدة: يخرج من خيارات الخانة. يعيد False حين لا يبقى لها ما يُجرَّب."""
        if allowed.names is None:
            position = self.slots[index].stages.index(allowed.stage)
            self._closed[index] = position + 1
            return any(self._pools[index][position + 1 :])
        self._banned[index] |= allowed.names
        self._memo.clear()
        return bool(self._options(index)[0])

    def cost(self) -> Cost:
        """أقل كلفة ممكنة لما بقي من خانات الورقة، بترتيب `COST`: صفرها الأول أن لكل خانة صيغة لا تتكرر."""
        total = NONE
        for lesson in dict.fromkeys(slot.lesson for slot in self.slots):
            costs = self._choices(self._open(lesson), tuple(sorted(self._used[lesson])))
            total = _add(total, min(costs.values(), default=NONE))
        return total

    def short(self) -> list[tuple[str, tuple[int, ...]]]:
        """الدروس التي لا تكفي صيغها خاناتها بقيودها (الدرس، خاناته): لا بد فيها من تكرار صيغة أو خروج عن قيد."""
        found = []
        for lesson in dict.fromkeys(slot.lesson for slot in self.slots):
            group = self._open(lesson)
            costs = self._choices(group, tuple(sorted(self._used[lesson])))
            if any(min(costs.values(), default=NONE)[: STAGE + 1]):
                found.append((lesson, group))
        return found

    def _open(self, lesson: str, skip: int = -1) -> tuple[int, ...]:
        return tuple(
            index
            for index, slot in enumerate(self.slots)
            if slot.lesson == lesson and index != skip and index not in self._filled
        )

    def _options(self, index: int) -> tuple[dict[str, int], list[Stage]]:
        """صيغ الخانة برتبة أقرب مرحلة تحملها (0 أول مرحلة لها صيغ)، والمراحل بترتيب رتبها."""
        ranks: dict[str, int] = {}
        stages: list[Stage] = []
        for stage, pool in zip(self.slots[index].stages, self._pools[index], strict=True):
            names = [name for name in pool if name not in self._banned[index]]
            if not names:
                continue
            for name in names:
                ranks.setdefault(name, len(stages))
            stages.append(stage)
        return ranks, stages

    def _example(self, lesson: str, name: str) -> str:
        key = (lesson, name)
        if key not in self._examples:
            self._examples[key] = example_idea(self.course, lesson, name)
        return self._examples[key]

    def _step(self, lesson: str, name: str, rank: int, used: tuple[str, ...]) -> Cost:
        """كلفة أن تأخذ خانة هذه الصيغة وفي الورقة من درسها used: مرات سبق الصيغة، ورتبة مرحلتها، وسبق مثالها."""
        example = self._example(lesson, name)
        shared = sum(1 for other in used if other != name and self._example(lesson, other) == example)
        parts = {"form": used.count(name), "stage": rank, "example": shared}
        return tuple(parts[key] for key in COST)

    def _choices(self, group: tuple[int, ...], used: tuple[str, ...]) -> dict[str, Cost]:
        """كلفة كل صيغة لأول خانات المجموعة مع أقل كلفة لما بعدها.

        يُحسب أولًا بصيغ المرحلة الأولى وحدها (قيود الخانات): إن خلا أقلّه مما هو أشد من الخروج عن القيد فهو الأقل
        مطلقًا، ولا يُفتح بحث المراحل كلها إلا عند نقص صيغ الدرس عن خاناته.
        """
        if not group:
            return {}
        lesson = self.slots[group[0]].lesson
        costs: dict[str, Cost] = {}
        for wide in (False, True):
            costs = {
                name: _add(
                    self._step(lesson, name, rank, used), self._best(group[1:], _with(used, name), wide)
                )
                for name, rank in self._options(group[0])[0].items()
                if wide or rank == 0
            }
            if costs and not any(min(costs.values())[:STAGE]):
                break
        return costs

    def _best(self, rest: tuple[int, ...], used: tuple[str, ...], wide: bool) -> Cost:
        if not rest:
            return NONE
        key = (rest, used, wide)
        if key not in self._memo:
            lesson = self.slots[rest[0]].lesson
            costs = [
                _add(self._step(lesson, name, rank, used), self._best(rest[1:], _with(used, name), wide))
                for name, rank in self._options(rest[0])[0].items()
                if wide or rank == 0
            ]
            # خانة بلا صيغة لا تدخل الحساب: التوليد يرفضها
            self._memo[key] = min(costs) if costs else self._best(rest[1:], used, wide)
        return self._memo[key]


def _with(used: tuple[str, ...], name: str) -> tuple[str, ...]:
    return tuple(sorted((*used, name)))
