"""بوابة الدمج الآلي: تحكم بآخر تشغيل لكل فحص، وتستثني حالة نافذة النشر، وتمنع المسارات المحظورة،
وتدمج مباشرة حين لا ينتظر GitHub شيئًا، مربوطةً بالرأس الذي فحصته."""

import subprocess

import pytest

from scripts import merge_gate as mg
from scripts.approval import approval_line

HEAD = "1ef42574e2aa00000000000000000000000000aa"


def run(name, conclusion, started, workflow="بوابة الجودة", status="COMPLETED"):
    return {
        "name": name,
        "workflowName": workflow,
        "status": status,
        "conclusion": conclusion,
        "startedAt": started,
    }


APPROVAL_OLD = run("approval-head", "FAILURE", "2026-11-14T04:41:32Z", "سطر الاعتماد يطابق الرأس")
APPROVAL_NEW = run("approval-head", "SUCCESS", "2026-11-14T04:46:03Z", "سطر الاعتماد يطابق الرأس")
GREEN = [
    run("ruff + format + secrets", "SUCCESS", "2026-11-14T04:41:32Z"),
    run("نافذة النشر (في طابور الدمج فقط)", "SKIPPED", "2026-11-14T04:41:31Z"),
    run("بوابة الجودة", "SUCCESS", "2026-11-14T04:45:28Z"),
]


def test_superseded_failed_run_is_not_counted():
    # ترتيب GitHub كما ورد في الطلب 22: القديم الفاشل ثم الجديد الناجح، وبينهما فحوص أخرى.
    assert mg.check_reasons([APPROVAL_OLD, *GREEN, APPROVAL_NEW]) == []
    assert mg.check_reasons([APPROVAL_NEW, *GREEN, APPROVAL_OLD]) == []  # الحكم بالوقت لا بالترتيب


def test_latest_run_decides_when_it_fails_or_is_pending():
    newer_failure = {**APPROVAL_OLD, "startedAt": "2026-11-14T05:00:00Z"}
    assert mg.check_reasons([APPROVAL_NEW, *GREEN, newer_failure]) == ["فحص فاشل: approval-head"]
    rerun = run("بوابة الجودة", "", "2026-11-14T05:00:00Z", status="IN_PROGRESS")
    assert mg.check_reasons([APPROVAL_NEW, *GREEN, rerun]) == ["فحص لم يكتمل: بوابة الجودة"]
    assert mg.check_reasons([]) == ["لا فحوص CI مسجّلة على الطلب بعد"]


def test_same_job_name_in_two_workflows_is_two_checks():
    other = run("بوابة الجودة", "FAILURE", "2026-11-14T04:00:00Z", workflow="سير آخر")
    assert mg.check_reasons([*GREEN, other]) == ["فحص فاشل: بوابة الجودة"]


def test_deploy_window_status_does_not_block_enabling_auto_merge():
    window = {"context": mg.DEPLOY_WINDOW, "state": "FAILURE", "startedAt": "2026-11-15T04:00:00Z"}
    assert mg.check_reasons([APPROVAL_NEW, *GREEN, window]) == []
    other = {"context": "فحص خارجي", "state": "PENDING", "startedAt": "2026-11-15T04:00:00Z"}
    assert mg.check_reasons([APPROVAL_NEW, *GREEN, other]) == ["فحص لم يكتمل: فحص خارجي"]


def pr(body, files, checks, state="BLOCKED", head=HEAD):
    return {
        "headRefOid": head,
        "body": body,
        "files": [{"path": p} for p in files],
        "statusCheckRollup": checks,
        "mergeStateStatus": state,
    }


def test_evaluate_allows_an_approved_green_pr():
    body = "وصف\n\n" + approval_line("2026-11-14", HEAD)
    checks = [APPROVAL_OLD, *GREEN, APPROVAL_NEW]
    assert mg.evaluate(pr(body, ["apps/papers/word/ooxml.py"], checks)) == (True, [])


def test_evaluate_keeps_guard_files_and_unapproved_heads_manual():
    checks = [*GREEN, APPROVAL_NEW]
    stale = "وصف\n\n" + approval_line("2026-11-14", "0" * 40)
    ok, reasons = mg.evaluate(pr(stale, ["scripts/merge_gate.py"], checks))
    assert ok is False and len(reasons) == 2
    assert "رأس قديم" in reasons[0] and "scripts/merge_gate.py" in reasons[1]
    ok, reasons = mg.evaluate(pr("بلا اعتماد", [".github/workflows/deploy-window.yml"], checks))
    assert ok is False and "لا سطر اعتماد" in reasons[0] and ".github" in reasons[1]


APPROVED = "وصف\n\n" + approval_line("2026-12-01", HEAD)
AUTO = ["gh", "pr", "merge", "22", "--auto", "--squash", "--match-head-commit", HEAD, "--repo", "o/r"]
DIRECT = ["gh", "pr", "merge", "22", "--squash", "--match-head-commit", HEAD, "--repo", "o/r"]
CLEAN_REFUSAL = "GraphQL: Pull request Pull request is in clean status (enablePullRequestAutoMerge)"


@pytest.fixture
def github(monkeypatch):
    """GitHub مزيّف: `views` ما تعيده قراءات الطلب بالترتيب (الأخيرة تتكرر)، و`answers` رمز ورسالة كل أمر دمج."""
    world = {"views": [], "answers": {}, "merges": [], "loads": 0}

    def load(number, repo):
        world["loads"] += 1
        view = world["views"][min(world["loads"], len(world["views"])) - 1]
        if isinstance(view, Exception):
            raise view
        return view

    def gh_run(cmd):
        world["merges"].append(cmd)
        code, err = world["answers"].get("--auto" in cmd, (0, ""))
        return subprocess.CompletedProcess(cmd, code, "", err)

    def gate(*flags):
        monkeypatch.setattr(mg.sys, "argv", ["merge_gate.py", "22", "--repo", "o/r", *flags])
        return mg.main()

    monkeypatch.setattr(mg, "load", load)
    monkeypatch.setattr(mg, "gh_run", gh_run)
    world["gate"] = gate
    return world


def green(state="BLOCKED", head=HEAD, body=APPROVED):
    return pr(body, ["apps/papers/services.py"], [*GREEN, APPROVAL_NEW], state, head)


def test_waiting_pr_gets_auto_merge_bound_to_the_evaluated_head(github, capsys):
    github["views"] = [green("BLOCKED")]
    assert github["gate"]("--enable") == 0
    assert github["merges"] == [AUTO] and github["loads"] == 1
    assert "[تفعيل]" in capsys.readouterr().out


def test_clean_pr_is_merged_directly_because_github_refuses_auto_merge(github, capsys):
    # الطلب 251: سطر الاعتماد كُتب بعد اكتمال الفحوص، فلا شيء يُنتظر وauto-merge مرفوض.
    github["views"] = [green("CLEAN")]
    assert github["gate"]("--enable") == 0
    assert github["merges"] == [DIRECT]
    assert f"دُمج مباشرة على الرأس {HEAD[:8]}" in capsys.readouterr().out


def test_checks_finishing_between_view_and_enable_fall_back_to_direct_merge(github):
    github["views"] = [green("BLOCKED"), green("CLEAN")]
    github["answers"] = {True: (1, CLEAN_REFUSAL)}
    assert github["gate"]("--enable") == 0
    assert github["merges"] == [AUTO, DIRECT] and github["loads"] == 2


@pytest.mark.parametrize(
    "second_view",
    [
        green("BLOCKED"),  # خطأ حقيقي: الطلب ما زال ينتظر
        green("UNKNOWN"),  # GitHub لم يحسب الحالة بعد
        green("CLEAN", head="f" * 40),  # دُفع إيداع بعد الفحص: الاعتماد على رأس قديم
        green("CLEAN", body="بلا اعتماد"),  # أُزيل سطر الاعتماد
    ],
)
def test_refused_auto_merge_never_becomes_a_direct_merge_unless_clean_on_the_same_head(
    github, capsys, second_view
):
    github["views"] = [green("BLOCKED"), second_view]
    github["answers"] = {True: (1, "HTTP 502: Bad Gateway")}
    assert github["gate"]("--enable") == 2
    assert github["merges"] == [AUTO]
    err = capsys.readouterr().err
    assert "تعذّر تفعيل auto-merge" in err and "502" in err and "Traceback" not in err


def test_github_or_network_failures_exit_2_without_a_traceback(github, capsys):
    github["views"] = [green("CLEAN")]
    github["answers"] = {False: (1, "Head branch was modified. Review and try the merge again.")}
    assert github["gate"]("--enable") == 2
    assert "تعذّر دمجه مباشرة" in capsys.readouterr().err

    github["loads"], github["merges"] = 0, []
    github["views"] = [subprocess.CalledProcessError(1, ["gh", "pr", "view"])]
    assert github["gate"]("--enable") == 2 and github["merges"] == []

    github["loads"] = 0
    github["views"] = [green("BLOCKED"), subprocess.CalledProcessError(1, ["gh", "pr", "view"])]
    github["answers"] = {True: (1, "error connecting to api.github.com")}
    assert github["gate"]("--enable") == 2 and github["merges"] == [AUTO]


def test_nothing_is_merged_without_enable_or_when_refused(github, capsys):
    github["views"] = [green("CLEAN")]
    assert github["gate"]() == 0 and github["merges"] == []
    github["loads"] = 0
    github["views"] = [pr(APPROVED, ["apps/x.py"], [*GREEN, APPROVAL_OLD], "CLEAN")]
    assert github["gate"]("--enable") == 1 and github["merges"] == []
    assert "يبقى دمجًا يدويًا" in capsys.readouterr().out
