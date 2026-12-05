"""حزمة المعلم البديل (M6.1، قرار المالك 2026-12-05): ملف مضغوط واحد لمن يغطّي حصة المعلم.

فيه صفحة سير الحصة (Word، `domain.run_sheet`)، والعرض إن بُني، والورقة الصفية وبطاقة الخروج ومفتاحهما (PDF) من لقطة
باقة الحصة نفسها؛ ولحصة غير الدرس أوراقها المربوطة بلا عرض. يطلبها المعلم لحصصه بنسخته من التحضير، ويرسلها لمن يغطّي.

مفتاح الملف مشتق من مدخلاته: بصمة باقة الحصة (التحضير وملف الطباعة والعرض وتأشير الخطة) وصفحة السير والمعلم والحصة.
فإعادة الطلب تجد الملف نفسه بلا بناء، وتغيّر أي مدخل مفتاح جديد لا يُقدَّم قبله ملف قديم؛ ومؤشر الحصة يحذف ملفها
السابق بعد كتابة الجديد. البناء والحالة والقفل وتسجيل الفشل من `package_build` نفسه. لا بيانات طلاب.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractBaseUser

from apps.assets.storage import Storage, get_storage
from apps.core.services import record_audit

from . import package_build, selectors
from .domain.lesson_package import CLASSWORK, EXIT, TITLES
from .domain.run_sheet import RunSheet, run_sheet
from .run_sheet_word import run_sheet_docx, run_sheet_filename

COVER_LAYOUT = 1  # يُرفع حين يتغير شكل الحزمة فتُبنى الحزم من جديد بمفاتيح جديدة
KINDS = (CLASSWORK, EXIT)
BUSY = "الحزمة قيد البناء"
INDEX_NAME = "فهرس الحزمة.txt"
POINTER = "current"


@dataclass(frozen=True)
class CoverScope(package_build.Scope):
    """حصة المعلم نفسها بمجلد وحالة غير مجلد باقتها وحالتها."""

    @property
    def folder(self) -> str:
        return "cover/" + super().folder.split("/", 1)[1]

    @property
    def state_key(self) -> str:
        return f"cover-pack-state:{self.folder}"


@dataclass(frozen=True)
class CoverView:
    """ما يعرضه التطبيق قبل التنزيل، ومفتاح الملف المشتق من مدخلاته."""

    sheets: tuple[str, ...]
    notes: tuple[str, ...]
    key: str
    run: RunSheet
    package: package_build.PackageView


def view(owner: AbstractBaseUser, course: str, lesson: str, k: int) -> CoverView:
    """الحزمة دون كتابة. `PrepNotFoundError` لحصة مجهولة."""
    package = package_build.view(owner, course, lesson, k)
    sheet = selectors.teacher_sheet(course, lesson, k, owner).sheet
    if package.other is None:
        hand_outs = [(kind, TITLES[kind]) for kind in KINDS if TITLES[kind] in package.sheets]
        notes = tuple(
            f"{TITLES[kind]}: لا ورقة لها في هذه الحصة"
            for kind in KINDS
            if TITLES[kind] not in package.sheets
        )
    else:  # حصة غير الدرس: أوراقها المربوطة كلها
        hand_outs = [("", title) for title in package.sheets]
        notes = package.notes
    run = run_sheet(sheet, hand_outs)
    scope = CoverScope(owner.pk, course, lesson, k)
    raw = json.dumps(
        [COVER_LAYOUT, scope.folder, package.signature, asdict(run)],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    signature = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return CoverView(
        tuple(title for _, title in hand_outs), notes, f"{scope.folder}/{signature[:40]}.zip", run, package
    )


def _settle(storage: Storage, scope: CoverScope, key: str) -> None:
    """يجعل `key` ملف الحصة الحالي ويحذف سابقه؛ يُعاد بلا ضرر بعد موت العامل بين الكتابتين."""
    pointer = f"{scope.folder}/{POINTER}"
    previous = storage.get(pointer).decode("utf-8") if storage.exists(pointer) else ""
    if previous == key:
        return
    storage.put(pointer, key.encode("utf-8"), "text/plain")
    if previous and storage.exists(previous):
        storage.delete(previous)


def build(scope: CoverScope, *, storage: Storage | None = None) -> str:
    """يبني الملف المضغوط ويضعه في التخزين ويعيد مفتاحه. idempotent: المفتاح الموجود لا يُبنى ثانية."""
    storage = storage or get_storage()
    started = time.monotonic()
    with package_build.locked(f"cover-pack:{scope.folder}", BUSY):
        owner = get_user_model().objects.get(pk=scope.owner_id)
        current = view(owner, scope.course, scope.lesson, scope.k)
        if storage.exists(current.key):
            _settle(storage, scope, current.key)
            return current.key
        with package_build.stage("صفحة سير الحصة"):
            files = [(run_sheet_filename(current.run), run_sheet_docx(current.run))]
        if current.package.other is None:
            kinds = [kind for kind in KINDS if TITLES[kind] in current.sheets]
            more, missing = package_build.lesson_files(owner, scope, storage, kinds)
        else:
            more, missing = package_build.other_files(current.package.other, owner)
        files = [(package_build.entry_name(name), data) for name, data in files + more]
        data = package_build.zip_bytes(files, list(current.notes) + missing, INDEX_NAME)
        with package_build.stage("حفظ الملف"):
            storage.put(current.key, data, package_build.ZIP_CONTENT_TYPE)
            _settle(storage, scope, current.key)
    seconds = round(time.monotonic() - started, 1)
    record_audit(
        action="cover.build",
        actor=owner,
        target=scope.target,
        payload={"files": len(files), "seconds": seconds},
    )
    return current.key


def state(scope: CoverScope, current: CoverView, storage: Storage | None = None) -> tuple[str, str]:
    """(idle | pending | ready | failed، السبب): الجاهز ملف مفتاح المدخلات الحالية، والجاري والفاشل من الكاش."""
    running = package_build.cached_state(scope, BUSY)
    if running is not None:
        return running
    storage = storage or get_storage()
    return ("ready" if storage.exists(current.key) else "idle"), ""


def file(current: CoverView, storage: Storage | None = None) -> bytes | None:
    """ملف مدخلات الحصة الحالية وحده بمفتاح يشتقه الخادم؛ لا يُقدَّم ملف مدخلات قديمة."""
    storage = storage or get_storage()
    return storage.get(current.key) if storage.exists(current.key) else None


def run(scope: CoverScope) -> str:
    """البناء وتسجيل نتيجته في الكاش كباقة الحصة (`package_build.run`)."""
    return package_build.run(scope, build)
