"""تشخيص الخطأ: إدخال نتائج الطلاب من الواجهة (M1.4).

مسار البنود يعيد بطاقة الخروج نفسها التي في عرض الحصة (المثال والبذرة والنص) من مصدر واحد (`check_items.period_items`)
وبلا كشف الصحيح، وما يُدخله المعلم بتلك البذور يُحفظ بالمسار القائم ويظهر في لوحة سوء الفهم، وطلاب الشعبة لا يقرؤهم غير
مالكها.
"""

import json

import pytest
from django.test import Client

from apps.core.tests.support import ensure_school_teacher
from apps.curriculum.courses import GRADE10_SLUG
from apps.papers.domain.bidi import strip_isolation
from apps.papers.domain.generators import ERROR_KINDS
from apps.papers.domain.item_bank import exit_ticket, exit_ticket_named
from apps.papers.domain.remedial import StudentError, original_fingerprints
from apps.planning.domain.check_items import OPTION_LETTERS, period_items
from apps.planning.domain.deck import ExampleClip, build_period_deck
from apps.planning.domain.item_results import Entry, mark
from apps.planning.domain.slide_math import display
from apps.planning.models import ItemResult
from apps.planning.selectors import lesson_preps

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

SECTION = "10/3"
PASSWORD = "Rasm-Bayani-2026"  # pragma: allowlist secret
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
PUBLIC_FIELDS = {"k", "n", "example", "page", "seed", "stem", "options", "graph", "option_graphs"}


def items_url(lesson: str, course: str = GRADE10_SLUG) -> str:
    return f"/api/v1/results/{course}/{lesson}/items"


def results_url(lesson: str) -> str:
    return f"/api/v1/results/{GRADE10_SLUG}/{lesson}"


@pytest.fixture
def lesson_periods():
    """حصص أول درس في الخطة له بطاقة خروج ببند من البنك: (رمز الدرس، تحضيرات حصصه كلها)."""
    by_lesson: dict[str, list] = {}
    for row in lesson_preps(GRADE10_SLUG):
        by_lesson.setdefault(row.prep.lesson, []).append(row.prep)
    return next(
        (code, preps)
        for code, preps in by_lesson.items()
        if any(period_items(prep).exit is not None for prep in preps)
    )


@pytest.fixture
def other_client(db):
    """معلم ثانٍ بصلاحية المعلم كاملة: الرفض لأن الشعبة ليست له لا لنقص صلاحية."""
    teacher, _ = ensure_school_teacher("teacher2", PASSWORD)
    client = Client()
    client.force_login(teacher)
    return client


def exit_slide(prep):
    clips = tuple(
        ExampleClip(n=e.n, png=PNG, width_px=1600, height_px=900, part=part)
        for e in prep.examples
        for part in range(1, (e.continuations or 1) + 1)
    )
    return next(s for s in build_period_deck(prep, clips).slides if s.kind == "exit")


def test_entry_items_match_exit_ticket(teacher_client, lesson_periods):
    lesson, preps = lesson_periods
    response = teacher_client.get(items_url(lesson))
    assert response.status_code == 200, response.content
    data = response.json()
    assert (data["course"], data["lesson"]) == (GRADE10_SLUG, lesson)
    shown = {prep.k: prep for prep in preps if period_items(prep).exit is not None}
    assert [item["k"] for item in data["items"]] == sorted(shown)
    for item in data["items"]:
        prep = shown[item["k"]]
        ticket = period_items(prep)
        # المثال والبذرة هما ما ولّد بند العرض والتحضير: البنك يعيد بهما البند نفسه
        assert item["example"] == prep.exit_ticket.example
        assert item["seed"] == ticket.exit_seed
        assert (
            exit_ticket_named(
                GRADE10_SLUG, lesson, item["example"], seed=item["seed"], variant=ticket.exit_variant
            )
            == ticket.exit
        )
        # والنص هو نص شريحة الخروج: السؤال ثم الخيارات الأربعة بترتيبها
        bullets = exit_slide(prep).bullets
        assert strip_isolation(item["stem"]) == strip_isolation(display(bullets[0]))
        assert [strip_isolation(display(b)) for b in bullets[1:]] == [
            strip_isolation(f"{OPTION_LETTERS[i]}) {text}") for i, text in enumerate(item["options"])
        ]
        # لا شيء في الرد يدل على الصحيح ولا على نوع الخطأ
        assert set(item) == PUBLIC_FIELDS
    assert_no_answer_leak(data)


GRAPH_FIELDS = ("graph", "option_graphs")


def public_view(value, shapes: list, in_graph: bool = False):
    """الرد كله بالتكرار إلا مفتاح `kind` داخل رسم البند (نوع الشكل: خط أعداد، مثلث)، وقيمه تُجمع في `shapes`."""
    if isinstance(value, dict):
        view = {}
        for key, inner in value.items():
            if in_graph and key == "kind":
                shapes.append(inner)
                continue
            view[key] = public_view(inner, shapes, in_graph or key in GRAPH_FIELDS)
        return view
    if isinstance(value, list):
        return [public_view(inner, shapes, in_graph) for inner in value]
    return value


def assert_no_answer_leak(data: dict) -> None:
    """لا مفتاح ولا قيمة في رد البنود يدل على الصحيح أو نوع الخطأ، ولا داخل الرسوم؛ و`kind` الرسم نوع شكل لا نوع خطأ."""
    shapes: list = []
    body = json.dumps(public_view(data, shapes), ensure_ascii=False)
    for word in ("correct", "answer", "kind", "misconception"):
        assert word not in body, word
    assert not {str(shape) for shape in shapes} & set(ERROR_KINDS)


def test_drawn_exit_items_leak_no_answer_inside_their_graphs(teacher_client):
    prep, _ = drawn_exit_period()
    data = teacher_client.get(items_url(prep.lesson)).json()
    assert any(item["graph"] or item["option_graphs"] for item in data["items"])
    assert_no_answer_leak(data)


def test_the_leak_guard_sees_inside_a_graph():
    """الحارس يرى ما يُدسّ داخل الرسم: لو حذف الرسم قبل الفحص كما كان لمرّ هذا."""
    leaked = {"items": [{"stem": "س", "graph": {"kind": "number_line", "points": [{"correct": True}]}}]}
    with pytest.raises(AssertionError):
        assert_no_answer_leak(leaked)
    assert_no_answer_leak({"items": [{"stem": "س", "graph": {"kind": "number_line"}}]})


def test_entry_items_require_a_session_and_the_teacher_permission(outsider_client, lesson_periods):
    lesson, _ = lesson_periods
    assert Client().get(items_url(lesson)).status_code == 401
    assert outsider_client.get(items_url(lesson)).status_code == 403


def test_unknown_lesson_or_course_is_404(teacher_client):
    assert teacher_client.get(items_url("9.9")).status_code == 404
    assert teacher_client.get(items_url("1.1", "no-such-course")).status_code == 404


def test_entered_choices_are_saved_and_reach_the_board(teacher_client, other_client, lesson_periods):
    """ما يرسله جدول الإدخال (بذور مسار البنود ورقم الخيار وحده) يُحفظ مصحَّحًا من البنك ويظهر في لوحة سوء الفهم."""
    lesson, preps = lesson_periods
    shown = teacher_client.get(items_url(lesson)).json()["items"][0]
    variant = next(period_items(p).exit_variant for p in preps if p.k == shown["k"])
    item = exit_ticket_named(GRADE10_SLUG, lesson, shown["example"], seed=shown["seed"], variant=variant)
    wrong = next(i for i, option in enumerate(item.options) if not option.correct)
    kind = item.options[wrong].kind

    def row(enrollment_no: str, first: str, last: str, choice: int) -> dict:
        return {
            "enrollment_no": enrollment_no,
            "first_name": first,
            "last_name": last,
            "example": shown["example"],
            "seed": shown["seed"],
            "choice": choice,
        }

    payload = {
        "section": SECTION,
        "results": [row("1001", "سالم", "المري", item.answer_index), row("1002", "ناصر", "الكواري", wrong)],
    }
    saved = teacher_client.post(
        results_url(lesson), data=json.dumps(payload), content_type="application/json"
    )
    assert saved.status_code == 200, saved.content
    assert saved.json() == {"students": 2, "results": 2, "created": 2, "updated": 0}
    assert ItemResult.objects.get(student__enrollment_no="1002").error_kind == kind

    # إعادة فتح الجدول: طلاب الشعبة واختياراتهم المحفوظة بالمثال والبذرة نفسيهما
    reopened = teacher_client.get(results_url(lesson), {"section": SECTION}).json()
    assert [(s["enrollment_no"], s["first_name"], s["last_name"]) for s in reopened["students"]] == [
        ("1001", "سالم", "المري"),
        ("1002", "ناصر", "الكواري"),
    ]
    assert [(r["example"], r["seed"], r["choice"]) for r in reopened["students"][1]["results"]] == [
        (shown["example"], shown["seed"], wrong)
    ]

    board = teacher_client.get(f"/api/v1/misconceptions/{GRADE10_SLUG}/{lesson}", {"section": SECTION}).json()
    assert (board["students"], board["entered"], board["correct"], board["missing"]) == (2, 2, 1, 0)
    assert [(k["kind"], k["label"], k["count"]) for k in board["kinds"]] == [(kind, ERROR_KINDS[kind], 1)]
    assert board["kinds"][0]["students"] == [
        {
            "enrollment_no": "1002",
            "first_name": "ناصر",
            "last_name": "الكواري",
            "examples": [shown["example"]],
        }
    ]

    # معلم آخر لا يقرأ طلاب الشعبة لتعبئة جدوله: 403 بلا أي بيان
    denied = other_client.get(results_url(lesson), {"section": SECTION})
    assert denied.status_code == 403
    assert "سالم" not in denied.content.decode() and "1001" not in denied.content.decode()


def drawn_exit_period():
    """أول حصة بطاقة خروجها برسم بصيغة غير الأولى: بندها يختلف عن بند الصيغة 0 (الصف القديم)."""
    for row in lesson_preps(GRADE10_SLUG):
        prep = row.prep
        items = period_items(prep)
        if items.exit is None or not (items.exit.graph or items.exit.option_graphs):
            continue
        legacy = exit_ticket_named(GRADE10_SLUG, prep.lesson, prep.exit_ticket.example, seed=items.exit_seed)
        if legacy != items.exit:
            return prep, items
    raise AssertionError("لا حصة ببطاقة خروج برسم بصيغة غير الأولى")


def post_one(client, lesson, example, seed, choice, enrollment_no="2001"):
    entry = {
        "enrollment_no": enrollment_no,
        "first_name": "خالد",
        "last_name": "الهاجري",
        "example": example,
        "seed": seed,
        "choice": choice,
    }
    payload = {"section": SECTION, "results": [entry]}
    return client.post(results_url(lesson), data=json.dumps(payload), content_type="application/json")


def test_result_for_a_drawn_exit_card_is_marked_on_the_drawn_item_and_keeps_its_variant(teacher_client):
    prep, items = drawn_exit_period()
    example, seed, drawn = prep.exit_ticket.example, items.exit_seed, items.exit
    legacy = exit_ticket_named(GRADE10_SLUG, prep.lesson, example, seed=seed)
    wrong = next(i for i, o in enumerate(drawn.options) if not o.correct)
    assert post_one(teacher_client, prep.lesson, example, seed, wrong).status_code == 200
    row = ItemResult.objects.get(student__enrollment_no="2001")
    assert row.variant == drawn.variant != legacy.variant
    assert (row.correct, row.error_kind) == (False, drawn.options[wrong].kind)
    # الصحيح للبند المرسوم صحيح، لا للبند القديم المختلف؛ والاسم يشتقه الخادم لا العميل
    assert post_one(teacher_client, prep.lesson, example, seed, drawn.answer_index).status_code == 200
    row.refresh_from_db()
    assert row.correct and row.variant == drawn.variant
    assert "variant" not in PUBLIC_FIELDS


def test_a_row_saved_before_the_drawn_exit_stays_on_its_first_item_when_edited(teacher_client):
    """صف حُفظ قبل أن تصير بطاقة الخروج برسم (صيغته فارغة) يُصحَّح عند تعديله بعد النشر على البند الذي رآه طالبه،
    وصيغته تبقى فارغة؛ وطالب جديد بالمثال والبذرة نفسيهما يأخذ البند المرسوم المعروض اليوم."""
    prep, items = drawn_exit_period()
    example, seed, drawn = prep.exit_ticket.example, items.exit_seed, items.exit
    legacy = exit_ticket_named(GRADE10_SLUG, prep.lesson, example, seed=seed)
    assert post_one(teacher_client, prep.lesson, example, seed, legacy.answer_index).status_code == 200
    ItemResult.objects.filter(student__enrollment_no="2001").update(variant=None)  # كما حُفظ قبل الهجرة 0013
    wrong = next(i for i, o in enumerate(legacy.options) if not o.correct)

    edited = post_one(teacher_client, prep.lesson, example, seed, wrong)
    assert edited.json() == {"students": 1, "results": 1, "created": 0, "updated": 1}
    old = ItemResult.objects.get(student__enrollment_no="2001")
    assert old.variant is None
    assert (old.choice, old.correct, old.error_kind) == (wrong, False, legacy.options[wrong].kind)
    # إعادة الإدخال نفسه لا تغيّر الصف القديم
    again = post_one(teacher_client, prep.lesson, example, seed, wrong)
    assert again.json() == {"students": 1, "results": 1, "created": 0, "updated": 0}

    drawn_wrong = next(i for i, o in enumerate(drawn.options) if not o.correct)
    assert post_one(teacher_client, prep.lesson, example, seed, drawn_wrong, "2003").status_code == 200
    new = ItemResult.objects.get(student__enrollment_no="2003")
    assert new.variant == drawn.variant
    assert (new.correct, new.error_kind) == (False, drawn.options[drawn_wrong].kind)


def test_remedial_fingerprint_matches_the_drawn_item_and_the_old_row_the_first_variant():
    prep, items = drawn_exit_period()
    example, seed = prep.exit_ticket.example, items.exit_seed
    new = StudentError(prep.lesson, example, "x", seed, items.exit.variant)
    old = StudentError(prep.lesson, example, "x", seed, None)
    key = (prep.lesson, example)
    assert original_fingerprints(GRADE10_SLUG, [new]) == {key: {items.exit.fingerprint}}
    assert original_fingerprints(GRADE10_SLUG, [old]) == {
        key: {exit_ticket(GRADE10_SLUG, prep.lesson, example, seed=seed).fingerprint}
    }


def test_old_row_without_a_variant_is_marked_as_before(lesson_periods):
    lesson, preps = lesson_periods
    prep = next(p for p in preps if period_items(p).exit is not None)
    example, seed = prep.exit_ticket.example, period_items(prep).exit_seed
    legacy = exit_ticket(GRADE10_SLUG, lesson, example, seed=seed)
    wrong = next(i for i, o in enumerate(legacy.options) if not o.correct)
    marked = mark(GRADE10_SLUG, lesson, [Entry("2002", "سالم", "المري", example, seed, wrong)])[0]
    assert (marked.correct, marked.error_kind) == (False, legacy.options[wrong].kind)
