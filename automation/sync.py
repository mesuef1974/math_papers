#!/usr/bin/env python3
"""مزامنة الدفتر مع GitHub: أحداث ما بعد فتح الطلب تُكتب من حالة الطلب نفسها لا من ذاكرة الجلسة.

    python automation/sync.py [--apply] [--repo owner/name]   # بلا --apply يعرض ما سيكتبه فقط
    python automation/sync.py --worktrees                      # أشجار وفروع البطاقات المنتهية (عرض فقط)

البطاقة تُطابَق بفرعها `card/<المعرّف>`. طلب مدموج ← `merged`، وطلب مفتوح لبطاقة لم تسجّله ← `pr_opened`.
طلب أُغلق بلا دمج يُذكر ولا يُكتب له حدث: إلغاء البطاقة قرار. `deployed` و`blocked` (المرحلة 5) من حالات
نشر Railway على GitHub لإيداع الدمج، أو من نشر لاحق ناجح يحتويه. المشغّل يستدعي `quiet()` في كل تشغيل، وبلا
بطاقة معلّقة لا يُستدعى gh.
`--worktrees` لا يحذف شيئًا: الحذف بيد المالك.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger  # noqa: E402
import notify  # noqa: E402

OPEN_STATES = ("prepush_ok", "pr_opened", "ci_green", "approved")
DONE_STATES = ("merged", "deployed", "cancelled")
BRANCH_PREFIX = "card/"
PR_FIELDS = "number,state,url,headRefName,mergedAt,mergeCommit"
DEPLOY_WINDOW = timedelta(hours=24)  # بطاقة دُمجت قبلها لا يُسأل عن نشرها كل خمس دقائق
DEPLOY_STAGE = 5  # مرحلة اللوحة التي يُحجب فيها النشر
CONTAINS = ("ahead", "identical")  # حالة compare/<دمج>...<منشور> حين يحتوي المنشور إيداع الدمج
FAILED = {"failure", "error"}
TERMINAL = FAILED | {"success"}  # حالات نشر محسومة؛ غيرها (in_progress، queued) لم يُحسم
PR_LIMIT = "500"


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=ledger.ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def fetch_prs(repo: str | None) -> list[dict]:
    cmd = ["gh", "pr", "list", "--state", "all", "--limit", PR_LIMIT, "--json", PR_FIELDS]
    proc = run(cmd + (["--repo", repo] if repo else []))
    if proc.returncode != 0:
        raise RuntimeError(f"gh فشل: {(proc.stderr or '').strip()[:160]}")
    return json.loads(proc.stdout or "[]")


def decide(state: str, prs: list[dict]) -> tuple[str | None, dict | None]:
    """حالة البطاقة وطلبات فرعها ← الحدث الذي يُكتب (أو None) والطلب الذي يشهد له."""
    merged = [pr for pr in prs if pr.get("state") == "MERGED"]
    if merged:
        return "merged", max(merged, key=lambda pr: pr.get("mergedAt") or "")
    opened = [pr for pr in prs if pr.get("state") == "OPEN"]
    if opened and state == "prepush_ok":
        return "pr_opened", opened[0]
    return None, (opened or prs or [None])[0]


def plan(prs: list[dict]) -> list[tuple[str, str | None, dict | None]]:
    """لكل بطاقة معلّقة: (المعرّف، الحدث أو None، الطلب أو None)."""
    by_branch: dict[str, list[dict]] = {}
    for pr in prs:
        by_branch.setdefault(pr.get("headRefName") or "", []).append(pr)
    rows = []
    for card in ledger.cards_in(*OPEN_STATES):
        event, pr = decide(ledger.state(card)["event"], by_branch.get(BRANCH_PREFIX + card, []))
        rows.append((card, event, pr))
    return rows


def apply(rows: list[tuple[str, str | None, dict | None]]) -> list[str]:
    written = []
    for card, event, pr in rows:
        if event:
            ledger.append(card, event, pr=pr["number"], url=pr.get("url", ""), note="sync")
            written.append(f"{card} → {event} (#{pr['number']})")
    return written


def awaiting_deploy(now: datetime | None = None) -> list[str]:
    """بطاقات دُمجت، أو حُجب نشرها (المرحلة 5)، ضمن النافذة: يُسأل عن نشرها حتى يُحسم.

    المحجوبة تُسأل لأن نشرًا لاحقًا ناجحًا قد يحتوي إيداعها بعد حجبها.
    """
    now = now or datetime.now(UTC)
    rows = []
    for card in ledger.cards_in("merged", "blocked"):
        last = ledger.state(card)
        if last["event"] == "blocked" and last.get("stage") != DEPLOY_STAGE:
            continue
        if now - datetime.fromisoformat(last["at"]) <= DEPLOY_WINDOW:
            rows.append(card)
    return rows


def gh_api(path: str, jq: str) -> str:
    proc = run(["gh", "api", path, "--jq", jq])
    if proc.returncode != 0:
        raise RuntimeError("gh api فشل")  # يظهر في نبض المشغّل «تعذّرت»
    return proc.stdout


def repo_path(repo: str | None) -> str:
    return f"repos/{repo or '{owner}/{repo}'}"


def deploy_states(sha: str, repo: str | None) -> set[str]:
    """حالات نشر Railway لهذا الإيداع كما يكتبها على GitHub؛ فارغة = لا نشر بعد."""
    base = f"{repo_path(repo)}/deployments"
    states: set[str] = set()
    for deployment in gh_api(f"{base}?sha={sha}", ".[].id").split():
        states |= set(gh_api(f"{base}/{deployment}/statuses", ".[].state").split())
    return states


def later_deploy(sha: str, repo: str | None) -> tuple[str, str] | None:
    """نشر إيداع آخر يحتوي `sha`: ("success"، إيداعه) أو ("pending"، إيداعه) لنشر لم يُحسم بعد، أو None.

    Railway يتخطّى نشر إيداع أُلغي CI عليه بدفع لاحق إلى main («CI check suite failed»)، أو يفشل نشره
    ثم ينجح نشر إيداع بعده: محتوى الدمج عندها في الإنتاج. ونشر الإيداع اللاحق يُنشأ لحظة دفعه «in_progress»
    حتى يكمل CI، فما دام لم يُحسم لا يُحجب الدمج ولا يُشعَر بفشل. النشرات من الأحدث وتاريخ main خطي،
    فأحدث نشر ناجح يكفي: ما لا يحتويه لا يحتويه ما قبله.
    """
    base = repo_path(repo)
    pending = []
    for line in gh_api(f"{base}/deployments", '.[] | "\\(.id) \\(.sha)"').splitlines():
        deployment, deployed = line.split()
        if deployed == sha:
            continue
        states = set(gh_api(f"{base}/deployments/{deployment}/statuses", ".[].state").split())
        if "success" in states:
            if contains(deployed, sha, base):
                return "success", deployed
            break
        if not states & TERMINAL:
            pending.append(deployed)
    return next((("pending", d) for d in pending if contains(d, sha, base)), None)


def contains(deployed: str, sha: str, base: str) -> bool:
    return gh_api(f"{base}/compare/{sha}...{deployed}", ".status").strip() in CONTAINS


def apply_deploys(cards: list[str], prs: list[dict], repo: str | None) -> list[str]:
    """النجاح، أو نشر لاحق ناجح يحتوي الدمج ← `deployed`؛ الفشل بلا ذلك ← `blocked` مع إشعار مرة واحدة.

    ما لم يُحسم، ومنه فشلٌ ينتظر نشرًا لاحقًا يحتويه، يبقى للدورة التالية.
    """
    written = []
    for card in cards:
        _, pr = decide("merged", [p for p in prs if p.get("headRefName") == BRANCH_PREFIX + card])
        sha = ((pr or {}).get("mergeCommit") or {}).get("oid")
        if not sha:
            continue
        states = deploy_states(sha, repo)
        later = None if "success" in states else later_deploy(sha, repo)
        if "success" in states:
            ledger.append(card, "deployed", pr=pr["number"], url=pr.get("url", ""), note="sync")
        elif later and later[0] == "success":
            note = f"sync: ضمن نشر {later[1][:8]} الناجح"
            ledger.append(card, "deployed", pr=pr["number"], url=pr.get("url", ""), note=note)
        elif later:
            continue  # نشر لاحق يحتويه لم يُحسم: لا حجب ولا إشعار بعد
        elif states & FAILED and ledger.state(card)["event"] != "blocked":
            ledger.append(
                card, "blocked", reason="فشل النشر على Railway", url=pr.get("url", ""), stage=DEPLOY_STAGE
            )
            notify.send("المشغّل: فشل النشر", f"{card} (#{pr['number']})")
        else:
            continue
        written.append(f"{card} → {ledger.state(card)['event']} (#{pr['number']})")
    return written


def quiet(repo: str | None = None) -> str:
    """للمشغّل: يزامن دون أن يُفشل تشغيله. يعيد ما كُتب، أو سبب التعذّر، أو نصًّا فارغًا."""
    try:
        waiting = awaiting_deploy()
        if not ledger.cards_in(*OPEN_STATES) and not waiting:
            return ""
        prs = fetch_prs(repo)
        written = apply(plan(prs))
        written += apply_deploys(awaiting_deploy(), prs, repo)
        return "، ".join(written)
    except Exception as exc:  # المزامنة خدمة جانبية: شبكة أو gh غائب لا يوقف البطاقات
        return f"تعذّرت ({type(exc).__name__})"


def card_worktrees(porcelain: str) -> list[tuple[str, str]]:
    """مخرج `git worktree list --porcelain` ← (المسار، الفرع) لأشجار فروع البطاقات."""
    out, path = [], ""
    for line in porcelain.splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree ") :]
        elif line.startswith("branch refs/heads/" + BRANCH_PREFIX):
            out.append((path, line[len("branch refs/heads/") :]))
    return out


def finished_worktrees(porcelain: str) -> list[tuple[str, str, str]]:
    """أشجار بطاقات انتهت في الدفتر: (المسار، الفرع، الحالة)."""
    rows = []
    for path, branch in card_worktrees(porcelain):
        state = ledger.state(branch[len(BRANCH_PREFIX) :])
        if state and state["event"] in DONE_STATES:
            rows.append((path, branch, state["event"]))
    return rows


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--repo")
    ap.add_argument("--worktrees", action="store_true")
    args = ap.parse_args(argv)

    if args.worktrees:
        rows = finished_worktrees(run(["git", "worktree", "list", "--porcelain"]).stdout)
        for path, branch, state in rows:
            print(f"{state:<10} {branch}  {path}")
        print(
            f"{len(rows)} شجرة لبطاقات منتهية — الحذف بيد المالك: git worktree remove <المسار> ثم git branch -d <الفرع>"
        )
        return 0

    try:
        rows = plan(fetch_prs(args.repo))
    except (RuntimeError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"[خطأ] {exc}", file=sys.stderr)
        return 2
    for card, event, pr in rows:
        where = f"#{pr['number']} {pr['state']}" if pr else "لا طلب على فرعها"
        print(f"{card}  {ledger.state(card)['event']:<11} → {event or 'يبقى'}  ({where})")
    if args.apply:
        for line in apply(rows):
            print("كُتب:", line)
    elif any(event for _, event, _ in rows):
        print("عرض فقط — أعِد بـ --apply للكتابة")
    return 0


if __name__ == "__main__":
    sys.exit(main())
