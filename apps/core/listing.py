"""قراءة محتوى المجلدات بلا ابتلاع لأخطاء النظام: المصدر الواحد لكل ما يعدّد ملفات المقررات والتقاويم والمقاطع.

`Path.glob` و`rglob` في بايثون 3.12 تبتلعان كل `OSError` من قراءة مجلد (`pathlib._WildcardSelector`:
`except OSError: pass`)، فمجلد تتعذّر قراءته لحظةً (نقص موارد النظام تحت ضغط) يسقط من القائمة بلا خطأ:
مقرر يختفي من `source_slugs`، أو دروس من مقرر، أو تقويم سنة. هنا يُرفع الخطأ نفسه. والمجلد الغائب
قائمة فارغة كما كان (`is_dir` لا يبتلع إلا أخطاء الغياب). خالص بلا Django.
"""

from __future__ import annotations

import os
from fnmatch import fnmatch
from pathlib import Path


def _raise(error: OSError) -> None:
    raise error


def _entries(directory: Path) -> list[os.DirEntry]:
    if not directory.is_dir():
        return []
    with os.scandir(directory) as entries:
        return list(entries)


def files(directory: Path, pattern: str) -> list[Path]:
    """ما يطابق النمط في المجلد نفسه، مرتّبًا (بديل `sorted(directory.glob(pattern))` لنمط بلا مجلدات)."""
    return sorted(directory / entry.name for entry in _entries(directory) if fnmatch(entry.name, pattern))


def marked_dirs(root: Path, marker: str) -> list[Path]:
    """المجلدات الفرعية التي فيها الملف `marker`، مرتّبة (بديل `root.glob(f"*/{marker}")`)."""
    return sorted(
        root / entry.name
        for entry in _entries(root)
        if entry.is_dir() and (root / entry.name / marker).is_file()
    )


def tree(directory: Path, pattern: str) -> list[Path]:
    """ما يطابق النمط في المجلد وكل ما تحته، مرتّبًا (بديل `sorted(directory.rglob(pattern))`)."""
    if not directory.is_dir():
        return []
    return sorted(
        Path(base) / name
        for base, _dirs, names in os.walk(directory, onerror=_raise)
        for name in names
        if fnmatch(name, pattern)
    )
