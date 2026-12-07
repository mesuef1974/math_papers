"""أيّ الأوراق يليها إطار التظليل (`answer_sheets.plan`): القرار الواحد الذي يرسم به باني Word ويحرس به `PdfIn`
الحمولة (مراجعة #341). الجدول هنا هو السياسة مكتوبة يدويًا، فيفشل إن غيّر الباني أو القرار ما يُطبع، والحارس لا يرفض
ورقة لا يرسم لها الملف إطارًا، ويرفض بـ 422 رقمًا أو خيارًا خارج حدود الشبكة."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from apps.papers.domain import answer_grid as g
from apps.papers.domain import answer_sheets
from apps.papers.tests.test_docx import bundle_payload, sample_payload


def _paper(kind: str, mcq: int = 2, essay: int = 1) -> dict:
    questions = [
        {"number": n, "kind": "mcq", "parts": [{"answer_index": n % 4}]} for n in range(1, mcq + 1)
    ] + [{"number": mcq + n, "kind": "essay", "parts": [{"answer_index": -1}]} for n in range(1, essay + 1)]
    return {"kind": kind, "questions": questions}


@pytest.mark.parametrize(
    ("options", "kinds", "papers", "keys"),
    [
        ({"bubble": False, "show_key": True}, ["exam"], set(), set()),
        ({"bubble": True}, ["exam", "exam"], {0, 1}, set()),
        ({"bubble": True, "show_key": True}, ["exam"], {0}, {0}),
        ({"bubble": True, "show_key": True}, ["worksheet"], {0}, {0}),
        ({"bubble": True, "show_key": True}, ["quiz"], {0}, {0}),
        ({"bubble": True, "show_key": True, "bundle": {"seed": 1}}, ["worksheet"] * 3, set(), set()),
        ({"bubble": True, "template": "school", "bundle": {"seed": 1}}, ["worksheet"] * 3, set(), set()),
        # قالب المدرسة: الاختبار وحده يليه إطاره، وملف الأسئلة بلا مفتاح ولو طُلب
        ({"bubble": True, "show_key": True, "template": "school"}, ["exam", "exam"], {0, 1}, set()),
        ({"bubble": True, "show_key": True, "template": "school"}, ["worksheet"], set(), set()),
        # الاختبار القصير لا يأخذ قالب المدرسة
        ({"bubble": True, "show_key": True, "template": "school"}, ["quiz"], {0}, {0}),
        ({"bubble": True, "key_only": True, "template": "school"}, ["exam", "exam"], set(), {0, 1}),
        ({"bubble": True, "key_only": True, "template": "school"}, ["worksheet"], set(), {0}),
    ],
)
def test_plan_policy(options, kinds, papers, keys):
    payload = {"papers": [_paper(kind) for kind in kinds], **options}
    assert answer_sheets.plan(payload) == answer_sheets.SheetPlan(frozenset(papers), frozenset(keys))


def test_plan_skips_papers_without_objective_questions_and_keys_of_copies():
    payload = {"papers": [_paper("exam"), _paper("exam", mcq=0)], "bubble": True, "show_key": True}
    assert answer_sheets.plan(payload) == answer_sheets.SheetPlan(frozenset({0}), frozenset({0}))
    copies = {"papers": [_paper("exam")] * 3, "keys": [_paper("exam", mcq=0), _paper("exam")], "bubble": True}
    assert answer_sheets.plan(copies) == answer_sheets.SheetPlan(frozenset({0, 1, 2}), frozenset({1}))


def _record(monkeypatch) -> list[tuple[int, bool]]:
    from apps.papers.word import builder

    calls: list[tuple[int, bool]] = []
    monkeypatch.setattr(
        builder,
        "answer_sheet",
        lambda doc, paper, header, *, answers, code="": calls.append((paper["seed"], answers)),
    )
    return calls


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("kind", "options", "expected"),
    [
        ("exam", {"bubble": True, "show_key": True}, [False, True]),
        ("exam", {"bubble": True, "show_key": True, "template": "school"}, [False]),
        ("exam", {"bubble": True, "key_only": True, "template": "school"}, [True]),
        ("worksheet", {"bubble": True, "show_key": True}, [False, True]),
        ("worksheet", {"bubble": True, "template": "school"}, []),
        ("worksheet", {"bubble": True, "key_only": True, "template": "school"}, [True]),
        ("exam", {"bubble": False, "show_key": True}, []),
    ],
)
def test_word_draws_exactly_the_plan(client, monkeypatch, kind, options, expected):
    from apps.papers.word.builder import build_docx

    # ورقة العمل المولَّدة بلا موضوعي، فهي هنا أسئلة الاختبار نفسها بنوع ورقة العمل (حمولة يرسلها عميل)
    payload = sample_payload(client, **options)
    payload["papers"] = [{**payload["papers"][0], "kind": kind}]
    assert answer_sheets.has_mcq(payload["papers"][0])
    calls = _record(monkeypatch)
    build_docx(payload)
    assert [answers for _, answers in calls] == expected


@pytest.mark.django_db
@pytest.mark.parametrize("template", ["awraq", "school"])
def test_bundle_has_no_answer_sheet_in_word(client, monkeypatch, template):
    from apps.papers.word.builder import build_docx

    payload = bundle_payload(client, bubble=True, show_key=True, template=template)
    calls = _record(monkeypatch)
    build_docx(payload)
    assert calls == []


@pytest.mark.django_db
def test_guard_follows_the_plan(client):
    """ورقة بأكثر من السعة تمرّ حيث لا يرسم الملف لها إطارًا (الحزمة وورقة العمل بقالب المدرسة) وتُرفض حيث يرسمه."""
    from apps.papers.api import PdfIn

    payload = sample_payload(client, "worksheet", bubble=True)
    fits = payload["papers"][0]
    mcq = {"number": 1, "kind": "mcq", "marks": 1, "parts": [next(p for p in _parts(fits))]}
    over = {**fits, "questions": [{**mcq, "number": n} for n in range(1, g.CAPACITY + 2)]}
    with pytest.raises(ValidationError, match="ورقة التظليل تسع"):
        PdfIn.model_validate({**payload, "papers": [over]})
    PdfIn.model_validate({**payload, "papers": [over], "template": "school"})
    bundle = bundle_payload(client, bubble=True)
    PdfIn.model_validate({**bundle, "papers": [over, *bundle["papers"][1:]]})


def _parts(paper):
    for question in paper["questions"]:
        yield from question["parts"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"number": 0}, "رقم سؤال موضوعي خارج"),
        ({"number": g.MAX_NUMBER + 1}, "رقم سؤال موضوعي خارج"),
        ({"answer_index": len(g.OPTIONS)}, "رقم الخيار الصحيح خارج"),
        ({"answer_index": -2}, "رقم الخيار الصحيح خارج"),
    ],
)
def test_number_and_option_out_of_the_grid_are_422(client, change, message):
    """ما يرفضه الرسم يرفضه الحارس قبل البناء بالرسالة نفسها، فلا تُقبل 202 ثم تفشل مهمة Word."""
    payload = sample_payload(client, bubble=True)
    paper = payload["papers"][0]
    questions = []
    for question in paper["questions"]:
        if question["kind"] == "mcq" and not questions:
            part = {**question["parts"][0]}
            if "answer_index" in change:
                part["answer_index"] = change["answer_index"]
            question = {**question, "number": change.get("number", question["number"]), "parts": [part]}
            questions.append(question)
        else:
            questions.append(question)
    bad = {**payload, "papers": [{**paper, "questions": questions}]}
    for path in ("/api/v1/pdf", "/api/v1/docx"):
        res = client.post(path, json.dumps(bad), content_type="application/json")
        assert res.status_code == 422, (path, res.content)
        assert message in json.dumps(res.json(), ensure_ascii=False)
    with pytest.raises(ValueError, match=message):
        rows = answer_sheets.rows(bad["papers"][0])
        g.render([n for n, _ in rows], [a for _, a in rows], dpi=50)
