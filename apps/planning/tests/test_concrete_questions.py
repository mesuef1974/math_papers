"""لا تقييم بنائي ولا بطاقة خروج بعبارة بلا سؤال محدد (قرار المالك 2026-11-28): المقرران."""

import json

import pytest

from apps.planning.domain.check_items import book_exercise, period_items, split_check_questions
from apps.planning.domain.deck import PERIOD_TEXT, build_period_deck
from apps.planning.domain.lesson_package import CLASSWORK, EXIT, FORMATIVE, BookEntry, compose_package
from apps.planning.domain.package_print import entry_snapshot
from apps.planning.selectors import lesson_preps

from .test_period_deck import fake_clips

ASKED = ("stem", "options", "graph", "option_graphs")
PHRASE = PERIOD_TEXT["skill_question"].split("{")[0].strip()


@pytest.mark.parametrize("course", ["g10-s1", "g12-sci-s1"])
def test_every_formative_and_exit_slide_asks_a_concrete_question(course, loaded_courses):
    rows = lesson_preps(course)
    assert rows
    for row in rows:
        prep, items = row.prep, period_items(row.prep)
        where = (course, prep.lesson, prep.k)
        _, as_open = split_check_questions(prep, items)
        assert all(n in items.open or book_exercise(prep, n) for n in as_open), where
        deck = build_period_deck(prep, fake_clips(prep))
        for slide in deck.slides:
            if slide.kind in ("check", "exit"):
                assert not any(PHRASE in b for b in slide.bullets), (where, slide.bullets)
                assert any("الإجابة" in n or "إجابته" in n for n in slide.notes), (where, slide.notes)


@pytest.mark.django_db
@pytest.mark.parametrize("course", ["g10-s1", "g12-sci-s1", "g12-sci-s2"])
def test_formative_and_exit_cards_do_not_repeat_a_class_exercise(course, loaded_courses):
    """تمرين حُلّ في التدريب الصفي لا يعود سؤال فحص ولا خروج في باقة الحصة، والبطاقتان سؤالان مختلفان."""
    rows = [row for row in lesson_preps(course) if row.prep.practice_examples]
    assert rows
    for row in rows:
        prep, items = row.prep, period_items(row.prep)
        where = (course, prep.lesson, prep.k)
        package = compose_package(prep, items, objectives={})
        sheets = {kind: package.sheet(kind) for kind in (CLASSWORK, FORMATIVE, EXIT)}
        cards = {kind: list(sheet.entries) if sheet else [] for kind, sheet in sheets.items()}
        solved = {entry.number for entry in cards[CLASSWORK] if isinstance(entry, BookEntry)}
        asked = [e.number for kind in (FORMATIVE, EXIT) for e in cards[kind] if isinstance(e, BookEntry)]
        assert not solved & set(asked), where
        assert len(asked) == len(set(asked)), where
        shown = [entry_snapshot(e) for k in (FORMATIVE, EXIT) for e in cards[k]]
        asked = [json.dumps([s.get(f) for f in ASKED]) for s in shown if s.get("stem")]
        assert len(asked) == len(set(asked)), where
