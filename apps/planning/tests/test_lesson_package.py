"""باقة الحصة (المرحلة 1): حصص الوحدة 1 من العاشر تجتاز B1 إلى B5، والمركِّب حتمي ويحجب الربط غير المعتمد."""

import hashlib
import json
import math
import re
from dataclasses import replace
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model

from apps.curriculum.courses import GRADE10_SLUG
from apps.knowledge.models import BookExerciseLink
from apps.papers.api import PrintPayload
from apps.papers.domain.graphs import Graph, Window
from apps.planning import selectors
from apps.planning.domain import package_print
from apps.planning.domain.check_items import MAX_ITEM_LINES, period_items
from apps.planning.domain.lesson_package import (
    ADVANCED,
    BASIC,
    CARDS_PER_PAGE,
    CLASSWORK,
    DRAWN_CARDS_PER_PAGE,
    EXIT,
    BookEntry,
    GeneratedEntry,
    ItemEntry,
    compose_package,
    package_problems,
)
from apps.planning.models import AssignmentItem
from apps.planning.services import lesson_package_payload

G12 = "g12-sci-s1"
DRAWINGS = [("1.3", 1, "draw_standard_form"), ("2.8", 1, "solve_system_by_graphing")]
# (المقرر، الدرس، الحصة، تجزئة لقطات الباقة بلا answer_graph): قيست على main قبل دخول «مثّل بيانيًا» الباقة
# أُعيد قياس ما تغيّر سؤاله من تمرين كتاب إلى جدول أو دالة متعددة التعريف جملًا (`linear_math`، 2026-12-16)
UNCHANGED = [
    (
        GRADE10_SLUG,
        "1.1",
        2,
        "3394298c8debc6674f57996c09ff0f9f144212561e1c3f809f6c04bc03acaff5",  # pragma: allowlist secret
    ),
    (
        GRADE10_SLUG,
        "1.2",
        1,
        "78fe0b6aaa00823b32246fe3658c19c92b52b04c195beaf76ffae794ee3af815",  # pragma: allowlist secret
    ),
    (
        GRADE10_SLUG,
        "2.2",
        2,
        "eb1c0e97e76a5cb687794e5f9aaf17318283951caae389830cb27aa7647bec23",  # pragma: allowlist secret
    ),
    (
        G12,
        "1.1",
        1,
        # أُعيد قياسها بعد قرار معامل الواحد (2026-12-07): «$-a+1$» بدل «$-1a+1$» في خطوتين، والباقي كما هو
        "c4799cfe0c76d63b5e0f09c025b056f4aef5bfd360c40bdae51e619e15e43d52",  # pragma: allowlist secret
    ),
    (
        G12,
        "1.2",
        1,
        "0c1ba9644376cf81a68c2d10d9ae59d00e1e15394b992d4094a42a7d4cc44572",  # pragma: allowlist secret
    ),
    (
        G12,
        "2.2",
        2,
        # أُعيد قياسها بعد قرار معامل الواحد (2026-12-07): «$y-(-12)=(x + 2)$» بدل «$=1(x + 2)$»، والباقي كما هو
        "a175c24aa9268e6640286351351e43804830a9bd516c401c8d3e49ba00c7f65a",  # pragma: allowlist secret
    ),
    # حصص تغيّرت فعلًا بالرسم أولًا (البطاقتان أ وب، 2026-12-02): تجزئاتها مقيسة بعد البطاقة ب
    (
        GRADE10_SLUG,
        "1.1",
        1,
        "caf1b5a9b2299925371ea459418884fed7ccec25c3f953044ffcb26fad0ad22c",  # pragma: allowlist secret
    ),
    (
        GRADE10_SLUG,
        "2.1",
        1,
        "10bf4971609f36fb40c2ff21c3acb71ce6976f2f08380cf83f27b172c7816254",  # pragma: allowlist secret
    ),
    (
        G12,
        "2.1",
        4,
        "0e73fb54e7a5d10af8cc71f193d6245f1691e36bb7ca28575277e2cb5552e9b3",  # pragma: allowlist secret
    ),
    (
        G12,
        "3.1",
        1,
        # أُعيد قياسها بعد قرارات البنك (البطاقة 20261206-7db218): «و» بين الفترتين ولا الفترات المغلقة مموّهًا
        "b75d4ee7e62079838335c53a5c392506e771ee0afaa68f4c6a712926ebb45731",  # pragma: allowlist secret
    ),
]


@pytest.fixture
def unit_one(loaded_courses):
    return [p for p in selectors.lesson_preps(GRADE10_SLUG) if p.prep.unit == 1]


def _package(period, periods, blocked=None):
    lesson = [p for p in periods if p.prep.lesson == period.prep.lesson]
    if blocked is None:
        return selectors.period_package(period, lesson)
    objectives = {o.example: o.behavior for p in lesson for o in p.prep.objectives}
    return compose_package(period.prep, period_items(period.prep), objectives=objectives, blocked=blocked)


def _numbers(package):
    return {e.number for s in package.sheets for e in s.entries if isinstance(e, BookEntry)}


@pytest.mark.django_db
def test_every_period_of_unit_one_passes_the_blocking_criteria(unit_one):
    assert unit_one
    for period in unit_one:
        package = _package(period, unit_one)
        blocked = selectors.blocked_exercises(GRADE10_SLUG, period.prep.lesson)
        problems = package_problems(period.prep, period_items(period.prep), package, blocked)
        assert not any(problems.values()), (period.prep.lesson, period.prep.k, problems)


@pytest.mark.django_db
def test_package_is_deterministic_and_never_repeats_a_problem(unit_one):
    for period in unit_one:
        package = _package(period, unit_one)
        assert package == _package(period, unit_one)
        prints = [
            e.problem.fingerprint for s in package.sheets for e in s.entries if isinstance(e, GeneratedEntry)
        ]
        assert len(prints) == len(set(prints))
        ticket = period_items(period.prep).exit
        if ticket:  # البطاقة برسم أقل نسخًا في الصفحة (قرار المالك 2026-12-02: الخروج بصيغة الرسم أولًا)
            expected = 1 if ticket.option_graphs else (2 if ticket.graph is not None else 4)
            assert package.sheet(EXIT).per_page == expected
        elif period.prep.exit_ticket:  # لا بند موضوعي: البطاقة بسؤال الشريحة المقالي أو تمرين الكتاب
            assert package.sheet(EXIT).entries


@pytest.mark.django_db
def test_unreviewed_links_are_replaced_by_generated_problems(unit_one):
    period = unit_one[0]
    numbers = {x for c in period.prep.classwork for x in c.exercises}
    assert numbers <= _numbers(_package(period, unit_one))
    BookExerciseLink.objects.filter(
        lesson__course__slug=GRADE10_SLUG, lesson__code=period.prep.lesson, number__in=numbers
    ).update(provenance=BookExerciseLink.Provenance.AI_UNREVIEWED, reviewed_at=None)
    package = _package(period, unit_one)
    assert not numbers & _numbers(package)
    assert any(isinstance(e, GeneratedEntry) for e in package.sheet(CLASSWORK).entries)
    assert any(n.code == "blocked" for n in package.notes)


@pytest.mark.django_db
def test_the_criteria_fail_on_a_broken_package(unit_one):
    period = next(p for p in unit_one if period_items(p.prep).exit and p.prep.basic)
    items = period_items(period.prep)
    package = _package(period, unit_one)
    broken = replace(
        package,
        sheets=tuple(replace(s, objectives=()) for s in package.sheets if s.kind not in (EXIT, BASIC)),
    )
    found = package_problems(period.prep, items, broken, _numbers(package))
    assert found["B1"] and found["B3"] and found["B4"] and found["B5"]
    sheet = package.sheet(CLASSWORK)
    entry = _package(period, unit_one, blocked=_numbers(package)).sheet(CLASSWORK).entries[0]
    empty = replace(entry, problem=replace(entry.problem, answer="", wrong_kinds=()))
    broken = replace(package, sheets=(replace(sheet, entries=(empty,)),))
    assert package_problems(period.prep, items, broken)["B2"]


def _period(course, lesson, k):
    periods = [p for p in selectors.lesson_preps(course) if p.prep.lesson == lesson]
    period = next(p for p in periods if p.prep.k == k)
    return period, selectors.period_package(period, periods)


@pytest.mark.django_db
@pytest.mark.parametrize(("lesson", "k", "variant"), DRAWINGS)
def test_draw_questions_enter_the_package_with_their_answer_graph(loaded_courses, lesson, k, variant):
    period, package = _period(GRADE10_SLUG, lesson, k)
    entry = next(
        e for e in package.sheet(ADVANCED).entries if isinstance(e, GeneratedEntry) and e.variant == variant
    )
    snapshot = package_print.entry_snapshot(entry)
    grid, answer = snapshot["graph"], snapshot["answer_graph"]
    assert grid["window"] == answer["window"] and not grid["curves"] and not grid["dots"]
    assert answer["curves"]
    assert not any(package_problems(period.prep, period_items(period.prep), package).values())


@pytest.mark.django_db
def test_b6_fails_when_a_snapshot_loses_its_answer_graph(loaded_courses, monkeypatch):
    period, package = _period(GRADE10_SLUG, "1.3", 1)
    full = package_print.entry_snapshot
    monkeypatch.setattr(
        package_print,
        "entry_snapshot",
        lambda entry: {k: v for k, v in full(entry).items() if k != "answer_graph"},
    )
    found = package_problems(period.prep, period_items(period.prep), package)
    assert found["B6"] and "draw_standard_form" in found["B6"][0]


@pytest.mark.django_db
def test_saved_snapshots_without_the_field_still_print(loaded_courses):
    teacher = get_user_model().objects.create_user("old-snapshot-teacher")
    lesson_package_payload(teacher, GRADE10_SLUG, "1.3", 1)
    for item in AssignmentItem.objects.all():
        item.snapshot.pop("answer_graph", None)
        item.save(update_fields=["snapshot"])
    payload = lesson_package_payload(teacher, GRADE10_SLUG, "1.3", 1)
    entries = [e for s in PrintPayload.model_validate(payload).package.sheets for e in s.entries]
    assert entries and all(e.answer_graph is None for e in entries)


@pytest.mark.django_db
def test_given_graphs_reach_the_snapshot_of_generated_and_prep_entries(unit_one):
    generated = next(
        e
        for period in unit_one
        for s in _package(period, unit_one).sheets
        for e in s.entries
        if isinstance(e, GeneratedEntry) and e.problem.graph and not e.problem.answer_graph
    )
    snapshot = package_print.entry_snapshot(generated)
    assert snapshot["graph"] == generated.problem.graph and snapshot["answer_graph"] is None

    # بنود التحضير بلا رسم اليوم (البوابة مغلقة): يُحقن الرسم في بند بطاقة الخروج
    graph = Graph(Window(-4, 4, -4, 4)).add_curve(lambda v: v * v - 2, -3, 3).as_dict()
    period = next(p for p in unit_one if period_items(p.prep).exit)
    items = period_items(period.prep)
    items = replace(items, exit=replace(items.exit, graph=graph))
    entry = compose_package(period.prep, items, objectives={}).sheet(EXIT).entries[0]
    assert isinstance(entry, ItemEntry)
    snapshot = package_print.entry_snapshot(entry)
    assert snapshot["graph"] == graph and snapshot["answer_graph"] is None


@pytest.mark.django_db
@pytest.mark.parametrize(("course", "lesson", "k", "digest"), UNCHANGED)
def test_packages_without_draw_questions_are_unchanged(loaded_courses, course, lesson, k, digest):
    _, package = _period(course, lesson, k)
    data = []
    for sheet in package.sheets:
        snapshots = [package_print.entry_snapshot(e) for e in sheet.entries]
        assert all(s.pop("answer_graph", None) is None for s in snapshots)
        data.append([sheet.kind, sheet.objectives, snapshots])
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True)
    assert hashlib.sha256(raw.encode()).hexdigest() == digest


FRONTEND = Path(__file__).resolve().parents[3] / "frontend" / "src"
MM_PER_PT, MM_PER_PX = 25.4 / 72, 25.4 / 96


def _css(path: str, name: str, unit: str, after: str = "") -> float:
    """أول قيمة للخاصية في ملف الأنماط بوحدتها (بعد المحدِّد `after` إن أُعطي)، فيتبع الاختبار أي تغيير فيها."""
    text = (FRONTEND / path).read_text(encoding="utf-8")
    text = text[text.index(after) :]
    return float(re.search(rf"{re.escape(name)}:\s*([\d.]+){unit};", text).group(1))


def test_drawn_exit_cards_per_page_follow_the_print_sizes():
    """عدد نسخ بطاقة الخروج ذات الرسم في الصفحة مشتق من مقاسات الطباعة نفسها، وأطول بطاقة لا تتجاوز الصفحة.

    حدّ أعلى لارتفاع البطاقة: الرسم بسقفه في `GraphPlot.vue`، وسبعة أسطر بخط البطاقة (الترويسة، والسؤال وخياراه في
    صفين كلٌّ في سطرين على الأكثر: `fits_slide` يقيسها بسطر الشريحة الأضيق من سطر الورقة)، ومسافات البطاقة في
    `LessonPackageSheets.vue`. `break-inside: avoid` ينقل البطاقة كاملة إلى الصفحة التالية ولا يقسمها.
    """
    page = (
        _css("styles/tokens.css", "--page-height", "mm")
        - _css("styles/tokens.css", "--page-margin-block-start", "mm")
        - _css("styles/tokens.css", "--page-margin-block-end", "mm")
        - _css("styles/print.css", "block-size", "mm", after=".print-reserve > tr > td")  # التذييل المحجوز
    )
    line = (
        _css("styles/tokens.css", "--print-small", "pt")
        * _css("styles/print.css", "--leading-body", "")
        * MM_PER_PT
    )
    lines = 1 + MAX_ITEM_LINES + 2 * MAX_ITEM_LINES
    space1, space3 = (
        _css("styles/tokens.css", "--space-1", "px"),
        _css("styles/tokens.css", "--space-3", "px"),
    )
    graph_margin = _css("components/GraphPlot.vue", "margin-block", "px")
    # حشو البطاقة وهامشها وهامش البند وهامش السؤال وفجوة صفي الخيارات وهامشا الرسم وفجوته وحدّا البطاقة
    spacing = 2 * space3 + space3 + space3 + space1 + space1 + 2 * graph_margin + 2 + 2
    card = _css("components/GraphPlot.vue", "max-block-size", "mm") + lines * line + spacing * MM_PER_PX
    sheets = (FRONTEND / "components" / "LessonPackageSheets.vue").read_text(encoding="utf-8")
    assert re.search(r"\.card \{[^}]*break-inside: avoid;", sheets)
    assert card <= page
    assert DRAWN_CARDS_PER_PAGE[EXIT] == math.floor(page / card) < CARDS_PER_PAGE[EXIT]


def test_fills_gaps_only_when_a_sheet_or_an_item_was_missing():
    """قرار المالك 2026-12-09: الأعداد المتساوية أو الأقل لا تملأ نقصًا، والورقة الغائبة أو الأكثر بنودًا تملؤه."""
    from apps.planning.domain.lesson_package import LessonPackage, Sheet, fills_gaps, sheet_sizes

    def sheet(kind, n):
        return Sheet(kind, kind, tuple(object() for _ in range(n)), ())

    package = LessonPackage("c", "1.1", 1, (sheet("basic", 3), sheet("homework", 1)), ())
    assert sheet_sizes(package) == (("basic", 3), ("homework", 1))
    assert not fills_gaps({"basic": 3, "homework": 1}, package)
    assert not fills_gaps({"basic": 4, "homework": 1}, package)
    assert fills_gaps({"basic": 2, "homework": 1}, package)
    assert fills_gaps({"basic": 3}, package)
