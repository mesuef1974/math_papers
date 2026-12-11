"""حزمة المعلم البديل (M6.1، قرار المالك 2026-12-05): ملف مضغوط واحد لمن يغطّي حصة المعلم.

فيه صفحة سير الحصة (Word، `domain.run_sheet`)، والعرض إن بُني، والورقة الصفية وبطاقة الخروج وما يذكره سير الحصة باسمه
(اختبار الدرس في آخر حصة الدرس، قرار المالك 2026-12-06) ومفتاحها (PDF) من لقطة باقة الحصة نفسها؛ ولحصة غير الدرس
أوراقها المربوطة بلا عرض. يطلبها المعلم لحصصه بنسخته من التحضير، ويرسلها لمن يغطّي.
ومع شعبة من شعبه اعتمد تهيئتها (M6.2، قرار المالك 2026-12-05) عرضها وسير حصتها بتهيئتها المعتمدة كباقتها.

مفتاح الملف مشتق من مدخلاته: بصمة باقة الحصة (التحضير وملف الطباعة والعرض وتأشير الخطة) وصفحة السير والمعلم والحصة.
فإعادة الطلب تجد الملف نفسه بلا بناء، وتغيّر أي مدخل مفتاح جديد لا يُقدَّم قبله ملف قديم؛ ومؤشر الحصة قائمة مفاتيحها
يُسجَّل فيها المفتاح قبل كتابة ملفه، ويُحذف ما سوى الحالي بعدها، فلا يبقى ملف لا يعرفه المؤشر ولو مات العامل بين
الكتابتين. البناء والحالة والقفل وتسجيل الفشل من `package_build` نفسه. لا بيانات طلاب.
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
from .domain.prep_sheet import PrepSheet
from .domain.run_sheet import RunSheet, left_out_note, mentioned_kinds, run_sheet
from .run_sheet_word import run_sheet_docx, run_sheet_filename

COVER_LAYOUT = 1  # يُرفع حين يتغير شكل الحزمة فتُبنى الحزم من جديد بمفاتيح جديدة
KINDS = (CLASSWORK, EXIT)  # أوراق كل حصة درس، ومعها ما يذكره سير الحصة باسمه (`mentioned_kinds`)
BUSY = "الحزمة قيد البناء"
FAILED = "تعذّر بناء الحزمة"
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

    @property
    def busy(self) -> str:
        return BUSY

    @property
    def failed(self) -> str:
        return FAILED


@dataclass(frozen=True)
class CoverView:
    """ما يعرضه التطبيق قبل التنزيل، ومفتاح الملف المشتق من مدخلاته."""

    sheets: tuple[str, ...]
    notes: tuple[str, ...]
    key: str
    run: RunSheet
    package: package_build.PackageView
    scope: CoverScope


def hand_outs_of(
    sheet: PrepSheet, package: package_build.PackageView
) -> tuple[list[tuple[str, str]], tuple[str, ...]]:
    """أوراق الحصة التي توزَّع (نوعها وعنوانها) من باقتها وملاحظاتها: المصدر الواحد لحزمة البديل ووضع الحصة."""
    if package.other is None:
        kinds = (*KINDS, *mentioned_kinds(sheet))
        hand_outs = [(kind, TITLES[kind]) for kind in kinds if TITLES[kind] in package.sheets]
        notes = tuple(  # والمذكور بلا ورقة في الباقة سطره «ليس في الحزمة» وحده
            f"{TITLES[kind]}: لا ورقة لها في هذه الحصة"
            for kind in KINDS
            if TITLES[kind] not in package.sheets
        )
        return hand_outs, notes
    return [("", title) for title in package.sheets], package.notes  # حصة غير الدرس: أوراقها المربوطة كلها


def view(owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str = "") -> CoverView:
    """الحزمة دون كتابة، ونطاقها المصدر الواحد لمفتاحها ومؤشرها وحالتها. `SectionNotOwnedError` لشعبة ليست للمعلم قبل
    أي قراءة أخرى، و`PrepNotFoundError` لحصة مجهولة. مع شعبة اعتمد تهيئتها (M6.2) عرضها وسير حصتها بتهيئتها المعتمدة
    ومجلدها ببصمة أهدافها كالباقة، وبلا شعبة أو بلا اعتماد كما كانت. حصص المعلم تُبنى مرة واحدة للباقة وورقة الحصة."""
    scope = package_build.scope_of(owner, course, lesson, k, section, kind=CoverScope)
    other = selectors.non_lesson_sheet_of(course, lesson, k)
    preps = None if other is not None else selectors.owner_preps(course, owner)
    package = package_build.view(owner, course, lesson, k, preps=preps)
    if other is None:
        sheet = selectors.teacher_sheet(course, lesson, k, owner, scope.section, preps=preps).sheet
    else:
        sheet = other
    hand_outs, notes = hand_outs_of(sheet, package)
    run = run_sheet(sheet, hand_outs)
    left_out = left_out_note(sheet, hand_outs)
    notes = notes + ((left_out,) if left_out else ())
    raw = json.dumps(
        [COVER_LAYOUT, scope.folder, package.signature, asdict(run)],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    signature = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return CoverView(
        tuple(title for _, title in hand_outs),
        notes,
        f"{scope.folder}/{signature[:40]}.zip",
        run,
        package,
        scope,
    )


def _pointed(storage: Storage, scope: CoverScope) -> list[str]:
    """مفاتيح ملفات الحصة في المؤشر: المكتوبة والتي بدأت كتابتها، والحالي آخرها."""
    pointer = f"{scope.folder}/{POINTER}"
    if not storage.exists(pointer):
        return []
    return [line for line in storage.get(pointer).decode("utf-8").splitlines() if line]


def _point(storage: Storage, scope: CoverScope, keys: list[str]) -> None:
    storage.put(f"{scope.folder}/{POINTER}", "\n".join(keys).encode("utf-8"), "text/plain")


def _remember(storage: Storage, scope: CoverScope, key: str) -> None:
    """يسجّل المفتاح في المؤشر قبل كتابة ملفه: موت العامل بعدها لا يترك ملفًا لا يعرفه المؤشر."""
    keys = _pointed(storage, scope)
    if key not in keys:
        _point(storage, scope, [*keys, key])


def _settle(storage: Storage, scope: CoverScope, key: str) -> None:
    """يحذف ملفات الحصة سوى `key` ثم يقلّص المؤشر إليه؛ ما لم يُحذف لموت العامل يبقى في المؤشر فيحذفه البناء التالي.
    وموته بين كتابة الملف وهذا يجعل الحالة «جاهزة» فلا يُبنى ثانية، فيبقى السابق حتى أول بناء لمدخلات أخرى."""
    keys = _pointed(storage, scope)
    for old in keys:
        if old != key and storage.exists(old):
            storage.delete(old)
    if keys != [key]:
        _point(storage, scope, [key])


def build(scope: CoverScope, *, storage: Storage | None = None) -> str:
    """يبني الملف المضغوط ويضعه في التخزين ويعيد مفتاحه. idempotent: المفتاح الموجود لا يُبنى ثانية. النطاق يُشتق
    ثانية من شعبته (`view`)، والمؤشر والعرض والمفتاح من المشتق وحده فلا يفترق مجلد الملف عن مجلد مؤشره."""
    storage = storage or get_storage()
    started = time.monotonic()
    with package_build.locked(f"cover-pack:{scope.folder}", scope.busy):
        owner = get_user_model().objects.get(pk=scope.owner_id)
        current = view(owner, scope.course, scope.lesson, scope.k, scope.section)
        here = current.scope
        if storage.exists(current.key):
            _settle(storage, here, current.key)
            return current.key
        with package_build.stage("صفحة سير الحصة"):
            files = [(run_sheet_filename(current.run), run_sheet_docx(current.run))]
        if current.package.other is None:
            kinds = [kind for kind, title in TITLES.items() if title in current.sheets]
            more, missing = package_build.lesson_files(owner, here, storage, kinds)
        else:
            more, missing = package_build.other_files(current.package.other, owner)
        files = [(package_build.entry_name(name), data) for name, data in files + more]
        data = package_build.zip_bytes(files, list(current.notes) + missing, INDEX_NAME)
        with package_build.stage("حفظ الملف"):
            _remember(storage, here, current.key)
            storage.put(current.key, data, package_build.ZIP_CONTENT_TYPE)
            _settle(storage, here, current.key)
    seconds = round(time.monotonic() - started, 1)
    record_audit(
        action="cover.build",
        actor=owner,
        target=here.target,
        payload={"files": len(files), "seconds": seconds},
    )
    return current.key


def state(scope: CoverScope, current: CoverView, storage: Storage | None = None) -> tuple[str, str]:
    """(idle | pending | ready | failed، السبب): الجاهز ملف مفتاح المدخلات الحالية، والجاري والفاشل من الكاش."""
    running = package_build.cached_state(scope)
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
