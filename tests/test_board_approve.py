"""زر الاعتماد: لا كتابة بلا عبارة صحيحة ورأس مطابق وفحوص ناجحة وأصل محلي ورمز اللوحة."""

import subprocess
import threading
import urllib.error
import urllib.request
from urllib.parse import urlencode

import pytest

from automation import ledger
from scripts import board, board_approve

HEAD = "a1b2c3d4" * 5
PHRASE = "عبارة-سرية-1"
ApprovalError = board_approve.ApprovalRefusedError


def pr(**extra):
    checks = [
        {"name": "pytest", "conclusion": "SUCCESS"},
        {"name": "approval-head", "conclusion": "FAILURE"},
    ]
    data = {
        "title": "طلب <b>",
        "url": "https://github.com/o/r/pull/7",
        "state": "OPEN",
        "body": "وصف",
        "files": [{"path": "apps/x.py"}],
        "statusCheckRollup": checks,
        "headRefOid": HEAD,
        "headRefName": "card/c1",
    }
    return data | extra


@pytest.fixture
def world(tmp_path, monkeypatch):
    """GitHub مزيّف: يسجّل ما كُتب في وصف الطلب ويعيد الطلب المعدّ."""
    state = {"pr": pr(), "written": [], "store": tmp_path / "approve.json"}
    monkeypatch.setattr(ledger, "LEDGER", tmp_path / "ledger")
    monkeypatch.setattr(board_approve, "fetch", lambda number: state["pr"])
    monkeypatch.setattr(board_approve, "_gate", lambda number: (True, "[مسموح]"))

    def run(cmd, text=None):
        state["written"].append((cmd, text))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(board_approve, "run", run)
    board_approve.save_phrase(PHRASE, state["store"])
    return state


def test_approval_writes_the_line_for_the_reviewed_head_and_records_it(world):
    ledger.append("c1", "created", title="t")
    assert board_approve.approve(7, HEAD, PHRASE, world["store"]) == (True, "[مسموح]")
    [(cmd, body)] = world["written"]
    assert cmd[:4] == ["gh", "pr", "edit", "7"]
    assert body.startswith("وصف") and body.rstrip().endswith(f"الرأس {HEAD[:8]}")
    assert ledger.state("c1")["event"] == "approved"


@pytest.mark.parametrize(
    ("head", "phrase", "change"),
    [
        (HEAD, "خطأ-خطأ-خطأ", {}),
        ("0" * 40, PHRASE, {}),
        (HEAD, PHRASE, {"state": "MERGED"}),
        (HEAD, PHRASE, {"statusCheckRollup": [{"name": "pytest", "conclusion": "FAILURE"}]}),
        (HEAD, PHRASE, {"statusCheckRollup": [{"name": "pytest", "status": "IN_PROGRESS"}]}),
        (HEAD, PHRASE, {"statusCheckRollup": []}),
    ],
)
def test_refusals_write_nothing(world, head, phrase, change):
    world["pr"] = pr(**change)
    with pytest.raises(ApprovalError):
        board_approve.approve(7, head, phrase, world["store"])
    assert world["written"] == []


def test_phrase_is_hashed_and_locks_after_repeated_failures(world):
    store = world["store"]
    assert PHRASE not in store.read_text(encoding="utf-8")
    for _ in range(board_approve.MAX_FAILURES):
        with pytest.raises(ApprovalError):
            board_approve.verify_phrase("خطأ-خطأ-خطأ", store)
    with pytest.raises(ApprovalError, match="مقفل"):
        board_approve.verify_phrase(PHRASE, store)


def test_missing_or_short_phrase_is_refused(tmp_path):
    with pytest.raises(ApprovalError):
        board_approve.verify_phrase(PHRASE, tmp_path / "none.json")
    with pytest.raises(ApprovalError):
        board_approve.save_phrase("قصيرة", tmp_path / "short.json")


def test_phrase_cannot_be_set_without_a_terminal(monkeypatch):
    monkeypatch.setattr(board_approve.sys.stdin, "isatty", lambda: False)
    assert board_approve.main(["set"]) == 2


def test_gate_is_retried_only_while_the_approval_check_is_the_sole_reason(monkeypatch):
    outputs = [
        (1, "[ممنوع]\n  - فحص فاشل: approval-head"),
        (0, "[مسموح]"),
        (1, "[ممنوع]\n  - مسارات محظورة\n  - فحص فاشل: approval-head"),
    ]
    calls = []

    def run(cmd, text=None):
        calls.append(cmd)
        code, out = outputs.pop(0)
        return subprocess.CompletedProcess(cmd, code, out, "")

    monkeypatch.setattr(board_approve, "run", run)
    monkeypatch.setattr(board_approve.time, "sleep", lambda s: None)
    assert board_approve._gate(7)[0] is True
    assert board_approve._gate(7)[0] is False
    assert len(calls) == 3 and calls[0][-1] == "--enable"


def test_confirm_page_escapes_and_offers_the_form_only_without_blockers(world):
    body = board.confirm_body(7, pr(files=[{"path": "scripts/board.py"}]), "tok")
    assert "<form" in body and "محظور على الدمج الآلي" in body and "<b>" not in body
    assert "<form" not in board.confirm_body(7, pr(state="CLOSED"), "tok")


@pytest.fixture
def server(monkeypatch):
    seen = []
    monkeypatch.setattr(board_approve, "approve", lambda *args: seen.append(args) or (True, "ok"))
    running = board.Board(0)
    thread = threading.Thread(target=running.serve_forever, daemon=True)
    thread.start()
    yield running, seen
    running.shutdown()
    running.server_close()


def post(running, origin, token):
    base = f"http://127.0.0.1:{running.server_address[1]}"
    data = urlencode({"token": token, "head": HEAD, "phrase": PHRASE}).encode()
    headers = {} if origin is None else {"Origin": base if origin == "self" else origin}
    request = urllib.request.Request(f"{base}/approve/7", data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def test_post_needs_a_local_origin_and_the_board_token(server):
    running, seen = server
    assert post(running, None, running.token) == 403
    assert post(running, "https://evil.example", running.token) == 403
    assert post(running, "self", "wrong") == 403
    assert seen == []
    assert post(running, "self", running.token) == 200
    assert seen == [(7, HEAD, PHRASE)]


def test_only_cards_awaiting_approval_get_the_button():
    row = {"id": "c1", "title": "t", "age": "1 د", "stage": None, "note": "", "url": pr()["url"]}
    assert "/approve/7" in board.render_card(row | {"group": "approval"})
    assert "/approve/7" not in board.render_card(row | {"group": "done"})


def test_the_board_cannot_change_itself_through_auto_merge():
    from merge_gate import forbidden_globs, path_forbidden

    for path in ("scripts/board.py", "scripts/board_approve.py"):
        assert path_forbidden(path, forbidden_globs())
