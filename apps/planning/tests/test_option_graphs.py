"""«اختر الرسم الصحيح» و«مثّل بيانيًا» في البنك والعرض والتحضير والإدخال والباقة (المرحلة 5، 5 من 5)."""

import random
import zipfile
from dataclasses import replace
from io import BytesIO
from xml.etree import ElementTree as ET

import pytest
from docx import Document
from docx.oxml.ns import qn

from apps.papers.api import PackageEntryOut
from apps.papers.domain.generators import ERROR_KINDS, REGISTRY, skill_example
from apps.papers.domain.item_bank import exit_ticket, open_problems, usable
from apps.planning import selectors
from apps.planning.domain import deck as deck_module
from apps.planning.domain import prep_sheet as sheet_domain
from apps.planning.domain.check_items import OPTION_LETTERS, OpenQuestion, fits_slide, period_items
from apps.planning.domain.deck import build_period_deck, item_slide
from apps.planning.domain.deck_checks import s6_density, s16_item_graph
from apps.planning.domain.package_print import entry_snapshot
from apps.planning.domain.prep_checks import PASS
from apps.planning.pptx_checks import check_pptx, s16_graph_clarity
from apps.planning.pptx_export import GRAPH_PREFIX, build_period_pptx
from apps.planning.prep_word import prep_docx
from apps.planning.tests.test_period_deck import fake_clips
from apps.planning.tests.test_period_pptx import CLEAR

G10, G12 = "g10-s1", "g12-sci-s1"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"

OPTION_FORMS = [
    (course, lesson, fn)
    for (course, lesson), fns in REGISTRY.items()
    for fn in fns
    if fn(random.Random(0)).option_graphs  # noqa: S311
]
IDS = [fn.__name__ for _, _, fn in OPTION_FORMS]


def pool_index(course, lesson, fn) -> tuple[int, int]:
    example = skill_example(course, lesson, fn.__name__)
    pool = [
        f
        for f in REGISTRY[course, lesson]
        if usable(f) and skill_example(course, lesson, f.__name__) == example
    ]
    return example, pool.index(fn)


def build(course, lesson, fn, seed):
    example, variant = pool_index(course, lesson, fn)
    return exit_ticket(course, lesson, example, seed=seed, variant=variant)


def test_both_courses_have_their_option_forms():
    assert [course for course, _, _ in OPTION_FORMS].count(G10) == 5
    assert [course for course, _, _ in OPTION_FORMS].count(G12) == 1


@pytest.mark.parametrize(("course", "lesson", "fn"), OPTION_FORMS, ids=IDS)
def test_option_form_builds_an_item_with_four_graphs(course, lesson, fn):
    _, variant = pool_index(course, lesson, fn)
    assert variant > 0  # بعد صيغ النص: الافتراضي لا يتغير
    for seed in range(100):
        item = build(course, lesson, fn, seed)
        assert item.variant == fn.__name__
        assert len(item.option_graphs) == 4 == len({repr(g) for g in item.option_graphs})
        assert all(option.text == "" for option in item.options)
        assert [option.correct for option in item.options].count(True) == 1
        assert all(option.kind in ERROR_KINDS for option in item.options if not option.correct)
        # الصحيح الموسوم هو رسم المسألة الأول
        problem_graph = item.options[item.answer_index].graph
        assert all(o.graph != problem_graph for o in item.options if not o.correct)
        assert item == build(course, lesson, fn, seed)


@pytest.mark.parametrize(("course", "lesson", "fn"), OPTION_FORMS, ids=IDS)
def test_correct_option_is_the_first_graph_of_the_problem(monkeypatch, course, lesson, fn):
    made = []

    def spy(rng):
        made.append(fn(rng))
        return made[-1]

    spy.__name__ = fn.__name__
    example, variant = pool_index(course, lesson, fn)
    names = {f.__name__: f for f in REGISTRY[course, lesson]}
    monkeypatch.setitem(
        REGISTRY, (course, lesson), [spy if f is names[fn.__name__] else f for f in REGISTRY[course, lesson]]
    )
    item = exit_ticket(course, lesson, example, seed=3, variant=variant)
    assert item.options[item.answer_index].graph == made[-1].option_graphs[0]


def _boxes(data: bytes, slide: int) -> list[tuple[str, int, int, int, int]]:
    with zipfile.ZipFile(BytesIO(data)) as z:
        root = ET.fromstring(z.read(f"ppt/slides/slide{slide}.xml"))  # noqa: S314
    out = []
    for pic in root.iter(f"{P}pic"):
        name = pic.find(f".//{P}cNvPr").get("name")
        if name.startswith(GRAPH_PREFIX):
            off, ext = pic.find(f".//{A}off"), pic.find(f".//{A}ext")
            out.append((name, *(int(v) for v in (off.get("x"), off.get("y"), ext.get("cx"), ext.get("cy")))))
    return out


def _disjoint(boxes) -> bool:
    return all(
        ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay
        for i, (_, ax, ay, aw, ah) in enumerate(boxes)
        for _, bx, by, bw, bh in boxes[i + 1 :]
    )


def exit_deck(item):
    """عرض حصة حقيقية استُبدلت شريحة خروجه (أو تذكّره) بشريحة البند."""
    row = selectors.lesson_preps(G10)[0]
    deck = build_period_deck(row.prep, fake_clips(row.prep, CLEAR))
    i = next(i for i, s in enumerate(deck.slides) if s.kind in ("exit", "recall"))
    old = deck.slides[i]
    new = item_slide(old.kind, item, refs=old.refs)
    new = replace(new, minutes=old.minutes, notes=(*old.notes[:2], *new.notes))
    return replace(deck, slides=(*deck.slides[:i], new, *deck.slides[i + 1 :])), i + 1


@pytest.mark.django_db
@pytest.mark.parametrize(("course", "lesson", "fn"), OPTION_FORMS, ids=IDS)
def test_option_slide_has_four_separate_pictures(loaded_courses, course, lesson, fn):
    item = build(course, lesson, fn, 1)
    assert fits_slide(item)
    deck, k = exit_deck(item)
    slide = deck.slides[k - 1]
    assert slide.option_graphs == item.option_graphs and len(slide.bullets) == 1
    assert s16_item_graph(deck).status == PASS and s6_density(deck).status == PASS
    data = build_period_pptx(deck)
    boxes = _boxes(data, k)
    # رسم سؤال الثاني عشر (المشتقة) صورة خامسة بجانب خياراته
    assert len(boxes) == 4 + (item.graph is not None) and _disjoint(boxes)
    assert s16_graph_clarity(data).status == PASS
    assert not [r for r in check_pptx(data, build_period_pptx(deck)) if r.status != PASS]


def test_s16_fails_for_three_option_graphs():
    item = build(*OPTION_FORMS[0], 1)
    slide = item_slide("exit", item)
    deck = type("Deck", (), {"slides": (replace(slide, option_graphs=slide.option_graphs[:3]),)})()
    assert s16_item_graph(deck).status != PASS


def _letter_and_drawing_runs(paragraph) -> list[str]:
    """تشغيلات الفقرة بترتيبها المنطقي: «img» للصورة ونص التشغيل غير الفارغ لغيرها."""
    tokens = []
    for run in paragraph.iter(qn("w:r")):
        if run.find(".//" + qn("w:drawing")) is not None:
            tokens.append("img")
        elif text := "".join(t.text or "" for t in run.iter(qn("w:t"))).strip():
            tokens.append(text)
    return tokens


@pytest.mark.django_db
@pytest.mark.parametrize(("course", "lesson", "fn"), OPTION_FORMS, ids=IDS)
def test_word_option_graphs_read_from_the_right_like_the_slide(
    loaded_courses, monkeypatch, course, lesson, fn
):
    """رسوم الخيارات في Word صفّان كشبكة الشريحة (`_option_grid`): «أ» ثم «ب» في الأول و«ج» ثم «د» في الثاني، والفقرة
    من اليمين (bidi) فيقع «أ» يمينًا وكل حرف يمين صورته. رسم سؤال المشتقة فقرة وحده بلا حرف قبلهما."""
    item = build(course, lesson, fn, 1)

    def with_options(prep):
        items = period_items(prep)
        return replace(items, exit=items.exit and item)

    row = next(r for r in selectors.lesson_preps(G10) if period_items(r.prep).exit and not r.prep.is_last)
    monkeypatch.setattr(sheet_domain, "period_items", with_options)
    sheet = selectors.period_sheet(G10, row.prep.lesson, row.prep.k)
    body = Document(BytesIO(prep_docx(sheet, "معلم"))).element.body
    letters = tuple(f"{letter})" for letter in OPTION_LETTERS)
    paragraphs = list(body.iter(qn("w:p")))
    rows = [
        i
        for i, p in enumerate(paragraphs)
        if any((d.get("descr") or "")[:2] in letters for d in p.iter(qn("wp:docPr")))
    ]
    assert len(rows) == 2 and rows[1] == rows[0] + 1
    for i, (first, second) in zip(rows, (letters[:2], letters[2:]), strict=True):
        p = paragraphs[i]
        assert p.find(f"{qn('w:pPr')}/{qn('w:bidi')}") is not None
        assert len(p.findall(".//" + qn("w:drawing"))) == 2
        assert _letter_and_drawing_runs(p) == [first, "img", second, "img"]
    if item.graph is not None:
        question = paragraphs[rows[0] - 1]
        assert len(question.findall(".//" + qn("w:drawing"))) == 1
        assert not [d for d in question.iter(qn("wp:docPr")) if (d.get("descr") or "")[:2] in letters]


@pytest.mark.django_db
def test_prep_sheet_and_word_carry_the_option_graphs_with_letters(loaded_courses, monkeypatch):
    item = build(*OPTION_FORMS[0], 1)

    def with_options(prep):
        items = period_items(prep)
        return replace(items, exit=items.exit and item)

    row = next(r for r in selectors.lesson_preps(G10) if period_items(r.prep).exit and not r.prep.is_last)
    monkeypatch.setattr(sheet_domain, "period_items", with_options)
    sheet = selectors.period_sheet(G10, row.prep.lesson, row.prep.k)
    # رسم سؤال المشتقة (إن وُجد) بلا حرف، ثم رسوم خياراته بحروفها
    assert [g["option"] for g in sheet.closing_graphs if "option" in g] == list(OPTION_LETTERS)
    assert f"الإجابة: الخيار ({OPTION_LETTERS[item.answer_index]})" in sheet.closing
    body = Document(BytesIO(prep_docx(sheet, "معلم"))).element.body
    alts = [d.get("descr") or "" for d in body.iter(qn("wp:docPr"))]
    letters = [f"{letter})" for letter in OPTION_LETTERS]
    assert [a[:2] for a in alts if a[:2] in letters] == letters


def test_package_snapshot_without_option_graphs_opens_as_before():
    old = {"source": "item", "example": 1, "options": ["a", "b", "c", "d"], "answer_index": 0, "stem": "س"}
    assert PackageEntryOut.model_validate(old).option_graphs == []


def drawn_question():
    problem, seed = next(found for found in open_problems(G10, "1.2", 3, seed="s") if found[0].answer_graph)
    return OpenQuestion(3, seed, problem)


@pytest.mark.django_db
def test_drawing_question_slide_has_the_blank_grid_and_the_sheet_the_answer(loaded_courses, monkeypatch):
    question = drawn_question()
    answer = question.problem.answer_graph

    def with_drawing(prep):
        items = period_items(prep)
        return replace(items, exit=None, exit_seed=None, exit_open=question)

    row = next(r for r in selectors.lesson_preps(G10) if period_items(r.prep).exit and not r.prep.is_last)
    monkeypatch.setattr(deck_module, "period_items", with_drawing)
    monkeypatch.setattr(sheet_domain, "period_items", with_drawing)
    deck = build_period_deck(row.prep, fake_clips(row.prep, CLEAR))
    slide = next(s for s in deck.slides if s.kind == "exit")
    assert slide.graph == question.problem.graph and not slide.graph["curves"] and slide.alt
    assert all(s.graph != answer for s in deck.slides)
    assert any("الإجابة" in note for note in slide.notes)
    assert s16_item_graph(deck).status == PASS and s6_density(deck).status == PASS
    data = build_period_pptx(deck)
    assert not [r for r in check_pptx(data, build_period_pptx(deck)) if r.status != PASS]
    sheet = selectors.period_sheet(G10, row.prep.lesson, row.prep.k)
    assert sheet.closing_graphs == (answer,)
    assert "الإجابة" in sheet.closing


def test_item_snapshot_carries_option_graphs_only_when_present():
    from apps.planning.domain.lesson_package import ItemEntry

    item = build(*OPTION_FORMS[0], 2)
    assert entry_snapshot(ItemEntry(item))["option_graphs"] == list(item.option_graphs)
    text = exit_ticket(G10, "1.1", 2, seed=2)
    assert "option_graphs" not in entry_snapshot(ItemEntry(text))
