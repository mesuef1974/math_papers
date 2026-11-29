#!/usr/bin/env python3
"""اعتماد المالك من اللوحة المحلية: يكتب سطر الاعتماد على الرأس الذي عاينه ثم يشغّل بوابة الدمج.

اللوحة خادم على 127.0.0.1 يصل إليه أي برنامج على الجهاز، ومنه النموذج؛ فكل اعتماد يتطلب عبارة مرور يكتبها المالك.
تُضبط مرة في طرفية تفاعلية، وتُحفظ مجزّأة خارج المستودع، وتُقفل بعد MAX_FAILURES محاولات خاطئة (يرفع القفلَ
حذفُ الملف بيد المالك ثم ضبط عبارة جديدة). هذا يمنع الاعتماد العارض، ولا يعزل برنامجًا يعمل بحساب المالك.

    .venv\\Scripts\\python.exe scripts\\board_approve.py set
"""

from __future__ import annotations

import getpass
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from approval import approval_line  # noqa: E402
from merge_gate import check_name, check_reasons, forbidden_globs, path_forbidden  # noqa: E402

from automation import ledger  # noqa: E402

STORE = Path.home() / ".math_papers" / "approve.json"
MIN_PHRASE = 8
MAX_FAILURES = 5
APPROVAL_CHECK = "approval-head"
GATE_TRIES, GATE_PAUSE = 12, 8  # إعادة فحص الاعتماد بعد تعديل الوصف تأخذ ثواني
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FIELDS = "number,title,url,state,body,files,statusCheckRollup,headRefOid,headRefName"
_LOCK = threading.Lock()  # اعتماد واحد في كل مرة، وعدّاد الإخفاقات لا يتسابق


class ApprovalRefusedError(Exception):
    """سبب الرفض بنص يُعرض للمالك."""


def _digest(phrase: str, salt: bytes) -> str:
    return hashlib.scrypt(phrase.encode("utf-8"), salt=salt, n=2**14, r=8, p=1).hex()


def _read(store: Path) -> dict | None:
    try:
        return json.loads(store.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def _write(store: Path, data: dict) -> None:
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(data), encoding="utf-8")


def save_phrase(phrase: str, store: Path = STORE) -> None:
    if len(phrase) < MIN_PHRASE:
        raise ApprovalRefusedError(f"العبارة أقصر من {MIN_PHRASE} أحرف")
    salt = secrets.token_bytes(16)
    _write(store, {"salt": salt.hex(), "hash": _digest(phrase, salt), "failures": 0})


def verify_phrase(phrase: str, store: Path = STORE) -> None:
    data = _read(store)
    if data is None:
        raise ApprovalRefusedError("لا عبارة مرور مضبوطة: شغّل scripts\\board_approve.py set في طرفية")
    if data["failures"] >= MAX_FAILURES:
        raise ApprovalRefusedError(
            f"الاعتماد مقفل بعد {MAX_FAILURES} محاولات خاطئة: احذف {store} ثم اضبط عبارة جديدة"
        )
    # تُحسب المحاولة قبل المقارنة، فقتل العملية في أثنائها لا يمنح محاولة مجانية
    _write(store, data | {"failures": data["failures"] + 1})
    if not hmac.compare_digest(_digest(phrase, bytes.fromhex(data["salt"])), data["hash"]):
        raise ApprovalRefusedError("عبارة المرور خاطئة")
    _write(store, data | {"failures": 0})


def run(cmd: list[str], text: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        input=text,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        creationflags=NO_WINDOW,
        env=os.environ | {"PYTHONUTF8": "1"},
    )


def fetch(number: int) -> dict:
    proc = run(["gh", "pr", "view", str(number), "--json", FIELDS])
    if proc.returncode != 0:
        raise ApprovalRefusedError("تعذّرت قراءة الطلب من GitHub")
    return json.loads(proc.stdout)


def blockers(data: dict) -> list[str]:
    """ما يمنع الاعتماد: طلب غير مفتوح، أو فحص غير ناجح عدا فحص الاعتماد نفسه."""
    if data.get("state") != "OPEN":
        return ["الطلب ليس مفتوحًا"]
    checks = data.get("statusCheckRollup") or []
    return check_reasons([c for c in checks if check_name(c) != APPROVAL_CHECK])


def forbidden_files(data: dict) -> list[str]:
    globs = forbidden_globs()
    return [f["path"] for f in data.get("files") or [] if path_forbidden(f["path"], globs)]


def _gate(number: int) -> tuple[bool, str]:
    """`merge_gate.py --enable` هي الطريق الوحيد للدمج؛ يُعاد ما دام المانع فحص الاعتماد وحده."""
    python = Path(sys.executable).with_name("python.exe" if os.name == "nt" else Path(sys.executable).name)
    for attempt in range(GATE_TRIES):
        proc = run([str(python), str(ROOT / "scripts" / "merge_gate.py"), str(number), "--enable"])
        output = (proc.stdout + proc.stderr).strip()
        reasons = [line for line in output.splitlines() if line.startswith("  - ")]
        waiting = reasons and all(APPROVAL_CHECK in line for line in reasons)
        if proc.returncode == 0 or not waiting or attempt == GATE_TRIES - 1:
            return proc.returncode == 0, output
        time.sleep(GATE_PAUSE)
    raise AssertionError("unreachable")


def approve(number: int, head: str, phrase: str, store: Path = STORE) -> tuple[bool, str]:
    """يعيد (فُعّل الدمج التلقائي، ناتج البوابة)؛ يرفع ApprovalRefusedError قبل أي كتابة."""
    with _LOCK:
        verify_phrase(phrase, store)
        data = fetch(number)
        if data.get("headRefOid") != head:
            raise ApprovalRefusedError("تغيّر رأس الطلب بعد معاينتك: أعد فتح صفحة الاعتماد")
        if reasons := blockers(data):
            raise ApprovalRefusedError("، ".join(reasons))
        body = f"{data.get('body') or ''}\n\n{approval_line(date.today().isoformat(), head)}\n"
        if run(["gh", "pr", "edit", str(number), "--body-file", "-"], body).returncode != 0:
            raise ApprovalRefusedError("تعذّرت كتابة سطر الاعتماد في وصف الطلب")
        card = (data.get("headRefName") or "").removeprefix("card/")
        if ledger.state(card):
            ledger.append(card, "approved", pr=number, url=data.get("url", ""), note="من اللوحة")
        return _gate(number)


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if (argv if argv is not None else sys.argv[1:]) != ["set"]:
        print("الاستعمال: board_approve.py set")
        return 2
    if not sys.stdin.isatty():
        print("تُضبط العبارة في طرفية تفاعلية بيد المالك وحده")
        return 2
    try:
        if _read(STORE) is not None:
            verify_phrase(getpass.getpass("العبارة الحالية: "))
        phrase = getpass.getpass("العبارة الجديدة: ")
        if phrase != getpass.getpass("أعدها: "):
            print("العبارتان غير متطابقتين")
            return 1
        save_phrase(phrase)
    except ApprovalRefusedError as exc:
        print(exc)
        return 1
    print("ضُبطت العبارة")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
