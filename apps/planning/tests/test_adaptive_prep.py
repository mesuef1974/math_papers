"""التهيئة المتكيّفة (M5.1، قرار المالك 2026-12-05): سؤالا تهيئة الحصة التالية من أكثر أمثلة الشعبة خطأً.

السؤال الأول الافتراضي من مهارة آخر أمثلة الحصة السابقة، فالبيانات هنا أكثر أمثلتها خطأً غيره: الاقتراح يخالف الافتراضي
ولا يعيد ما رآه الطلاب، ونفسه في كل استدعاء. والنافذة الدرس الجاري قبل الحصة (ولأول حصة الدرس السابق)، والعتبة عتبة
الإتقان، والصيغة بنوع الخطأ الأشيع، والمعلم لا يقرأ إلا شعبه.

واعتماده (M5.2): المعتمد يدخل عرض الشعبة وتحضيرها في Word وحدها بلقطته، وبلا شعبة أو بلا اعتماد كل شيء كما كان بمفتاح
العرض نفسه حرفًا حرفًا، والمرفوض يغلق الحصة للشعبة، والقرار واحد نهائي، والمعلم لا يقرّر إلا لشعبه.
"""

import html
from dataclasses import asdict, replace
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone

from apps.assets.storage import get_storage
from apps.core.models import AuditLog
from apps.core.tests.support import ensure_school_teacher
from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import Lesson
from apps.papers.domain.generators import ERROR_KINDS
from apps.papers.domain.item_bank import exit_ticket_named
from apps.planning import selectors, services
from apps.planning.domain.adaptive_prep import (
    COVERED,
    MASTERED,
    NO_ITEM,
    NO_RESULTS,
    ExampleTally,
    adaptive_seed,
    effective_items,
    effective_warmup,
    pin,
    pins_digest,
    suggest_warmup,
    target_item,
    weak_examples,
)
from apps.planning.domain.check_items import item_stem, period_items
from apps.planning.domain.deck import item_bullets, school_key
from apps.planning.models import DeckBuild, ItemResult, SectionStudent, WarmupDecision
from apps.planning.tests.test_deck_jobs import _publish
from apps.planning.tests.test_prep_api import document_text

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

LESSON, NEXT_LESSON, FIRST_LESSON = "1.2", "1.3", "1.1"
SECTION, OTHER_SECTION = "10/3", "10/1"
PASSWORD = "Tahyia-Mutakayyifa-2026"  # pragma: allowlist secret
STUDENTS = ("1001", "1002", "1003", "1004", "1005")


def prep_of(owner, lesson: str, k: int):
    return next(
        p.prep
        for p in selectors.owner_preps(GRADE10_SLUG, owner)
        if p.prep.lesson == lesson and p.prep.k == k
    )


def kinds_of(item) -> set[str]:
    return {option.kind for option in item.options if option.kind}


@pytest.fixture
def teacher(teacher_client):
    return get_user_model().objects.get(username="teacher")


@pytest.fixture
def roster(teacher):
    return [
        SectionStudent.objects.create(
            owner=teacher, section=SECTION, enrollment_no=no, first_name="سالم", last_name="المري"
        )
        for no in STUDENTS
    ]


def enter(owner, students, lesson: str, k: int, kinds: list[str]) -> tuple[int, int, str]:
    """نتائج بطاقة خروج الحصة `k` كما عُرضت (مثالها وبذرتها وصيغتها من `period_items`): نوع خطأ كل طالب، والفارغ صحيح."""
    prep = prep_of(owner, lesson, k)
    items = period_items(prep)
    example, seed, variant = prep.exit_ticket.example, items.exit_seed, items.exit_variant
    record = Lesson.objects.get(course__slug=GRADE10_SLUG, code=lesson)
    for student, kind in zip(students, kinds, strict=True):
        ItemResult.objects.create(
            student=student,
            lesson=record,
            example=example,
            seed=seed,
            variant=variant,
            choice=0,
            correct=not kind,
            error_kind=kind,
        )
    return example, seed, variant


def test_recall_targets_top_errors(teacher, roster):
    weak = enter(teacher, roster, LESSON, 1, ["direction", "direction", "concept", "", ""])  # 2 من 5
    enter(teacher, roster, LESSON, 2, ["sign", "", "", "", ""])  # 4 من 5: بلغ عتبة الإتقان
    prep = prep_of(teacher, LESSON, 3)
    default = period_items(prep).warmup
    # الافتراضي من آخر أمثلة الحصة السابقة، وأكثر الأمثلة خطأً مثال الحصة الأولى
    assert (default[0].lesson, default[0].example) == (LESSON, prep.previous_examples[-1])
    assert prep.previous_examples[-1] != weak[0]

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 3, SECTION)

    assert [(t.position, t.lesson, t.example, t.kind, t.correct, t.total) for t in suggestion.targets] == [
        (0, LESSON, weak[0], "direction", 2, 5)
    ]
    first = suggestion.warmup[0]
    assert (first.lesson, first.example) == (LESSON, weak[0])
    assert "direction" in kinds_of(first)  # بنوع الخطأ الأشيع للشعبة في المثال
    answered = exit_ticket_named(GRADE10_SLUG, LESSON, weak[0], seed=weak[1], variant=weak[2])
    assert first.fingerprint not in {answered.fingerprint, default[0].fingerprint}
    assert suggestion.warmup[1:] == default[1:]  # الثاني يبقى الاسترجاع المتباعد
    target = suggestion.targets[0]
    rebuilt = exit_ticket_named(GRADE10_SLUG, LESSON, weak[0], seed=target.seed, variant=target.variant)
    assert rebuilt.fingerprint == first.fingerprint  # صيغته وبذرته تعيدانه كما هو
    assert suggestion.seed == adaptive_seed(prep, SECTION) and suggestion.reason is None
    assert selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 3, SECTION) == suggestion


def test_second_question_for_second_weak_example(teacher, roster):
    first = enter(teacher, roster, LESSON, 1, ["direction"] * 4 + [""])  # 1 من 5
    second = enter(teacher, roster, LESSON, 2, ["sign", "sign", "formula", "", ""])  # 2 من 5
    default = period_items(prep_of(teacher, LESSON, 3)).warmup

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 3, SECTION)

    assert [(t.position, t.example, t.kind) for t in suggestion.targets] == [
        (0, first[0], "direction"),
        (1, second[0], "sign"),
    ]
    assert [(item.lesson, item.example) for item in suggestion.warmup] == [
        (LESSON, first[0]),
        (LESSON, second[0]),
    ]
    assert "sign" in kinds_of(suggestion.warmup[1])
    assert suggestion.warmup[1].fingerprint != default[1].fingerprint


def test_first_period_reads_previous_lesson(teacher, roster):
    weak = enter(teacher, roster, LESSON, 1, ["direction"] * 3 + ["", ""])
    enter(teacher, roster, NEXT_LESSON, 1, ["sign"] * 5)  # نتائج الحصة نفسها خارج نافذتها

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, NEXT_LESSON, 1, SECTION)

    assert [(t.lesson, t.example) for t in suggestion.targets] == [(LESSON, weak[0])]
    assert (suggestion.warmup[0].lesson, suggestion.warmup[0].example) == (LESSON, weak[0])


def test_default_already_asks_the_weakest(teacher, roster):
    """الحصة 2: أضعف الأمثلة بطاقة خروج الأمس، وسؤال التهيئة الافتراضي الأول هو سؤالها بصيغتها: لا اقتراح."""
    weak = enter(teacher, roster, LESSON, 1, ["direction"] * 3 + ["", ""])
    default = period_items(prep_of(teacher, LESSON, 2)).warmup
    assert (default[0].lesson, default[0].example, default[0].variant) == (LESSON, weak[0], weak[2])

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 2, SECTION)

    assert (suggestion.targets, suggestion.reason, suggestion.warmup) == ((), COVERED, default)


def test_window_stops_before_the_period(teacher, roster):
    enter(teacher, roster, LESSON, 1, ["", "", "", "", "direction"])  # 4 من 5
    enter(teacher, roster, LESSON, 2, ["sign"] * 5)  # بطاقة خروج الحصة 2 نفسها: بعد بدايتها

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 2, SECTION)

    assert (suggestion.targets, suggestion.reason) == ((), MASTERED)
    assert suggestion.warmup == period_items(prep_of(teacher, LESSON, 2)).warmup


def test_no_results_keeps_default(teacher, roster):
    elsewhere = SectionStudent.objects.create(
        owner=teacher, section=OTHER_SECTION, enrollment_no="2001", first_name="خالد", last_name="المهندي"
    )
    enter(teacher, [elsewhere], LESSON, 1, ["direction"])  # شعبة أخرى لا تدخل

    suggestion = selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, 2, SECTION)
    assert (suggestion.targets, suggestion.reason) == ((), NO_RESULTS)
    assert suggestion.warmup == period_items(prep_of(teacher, LESSON, 2)).warmup
    first = selectors.adaptive_warmup(teacher, GRADE10_SLUG, FIRST_LESSON, 1, SECTION)
    assert (first.targets, first.reason) == ((), NO_RESULTS)  # أول درس في الخطة بلا نافذة


def test_other_teacher_section_refused(roster):
    other, _ = ensure_school_teacher("teacher2", PASSWORD)
    with pytest.raises(selectors.SectionNotOwnedError):
        selectors.adaptive_warmup(other, GRADE10_SLUG, LESSON, 3, SECTION)


def test_weak_examples_order_and_threshold():
    tallies = [
        ExampleTally(LESSON, 4, 4, 5),  # 0.8: بلغ عتبة الإتقان
        ExampleTally(LESSON, 3, 3, 5),  # 0.6 بخطأين
        ExampleTally(LESSON, 1, 6, 10),  # 0.6 بأربعة أخطاء: قبل الثالث
        ExampleTally(LESSON, 2, 1, 5),  # الأضعف
        ExampleTally(LESSON, 5, 0, 0),  # لم يُقَس
    ]
    assert [t.example for t in weak_examples(tallies)] == [2, 1, 3]
    tied = ExampleTally(LESSON, 1, 0, 4, {"swap": 2, "sign": 2})
    assert tied.top_kind == min(("swap", "sign"), key=list(ERROR_KINDS).index)
    assert ExampleTally(LESSON, 1, 4, 4).top_kind is None


def test_item_avoids_what_students_saw(teacher):
    prep = prep_of(teacher, NEXT_LESSON, 3)
    first, _ = target_item(prep, NEXT_LESSON, 2, None, 0)
    other, _ = target_item(prep, NEXT_LESSON, 2, None, 0, avoid={first.fingerprint})
    assert other.fingerprint != first.fingerprint and other.example == first.example


def test_suggestion_skips_seen_items(teacher):
    prep = prep_of(teacher, LESSON, 3)
    tallies = [ExampleTally(LESSON, 2, 1, 5, {"direction": 4})]
    plain = suggest_warmup(prep, tallies, section=SECTION).warmup[0]
    seen = {(LESSON, 2): {plain.fingerprint}}
    again = suggest_warmup(prep, tallies, section=SECTION, seen=seen).warmup[0]
    assert again.example == plain.example and again.fingerprint != plain.fingerprint


def test_weak_example_without_item(teacher):
    prep = prep_of(teacher, LESSON, 3)
    suggestion = suggest_warmup(prep, [ExampleTally(LESSON, 99, 0, 5, {"sign": 5})], section=SECTION)
    assert (suggestion.targets, suggestion.reason) == ((), NO_ITEM)
    assert suggestion.warmup == period_items(prep).warmup


@pytest.mark.parametrize("kind", ["swap", "formula"])
def test_item_carries_the_class_error_kind(teacher, kind):
    prep = prep_of(teacher, NEXT_LESSON, 3)
    plain, _ = target_item(prep, NEXT_LESSON, 2, None, 0)
    steered, _ = target_item(prep, NEXT_LESSON, 2, kind, 0)
    assert kind not in kinds_of(plain)  # صيغة الرسم أولًا لا تحمل هذا النوع
    assert kind in kinds_of(steered) and steered.variant != plain.variant


# ───── اعتماد الاقتراح (M5.2، قرار المالك 2026-12-05) ─────

PERIOD = 3  # حصة الاقتراح: الحصة 1 أكثر أمثلة الدرس خطأً قبلها
DECKS, PREPS = "/api/v1/decks", "/api/v1/preps"


def suggest(owner, students):
    """نتائج الحصتين 1 و2: مثال الحصة الأولى الأضعف، فاقتراح للحصة 3 في موضعها الأول (كـ test_recall_targets_top_errors)."""
    enter(owner, students, LESSON, 1, ["direction", "direction", "concept", "", ""])
    enter(owner, students, LESSON, 2, ["sign", "", "", "", ""])
    suggestion = selectors.adaptive_warmup(owner, GRADE10_SLUG, LESSON, PERIOD, SECTION)
    assert suggestion.suggested
    return suggestion


def decide(owner, approve: bool, k: int = PERIOD, section: str = SECTION):
    return services.decide_warmup(owner, GRADE10_SLUG, LESSON, k, section, approve)


def shared_key(owner) -> str:
    """مفتاح عرض الحصة كما يحسبه ما قبل M5.2: `deck_key_of` من فهرس الأصول و`school_key`، بلا شيء من التهيئة."""
    prep = prep_of(owner, LESSON, PERIOD)
    assets = selectors.deck_assets(GRADE10_SLUG, LESSON, [e.n for e in prep.examples])
    return school_key(selectors.deck_key(prep, assets), selectors.deck_school(owner))


@pytest.fixture
def published(teacher):
    _publish(LESSON, prep_of(teacher, LESSON, PERIOD).examples)


def test_approved_suggestion_reaches_deck(teacher, roster, published, monkeypatch):
    suggestion = suggest(teacher, roster)
    default_key = services.build_period_deck_file(GRADE10_SLUG, LESSON, PERIOD, owner=teacher)
    default_file = get_storage().get(default_key)
    row = decide(teacher, True)
    assert row.status == WarmupDecision.Status.APPROVED and len(row.targets) == len(suggestion.targets)

    built = []
    real = services.build_period_deck

    def spy(*args, **kwargs):
        built.append(real(*args, **kwargs))
        return built[-1]

    monkeypatch.setattr(services, "build_period_deck", spy)
    key = services.build_period_deck_file(GRADE10_SLUG, LESSON, PERIOD, owner=teacher, section=SECTION)

    assert services.deck_state(key) == ("ready", "")  # اجتاز معايير النموذج والملف
    assert key != default_key and key.startswith(default_key.removesuffix(".pptx") + "-w")
    recalls = [slide for slide in built[0].slides if slide.kind == "recall"]
    assert [slide.bullets for slide in recalls] == [item_bullets(item) for item in suggestion.warmup]
    default = period_items(prep_of(teacher, LESSON, PERIOD)).warmup
    assert suggestion.warmup[0].fingerprint != default[0].fingerprint
    assert recalls[0].bullets != item_bullets(default[0])  # السؤال المقترح لا الافتراضي
    # عرض المعلم المشترك (بلا شعبة) بمفتاحه وملفه كما هما
    assert services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, teacher) == default_key == shared_key(teacher)
    assert get_storage().get(default_key) == default_file
    assert (
        services.build_period_deck_file(GRADE10_SLUG, LESSON, PERIOD, owner=teacher, section=SECTION) == key
    )
    assert len(built) == 1  # الملف الموجود لا يُعاد بناؤه


def test_deck_key_unchanged_without_approval(teacher, roster, published):
    expected = shared_key(teacher)
    assert services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, teacher) == expected
    assert services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION) == expected  # بلا قرار
    suggest(teacher, roster)
    assert (
        services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION) == expected
    )  # اقتراح لم يُعتمد
    decide(teacher, False)
    assert services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION) == expected  # مرفوض
    assert services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD) == school_key(
        selectors.deck_key(
            prep_of(None, LESSON, PERIOD),
            selectors.deck_assets(
                GRADE10_SLUG, LESSON, [e.n for e in prep_of(None, LESSON, PERIOD).examples]
            ),
        ),
        "",
    )


def test_section_deck_build_is_recorded_apart(teacher_client, teacher, roster, published):
    suggest(teacher, roster)
    decide(teacher, True)
    body = {"course": GRADE10_SLUG, "lesson": LESSON, "k": PERIOD}
    shared = teacher_client.post(f"{DECKS}/", body, content_type="application/json")
    mine = teacher_client.post(f"{DECKS}/", {**body, "section": SECTION}, content_type="application/json")
    assert shared.status_code == mine.status_code == 200
    assert shared.json()["filename"] == mine.json()["filename"]  # اسم الملف من رقم الحصة كما كان
    rows = dict(DeckBuild.objects.values_list("section", "key"))
    assert set(rows) == {"", SECTION} and rows[""] == shared_key(teacher) and rows[SECTION] != rows[""]
    query = f"course={GRADE10_SLUG}&lesson={LESSON}&k={PERIOD}&section={SECTION}"
    assert teacher_client.get(f"{DECKS}/status?{query}").json()["status"] == "ready"
    download = teacher_client.get(f"{DECKS}/download?{query}")
    assert download.status_code == 200 and download.content == get_storage().get(rows[SECTION])
    listing = selectors.deck_periods(GRADE10_SLUG, teacher)
    row = next(r for r in listing if (r["lesson"], r["k"]) == (LESSON, PERIOD))
    assert row["stale"] is False  # عرض الشعبة لا يجعل العرض المشترك قديمًا


def test_word_for_section_carries_approved_warmup(teacher_client, teacher, roster):
    suggestion = suggest(teacher, roster)
    default = selectors.teacher_sheet(GRADE10_SLUG, LESSON, PERIOD, teacher).sheet
    assert (
        selectors.teacher_sheet(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION).sheet == default
    )  # قبل القرار
    decide(teacher, True)

    sheet = selectors.teacher_sheet(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION).sheet
    assert item_stem(suggestion.warmup[0]) in sheet.warmup
    assert item_stem(suggestion.warmup[0]) not in default.warmup
    assert selectors.teacher_sheet(GRADE10_SLUG, LESSON, PERIOD, teacher).sheet == default  # بلا شعبة كما هو
    base = f"{PREPS}/{GRADE10_SLUG}/{LESSON}/{PERIOD}/word"
    mine = html.unescape(document_text(teacher_client.get(f"{base}?section={SECTION}").content))
    shared = html.unescape(document_text(teacher_client.get(base).content))
    assert item_stem(suggestion.warmup[0]) in mine and item_stem(suggestion.warmup[0]) not in shared
    target = f"{GRADE10_SLUG}/{LESSON}/{PERIOD}/{SECTION}"
    assert AuditLog.objects.filter(action="preps.word", target=target).exists()


def test_rejection_closes_the_period(teacher, roster, published):
    suggest(teacher, roster)
    row = decide(teacher, False)
    assert (row.status, row.targets) == (WarmupDecision.Status.REJECTED, [])
    more = [
        SectionStudent.objects.create(
            owner=teacher, section=SECTION, enrollment_no=f"20{i}", first_name="سالم", last_name="المري"
        )
        for i in range(5)
    ]
    enter(teacher, more, LESSON, 1, ["direction"] * 5)  # نتائج جديدة بعد الرفض

    state = selectors.warmup_state(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)
    assert (state["decision"], state["suggested"], state["targets"], state["reason"]) == (
        "rejected",
        False,
        [],
        None,
    )
    assert selectors.warmup_pins(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION) == ()
    default = selectors.teacher_sheet(GRADE10_SLUG, LESSON, PERIOD, teacher).sheet
    assert selectors.teacher_sheet(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION).sheet == default
    with pytest.raises(services.WarmupDecidedError):
        decide(teacher, True)
    # حصة أخرى لا يمسّها الرفض: أول حصة الدرس التالي تقرأ الدرس نفسه
    other = selectors.warmup_state(teacher, GRADE10_SLUG, NEXT_LESSON, 1, SECTION)
    assert other["decision"] is None and other["suggested"] is True


def test_decision_is_idempotent_and_final(teacher, roster):
    suggest(teacher, roster)
    first = decide(teacher, True)
    again = decide(teacher, True)
    assert again.pk == first.pk and again.targets == first.targets
    assert WarmupDecision.objects.count() == 1
    assert AuditLog.objects.filter(action="warmup.decide").count() == 1
    log = AuditLog.objects.get(action="warmup.decide")
    assert log.target == f"{GRADE10_SLUG}/{LESSON}/{PERIOD}/{SECTION}"
    assert log.payload == {"status": "approved", "targets": len(first.targets)}
    with pytest.raises(services.WarmupDecidedError):
        decide(teacher, False)
    assert WarmupDecision.objects.get().status == WarmupDecision.Status.APPROVED


def test_repeat_approval_after_new_results_is_a_no_op(teacher, roster):
    suggest(teacher, roster)
    first = decide(teacher, True)
    for student in roster:  # الشعبة أتقنت مثال الحصة الأولى بعد الاعتماد: لا اقتراح الآن
        ItemResult.objects.filter(student=student).update(correct=True, error_kind="")
    assert not selectors.adaptive_warmup(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION).suggested
    assert decide(teacher, True).pk == first.pk


def test_approval_needs_a_suggestion_and_reject_needs_the_period(teacher, roster):
    with pytest.raises(services.WarmupNotSuggestedError):
        decide(teacher, True)  # لا نتائج للشعبة
    with pytest.raises(selectors.PrepNotFoundError):
        decide(teacher, False, k=99)
    assert not WarmupDecision.objects.exists()


def test_other_teacher_section_refused_everywhere(roster, published):
    other, _ = ensure_school_teacher("teacher2", PASSWORD)
    with pytest.raises(selectors.SectionNotOwnedError):
        selectors.warmup_state(other, GRADE10_SLUG, LESSON, PERIOD, SECTION)
    with pytest.raises(selectors.SectionNotOwnedError):
        services.decide_warmup(other, GRADE10_SLUG, LESSON, PERIOD, SECTION, True)
    with pytest.raises(selectors.SectionNotOwnedError):
        services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, other, SECTION)
    with pytest.raises(selectors.SectionNotOwnedError):
        services.build_period_deck_file(GRADE10_SLUG, LESSON, PERIOD, owner=other, section=SECTION)
    with pytest.raises(selectors.SectionNotOwnedError):
        selectors.teacher_sheet(GRADE10_SLUG, LESSON, PERIOD, other, SECTION)
    assert not WarmupDecision.objects.exists()


def test_snapshot_rebuilds_the_same_items(teacher, roster):
    suggestion = suggest(teacher, roster)
    decide(teacher, True)
    prep = prep_of(teacher, LESSON, PERIOD)
    pins = selectors.warmup_pins(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)
    assert pins == pin(suggestion)
    warmup = effective_warmup(prep, pins)
    assert warmup == suggestion.warmup
    assert [warmup[p.position].fingerprint for p in pins] == [p.fingerprint for p in pins]
    assert effective_warmup(prep, ()) is period_items(prep).warmup
    assert effective_items(prep, ()) is period_items(prep)
    assert (
        effective_items(prep, pins).warmup == warmup and period_items(prep).warmup != warmup
    )  # المحفوظ لا يُمسّ


def test_removed_variant_falls_back_to_default(teacher, roster, published):
    suggestion = suggest(teacher, roster)
    prep = prep_of(teacher, LESSON, PERIOD)
    gone = tuple(replace(p, variant="no_such_variant") for p in pin(suggestion))
    assert effective_warmup(prep, gone) == period_items(prep).warmup
    WarmupDecision.objects.create(
        owner=teacher,
        section=SECTION,
        lesson=Lesson.objects.get(course__slug=GRADE10_SLUG, code=LESSON),
        k=PERIOD,
        status=WarmupDecision.Status.APPROVED,
        targets=[asdict(p) for p in gone],
        decided_at=timezone.now(),
    )
    default = selectors.teacher_sheet(GRADE10_SLUG, LESSON, PERIOD, teacher).sheet
    assert (
        selectors.teacher_sheet(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION).sheet.warmup == default.warmup
    )
    key = services.build_period_deck_file(GRADE10_SLUG, LESSON, PERIOD, owner=teacher, section=SECTION)
    assert services.deck_state(key) == ("ready", "") and key != shared_key(teacher)


def test_stale_digest_cannot_approve_a_changed_suggestion(teacher, roster, published):
    suggestion = suggest(teacher, roster)
    shown = selectors.warmup_state(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)
    assert shown["digest"] == pins_digest(pin(suggestion)) and len(shown["digest"]) == 8
    more = [
        SectionStudent.objects.create(
            owner=teacher, section=SECTION, enrollment_no=f"30{i}", first_name="سالم", last_name="المري"
        )
        for i in range(5)
    ]
    enter(teacher, more, LESSON, 2, ["sign"] * 5)  # بعد العرض: مثال الحصة 2 ضعيف أيضًا فتغيّر الاقتراح
    now = selectors.warmup_state(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)
    assert now["targets"] and now["targets"] != shown["targets"] and now["digest"] != shown["digest"]

    with pytest.raises(services.WarmupChangedError):
        services.decide_warmup(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION, True, digest=shown["digest"])
    assert (
        not WarmupDecision.objects.exists() and not AuditLog.objects.filter(action="warmup.decide").exists()
    )

    row = services.decide_warmup(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION, True, digest=now["digest"])
    assert len(row.targets) == len(now["targets"])
    again = services.decide_warmup(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION, True, digest=now["digest"])
    assert again.pk == row.pk  # التكرار بالبصمة نفسها لا يغيّر شيئًا
    with pytest.raises(services.WarmupChangedError):  # المعتمد غير ما عُرض قديمًا
        services.decide_warmup(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION, True, digest=shown["digest"])
    approved = selectors.warmup_state(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)
    assert approved["digest"] == now["digest"]
    key = services.prepare_deck(GRADE10_SLUG, LESSON, PERIOD, teacher, SECTION)
    assert key.endswith(f"-w{now['digest']}.pptx")  # أساس البصمة نفسه في لاحقة مفتاح العرض


def test_approval_without_digest_keeps_todays_behaviour(teacher, roster):
    suggest(teacher, roster)
    shown = selectors.warmup_state(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION)["digest"]
    enter(
        teacher,
        [
            SectionStudent.objects.create(
                owner=teacher, section=SECTION, enrollment_no=f"40{i}", first_name="سالم", last_name="المري"
            )
            for i in range(5)
        ],
        LESSON,
        2,
        ["sign"] * 5,
    )
    row = decide(teacher, True)  # بلا بصمة: يعتمد الاقتراح الحالي كما كان
    assert row.targets and pins_digest(selectors.decision_pins(row)) != shown
    with pytest.raises(services.WarmupDecidedError):  # البصمة لا تخص الرفض: عكس القرار يبقى مرفوضًا
        services.decide_warmup(teacher, GRADE10_SLUG, LESSON, PERIOD, SECTION, False, digest="00000000")


def test_purge_removes_warmup_decisions(teacher, roster, monkeypatch, capsys):
    suggest(teacher, roster)
    decide(teacher, True)
    SectionStudent.objects.create(
        owner=teacher, section=OTHER_SECTION, enrollment_no="2001", first_name="خالد", last_name="المهندي"
    )
    decide(teacher, False, section=OTHER_SECTION)
    assert services.purge_ended_results(date(2026, 12, 5), write=False).decisions == 0  # السنة لم تنتهِ

    after = date(2100, 1, 1)
    preview = services.purge_ended_results(after, write=False)
    assert (preview.decisions, preview.results) == (2, 10) and WarmupDecision.objects.count() == 2
    monkeypatch.setattr(services.timezone, "localdate", lambda: after)
    call_command("purge_student_results", "--dry-run")
    assert "2 قرار تهيئة" in capsys.readouterr().out and WarmupDecision.objects.count() == 2
    call_command("purge_student_results")
    assert not WarmupDecision.objects.exists() and not ItemResult.objects.exists()
    assert AuditLog.objects.get(action="results.purge").payload["decisions"] == 2
    again = services.purge_ended_results(after)
    assert (again.students, again.results, again.decisions) == (0, 0, 0)
    assert AuditLog.objects.filter(action="results.purge").count() == 1


# ───── الواجهة ─────


def warmup_url(k: int = PERIOD) -> str:
    return f"{PREPS}/{GRADE10_SLUG}/{LESSON}/{k}/warmup"


def test_warmup_api_requires_a_session(client):
    assert client.get(f"{warmup_url()}?section={SECTION}").status_code == 401
    body = {"section": SECTION, "approve": True}
    assert client.post(warmup_url(), body, content_type="application/json").status_code == 401


def test_warmup_api_requires_the_teacher_permission(outsider_client):
    assert outsider_client.get(f"{warmup_url()}?section={SECTION}").status_code == 403
    body = {"section": SECTION, "approve": True}
    assert outsider_client.post(warmup_url(), body, content_type="application/json").status_code == 403


def test_warmup_api_read_and_decide(teacher_client, teacher, roster):
    suggestion = suggest(teacher, roster)
    response = teacher_client.get(f"{warmup_url()}?section={SECTION}")
    assert response.status_code == 200 and response["Cache-Control"] == "private, no-store"
    data = response.json()
    assert (data["decision"], data["suggested"], data["reason"]) == (None, True, None)
    target = suggestion.targets[0]
    shown = data["targets"][0]
    assert (shown["example"], shown["kind"], shown["correct"], shown["total"]) == (
        target.example,
        target.kind,
        target.correct,
        target.total,
    )
    assert shown["stem"] == item_stem(suggestion.warmup[target.position]) and len(shown["options"]) == 4
    read = AuditLog.objects.get(action="warmup.read")
    assert read.payload == {"decision": None, "suggested": True, "targets": 1}

    body = {"section": SECTION, "approve": True}
    decided = teacher_client.post(warmup_url(), body, content_type="application/json")
    assert decided.status_code == 200 and decided.json()["decision"] == "approved"
    assert decided.json()["targets"] == data["targets"]  # المعتمد هو ما عُرض
    again = teacher_client.post(warmup_url(), body, content_type="application/json")
    assert again.status_code == 200 and again.json()["decided_at"] == decided.json()["decided_at"]
    conflict = teacher_client.post(warmup_url(), {**body, "approve": False}, content_type="application/json")
    assert conflict.status_code == 409
    log = AuditLog.objects.get(action="warmup.decide")
    assert log.payload == {"status": "approved", "targets": 1}
    text = str([row.payload for row in AuditLog.objects.all()])
    assert not any(no in text for no in STUDENTS) and "سالم" not in text and "المري" not in text


def test_warmup_api_refuses_foreign_section_and_unknown_period(teacher_client, roster, published):
    foreign = f"section={OTHER_SECTION}"
    assert teacher_client.get(f"{warmup_url()}?{foreign}").status_code == 403
    body = {"section": OTHER_SECTION, "approve": False}
    assert teacher_client.post(warmup_url(), body, content_type="application/json").status_code == 403
    deck = f"course={GRADE10_SLUG}&lesson={LESSON}&k={PERIOD}&{foreign}"
    assert teacher_client.get(f"{DECKS}/status?{deck}").status_code == 403
    assert teacher_client.get(f"{DECKS}/download?{deck}").status_code == 403
    word = f"{PREPS}/{GRADE10_SLUG}/{LESSON}/{PERIOD}/word?{foreign}"
    assert teacher_client.get(word).status_code == 403
    denied = set(AuditLog.objects.filter(action__endswith=".denied").values_list("action", flat=True))
    assert denied == {"warmup.denied", "decks.denied", "preps.word.denied"}
    assert teacher_client.get(f"{warmup_url(99)}?section={SECTION}").status_code == 404
    assert (
        teacher_client.post(
            warmup_url(99), {"section": SECTION, "approve": False}, content_type="application/json"
        ).status_code
        == 404
    )
    assert not WarmupDecision.objects.exists()


def test_warmup_api_refuses_a_stale_digest(teacher_client, teacher, roster):
    suggest(teacher, roster)
    digest = teacher_client.get(f"{warmup_url()}?section={SECTION}").json()["digest"]
    stale = {"section": SECTION, "approve": True, "digest": "00000000"}
    refused = teacher_client.post(warmup_url(), stale, content_type="application/json")
    assert refused.status_code == 409 and "أعد تحميل" in refused.json()["detail"]
    assert not WarmupDecision.objects.exists()
    fresh = {**stale, "digest": digest}
    decided = teacher_client.post(warmup_url(), fresh, content_type="application/json")
    assert decided.status_code == 200 and decided.json()["digest"] == digest
