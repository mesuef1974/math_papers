"""فتح البوابة لبنود الرسم المعطى (المرحلة 5، 4 من 5) وحارسها.

الحارس مصدر القاعدة الواحد: `GATE` أين يُسمح بكل صيغة برسم، و`lost_graphs` يفشل إن دخل بند برسم مسارًا لا يحمل
مخرجه الرسم. القيم المثبتة في `gate_pins.py` قيست قبل فتح البوابة.
"""

import random
from collections.abc import Iterator
from dataclasses import replace

import pytest

from apps.papers.access import ensure_teacher
from apps.papers.domain.generators import REGISTRY, skill_example, variant_profile
from apps.papers.domain.item_bank import exit_ticket, usable
from apps.planning import selectors
from apps.planning.domain import check_items, package_print
from apps.planning.domain import deck as deck_module
from apps.planning.domain import prep_sheet as sheet_domain
from apps.planning.domain.check_items import fits_slide, item_stem, split_check_questions
from apps.planning.domain.deck import build_period_deck
from apps.planning.domain.deck_checks import check_deck
from apps.planning.domain.item_results import Entry, mark
from apps.planning.domain.lesson_package import (
    EXIT,
    FORMATIVE,
    ItemEntry,
    cards_per_page,
    entry_graph,
    package_problems,
)
from apps.planning.domain.prep_checks import FAIL
from apps.planning.pptx_checks import check_pptx
from apps.planning.pptx_export import build_period_pptx
from apps.planning.tests.gate_digests import FIELDS, period_digests, ticket_digest
from apps.planning.tests.gate_pins import PERIODS, TICKETS
from apps.planning.tests.test_period_deck import GRAPHS, fake_clips
from apps.planning.tests.test_period_pptx import CLEAR

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

G10, G12 = "g10-s1", "g12-sci-s1"
COURSES = (G10, G12)

OPTIONS_ONLY = "options"  # رسوم خيارية: لا يحملها مخرج، فخارج البنك
SLIDE = "slide"  # في البنك ويتسع للشريحة، فيدخل الحصة والباقة
TOO_LONG = "dense"  # في البنك، ونصه أكثر من سطرين بجانب الرسم: لا يدخل الحصة
# كل صيغة موضوعية برسم في المقررين: (المقرر، الصيغة) -> أين تصل
GATE = {
    (G10, "coefficient_from_graph"): SLIDE,
    (G10, "vertex_form_rule_from_graph"): TOO_LONG,
    (G10, "graph_of_vertex_form"): OPTIONS_ONLY,
    (G10, "graph_of_standard_form"): OPTIONS_ONLY,
    (G10, "vertex_and_axis_from_graph"): TOO_LONG,
    (G10, "solutions_read_from_graph"): SLIDE,
    (G10, "center_and_radius_from_graph"): TOO_LONG,
    (G10, "circle_equation_from_graph"): TOO_LONG,
    (G10, "graph_of_circle_equation"): OPTIONS_ONLY,
    (G10, "factored_form_from_graph"): TOO_LONG,
    (G10, "graph_after_completing_square"): OPTIONS_ONLY,
    (G10, "discriminant_sign_from_graph"): TOO_LONG,
    (G10, "system_solutions_from_graph"): TOO_LONG,
    (G10, "inequality_read_from_graph"): SLIDE,
    (G10, "inequality_interval_from_number_line"): TOO_LONG,
    (G10, "number_line_of_quadratic_inequality"): OPTIONS_ONLY,
    (G10, "similarity_criterion_from_figure"): TOO_LONG,
    (G10, "similarity_statement_from_figure"): TOO_LONG,
    (G12, "limit_from_graph"): SLIDE,
    (G12, "discontinuity_type_from_graph"): SLIDE,
    (G12, "tangent_slope_from_graph"): TOO_LONG,
    (G12, "monotonic_from_derivative_graph"): SLIDE,
    (G12, "function_from_derivative_graph"): OPTIONS_ONLY,
    (G12, "monotonic_from_piecewise_graph"): TOO_LONG,
    (G12, "extremum_from_derivative_graph"): TOO_LONG,
    (G12, "extrema_from_corner_graph"): TOO_LONG,
    (G12, "concavity_from_derivative_graph"): TOO_LONG,
    (G12, "shape_interval_from_derivative_graph"): TOO_LONG,
}

# الحصص التي تغيّرت بنودها بفتح البوابة: (المقرر، الدرس، الحصة) -> حقول `FIELDS` المتغيرة
CHANGED = {
    (G10, "2.9", 1): ("formative",),
    (G10, "2.9", 3): ("formative",),
    (G12, "1.1", 2): ("formative",),
    (G12, "1.1", 4): ("formative",),
    (G12, "1.4", 1): ("formative",),
    (G12, "1.4", 2): ("warmup",),
    (G12, "1.4", 4): ("formative",),
    (G12, "3.1", 1): ("formative",),
    (G12, "3.1", 4): ("formative",),
}


def drawn_forms() -> Iterator[tuple[str, str, int, object]]:
    """(المقرر، الدرس، المثال، الصيغة) لكل صيغة موضوعية برسم."""
    for (course, lesson), fns in REGISTRY.items():
        if course not in COURSES:
            continue
        for fn in fns:
            sample = fn(random.Random(0))  # noqa: S311
            if variant_profile(fn)[1] and (sample.graph is not None or sample.option_graphs):
                yield course, lesson, skill_example(course, lesson, fn.__name__), fn


def test_every_drawn_form_is_allowed_where_the_gate_says():
    found = {}
    for course, lesson, example, fn in drawn_forms():
        if not usable(fn):
            assert fn(random.Random(0)).option_graphs, fn.__name__  # noqa: S311 — لا مستثنى غيرها
            found[course, fn.__name__] = OPTIONS_ONLY
            continue
        pool = [
            f
            for f in REGISTRY[course, lesson]
            if usable(f) and skill_example(course, lesson, f.__name__) == example
        ]
        items = [exit_ticket(course, lesson, example, seed=s, variant=pool.index(fn)) for s in range(8)]
        assert all(item.graph is not None for item in items)
        fits = {fits_slide(item) for item in items}
        assert len(fits) == 1, fn.__name__
        found[course, fn.__name__] = SLIDE if fits.pop() else TOO_LONG
    assert found == GATE


def shown_items(prep):
    """(المسار، بنوده) كما يختارها كل مخرج من `period_items`."""
    items = check_items.period_items(prep)
    asked, _ = split_check_questions(prep, items)
    exits = [items.exit] if items.exit else []
    checks = [items.formative[n] for n in asked]
    return {
        "slide": [*items.warmup, *checks, *exits],
        "entry": exits,
        "package": [*items.formative.values(), *exits],
    }


def graphs_of(items) -> list[dict]:
    return [item.graph for item in items if item.graph is not None]


def sheet_graphs_by_text(prep, sheet) -> list[dict]:
    """رسوم ورقة التحضير المتوقعة من نصها: كل بند يظهر سؤاله (`item_stem`) في خانة منها يحمل رسمه فيها، بترتيب
    الخانات. لا يعيد منطق اختيار الورقة لبنودها، فيبقى صحيحًا إن تغيّر."""
    items = check_items.period_items(prep)
    pool = [*items.warmup, *items.formative.values(), *([items.exit] if items.exit else [])]
    fields = [sheet.warmup, *(r.check_assessment for r in sheet.objectives), sheet.closing]
    return [i.graph for text in fields for i in pool if i.graph is not None and item_stem(i) in text]


def lost_graphs(row, teacher) -> list[str]:
    """المسارات التي دخلها بند برسم ولا يحمل مخرجها رسمه."""
    prep = row.prep
    course, lesson, k = prep.course, prep.lesson, prep.k
    shown = {path: graphs_of(items) for path, items in shown_items(prep).items()}
    lost = []

    deck = build_period_deck(prep, fake_clips(prep))
    if [s.graph for s in deck.slides if s.graph is not None] != shown["slide"] or any(
        s.graph is not None and not s.alt for s in deck.slides
    ):
        lost.append("slide")

    sheet = selectors.period_sheet(course, lesson, k)
    on_sheet = [
        *sheet.warmup_graphs,
        *(g for r in sheet.objectives for g in r.check_assessment_graphs),
        *sheet.closing_graphs,
    ]
    if on_sheet != sheet_graphs_by_text(prep, sheet):
        lost.append("sheet")

    entries = selectors.entry_items(teacher, course, lesson)["items"]
    if [e["graph"] for e in entries if e["k"] == k and e["graph"] is not None] != shown["entry"]:
        lost.append("entry")

    siblings = [p for p in selectors.lesson_preps(course) if p.prep.lesson == lesson]
    package = selectors.period_package(row, siblings)
    cards = [
        package_print.entry_snapshot(e)["graph"]
        for kind in (FORMATIVE, EXIT)
        if (found := package.sheet(kind))
        for e in found.entries
        if isinstance(e, ItemEntry)
    ]
    if [g for g in cards if g is not None] != shown["package"]:
        lost.append("package")
    return lost


@pytest.fixture
def teacher(db):
    return ensure_teacher("gate", "Rasm-Bayani-2026")[0]  # pragma: allowlist secret


def rows():
    return [row for course in COURSES for row in selectors.lesson_preps(course)]


def has_graph(row) -> bool:
    return any(graphs_of(items) for items in shown_items(row.prep).values())


def test_every_graph_item_keeps_its_graph_in_every_output(teacher):
    drawn = [row for row in rows() if has_graph(row)]
    assert {(r.prep.course, r.prep.lesson, r.prep.k) for r in drawn} == set(CHANGED)
    for row in drawn:
        assert lost_graphs(row, teacher) == [], (row.prep.course, row.prep.lesson, row.prep.k)


def test_all_decks_preps_and_packages_pass_their_criteria():
    for row in rows():
        prep = row.prep
        where = (prep.course, prep.lesson, prep.k)
        clips = fake_clips(prep, CLEAR)
        deck = build_period_deck(prep, clips)
        failed = [r for r in check_deck(deck, prep, clips, row.checks) if r.status == FAIL and r.blocking]
        assert not failed, (where, failed)
        assert not [c for c in row.checks if c.status == FAIL and c.blocking], where
        siblings = [p for p in selectors.lesson_preps(prep.course) if p.prep.lesson == prep.lesson]
        package = selectors.period_package(row, siblings)
        blocked = selectors.blocked_exercises(prep.course, prep.lesson)
        assert not any(package_problems(prep, check_items.period_items(prep), package, blocked).values()), (
            where
        )
        if where in CHANGED:
            data = build_period_pptx(deck)
            assert not [r for r in check_pptx(data, build_period_pptx(deck)) if r.status == FAIL], where


def test_default_exit_ticket_is_unchanged_for_every_lesson_example():
    assert {key for key in TICKETS if ticket_digest(*key) != TICKETS[key]} == set()


def test_only_the_listed_periods_changed():
    found = {}
    for row in rows():
        prep = row.prep
        key = (prep.course, prep.lesson, prep.k)
        changed = tuple(
            f for f, a, b in zip(FIELDS, period_digests(prep), PERIODS[key], strict=True) if a != b
        )
        if changed:
            found[key] = changed
    assert len(list(rows())) == len(PERIODS)
    assert found == CHANGED


# (المقرر، الدرس، المثال، البذرة، رقم الصحيح، أنواع أخطاء الخيارات): قيست على main (3a50016) قبل فتح البوابة
SAVED = [
    (G10, "1.1", 2, 3, 0, ("", "partial", "direction", "partial")),
    (G10, "2.9", 2, 11, 2, ("concept", "concept", "", "concept")),
    (G12, "1.1", 2, 5, 3, ("concept", "concept", "nearby", "")),
]


@pytest.mark.parametrize(("course", "lesson", "example", "seed", "answer", "kinds"), SAVED)
def test_saved_result_is_marked_as_before_the_gate(course, lesson, example, seed, answer, kinds):
    """النتيجة المحفوظة (مثال وبذرة وخيار) تُصحَّح بعد فتح البوابة كما كانت تُصحَّح قبله: الصحيح وأنواع الأخطاء مثبتة."""
    marked = mark(course, lesson, [Entry("1", "س", "م", example, seed, i) for i in range(4)])
    assert [m.correct for m in marked] == [i == answer for i in range(4)]
    assert [m.error_kind for m in marked] == list(kinds)
    assert exit_ticket(course, lesson, example, seed=seed).graph is None


# ---- الحارس يفشل حين يسقط الرسم من مسار ----


def _drawn_exit(monkeypatch):
    """لا بطاقة خروج برسم تتسع لشريحتها اليوم، فيُحقن رسم في خروج حصة لتُختبر مساراته كلها."""
    build = check_items.period_items
    row = next(r for r in selectors.lesson_preps(G10) if build(r.prep).exit and not r.prep.is_last)

    def injected(prep):
        items = build(prep)
        return replace(items, exit=items.exit and replace(items.exit, graph=GRAPHS["plane"]))

    for module in (check_items, deck_module, sheet_domain, selectors):
        monkeypatch.setattr(module, "period_items", injected)
    return row


def _drop_slide(monkeypatch):
    build = deck_module.item_slide
    monkeypatch.setattr(
        deck_module, "item_slide", lambda *a, **kw: replace(build(*a, **kw), graph=None, alt="")
    )


def _drop_sheet(monkeypatch):
    monkeypatch.setattr(sheet_domain, "_graphs", lambda *sources: ())


def _drop_entry(monkeypatch):
    build = selectors.entry_items

    def bare(*args):
        found = build(*args)
        return {**found, "items": [{**item, "graph": None} for item in found["items"]]}

    monkeypatch.setattr(selectors, "entry_items", bare)


def _drop_package(monkeypatch):
    build = package_print.entry_snapshot
    monkeypatch.setattr(package_print, "entry_snapshot", lambda entry: {**build(entry), "graph": None})


def test_exit_with_a_graph_passes_every_path_and_halves_the_cards(monkeypatch, teacher):
    row = _drawn_exit(monkeypatch)
    assert lost_graphs(row, teacher) == []
    siblings = [p for p in selectors.lesson_preps(G10) if p.prep.lesson == row.prep.lesson]
    package = selectors.period_package(row, siblings)
    sheet = package.sheet(EXIT)
    assert entry_graph(sheet.entries[0]) == GRAPHS["plane"]
    assert sheet.per_page == 2 == cards_per_page(EXIT, sheet.entries)


@pytest.mark.parametrize(
    ("path", "drop"),
    [("slide", _drop_slide), ("sheet", _drop_sheet), ("entry", _drop_entry), ("package", _drop_package)],
)
def test_guard_fails_when_a_path_drops_the_graph(monkeypatch, teacher, path, drop):
    row = _drawn_exit(monkeypatch)
    drop(monkeypatch)
    assert lost_graphs(row, teacher) == [path]


def test_package_criteria_fail_when_the_snapshot_drops_the_question_graph(monkeypatch):
    row = _drawn_exit(monkeypatch)
    siblings = [p for p in selectors.lesson_preps(G10) if p.prep.lesson == row.prep.lesson]
    package = selectors.period_package(row, siblings)
    items = selectors.period_items(row.prep)
    _drop_package(monkeypatch)
    assert package_problems(row.prep, items, package)["B6"]
