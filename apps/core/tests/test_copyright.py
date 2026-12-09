"""سطر الحقوق في كل مُخرَج (قرار المالك 2026-12-09): «© قسم الرياضيات» بلا اسم شخص ولا رقم هاتف.

مصدران لا ثالث لهما: `COPYRIGHT_NAME` في `apps/papers/word/builder.py` (Word والعروض والخطة الفصلية)
ونظيره في الواجهة `frontend/src/utils/brand.ts` (الطباعة وPDF). يحرس هذا الملف تطابقهما، وألّا يعود الاسم
القديم أو الرقم إلى أي ملف في المستودع (عدا سجل الدفتر التاريخي وهذا الملف).
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from apps.papers.word.builder import COPYRIGHT_NAME
from apps.planning import plan_docx, pptx_export

ROOT = Path(__file__).resolve().parents[3]
RETIRED = ("سفيان مسيف", "55296286")  # ما كان في سطر الحقوق قبل القرار
EXEMPT = ("automation/ledger/", "apps/core/tests/test_copyright.py")
TEXT_SUFFIXES = {
    ".py",
    ".ts",
    ".vue",
    ".css",
    ".html",
    ".md",
    ".json",
    ".yaml",
    ".yml",
    ".txt",
    ".js",
    ".toml",
}


def _tracked_files() -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True
        ).stdout
        names = out.splitlines()
    except (OSError, subprocess.CalledProcessError):
        names = [str(p.relative_to(ROOT)).replace("\\", "/") for p in ROOT.rglob("*") if p.is_file()]
    return [
        ROOT / name
        for name in names
        if Path(name).suffix in TEXT_SUFFIXES
        and not name.startswith(EXEMPT)
        and "node_modules/" not in name
        and (ROOT / name).is_file()
    ]


def test_copyright_is_the_department():
    assert COPYRIGHT_NAME == "قسم الرياضيات"
    assert plan_docx.COPYRIGHT == f"© {COPYRIGHT_NAME}"
    assert pptx_export.COPYRIGHT_NAME is COPYRIGHT_NAME


def test_frontend_copyright_matches_the_server():
    brand = (ROOT / "frontend/src/utils/brand.ts").read_text(encoding="utf-8")
    assert re.findall(r'export const COPYRIGHT_NAME = "([^"]+)";', brand) == [COPYRIGHT_NAME]
    assert "PHONE" not in brand


def test_no_personal_name_or_phone_anywhere():
    files = _tracked_files()
    assert len(files) > 100  # المسح يرى المستودع فعلًا
    offenders = [
        f"{path.relative_to(ROOT)}: {needle}"
        for path in files
        for needle in RETIRED
        if needle in path.read_text(encoding="utf-8", errors="ignore")
    ]
    assert not offenders, offenders
    assert not (ROOT / "apps/papers/word/assets/phone.png").exists()
