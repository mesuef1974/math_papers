#!/usr/bin/env python3
"""المشغّل المجدوَل: بطاقة ready → worktree → claude بصلاحيات مخفَّضة → فحص محلي → PR. كل خطوة حدث في الدفتر.

الصلاحيات: النموذج يكتب الشيفرة ويشغّل الاختبارات فقط. الدفع وفتح الطلب يفعلهما هذا السكربت بعد نجاح
prepush_check.py، والدمج بوابة CI وطابور الدمج. حارس .claude/hooks/guard_git.py يحجب ما يتسرّب.
قائمة الأدوات تضيّق لا تعزل (اختبار يكتبه النموذج يشغّل ما يشاء)، فبيئة الجلسة الآلية نفسها بلا دفع
(`model_env`: عنوان دفع معطَّل ورمز gh غير صالح)، والفرع الذي يمسّ حارسًا أو ملف CI لا يُدفع آليًا.

    python automation/runner.py --once [--dry-run] [--max-turns 40] [--model <id>]
`--max-turns` حد البطاقة التي لا تحمل حدّها؛ والبطاقة الكبيرة تحمله في الدفتر (`ledger.py new|ready --max-turns 80`).
يُجدوَل كل N دقائق (automation/schedule.py)؛ قفل automation/.lock يمنع تشغيلين متوازيين.
بلا بطاقة ready لا يُستدعى النموذج ولا يُستهلك شيء.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import ledger  # noqa: E402
import notify  # noqa: E402
import publish  # noqa: E402
import review  # noqa: E402
import sync  # noqa: E402
from merge_gate import ALWAYS_FORBIDDEN, path_forbidden  # noqa: E402

ROOT = ledger.ROOT
WORKTREES = ROOT / ".worktrees"
LOCK = ROOT / "automation" / ".lock"
LOCK_STALE_SECONDS = 3 * 60 * 60
HEALTH = ROOT / "automation" / ".health"
MAX_RETRIES = 1  # إعادة آلية واحدة للبطاقة: انقطاع المشغّل أو فشل النموذج قبل أي إيداع
RETRYING = 2  # رمز داخلي: الإعادة المجدولة ليست نتيجة نهائية
HALT_AFTER = 2  # إخفاقات متتالية توقف التقاط البطاقات حتى `--resume`
DEFAULT_TURNS = 40  # حد أدوار الجلسة الآلية للبطاقة التي لا تحمل حدّها
# حد البطاقة الكبيرة (قرار المالك 2026-12-02): يُكتب فيها عند إنشائها، وتأخذه آليًا إعادة البطاقة التي نفدت أدوارها.
LARGE_CARD_TURNS = 80
TURNS_EXHAUSTED = "error_max_turns"  # subtype في خرج `claude -p` حين تبلغ الجلسة `--max-turns`
REQUIRED_TOOLS = ("claude", "git", "gh")
HEARTBEAT_KEEP = 200
PUSH_DISABLED = "push-disabled://runner-model"
GH_NO_AUTH = "runner-model-no-auth"
# بلا تثبيت تأخذ الجلسة الآلية نموذج المستخدم الافتراضي، وهو الأغلى عادة (قرار المالك 2026-11-26).
DEFAULT_MODEL = "claude-sonnet-5-5"
USAGE_KEYS = {
    "input": "inputTokens",
    "cache_write": "cacheCreationInputTokens",
    "cache_read": "cacheReadInputTokens",
    "output": "outputTokens",
}

# الجلسة الآلية بلا من يوافق: ما لم يُسمح به هنا يُرفض، فبلا هذه القائمة لا اختبار يُشغَّل ولا إيداع يُكتب.
GUIDE_EXTRACT_PYTHON = "C:/Users/mesue/.venvs/guide_extract/Scripts/python"  # بيئة OpenCV وpymupdf (`tools/extraction/README.md`)
ALLOWED_TOOLS = [
    "Read",
    "Edit",
    "Write",
    "Glob",
    "Grep",
    "Bash(python manage.py *)",
    "Bash(python -m pytest *)",
    "Bash(python -m ruff *)",
    "Bash(python scripts/prepush_check.py *)",
    "Bash(pytest *)",
    "Bash(ruff *)",
    "Bash(npm --prefix frontend *)",
    "Bash(git status*)",
    "Bash(git diff*)",
    "Bash(git log*)",
    "Bash(git add *)",
    "Bash(git commit *)",
    # خط الاستخراج (`tools/extraction`) ببيئته المحلية: مرحلة المقرر واختباراتها وحدهما، لا بايثون مطلق (قرار المالك 2026-11-20)
    f"Bash({GUIDE_EXTRACT_PYTHON} -m tools.extraction *)",
    f"Bash({GUIDE_EXTRACT_PYTHON} -m pytest *)",
]

DISALLOWED_TOOLS = [
    "Bash(git push*)",
    "Bash(git merge*)",
    "Bash(git rebase*)",
    "Bash(gh pr merge*)",
    "Bash(gh *)",
    "Bash(railway*)",
    "Bash(rm -rf*)",
    "WebFetch",
]

PROMPT = """أنت تنفّذ بطاقة عمل واحدة في مستودع Django + Vue. اعمل داخل هذا المجلد فقط.

العنوان: {title}
المطلوب:
{body}

ما يُعدّ نجاحًا (يجب أن يتحقق باختبار أو سلوك قابل للتشغيل):
{success}

القواعد:
- لا تعدّل ملفات .github/ أو scripts/ أو security/ أو lockfiles أو requirements*.txt أو Dockerfile أو railway.toml أو .railway/.
- كل تغيير في النماذج يرافقه makemigrations، وكل منطق في services.py لا في النماذج أو العروض.
- أضف اختبارًا يفشل قبل تغييرك وينجح بعده.
- الأمر python هو بايثون المشروع، وقاعدة الاختبار مضبوطة في البيئة (DATABASE_URL)؛ لا تغيّرهما.
- في النهاية شغّل: python scripts/prepush_check.py --allow-missing، وأصلح ما يفشل.
- أودع تغييراتك بـ git add <مسارات صريحة> ثم git commit برسالة عربية واضحة. لا تدفع.
"""


def sh(cmd: list[str], cwd: Path = ROOT, check: bool = True, **kw) -> subprocess.CompletedProcess:
    # على ويندوز لا تظهر نافذة طرفية لأي أمر فرعي (قرار المالك)
    kw.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return subprocess.run(cmd, cwd=cwd, text=True, encoding="utf-8", errors="replace", check=check, **kw)


def process_alive(pid: int) -> bool:
    """لا `os.kill(pid, 0)` على ويندوز: يُنهي العملية بدل أن يفحصها."""
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return kernel.GetLastError() == 5  # رُفض الوصول: العملية موجودة
    code = ctypes.c_ulong()
    ok = kernel.GetExitCodeProcess(handle, ctypes.byref(code))
    kernel.CloseHandle(handle)
    return not ok or code.value == 259  # STILL_ACTIVE


def lock_owner() -> tuple[int | None, str]:
    """(pid، البطاقة) من القفل؛ قفل قديم الصيغة أو تالف بلا بطاقة."""
    parts = LOCK.read_text(encoding="utf-8").split()
    pid = int(parts[0]) if parts and parts[0].isdigit() else None
    return pid, parts[1] if len(parts) > 1 else ""


def acquire_lock(card: str = "") -> bool:
    if LOCK.exists():
        age = time.time() - LOCK.stat().st_mtime
        if age < LOCK_STALE_SECONDS:
            print(f"مشغّل آخر يعمل (قفل عمره {int(age)} ث) — خروج")
            return False
        print("قفل قديم — يُزال")
        LOCK.unlink()
    LOCK.write_text(f"{os.getpid()} {card}", encoding="utf-8")
    return True


def release_lock() -> None:
    LOCK.unlink(missing_ok=True)


def retry(card: str, reason: str, **extra) -> bool:
    """يعيد البطاقة إلى ready إن بقي لها رصيد؛ شجرة عملها تبقى فيُستأنف ما فيها."""
    if sum(1 for event in ledger.events(card) if event.get("retry")) >= MAX_RETRIES:
        return False
    ledger.append(card, "ready", retry=True, note=reason, **extra)
    return True


def card_turns(card: str, default: int) -> int:
    """حد أدوار البطاقة: أحدث حدث يحمل max_turns (created من `ledger.py new`، أو ready من `ledger.py ready`
    أو من إعادة نفاد الأدوار)، وإلا الافتراضي."""
    for event in reversed(ledger.events(card)):
        if event.get("max_turns"):
            return int(event["max_turns"])
    return default


def retry_limit(turns: int, usage: dict) -> dict:
    """الجلسة التي نفدت أدوارها بطاقتها كبيرة: تُعاد بحد البطاقة الكبيرة، والحد الأعلى منه لا يُضاعَف.
    فشل النموذج الآخر يُعاد بحد البطاقة نفسه."""
    if usage.get("stop") == TURNS_EXHAUSTED:
        return {"max_turns": max(turns, LARGE_CARD_TURNS)}
    return {}


def failure_streak() -> int:
    try:
        return int(json.loads(HEALTH.read_text(encoding="utf-8"))["streak"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def halted() -> bool:
    return failure_streak() >= HALT_AFTER


def settle(ok: bool, outcome: str) -> None:
    """نتيجة تشغيل بطاقة: تحدّث عدّاد الإخفاق المتتالي وتُشعر المالك."""
    streak = 0 if ok else failure_streak() + 1
    HEALTH.parent.mkdir(parents=True, exist_ok=True)
    HEALTH.write_text(json.dumps({"streak": streak}), encoding="utf-8")
    notify.send("المشغّل: طلب جاهز للمراجعة" if ok else "المشغّل: فشلت بطاقة", outcome)
    if streak == HALT_AFTER:
        notify.send("المشغّل توقف", f"{streak} إخفاقات متتالية — runner.py --resume بعد الفحص")


def recover() -> str:
    """قفل صاحبه ميت = تشغيل انقطع (إطفاء الجهاز أو قتل العملية): تُحرَّر بطاقته ولا يُنتظر عمر القفل.
    البطاقات التي حجزتها جلسة يدويًا لا قفل لها فلا تُمسّ."""
    if not LOCK.exists():
        return ""
    pid, card = lock_owner()
    if pid is None or process_alive(pid):
        return ""
    release_lock()
    last = ledger.state(card) if card else None
    if not last or last["event"] not in ("claimed", "coded", "prepush_ok"):
        return ""
    if retry(card, "انقطع التشغيل"):
        return f"{card}: استُعيدت بعد انقطاع"
    ledger.append(card, "blocked", reason="انقطع التشغيل بعد استنفاد الإعادة")
    settle(False, f"{card}: انقطع التشغيل ولا إعادة")
    return f"{card}: انقطعت وأُوقفت"


def pick_card() -> str | None:
    ready = ledger.cards_in("ready")
    return ready[0] if ready else None


def make_worktree(card: str) -> tuple[Path, str]:
    WORKTREES.mkdir(exist_ok=True)
    branch = f"card/{card}"
    path = WORKTREES / card
    sh(["git", "fetch", "origin", "main"], check=False)
    if path.exists():
        return path, branch
    sh(["git", "worktree", "add", "-b", branch, str(path), "origin/main"])
    return path, branch


def work_env(card: str) -> dict[str, str]:
    """بيئة النموذج والفحص: python المشروع أول المسار، وقاعدة اختبار SQLite خارج المستودع إن لم تُضبط قاعدة."""
    env = os.environ.copy()
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    if not env.get("DATABASE_URL"):
        db = Path(tempfile.gettempdir()) / "math_papers_runner" / f"{card}.db"
        db.parent.mkdir(parents=True, exist_ok=True)
        env["DATABASE_URL"] = f"sqlite:///{db.as_posix()}"
    return env


def model_env(card: str) -> dict[str, str]:
    """بيئة الجلسة الآلية: بيئة العمل بلا قدرة على النشر. git يدفع إلى عنوان معطَّل، وgh برمز غير صالح
    (يسبق الرمز المخزَّن)، فلا يدفع النموذج ولا يفتح طلبًا ولو من داخل بايثون. الجلب يبقى يعمل."""
    env = work_env(card)
    count = int(env.get("GIT_CONFIG_COUNT") or 0)
    env[f"GIT_CONFIG_KEY_{count}"] = "remote.origin.pushurl"
    env[f"GIT_CONFIG_VALUE_{count}"] = PUSH_DISABLED
    env["GIT_CONFIG_COUNT"] = str(count + 1)
    env["GH_TOKEN"] = env["GITHUB_TOKEN"] = GH_NO_AUTH
    return env


def model_command(model: str | None, max_turns: int) -> list[str]:
    """النص يُمرَّر على الدخل القياسي: الخيارات متعددة القيم تبتلع أي وسيط موضعي يليها."""
    cmd = [shutil.which("claude") or "claude", "-p", "--max-turns", str(max_turns)]
    cmd += ["--permission-mode", "acceptEdits", "--output-format", "json"]
    if model:
        cmd += ["--model", model]
    return [*cmd, "--allowedTools", *ALLOWED_TOOLS, "--disallowedTools", *DISALLOWED_TOOLS]


def parse_result(stdout: str) -> tuple[str, dict]:
    """نص الجلسة واستهلاكها من خرج `--output-format json`. `modelUsage` يشمل الوكلاء الفرعيين.
    خرج غير مفهوم (انقطاع أو خطأ قبل البدء) يُعاد كما هو بلا استهلاك: القياس لا يُسقط البطاقة."""
    try:
        data = json.loads(stdout)
        models = data["modelUsage"]
        usage = {key: sum(m.get(src, 0) for m in models.values()) for key, src in USAGE_KEYS.items()}
        usage |= {"models": sorted(models), "turns": data.get("num_turns")}
        usage["cost_usd"] = data.get("total_cost_usd")
        usage["stop"] = data.get("subtype")
    except (ValueError, KeyError, TypeError, AttributeError):
        return stdout, {}
    return str(data.get("result") or data.get("subtype") or ""), usage


def run_model(path: Path, card: str, model: str | None, max_turns: int) -> tuple[int, dict]:
    meta = ledger.first(card) or {}
    prompt = PROMPT.format(
        title=meta.get("title", card),
        body=meta.get("body", ""),
        success=meta.get("success", "غير محدد — حدّده أولًا في الاختبار"),
    )
    proc = sh(
        model_command(model, max_turns),
        cwd=path,
        check=False,
        input=prompt,
        capture_output=True,
        env=model_env(card),
    )
    # مخرجات الجلسة الآلية بجوار شجرة العمل (المجلد خارج git) لمراجعة ما فعله النموذج.
    log = WORKTREES / f"{card}.log"
    text, usage = parse_result(proc.stdout or "")
    log.write_text(text + (proc.stderr or ""), encoding="utf-8")
    return proc.returncode, usage


def unpushable(path: Path) -> str:
    """سبب يمنع الدفع، أو نص فارغ. فرع بلا إيداع يُفشل فتح الطلب، وتعديل غير مودَع يعني عملًا ناقصًا."""
    ahead = sh(
        ["git", "rev-list", "--count", "origin/main..HEAD"], cwd=path, capture_output=True
    ).stdout.strip()
    if not int(ahead or 0):
        return "لا إيداعات فوق origin/main"
    status = sh(["git", "status", "--porcelain"], cwd=path, capture_output=True).stdout.splitlines()
    dirty = [line[3:] for line in status]
    if dirty:
        return "تعديلات غير مودَعة: " + "، ".join(dirty[:5])
    changed = sh(
        ["git", "diff", "--name-only", "origin/main...HEAD"], cwd=path, capture_output=True
    ).stdout.split()
    guarded = [f for f in changed if path_forbidden(f, ALWAYS_FORBIDDEN)]
    if guarded:
        # الفحص المحلي يُشغَّل من نسخة الفرع: فرع عدّل الحارس أو الفحص لا يشهد لنفسه.
        return "الفرع يمسّ مسارات محروسة (دفعها بيد المالك): " + "، ".join(guarded[:5])
    return ""


def prepush(path: Path, card: str, head: str) -> dict[str, str] | None:
    """الفحص الصارم (أداة غائبة فشل، لا نجاح صامت) ثم بصمته: ما قيس، وعلى أي رأس. None = لا يُدفع."""
    receipt = path / ".prepush_receipt"
    receipt.unlink(missing_ok=True)
    proc = sh([sys.executable, "scripts/prepush_check.py"], cwd=path, check=False, env=work_env(card))
    if proc.returncode != 0 or not receipt.exists():
        return None
    data = json.loads(receipt.read_text(encoding="utf-8"))
    checks = data.get("checks") or {}
    if data.get("head") != head or not checks or any(v != "ok" for v in checks.values()):
        return None
    return checks


def review_card(path: Path, card: str) -> dict:
    """رأي مراجع للقراءة فقط: {text, usage}. أي تعذّر يعيد نصًّا فارغًا."""
    meta = ledger.first(card) or {}
    prompt = review.PROMPT.format(
        title=meta.get("title", card), body=meta.get("body", ""), success=meta.get("success", "")
    )
    try:
        proc = sh(
            review.command(),
            cwd=path,
            check=False,
            input=prompt,
            capture_output=True,
            env=model_env(card),
            timeout=review.REVIEW_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):
        return {"text": "", "usage": {}}
    text, usage = parse_result(proc.stdout or "")
    return {"text": text if proc.returncode == 0 and usage else "", "usage": usage}


def push_and_open_pr(path: Path, branch: str, card: str, opinion: str = "") -> str:
    sh(["git", "push", "-u", "origin", branch], cwd=path)
    meta = ledger.first(card) or {}
    body = f"بطاقة `{card}`\n\n{meta.get('body', '')}\n\nالنجاح: {meta.get('success', '')}\n\n(يُكتب سطر الاعتماد هنا بعد المراجعة: اعتُمد من المالك — YYYY-MM-DD — الرأس sha8)"
    body = f"{review.section(opinion)}\n\n{body}"
    proc = sh(
        [
            "gh",
            "pr",
            "create",
            "--base",
            "main",
            "--head",
            branch,
            "--title",
            meta.get("title", card),
            "--body",
            body,
        ],
        cwd=path,
        capture_output=True,
    )
    return proc.stdout.strip()


def refresh_plan() -> str:
    """وثيقة الخطة بعد مزامنة الدفتر (M0.2، قرار المالك 2026-12-04): تُقاس على origin/main بعد جلبه،
    فالجذر الذي لا يُسحب لا يؤخرها. خدمة جانبية كالبث: استيرادها كسول وتعذّرها سطر في النبض لا يوقف بطاقة."""
    try:
        sh(["git", "fetch", "origin", "main", "--quiet"], check=False, capture_output=True, timeout=60)
        import plan_status

        return "الخطة: حُدِّثت الوثيقة" if plan_status.refresh() else ""
    except Exception as exc:  # noqa: BLE001 — أي تعذّر هنا لا يمنع التقاط البطاقة
        return f"الخطة: تعذّر التحديث ({type(exc).__name__})"


def heartbeat(outcome: str) -> None:
    """سطر لكل تشغيل في .worktrees/runner.log: conhost --headless لا يعيد رمز الخروج إلى Task Scheduler،
    فهذا السجل هو الدليل أن المهمة المجدولة تعمل فعلًا وأن أدواتها على المسار."""
    WORKTREES.mkdir(exist_ok=True)
    log = WORKTREES / "runner.log"
    missing = [tool for tool in REQUIRED_TOOLS if not shutil.which(tool)]
    line = f"{ledger.now()} {outcome}"
    if missing:
        line += f" | غائب عن المسار: {', '.join(missing)}"
    lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    log.write_text("\n".join([*lines, line][-HEARTBEAT_KEEP:]) + "\n", encoding="utf-8")


def run_card(card: str, model: str | None, max_turns: int) -> tuple[int, str]:
    """رمز الخروج ووصف ما انتهى إليه التشغيل."""
    try:
        ledger.append(card, "claimed", pid=os.getpid())
        path, branch = make_worktree(card)
        turns = card_turns(card, max_turns)
        rc, usage = run_model(path, card, model, turns)
        head = sh(["git", "rev-parse", "HEAD"], cwd=path, capture_output=True).stdout.strip()
        ledger.append(card, "coded", exit_code=rc, head=head, usage=usage, turn_limit=turns)
        reason = unpushable(path)
        raised = retry_limit(turns, usage)
        why = f"نفدت الأدوار ({turns})" if raised else f"فشل النموذج (رمز {rc})"
        if reason and (rc != 0 or raised) and retry(card, why, **raised):
            limit = f" بحد {raised['max_turns']}" if raised else ""
            return RETRYING, f"{card}: {why} — تُعاد مرة{limit}"
        if reason:
            ledger.append(card, "blocked", reason=reason, head=head)
            return 1, f"{card}: لا دفع: {reason} — راجع .worktrees/{card}.log"
        checks = prepush(path, card, head)
        if checks is None:
            ledger.append(card, "prepush_failed", head=head)
            return 1, f"{card}: الفحص المحلي فشل — البطاقة تبقى في worktree للمراجعة"
        ledger.append(card, "prepush_ok", head=head, checks=sorted(checks))
        opinion = review_card(path, card)
        url = push_and_open_pr(path, branch, card, opinion["text"])
        ledger.append(card, "pr_opened", url=url, head=head, review=opinion["usage"])
        return 0, f"{card}: PR {url}"
    finally:
        release_lock()


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", default=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true", help="استئناف بعد إيقاف الإخفاقات")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument(
        "--max-turns", type=int, default=DEFAULT_TURNS, help="حد البطاقة التي لا تحمل max_turns في الدفتر"
    )
    args = ap.parse_args(argv)

    stopped = "متوقف بعد إخفاقات متتالية — --resume"
    if args.resume:
        HEALTH.unlink(missing_ok=True)
        print("استؤنف التقاط البطاقات")
        return 0
    if args.dry_run:
        card = pick_card()
        if halted():
            print(stopped)
        elif card:
            turns = card_turns(card, args.max_turns)
            print(f"سيُلتقط: {card} → worktree .worktrees/{card} → claude ({turns} دورًا) → prepush → PR")
        else:
            print("لا بطاقات ready")
        return 0
    recovered = recover()
    synced = sync.quiet()
    planned = refresh_plan()
    card = None if halted() else pick_card()
    if halted():
        code, outcome = 0, stopped
    elif not card:
        code, outcome = 0, "لا بطاقات ready" + (f" | مزامنة: {synced}" if synced else "")
    elif not acquire_lock(card):
        code, outcome = 0, "مشغّل آخر يعمل"
    else:
        try:
            with publish.live():
                code, outcome = run_card(card, args.model, args.max_turns)
        except Exception as exc:
            heartbeat(f"{card}: خطأ: {exc!r}")
            ledger.append(card, "blocked", reason=f"خطأ في المشغّل: {type(exc).__name__}")
            settle(False, f"{card}: خطأ في المشغّل ({type(exc).__name__})")
            raise
        if code == RETRYING:
            code = 1
        else:
            settle(code == 0, outcome)
    if recovered:
        outcome += f" | {recovered}"
    if planned:
        outcome += f" | {planned}"
    print(outcome)
    heartbeat(outcome)
    # بعد النبض فتحمله اللقطة؛ وحين لا بطاقة هذا هو الإرسال الدوري
    if failed := publish.send():
        print(failed)
    return code


if __name__ == "__main__":
    sys.exit(main())
