"""الرسم أولًا في البنائي والتهيئة، والسؤال فوق الرسم (قرار المالك 2026-12-02، البطاقة أ)."""

import re

import pytest

from apps.papers.domain.item_bank import example_variants, exit_ticket
from apps.planning import pptx_export
from apps.planning.domain import check_items
from apps.planning.domain.check_items import fits_slide
from apps.planning.domain.deck import build_period_deck
from apps.planning.tests.test_graph_gate import rows
from apps.planning.tests.test_period_deck import fake_clips

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]


def _fitting_drawn_variants(prep, example, seed, skip=None, lesson=None):
    """صيغ المثال برسم يتسع بندها ببذرة ما من بذور الحصة المتتالية: قياس مستقل عن اختيار `check_items` (كل صيغة
    وكل بذرة ثم الحكم، بلا ترتيب `_seeded_item` ولا خروج مبكر)."""
    at = lesson or prep.lesson
    seeds = [seed + attempt * 2 for attempt in range(check_items.SEED_TRIES)]
    items = [
        exit_ticket(prep.course, at, example, seed=s, variant=v)
        for v in range(example_variants(prep.course, at, example))
        for s in seeds
    ]
    return [i for i in items if fits_slide(i) and check_items.drawn(i) and i.variant != skip]


def _any_fits(prep, lesson, example, seed):
    return any(
        fits_slide(exit_ticket(prep.course, lesson, example, seed=seed + a * 2))
        for a in range(check_items.SEED_TRIES)
    )


def test_warmup_from_the_nearest_earlier_lesson_prefers_a_drawn_form():
    """حصة بلا أمثلة سابقة في درسها: التهيئة من أقرب درس سابق، وبصيغة رسم حين تتسع لأول مثال يعطي بندًا."""
    checked = 0
    for row in rows():
        prep = row.prep
        if prep.previous_examples or not prep.earlier_lessons:
            continue
        seed = check_items.items_seed(prep)
        target = None
        for lesson in reversed(prep.earlier_lessons):
            for n in check_items.skill_examples(prep.course, lesson):
                if _fitting_drawn_variants(prep, n, seed, lesson=lesson) or _any_fits(prep, lesson, n, seed):
                    target = (lesson, n)
                    break
            if target:
                break
        warmup = check_items.period_items(prep).warmup
        if target and warmup and _fitting_drawn_variants(prep, target[1], seed, lesson=target[0]):
            assert check_items.drawn(warmup[0]), (prep.course, prep.lesson, prep.k, target)
            checked += 1
    assert checked > 0


def test_formative_variant_is_never_the_exit_variant_when_the_example_has_another():
    """قاعدة المالك: صيغة البنائي غير صيغة بطاقة الخروج حين يكون مثاله مثالها، والاحتياط كذلك (بطاقة الخروج ب)."""
    checked = 0
    for row in rows():
        prep = row.prep
        items = check_items.period_items(prep)
        if items.exit is None:
            continue
        n = prep.exit_ticket.example
        if n not in items.formative:
            continue
        seed = check_items.items_seed(prep)
        others = [
            exit_ticket(prep.course, prep.lesson, n, seed=seed + a * 2, variant=v)
            for v in range(example_variants(prep.course, prep.lesson, n))
            for a in range(check_items.SEED_TRIES)
        ]
        # صيغة أخرى تتسع للشريحة ببعض البذور: الواجب ألا يأخذ البنائي صيغة الخروج
        if not any(fits_slide(i) and i.variant != items.exit.variant for i in others):
            continue
        checked += 1
        assert items.formative[n].variant != items.exit.variant, (prep.course, prep.lesson, prep.k, n)
    assert checked > 0


def test_exit_ticket_prefers_a_drawn_form_and_carries_its_variant():
    drawn_exit = 0
    for row in rows():
        prep = row.prep
        items = check_items.period_items(prep)
        if items.exit is None:
            continue
        seed = check_items.items_seed(prep) + 1
        if _fitting_drawn_variants(prep, prep.exit_ticket.example, seed):
            assert check_items.drawn(items.exit), (prep.course, prep.lesson, prep.k)
            drawn_exit += 1
        assert items.exit_variant == items.exit.variant
    assert drawn_exit > 0


def test_formative_and_warmup_prefer_a_drawn_form_that_fits():
    formative = warmup = 0
    for row in rows():
        prep = row.prep
        items = check_items.period_items(prep)
        seed = check_items.items_seed(prep)
        for n, item in items.formative.items():
            skip = items.exit.variant if items.exit and n == prep.exit_ticket.example else None
            if _fitting_drawn_variants(prep, n, seed, skip):
                assert check_items.drawn(item), (prep.course, prep.lesson, prep.k, n)
                assert item.variant != skip
                formative += 1
        if prep.previous_examples and items.warmup:
            n = prep.previous_examples[-1]
            if _fitting_drawn_variants(prep, n, seed + 2):
                assert check_items.drawn(items.warmup[0]), (prep.course, prep.lesson, prep.k, n)
                warmup += 1
    assert formative > 0
    assert warmup > 0


def _boxes(canvas) -> list[tuple[str, int, int, int, int]]:
    """(النوع، x، y، cx، cy) لكل شكل في الشريحة بالترتيب."""
    out = []
    for shape in canvas.shapes:
        m = re.search(r'<a:off x="(-?\d+)" y="(-?\d+)"/><a:ext cx="(\d+)" cy="(\d+)"/>', shape)
        kind = "pic" if "<p:pic" in shape else "text"
        out.append((kind, *map(int, m.groups())))
    return out


def _overlap(a, b) -> bool:
    return a[1] < b[1] + b[3] and b[1] < a[1] + a[3] and a[2] < b[2] + b[4] and b[2] < a[2] + a[4]


def test_given_graph_slide_has_the_stem_above_the_graph_without_overlap():
    x, y, cx0, cy0 = pptx_export.CONTENT_BOX
    checked = 0
    for row in rows():
        prep = row.prep
        deck = build_period_deck(prep, fake_clips(prep))
        for k, slide in enumerate(deck.slides):
            if not slide.given_graph:
                continue
            canvas = pptx_export._render(slide, k + 1, len(deck.slides))
            content = [b for b in _boxes(canvas) if y <= b[2] < y + cy0]
            stems = [b for b in content if b[0] == "text" and b[3] == cx0]
            pics = [b for b in content if b[0] == "pic"]
            texts = [b for b in content if b[0] == "text" and b[3] < cx0]
            where = (prep.course, prep.lesson, prep.k)
            assert len(stems) == 1 and len(pics) == 1, where
            stem, pic = stems[0], pics[0]
            assert stem[2] == y and stem[4] == pptx_export.OPTIONS_STEM_H, where
            assert pic[2] >= stem[2] + stem[4], where
            assert not _overlap(stem, pic), where
            for t in texts:
                assert not _overlap(stem, t) and not _overlap(pic, t), where
                assert t[1] + t[3] == x + cx0, where  # الخيارات في بداية السطر (اليمين)
            checked += 1
    assert checked > 20
