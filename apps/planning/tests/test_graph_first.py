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


def _fitting_drawn_variants(prep, example, seed, skip=None):
    """صيغ المثال برسم تصلح للشريحة ببعض بذور الحصة المتتالية: قياس مستقل عن اختيار `check_items`."""
    found = []
    for variant in range(example_variants(prep.course, prep.lesson, example)):
        for attempt in range(check_items.SEED_TRIES):
            item = exit_ticket(prep.course, prep.lesson, example, seed=seed + attempt * 2, variant=variant)
            if fits_slide(item):
                if check_items.drawn(item) and item.variant != skip:
                    found.append(item)
                break
    return found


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
