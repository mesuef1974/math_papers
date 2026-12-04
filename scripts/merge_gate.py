#!/usr/bin/env python3
"""بوابة الدمج الآلي: تقرّر هل يُدمج طلب معيّن آليًا أم يبقى يدويًا، وهي الطريق الوحيد إلى `gh pr merge`.

الشروط (كلها لازمة):
  1. سطر اعتماد المالك في وصف الطلب مربوط برأس الطلب الحالي (scripts/approval.py).
  2. لا ملف متغيّر يطابق المسارات المحظورة (security/sensitive_paths.json → forbidden_for_auto_merge).
     ملفات CI والـ lockfiles وسكربتات البوابات نفسها محظورة دائمًا: النموذج لا يعدّل حارسه.
  3. كل فحوص CI خضراء (لا PENDING ولا FAILURE)، بآخر تشغيل لكل فحص: تشغيل قديم أُعيد بعده لا يُحسب.
     حالة «نافذة النشر» مستثناة: هي فحص مطلوب على main، فالدمج المفعَّل ينتظرها ويُنفَّذ عند فتح النافذة.

مع `--enable` والشروط مستوفاة، والدمج في الحالين squash مربوط بالرأس الذي فُحص (`--match-head-commit`):
  - GitHub ينتظر شيئًا (فحصًا مطلوبًا أو «نافذة النشر»): يُفعَّل auto-merge وGitHub يدمج حين يكتمل.
  - GitHub لا ينتظر شيئًا (حالة الطلب CLEAN): يرفض auto-merge، فتدمج البوابة مباشرة (قرار المالك 2026-12-01).
    حماية الفرع على GitHub سارية في الحالين: الدمج بلا `--admin`.

الاستعمال:  python scripts/merge_gate.py <رقم الطلب> [--repo owner/name] [--enable]
الخروج:     0 مسموح (أو فُعِّل أو دُمج)، 1 ممنوع يبقى يدويًا، 2 خطأ gh/شبكة أو رفض GitHub للدمج.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from approval import approved_heads, same_head  # noqa: E402
from deploy_window import STATUS_CONTEXT as DEPLOY_WINDOW  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "security" / "sensitive_paths.json"

ALWAYS_FORBIDDEN = (
    ".github/*",
    ".github/**",
    "scripts/merge_gate.py",
    "scripts/approval.py",
    "scripts/pr_approval_head_check.py",
    "scripts/prepush_check.py",
    "scripts/deploy_window.py",
    "scripts/check_migration_collisions.py",
    "scripts/board.py",
    "scripts/board_approve.py",
    "automation/*.py",
    "security/*",
    ".claude/hooks/*",
    ".claude/settings.json",
    "package-lock.json",
    "frontend/package-lock.json",
    "requirements*.txt",
    "Dockerfile",
    "railway.toml",
    ".railway/*",
)
FAILING = {"FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED"}
PENDING = {"PENDING", "IN_PROGRESS", "QUEUED", "EXPECTED", "REQUESTED", "WAITING"}
FIELDS = "body,files,statusCheckRollup,headRefOid,mergeStateStatus"
MERGEABLE_NOW = "CLEAN"  # حالة GitHub حين لا ينتظر الطلب شيئًا: يرفض auto-merge ويقبل الدمج المباشر


def gh_json(args: list[str]) -> dict:
    out = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)


def gh_run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def load(pr: str, repo: str | None) -> dict:
    return gh_json(["pr", "view", pr, "--json", FIELDS] + (["--repo", repo] if repo else []))


def forbidden_globs() -> tuple[str, ...]:
    extra: list[str] = []
    if RULES.exists():
        data = json.loads(RULES.read_text(encoding="utf-8"))
        extra = list(data.get("forbidden_for_auto_merge", []))
    return ALWAYS_FORBIDDEN + tuple(extra)


def path_forbidden(path: str, globs: tuple[str, ...]) -> str | None:
    for pattern in globs:
        if fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(path.lower(), pattern.lower()):
            return pattern
    return None


def check_name(check: dict) -> str:
    return check.get("name") or check.get("context") or "؟"


def latest_checks(checks: list[dict]) -> list[dict]:
    """آخر تشغيل لكل فحص. GitHub يُبقي التشغيل القديم في القائمة بعد إعادته (فحص الاعتماد يُعاد عند تعديل الوصف)."""
    latest: dict[tuple[str, str], dict] = {}
    for check in checks:
        key = (check.get("workflowName") or "", check_name(check))
        stamp = check.get("startedAt") or check.get("completedAt") or ""
        kept = latest.get(key)
        if kept is None or stamp >= (kept.get("startedAt") or kept.get("completedAt") or ""):
            latest[key] = check
    return list(latest.values())


def check_reasons(checks: list[dict]) -> list[str]:
    if not checks:
        return ["لا فحوص CI مسجّلة على الطلب بعد"]
    reasons = []
    for check in latest_checks(checks):
        name = check_name(check)
        if name == DEPLOY_WINDOW:
            continue
        state = (check.get("conclusion") or check.get("state") or check.get("status") or "").upper()
        if state in FAILING:
            reasons.append(f"فحص فاشل: {name}")
        elif state in PENDING or not state:
            reasons.append(f"فحص لم يكتمل: {name}")
    return reasons


def evaluate(data: dict) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    head = data.get("headRefOid") or ""
    heads = approved_heads(data.get("body") or "")
    if not heads:
        reasons.append("لا سطر اعتماد («اعتُمد من المالك — YYYY-MM-DD — الرأس sha8») في وصف الطلب")
    elif not any(same_head(h, head) for h in heads):
        reasons.append(
            f"سطر الاعتماد على رأس قديم ({', '.join(h[:8] for h in heads)})، والرأس الحالي {head[:8]}"
        )

    globs = forbidden_globs()
    blocked = []
    for f in data.get("files") or []:
        path = f.get("path", "")
        pattern = path_forbidden(path, globs)
        if pattern:
            blocked.append(f"{path} ({pattern})")
    if blocked:
        reasons.append("مسارات محظورة على الدمج الآلي: " + "، ".join(blocked))

    reasons += check_reasons(data.get("statusCheckRollup") or [])
    return (not reasons), reasons


def merge_command(pr: str, repo: str | None, head: str, *, auto: bool) -> list[str]:
    """squash طريقة الدمج الوحيدة في المستودع، وgh يطلبها صريحة خارج الطرفية التفاعلية.
    الربط بالرأس: دفعٌ بين الفحص والدمج يُفشل الأمر بدل أن يُدمج ما لم يُعتمد."""
    cmd = ["gh", "pr", "merge", pr, *(["--auto"] if auto else []), "--squash", "--match-head-commit", head]
    return cmd + (["--repo", repo] if repo else [])


def said(proc: subprocess.CompletedProcess) -> str:
    return (proc.stderr or proc.stdout or "").strip() or f"gh خرج بالرمز {proc.returncode}"


def merge(pr: str, repo: str | None, data: dict) -> tuple[int, str]:
    """يعيد (رمز الخروج، الرسالة). `data` طلبٌ أجازه `evaluate`؛ الدمج المباشر للحالة CLEAN وحدها."""
    head = data["headRefOid"]
    if data.get("mergeStateStatus") != MERGEABLE_NOW:
        proc = gh_run(merge_command(pr, repo, head, auto=True))
        if proc.returncode == 0:
            return 0, "[تفعيل] auto-merge مفعّل؛ GitHub يدمج حين تخضرّ الفحوص المطلوبة، ومنها «نافذة النشر»"
        # الرفض إما لأن آخر فحص اكتمل بين القراءة والتفعيل فصار الطلب CLEAN، وإما خطأ حقيقي: تحسم القراءة الثانية.
        refusal = said(proc)
        data = load(pr, repo)
        ok, reasons = evaluate(data)
        if not ok or data.get("headRefOid") != head or data.get("mergeStateStatus") != MERGEABLE_NOW:
            state = data.get("mergeStateStatus") or "؟"
            detail = "، ".join(reasons) or f"حالة الطلب {state}"
            return 2, f"[خطأ] تعذّر تفعيل auto-merge ({detail}): {refusal}"
    proc = gh_run(merge_command(pr, repo, head, auto=False))
    if proc.returncode != 0:
        return 2, f"[خطأ] الطلب أخضر كله لكن تعذّر دمجه مباشرة: {said(proc)}"
    return 0, f"[دمج] لا ينتظر GitHub شيئًا على الطلب، فدُمج مباشرة على الرأس {head[:8]}"


def decide(pr: str, repo: str | None, enable: bool) -> int:
    data = load(pr, repo)
    ok, reasons = evaluate(data)
    if not ok:
        print(f"[ممنوع] الطلب #{pr} يبقى دمجًا يدويًا:")
        for r in reasons:
            print(f"  - {r}")
        return 1
    print(f"[مسموح] الطلب #{pr} يستوفي شروط الدمج الآلي")
    if not enable:
        return 0
    code, message = merge(pr, repo, data)
    print(message, file=sys.stderr if code else sys.stdout)
    return code


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pr")
    ap.add_argument("--repo")
    ap.add_argument("--enable", action="store_true")
    args = ap.parse_args()
    try:
        return decide(args.pr, args.repo, args.enable)
    except (subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        print(f"[خطأ] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
