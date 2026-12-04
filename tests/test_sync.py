"""مزامنة الدفتر: الحدث من حالة الطلب على GitHub، والمغلق بلا دمج لا يُكتب، والعطل لا يوقف المشغّل."""

import pytest

from automation import sync

ledger = sync.ledger  # الوحدة التي تقرؤها المزامنة نفسها

CARD = "20260101-abcdef"


def pr(number, state, branch=f"card/{CARD}", merged_at=None):
    return {
        "number": number,
        "state": state,
        "url": f"https://example.invalid/pull/{number}",
        "headRefName": branch,
        "mergedAt": merged_at,
    }


@pytest.fixture(autouse=True)
def book(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "LEDGER", tmp_path / "ledger")


def card_in(state: str, card: str = CARD) -> str:
    ledger.append(card, "created", title="عنوان", body="وصف")
    ledger.append(card, state)
    return card


def test_merged_pr_writes_merged_with_its_number():
    card_in("pr_opened")
    assert sync.apply(sync.plan([pr(7, "MERGED", merged_at="2026-11-18T10:00:00Z")])) == [
        f"{CARD} → merged (#7)"
    ]
    last = ledger.state(CARD)
    assert (last["event"], last["pr"], last["note"]) == ("merged", 7, "sync")


def test_open_pr_is_recorded_only_for_a_card_that_never_recorded_it():
    assert sync.decide("prepush_ok", [pr(3, "OPEN")])[0] == "pr_opened"
    assert sync.decide("pr_opened", [pr(3, "OPEN")])[0] is None
    assert sync.decide("approved", [pr(3, "OPEN")])[0] is None


def test_closed_unmerged_pr_writes_nothing_but_is_shown():
    event, shown = sync.decide("pr_opened", [pr(4, "CLOSED")])
    assert event is None and shown["number"] == 4


def test_a_reopened_branch_follows_its_merged_pr():
    event, shown = sync.decide(
        "pr_opened", [pr(4, "CLOSED"), pr(5, "MERGED", merged_at="2026-11-18T10:00:00Z")]
    )
    assert (event, shown["number"]) == ("merged", 5)


def test_card_without_a_pr_and_finished_cards_are_left_alone():
    card_in("prepush_ok")
    card_in("merged", "20260102-bbbbbb")
    rows = sync.plan([pr(9, "MERGED", branch="card/20260102-bbbbbb"), pr(8, "MERGED", branch="other")])
    assert rows == [(CARD, None, None)]
    assert sync.apply(rows) == [] and ledger.state(CARD)["event"] == "prepush_ok"


def test_sync_is_idempotent():
    card_in("pr_opened")
    prs = [pr(7, "MERGED", merged_at="2026-11-18T10:00:00Z")]
    sync.apply(sync.plan(prs))
    assert sync.apply(sync.plan(prs)) == []
    assert [e["event"] for e in ledger.events(CARD)] == ["created", "pr_opened", "merged"]


def test_quiet_never_calls_gh_without_pending_cards(monkeypatch):
    card_in("deployed")
    monkeypatch.setattr(sync, "fetch_prs", lambda _: pytest.fail("gh استُدعي بلا بطاقة معلّقة"))
    assert sync.quiet() == ""


def test_quiet_reports_a_failure_instead_of_raising(monkeypatch):
    card_in("pr_opened")

    def broken(_):
        raise RuntimeError("gh فشل")

    monkeypatch.setattr(sync, "fetch_prs", broken)
    assert sync.quiet() == "تعذّرت (RuntimeError)"
    assert ledger.state(CARD)["event"] == "pr_opened"


def test_finished_worktrees_lists_only_done_cards():
    card_in("merged")
    card_in("pr_opened", "20260102-bbbbbb")
    porcelain = (
        "worktree D:/p\nHEAD aaa\nbranch refs/heads/main\n\n"
        f"worktree D:/p/.worktrees/{CARD}\nHEAD bbb\nbranch refs/heads/card/{CARD}\n\n"
        "worktree D:/p/.worktrees/20260102-bbbbbb\nHEAD ccc\nbranch refs/heads/card/20260102-bbbbbb\n\n"
        "worktree D:/p/.worktrees/x\nHEAD ddd\ndetached\n"
    )
    assert sync.finished_worktrees(porcelain) == [(f"D:/p/.worktrees/{CARD}", f"card/{CARD}", "merged")]


@pytest.mark.parametrize(
    ("states", "event"),
    [({"success", "in_progress"}, "deployed"), ({"failure"}, "blocked"), (set(), "merged")],
)
def test_a_merged_card_follows_its_deployment(book, monkeypatch, states, event):
    card_in("merged")
    toasts = []
    monkeypatch.setattr(sync, "deploy_states", lambda sha, repo: states)
    monkeypatch.setattr(sync, "later_deploy", lambda sha, repo: None)
    monkeypatch.setattr(sync.notify, "send", lambda *args: toasts.append(args))
    prs = [pr(7, "MERGED") | {"mergeCommit": {"oid": "a" * 40}}]
    sync.apply_deploys(sync.awaiting_deploy(), prs, None)
    assert ledger.state(CARD)["event"] == event
    assert len(toasts) == (event == "blocked")


def test_old_merges_are_not_asked_about(book):
    card_in("merged")
    later = sync.datetime.now(sync.UTC) + sync.DEPLOY_WINDOW * 2
    assert sync.awaiting_deploy() == [CARD] and sync.awaiting_deploy(later) == []


def test_quiet_asks_about_a_fresh_merge_and_records_its_deployment(book, monkeypatch):
    card_in("merged")
    monkeypatch.setattr(sync, "fetch_prs", lambda _: [pr(7, "MERGED") | {"mergeCommit": {"oid": "a" * 40}}])
    monkeypatch.setattr(sync, "deploy_states", lambda sha, repo: {"success"})
    assert sync.quiet() == f"{CARD} → deployed (#7)"


def test_quiet_leaves_an_old_merge_without_calling_gh(book, monkeypatch):
    card_in("merged")
    monkeypatch.setattr(sync, "DEPLOY_WINDOW", sync.timedelta(0) - sync.timedelta(seconds=1))
    monkeypatch.setattr(sync, "fetch_prs", lambda _: pytest.fail("gh استُدعي لدمج قديم"))
    assert sync.quiet() == ""


def test_a_failing_gh_is_not_read_as_no_deployment(monkeypatch):
    failed = sync.subprocess.CompletedProcess([], 1, stdout="", stderr="403")
    monkeypatch.setattr(sync, "run", lambda _: failed)
    with pytest.raises(RuntimeError):
        sync.deploy_states("a" * 40, None)


MERGE, LATER, NEWER, OLDER = "a" * 40, "b" * 40, "c" * 40, "d" * 40
MERGED_PR = [pr(7, "MERGED") | {"mergeCommit": {"oid": MERGE}}]


def follow(monkeypatch, states, later):
    """يشغّل apply_deploys بحالات نشر الدمج وبما يعيده later_deploy، ويعيد الإشعارات."""
    toasts = []
    monkeypatch.setattr(sync, "deploy_states", lambda sha, repo: states)
    monkeypatch.setattr(sync, "later_deploy", lambda sha, repo: later)
    monkeypatch.setattr(sync.notify, "send", lambda *args: toasts.append(args))
    sync.apply_deploys(sync.awaiting_deploy(), MERGED_PR, None)
    return toasts


@pytest.mark.parametrize("states", [{"failure"}, {"error"}, set(), {"in_progress"}])
def test_a_later_successful_deploy_that_contains_the_merge_records_deployed(book, monkeypatch, states):
    card_in("merged")
    assert follow(monkeypatch, states, ("success", LATER)) == []
    last = ledger.state(CARD)
    assert last["event"] == "deployed" and last["pr"] == 7 and LATER[:8] in last["note"]


def test_a_failure_waits_while_a_later_deploy_containing_it_is_unresolved(book, monkeypatch):
    card_in("merged")
    assert follow(monkeypatch, {"failure"}, ("pending", LATER)) == []
    assert ledger.state(CARD)["event"] == "merged"


def test_a_failure_with_no_later_deploy_containing_it_is_blocked(book, monkeypatch):
    card_in("merged")
    assert len(follow(monkeypatch, {"failure"}, None)) == 1
    assert ledger.state(CARD)["event"] == "blocked" and ledger.state(CARD)["stage"] == sync.DEPLOY_STAGE


def test_a_blocked_deploy_is_asked_again_and_resolved_by_a_later_success(book, monkeypatch):
    card_in("merged")
    follow(monkeypatch, {"failure"}, None)
    assert sync.awaiting_deploy() == [CARD]
    assert follow(monkeypatch, {"failure"}, ("success", LATER)) == []
    assert ledger.state(CARD)["event"] == "deployed"


def test_a_blocked_deploy_is_not_blocked_or_notified_twice(book, monkeypatch):
    card_in("merged")
    follow(monkeypatch, {"failure"}, None)
    assert follow(monkeypatch, {"failure"}, None) == []
    assert [e["event"] for e in ledger.events(CARD)].count("blocked") == 1


def test_only_deploy_blocks_within_the_window_are_asked_again(book):
    card_in("merged")
    ledger.append(CARD, "blocked", reason="فشل النشر على Railway", stage=sync.DEPLOY_STAGE)
    other = card_in("merged", "20260101-fedcba")
    ledger.append(other, "blocked", reason="فشل الفحص", stage=3)
    later = sync.datetime.now(sync.UTC) + sync.DEPLOY_WINDOW * 2
    assert sync.awaiting_deploy() == [CARD] and sync.awaiting_deploy(later) == []


def fake_gh(monkeypatch, deployments, statuses, compares):
    """gh api مختلق: النشرات من الأحدث (المعرّف والإيداع)، وحالات كل نشر، وحالة compare لكل إيداع منشور."""
    calls = []

    def answer(path, jq):
        calls.append(path)
        if path.endswith("/deployments"):
            return "".join(f"{i} {sha}\n" for i, sha in deployments)
        if "/statuses" in path:
            return "\n".join(statuses[path.split("/")[-2]])
        base, deployed = path.split("/compare/")[1].split("...")
        assert base == MERGE
        return compares[deployed] + "\n"

    monkeypatch.setattr(sync, "gh_api", answer)
    return calls


@pytest.mark.parametrize(
    ("status", "found"), [("ahead", ("success", LATER)), ("identical", ("success", LATER)), ("behind", None)]
)
def test_later_deploy_compares_the_newest_successful_deploy(monkeypatch, status, found):
    calls = fake_gh(
        monkeypatch, [("2", NEWER), ("1", LATER)], {"2": ["failure"], "1": ["success"]}, {LATER: status}
    )
    assert sync.later_deploy(MERGE, "o/r") == found
    assert sum("/compare/" in c for c in calls) == 1


@pytest.mark.parametrize(("status", "found"), [("ahead", ("pending", NEWER)), ("behind", None)])
def test_later_deploy_reports_an_unresolved_newer_deploy_that_contains_the_merge(monkeypatch, status, found):
    statuses = {"3": ["in_progress"], "2": ["success"]}
    fake_gh(monkeypatch, [("3", NEWER), ("2", OLDER)], statuses, {OLDER: "behind", NEWER: status})
    assert sync.later_deploy(MERGE, "o/r") == found


def test_later_deploy_skips_the_merge_own_deploy_and_is_none_without_others(monkeypatch):
    calls = fake_gh(monkeypatch, [("1", MERGE)], {}, {})
    assert sync.later_deploy(MERGE, "o/r") is None
    assert calls == ["repos/o/r/deployments"]
