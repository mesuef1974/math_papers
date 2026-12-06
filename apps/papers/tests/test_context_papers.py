"""ظهور قوالب السياق في الأوراق (M8.3، قرار المالك 2026-12-06): ورقة العمل وحدها بخيار المعلم.

لا تدخل ورقةً مسألةٌ بسياق إلا من قالب معتمد يطابق بصمته، ونصها وخطوة نمذجتها بعد حجب الأعداد من نصوص مشاهده التي
اعتمدها المالك، وجوابها يجتاز الفحص العددي المستقل لقالبها، ومستواها واسم صيغتها (ومنه صف نتيجتها) كالصيغة المجرّدة.
وحين يختار المعلم السياق تلبسه كل مسألة لصيغتها قالب معتمد، وبلا اختياره الورقة كما كانت.
"""

import json
import random

import pytest

from apps.curriculum.courses import GRADE10_SLUG
from apps.papers import services
from apps.papers.domain import context_approvals
from apps.papers.domain.context_approvals import Approval
from apps.papers.domain.contexts import (
    CONTEXTS,
    InContext,
    approved_context,
    contextualize,
    masked,
    scene_texts,
    specimen,
    verified,
)
from apps.papers.domain.generators import Problem, generate, lesson_levels
from apps.papers.tests.test_contexts import CONTEXT_CHECKS, kept
from apps.papers.tests.test_error_spotting_paper import PROFILE, document_text, plain_pieces
from apps.papers.word.builder import build_docx

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

SEEDS = range(3)
COUNT = 12
LESSONS = sorted({context.lesson for context in CONTEXTS.values() if context.course == GRADE10_SLUG})


@pytest.fixture(autouse=True)
def fresh_verification():
    """`verified` محفوظ لكل عملية؛ الاختبار الذي يغيّر سجل الاعتماد يبدأ وينتهي بحساب جديد."""
    verified.cache_clear()
    yield
    verified.cache_clear()


def parts(paper):
    return [part for question in paper["questions"] for part in question["parts"]]


def approved_texts(context) -> set[tuple[str, str]]:
    """ما اعتمده المالك من نص كل مشهد بالمقالي وخطوة نمذجته، بلا أعداد (من `wording` نفسها)."""
    return {scene_texts(specimen(context, scene, "essay"), "essay") for scene in range(len(context.scenes))}


ALL_TEXTS = {name: approved_texts(context) for name, context in CONTEXTS.items()}


def worksheets(lesson, **extra):
    for seed in SEEDS:
        for form in ("A", "B"):
            yield services.build_worksheet(lesson, COUNT, seed, form=form, course=GRADE10_SLUG, **extra)


def read_back(part) -> Problem:
    """المسألة كما طُبعت في الورقة: الفحص المستقل يقرأ أعدادها من نصها ويحسب جوابها."""
    return Problem(part["lesson"], part["stem"], part["answer"], (), tuple(part["steps"]), part["level"])


def assert_only_approved(paper) -> set[str]:
    seen = set()
    for part in parts(paper):
        context = approved_context(GRADE10_SLUG, part["lesson"], part["variant"])
        texts = (masked(part["stem"]), masked(part["steps"][0]))
        name = part.get("context", "")
        if not name:
            assert context is None, (part["variant"], "لصيغته قالب معتمد ولم يلبسه")
            assert not any(texts in found for found in ALL_TEXTS.values()), part["stem"]
            continue
        assert context is not None and context.name == name, (name, part["variant"])
        assert texts in ALL_TEXTS[name], (name, texts)
        CONTEXT_CHECKS[name](read_back(part))
        seen.add(name)
    return seen


def test_only_approved_contexts_reach_papers():
    seen: set[str] = set()
    for lesson in LESSONS:
        for paper in worksheets(lesson, contexts=True):
            seen |= assert_only_approved(paper)
    approved = {name for name in CONTEXTS if verified(name)}
    assert len(approved) >= 30 and seen == approved, sorted(approved - seen)


def test_a_context_whose_wording_changed_after_approval_stays_out(monkeypatch):
    """القالب الذي لا تطابق بصمته الحالية سجل اعتماده مسودة: صيغته تبقى مجرّدة في الورقة."""
    name = "enlarged_logo_side"
    lesson = CONTEXTS[name].lesson
    assert any(
        part.get("context") == name for paper in worksheets(lesson, contexts=True) for part in parts(paper)
    )
    stale = {**context_approvals.APPROVALS, name: Approval("0" * 16, "بصمة قديمة")}
    monkeypatch.setattr(context_approvals, "APPROVALS", stale)
    verified.cache_clear()
    for paper in worksheets(lesson, contexts=True):
        assert_only_approved(paper)
        variant = CONTEXTS[name].variant
        assert all(not part.get("context") for part in parts(paper) if part["variant"] == variant)


@pytest.mark.parametrize("name", sorted(CONTEXTS))
def test_context_keeps_answer_level_and_variant_of_the_abstract_problem(name):
    context = CONTEXTS[name]
    for seed in range(5):
        rng = random.Random(seed)
        problem = generate(context.lesson, rng, "essay", variant_name=context.variant, course=context.course)
        taken = contextualize(
            problem, random.Random(f"contexts-{seed}"), "essay", {problem.key}, GRADE10_SLUG
        )
        assert isinstance(taken, InContext) and taken.context == name
        assert kept(taken.shown) == kept(taken.base) and taken.shown.steps[1:] == taken.base.steps
        assert taken.shown.variant == problem.variant and taken.shown.level == problem.level
        assert taken.base.key != problem.key or taken.base is problem


def test_without_the_choice_the_worksheet_is_unchanged():
    for lesson in LESSONS:
        for seed in SEEDS:
            plain = services.build_worksheet(lesson, COUNT, seed, course=GRADE10_SLUG)
            assert services.build_worksheet(lesson, COUNT, seed, course=GRADE10_SLUG, contexts=False) == plain
            assert not any("context" in part for part in parts(plain))


def test_contexts_are_deterministic_and_form_b_keeps_them_without_repeating_a_problem():
    for lesson in LESSONS:
        for seed in range(8):
            a = services.build_worksheet(lesson, COUNT, seed, course=GRADE10_SLUG, contexts=True)
            b = services.build_worksheet(lesson, COUNT, seed, form="B", course=GRADE10_SLUG, contexts=True)
            assert [p.get("context") for p in parts(b)] == [p.get("context") for p in parts(a)], (
                lesson,
                seed,
            )
            fingerprints = [p["fingerprint"] for p in parts(a) + parts(b)]
            assert len(set(fingerprints)) == len(fingerprints), (lesson, seed)
            assert_only_approved(b)
    assert services.build_worksheet(
        "3.4", COUNT, 4, course=GRADE10_SLUG, contexts=True
    ) == services.build_worksheet("3.4", COUNT, 4, course=GRADE10_SLUG, contexts=True)


def test_replacement_never_returns_a_problem_already_in_the_worksheet():
    for lesson in LESSONS:
        paper = services.build_worksheet(lesson, COUNT, 2, course=GRADE10_SLUG, contexts=True)
        exclude = {p["fingerprint"] for p in parts(paper)}
        for part in (p for p in parts(paper) if p.get("context")):
            slot = services.PartSlot("", lesson, "", part["slot"]["kind"], 0, part["slot"]["level"])
            for seed in range(5):
                new = services.replacement_part(lesson, slot, exclude, seed, GRADE10_SLUG, contexts=True)
                assert new["fingerprint"] not in exclude, (lesson, part["context"], seed)


@pytest.mark.parametrize(("level", "purpose"), [("K", ""), ("A", ""), ("R", ""), (None, "remedial")])
def test_every_eligible_problem_wears_its_context_at_any_level(level, purpose):
    for lesson in LESSONS:
        levels = lesson_levels(lesson, course=GRADE10_SLUG)
        if (level or "K") not in levels:
            continue
        paper = services.build_worksheet(
            lesson, COUNT, 1, level, purpose=purpose, course=GRADE10_SLUG, contexts=True
        )
        assert_only_approved(paper)


def test_other_papers_never_carry_a_context():
    papers = [
        services.build_quiz([lesson], 3, form, GRADE10_SLUG) for lesson in ("1.3", "3.5") for form in "AB"
    ]
    papers += [services.build_worksheet("3.5", 6, 3, purpose="remedial", course=GRADE10_SLUG)]
    for slug in [row.slug for row in services.ready_blueprints()]:
        papers += [services.build_exam(slug, 3, form) for form in services.FORMS]
    assert not any(part.get("context") for paper in papers for part in parts(paper))


# الواجهة البرمجية


QUERY = {"lesson": "3.5", "count": 6, "seed": 5, "course": GRADE10_SLUG}


def get_worksheet(client, **extra):
    response = client.get("/api/v1/papers/worksheet", {**QUERY, **extra})
    assert response.status_code == 200, response.content
    return response.json()


def post(client, path, body):
    return client.post(path, json.dumps(body), content_type="application/json")


def recipe(paper, **extra):
    return {
        "kind": paper["kind"],
        "lesson_code": "3.5",
        "seed": paper["seed"],
        "course": GRADE10_SLUG,
        **extra,
    }


def test_teacher_choice_reaches_the_worksheet_through_the_api(client):
    plain, dressed = get_worksheet(client), get_worksheet(client, contexts="true")
    assert all(part["context"] == "" for part in parts(plain))
    assert any(part["context"] for part in parts(dressed))
    assert all(part["marking"] == [] for part in parts(dressed))


def test_lessons_offer_the_choice_only_where_an_approved_context_exists(client):
    rows = client.get("/api/v1/lessons", {"course": GRADE10_SLUG}).json()
    offered = {row["code"] for row in rows if row["has_contexts"]}
    assert offered == set(LESSONS)
    other = client.get("/api/v1/lessons").json()
    assert not any(row["has_contexts"] for row in other)


def test_replacement_in_a_context_worksheet_wears_its_context(client):
    part = next(p for p in parts(get_worksheet(client, contexts="true")) if p["context"])
    body = {
        "lesson": part["lesson"],
        "slot": part["slot"],
        "exclude": [part["fingerprint"]],
        "seed": 11,
        "course": GRADE10_SLUG,
        "contexts": True,
    }
    found = set()
    for seed in range(12):
        response = post(client, "/api/v1/papers/replace-part", {**body, "seed": seed})
        assert response.status_code == 200, response.content
        new = response.json()
        assert new["fingerprint"] != part["fingerprint"]
        assert bool(new["context"]) == bool(approved_context(GRADE10_SLUG, new["lesson"], new["variant"]))
        found.add(new["context"])
    assert found - {""}


def test_saved_recipe_without_the_choice_keeps_its_identity(client):
    paper = get_worksheet(client)
    first = post(client, "/api/v1/saved", {"paper": paper, "recipe": recipe(paper)})
    again = post(client, "/api/v1/saved", {"paper": paper, "recipe": recipe(paper, contexts=False)})
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["id"] == first.json()["id"]
    dressed = get_worksheet(client, contexts="true")
    saved = post(client, "/api/v1/saved", {"paper": dressed, "recipe": recipe(dressed, contexts=True)})
    assert saved.status_code == 201 and saved.json()["id"] != first.json()["id"]
    opened = client.get(f"/api/v1/saved/{saved.json()['id']}").json()["paper"]
    assert [p["context"] for p in parts(opened)] == [p["context"] for p in parts(dressed)]


@pytest.mark.parametrize("kind", ["exam", "quiz"])
def test_client_cannot_put_a_context_into_a_test(client, kind):
    paper = {**get_worksheet(client, contexts="true"), "kind": kind}
    assert post(client, "/api/v1/saved", {"paper": paper, "recipe": recipe(paper)}).status_code == 422


@pytest.mark.parametrize("template", ["awraq", "school"])
def test_word_prints_the_context_question_and_its_modelling_step_in_the_key(client, template):
    paper = get_worksheet(client, contexts="true")
    part = next(p for p in parts(paper) if p["context"])
    payload = {"papers": [paper], "profile": PROFILE, "template": template}
    sheet = document_text(build_docx(payload))
    assert max(plain_pieces(part["stem"]), key=len) in sheet
    key_options = {"key_only": True} if template == "school" else {"show_key": True}
    key = document_text(build_docx({**payload, **key_options}))
    assert max(plain_pieces(part["steps"][0]), key=len) in key
