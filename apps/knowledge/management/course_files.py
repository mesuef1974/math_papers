"""قراءة ملفات المقرر والكتاب وكتابتها للأوامر التي تكتب في مجلد المقرر (`init_course_lessons` و`write_example_skills`
و`write_terms`): مصدر واحد بدل استيراد دوال خاصة من أمر إلى أمر. رسائل الخطأ موضع وسبب بلا قيمة المدخل.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from django.core.management.base import CommandError
from pydantic import ValidationError


def read_json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CommandError(f"{what} غير موجود أو غير صالح: {path.name}") from error


def error_reason(error: Exception) -> str:
    """سبب الخطأ بلا قيمة المدخل: `str(ValidationError)` في pydantic يحمل `input_value`، وقد يكون عنوان مقرر أو درس."""
    if isinstance(error, ValidationError):
        return "؛ ".join(
            f"{'.'.join(map(str, item['loc']))}: {item['msg']}"
            for item in error.errors(include_input=False, include_url=False)
        )
    return str(error)


def dump_json(data: Any, indent: int) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=indent) + "\n").encode("utf-8")


def write_atomic(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(payload)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
