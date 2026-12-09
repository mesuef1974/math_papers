"""ملف باقة الحصة المضغوط (المرحلة 3 من docs/lesson_package_plan.md): التحضير Word، والعرض، وPDF لكل ورقة، ومفتاح
واحد، وفهرس. يبنيه العامل ويضعه في تخزين الأصول، وبصمته بجانبه: تغيّر التحضير يجعله «قديمًا». لا بيانات طلاب.

ومع شعبة للمعلم اعتمد تهيئتها في الحصة (M5.2، `scope_of`) عرضها وتحضيرها بالتهيئة المعتمدة، ولمجلدها مكوّن من بصمة
أهدافها (`pins_digest`)؛ بلا شعبة أو بلا قرار معتمد النطاق والمجلد كما كانا حرفًا حرفًا."""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import Protocol

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractBaseUser
from django.core.cache import cache

from apps.assets.storage import Storage, StorageNotFoundError, get_storage
from apps.core.services import record_audit
from apps.papers import pdf
from apps.papers.domain.generators import generator_version
from apps.papers.selectors import print_profile

from . import non_lesson_package, selectors, services
from .domain.adaptive_prep import pins_digest
from .domain.calendar_engine import PlanningError
from .domain.lesson_package import sheet_sizes
from .domain.non_lesson import NonLessonPrep
from .domain.prep import prep_digest
from .prep_word import prep_docx, prep_filename

ZIP_CONTENT_TYPE = "application/zip"
ZIP_FILE, ZIP_STAMP = "package.zip", "digest"
LOCK_SECONDS = 600
STATE_SECONDS = 3600
BUSY = "الباقة قيد البناء"
FAILED = "تعذّر بناء الباقة"
INDEX_NAME = "فهرس الباقة.txt"
KEY_NAME = "مفتاح الإجابة.pdf"
ZIP_LAYOUT = 2  # يُرفع حين يتغير شكل الملف المضغوط فتصير الباقات المبنية سابقًا «قديمة»
_NET_CODE = re.compile(r"net::ERR_[A-Z_]+")


@contextmanager
def stage(name: str) -> Iterator[None]:
    """يَسِم الاستثناء بمرحلة البناء التي وقع فيها (الأعمق تغلب)."""
    try:
        yield
    except Exception as error:
        if not hasattr(error, "package_stage"):
            error.package_stage = name
        raise


def failure_detail(error: Exception, failed: str = FAILED) -> str:
    """المرحلة ونوع الخطأ ورمز الشبكة وحدها: نص الاستثناء قد يحمل رابط الطباعة برمزه الموقّع."""
    cause = type(error).__name__
    code = _NET_CODE.search(str(error))
    if code:
        cause = f"{cause} {code.group()}"
    return f"{failed} في مرحلة {getattr(error, 'package_stage', 'التجهيز')} ({cause})"


class PackageBusyError(PlanningError):
    """بناء آخر للملف نفسه جارٍ."""


@dataclass(frozen=True)
class PackageView:
    """ما يعرضه التطبيق قبل التنزيل: الأوراق وملاحظات الفهرس، وبصمة ما تُبنى منه."""

    sheets: tuple[str, ...]
    notes: tuple[str, ...]
    signature: str
    other: NonLessonPrep | None = None  # حصة غير الدرس: أوراقها المربوطة


class BuildScope(Protocol):
    """ما تحتاجه حالة البناء وقفله وتشغيله من نطاق ملف (الباقة، وحزمة البديل، وتقارير الأسبوع M9.2)."""

    @property
    def state_key(self) -> str: ...

    @property
    def busy(self) -> str: ...

    @property
    def failed(self) -> str: ...

    @property
    def target(self) -> str: ...


@dataclass(frozen=True)
class Scope:
    owner_id: int
    course: str
    lesson: str
    k: int
    section: str = ""  # شعبة المعلم حين تنطبق تهيئتها المعتمدة (M5.2)، وإلا فارغة
    warmup: str = ""  # بصمة أهدافها المعتمدة (`pins_digest`): مكوّن مجلد الباقة؛ فارغة فالمجلد كما كان

    @property
    def target(self) -> str:
        base = f"{self.course}/{self.lesson}/{self.k}"
        return f"{base}/{self.section}" if self.section else base

    @property
    def folder(self) -> str:
        parts = [self.owner_id, self.course, self.lesson, self.k, *([self.warmup] if self.warmup else [])]
        raw = json.dumps(parts, ensure_ascii=False)
        return f"packages/{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]}"

    @property
    def state_key(self) -> str:
        return f"lesson-package-state:{self.folder}"

    @property
    def busy(self) -> str:
        """رسالة البناء الجاري لملف هذا النطاق (والفشل بعدها): الباقة هنا، والحزمة في `cover_pack.CoverScope`."""
        return BUSY

    @property
    def failed(self) -> str:
        return FAILED


def scope_of[S: Scope](
    owner: AbstractBaseUser, course: str, lesson: str, k: int, section: str = "", *, kind: type[S] = Scope
) -> S:
    """نطاق ملف المعلم للحصة (`kind`: الباقة، أو `cover_pack.CoverScope` لحزمة المعلم البديل)، المصدر الواحد لمسارها
    ومهمتها: مع شعبة من شعبه اعتمد تهيئتها في الحصة الشعبة وبصمة أهدافها المعتمدة، وبلا شعبة أو بلا قرار معتمد (أو
    المرفوض، أو حصة غير الدرس) النطاق كما كان. `SectionNotOwnedError` لشعبة ليست للمعلم قبل أي قراءة أخرى. البصمة وحدها
    تفرّق المجلد: تغيّر التحضير أو العرض يغيّر بصمة الملف كما كان."""
    section = section.strip()[:40]
    digest = pins_digest(selectors.section_pins(owner, course, lesson, k, section)) if section else ""
    return kind(owner.pk, course, lesson, k, section if digest else "", digest)


def task_scope[S: Scope](
    owner_id: int, course: str, lesson: str, k: int, section: str = "", *, kind: type[S] = Scope
) -> S:
    """نطاق مهمة البناء: بلا شعبة من المعرّف وحده كما كان، ومع شعبة من `scope_of` كالمسار الذي أرسلها."""
    if not section:
        return kind(owner_id, course, lesson, k)
    return scope_of(get_user_model().objects.get(pk=owner_id), course, lesson, k, section, kind=kind)


def view(
    owner: AbstractBaseUser,
    course: str,
    lesson: str,
    k: int,
    *,
    preps: Sequence[selectors.PreparedPeriod] | None = None,
) -> PackageView:
    """باقة الحصة دون كتابة: من تحضير المعلم، أو من أوراق حصة غير الدرس. `PrepNotFoundError` لمجهولة. حصص المعلم
    (`preps`، أو تُبنى هنا) تُبنى مرة واحدة للحصة وأخواتها والعرض."""
    if selectors.non_lesson_sheet_of(course, lesson, k) is not None:
        return _non_lesson_view(owner, course, lesson, k)
    preps = selectors.owner_preps(course, owner) if preps is None else preps
    item = selectors.period_item(course, lesson, k, owner, preps=preps)
    siblings = [p for p in preps if p.prep.lesson == lesson]
    try:
        deck = services.prepare_deck(course, lesson, k, owner, preps=preps)
    except PlanningError:
        deck = ""  # العرض لا يُبنى بعد (مقاطع غير منشورة): نشرها لاحقًا يجعل الباقة قديمة
    package = selectors.period_package(item, siblings)
    # عدد بنود كل ورقة (قرار المالك 2026-12-09): نقص تملؤه المولّدات يجعل الملف قديمًا فيُبنى بلقطة جديدة
    parts = [prep_digest(item.prep), print_profile(owner), deck, sheet_sizes(package)]
    marks = selectors.plan_marks(course, lesson, item.period.week)
    if any(marks):  # بلا تأشير تبقى بصمة الباقات السابقة كما هي
        parts.append(marks)
    return PackageView(
        tuple(sheet.title for sheet in package.sheets),
        tuple(note.message for note in package.notes),
        _signature(parts),
    )


def entry_name(name: str) -> str:
    """اسم ملف داخل المضغوط يقبله ويندوز: عناوين الأوراق فيها «:» فيتعذر فكها."""
    stem, _, extension = name.rpartition(".")
    return pdf.safe_filename(stem, extension)


def _signature(parts: list) -> str:
    parts = [ZIP_LAYOUT, *parts]
    raw = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _non_lesson_view(owner: AbstractBaseUser, course: str, slug: str, k: int) -> PackageView:
    items = selectors.non_lesson_preps(course)
    prep = next(p.prep for p in items if p.prep.slug == slug and p.prep.k == k)
    notes = (prep.missing_paper,) if prep.missing_paper else ()
    if not prep.papers and not notes:
        notes = ("حصة بلا ورقة مولَّدة: الباقة تحضيرها وحده",)
    return PackageView(
        tuple(link.label for link in prep.papers),
        notes,
        _signature([asdict(prep), print_profile(owner), generator_version(course)]),
        prep,
    )


def deck_file(owner: AbstractBaseUser, scope: Scope, storage: Storage) -> tuple[bytes | None, str]:
    """ملف العرض أو سبب غيابه الدائم: الملف يُسلَّم دونه ويذكر الفهرس السبب. الدائم `PlanningError` (كمقاطع غير
    منشورة) و`StorageNotFoundError` (مقطع منشور بلا ملف). وغيرهما من أخطاء التخزين عابر يُفشل البناء في مرحلة «العرض»
    فلا يُحفظ ملف بلا عرض تحت بصمة مدخلاته فيبقى جاهزًا، ويعيده طلب المعلم."""
    try:
        key = services.build_period_deck_file(
            scope.course, scope.lesson, scope.k, storage, owner, scope.section
        )
        return storage.get(key), ""
    except (PlanningError, StorageNotFoundError) as error:
        reason = str(error) if isinstance(error, PlanningError) else "تعذّرت قراءته من التخزين"
        return None, f"العرض غير مرفق: {reason}"


def sheet_pdfs(payload: dict) -> list[tuple[str, bytes]]:
    """ملف PDF لكل ورقة ثم ملف المفتاح، بمحرك الطباعة القائم."""
    package = payload["package"]
    out = []
    for order, sheet in enumerate(package["sheets"], start=1):
        one = {**payload, "show_key": False, "package": {**package, "sheets": [sheet], "part": "sheets"}}
        out.append((f"{order}- {sheet['title']}.pdf", pdf.render_payload(one)))
    key = {**payload, "package": {**package, "part": "key"}}
    out.append((KEY_NAME, pdf.render_payload(key)))
    return out


def lesson_files(
    owner: AbstractBaseUser, scope: Scope, storage: Storage, kinds: Collection[str] | None = None
) -> tuple[list[tuple[str, bytes]], list[str]]:
    """عرض حصة الدرس وأوراقها ومفتاحها، وسبب غياب العرض إن غاب. `kinds`: أنواع الأوراق وحدها من لقطة الباقة نفسها
    (حزمة المعلم البديل)، والمفتاح لها وحدها؛ والفارغة عرض بلا أوراق ولا مفتاح."""
    payload = None
    if kinds is None or kinds:
        with stage("تجهيز الأوراق"):
            payload = services.lesson_package_payload(owner, scope.course, scope.lesson, scope.k)
            if kinds is not None:
                package = payload["package"]
                chosen = [sheet for sheet in package["sheets"] if sheet["kind"] in kinds]
                payload = {**payload, "package": {**package, "sheets": chosen}}
    with stage("العرض"):
        deck, missing = deck_file(owner, scope, storage)
    files = [] if deck is None else [(f"العرض {scope.lesson} الحصة {scope.k}.pptx", deck)]
    with stage("طباعة PDF"):
        pdfs = sheet_pdfs(payload) if payload and payload["package"]["sheets"] else []
    return files + pdfs, [missing] if missing else []


def other_files(other: NonLessonPrep, owner: AbstractBaseUser) -> tuple[list[tuple[str, bytes]], list[str]]:
    """أوراق حصة غير الدرس المربوطة PDF (لا عرض لها)، وما غاب منها."""
    with stage("تجهيز الأوراق"):
        payloads, missing = non_lesson_package.print_payloads(other, print_profile(owner))
    with stage("طباعة PDF"):
        return [(f"{name}.pdf", pdf.render_payload(payload)) for name, payload in payloads], list(missing)


def build(scope: Scope, *, storage: Storage | None = None) -> str:
    """يبني الملف المضغوط ويضعه في التخزين ويعيد مفتاحه. idempotent: البصمة نفسها لا تعيد بناءه."""
    storage = storage or get_storage()
    with locked(f"lesson-package:{scope.folder}"):
        owner = get_user_model().objects.get(pk=scope.owner_id)
        current = view(owner, scope.course, scope.lesson, scope.k)
        key, stamp = f"{scope.folder}/{ZIP_FILE}", f"{scope.folder}/{ZIP_STAMP}"
        if _stamp(storage, scope) == current.signature and storage.exists(key):
            return key
        with stage("ملف التحضير"):
            sheet = selectors.teacher_sheet(scope.course, scope.lesson, scope.k, owner, scope.section).sheet
            teacher = owner.get_full_name() or owner.get_username()
            files = [(prep_filename(sheet), prep_docx(sheet, teacher=teacher))]
        if current.other is None:
            more, missing = lesson_files(owner, scope, storage)
        else:
            more, missing = other_files(current.other, owner)
        files = [(entry_name(name), data) for name, data in files + more]
        data = zip_bytes(files, list(current.notes) + missing)
        # البصمة تُزال قبل الملف وتُكتب بعده: موت العامل بينهما يعيد البناء
        with stage("حفظ الملف"):
            storage.delete(stamp)
            storage.put(key, data, ZIP_CONTENT_TYPE)
            storage.put(stamp, current.signature.encode("ascii"), "text/plain")
    record_audit(action="package.build", actor=owner, target=scope.target, payload={"files": len(files)})
    return key


@contextmanager
def locked(name: str, busy: str = BUSY) -> Iterator[None]:
    """قفل بناء ملف واحد في الكاش المشترك: بناء ثانٍ للملف نفسه يرفع `PackageBusyError` برسالة `busy`."""
    if not cache.add(name, 1, LOCK_SECONDS):
        raise PackageBusyError(busy)
    try:
        yield
    finally:
        cache.delete(name)


def zip_bytes(files: list[tuple[str, bytes]], notes: list[str], index_name: str = INDEX_NAME) -> bytes:
    """الملف المضغوط: الملفات بأسمائها ثم الفهرس (أسماؤها ثم الملاحظات) بترميز يفتحه المفكرة."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files:
            archive.writestr(name, data)
        index = [name for name, _ in files] + notes
        archive.writestr(index_name, "\r\n".join(index).encode("utf-8-sig"))
    return buffer.getvalue()


def _stamp(storage: Storage, scope: Scope) -> str:
    key = f"{scope.folder}/{ZIP_STAMP}"
    return storage.get(key).decode("ascii") if storage.exists(key) else ""


def state(scope: Scope, signature: str, storage: Storage | None = None) -> tuple[str, str]:
    """(idle | pending | ready | stale | failed، السبب): الجاهز والقديم من التخزين، والجاري والفاشل من الكاش المشترك."""
    running = cached_state(scope)
    if running is not None:
        return running
    storage = storage or get_storage()
    stamp = _stamp(storage, scope)
    if not stamp or not storage.exists(f"{scope.folder}/{ZIP_FILE}"):
        return "idle", ""
    return ("ready" if stamp == signature else "stale"), ""


def cached_state(scope: BuildScope) -> tuple[str, str] | None:
    """البناء الجاري أو الفاشل من الكاش المشترك؛ None حين لا هذا ولا ذاك فالحالة من التخزين."""
    status, detail = cache.get(scope.state_key, ("", ""))
    if status == "pending":
        return "pending", scope.busy
    if status == "failed":
        return "failed", detail
    return None


def start(scope: BuildScope) -> bool:
    """يعلّم الباقة قيد البناء؛ False حين يكون بناؤها مطلوبًا فلا تُرسل مهمة ثانية."""
    return cache.add(scope.state_key, ("pending", ""), LOCK_SECONDS)


def clear_failure(scope: BuildScope) -> None:
    if cache.get(scope.state_key, ("", ""))[0] == "failed":
        cache.delete(scope.state_key)


def fail(scope: BuildScope, detail: str | None = None) -> None:
    """يسجّل فشل البناء برسالته، أو برسالة فشل ملف النطاق (`Scope.failed`) حين لا سبب أدق."""
    cache.set(scope.state_key, ("failed", scope.failed if detail is None else detail), STATE_SECONDS)


def run[S: BuildScope](scope: S, build_with: Callable[[S], str] | None = None) -> str:
    """`build` (أو `build_with` لملف آخر بحالته في الكاش كحزمة المعلم البديل) وتسجيل نتيجته: رسالة `PlanningError`
    تصل المعلم كما هي، وغيرها مرحلتها ونوعها."""
    try:
        key = (build_with or build)(scope)  # type: ignore[arg-type]  # بلا `build_with` النطاق `Scope`
    except PackageBusyError:
        raise
    except PlanningError as error:
        fail(scope, str(error))
        raise
    except Exception as error:
        fail(scope, failure_detail(error, scope.failed))
        raise
    cache.delete(scope.state_key)
    return key


def file(scope: Scope, storage: Storage | None = None) -> bytes | None:
    """الملف المكتمل (بصمته بجانبه) بمفتاح يشتقه الخادم وحده؛ القديم يُقدَّم ويعلّمه التطبيق قديمًا."""
    storage = storage or get_storage()
    key = f"{scope.folder}/{ZIP_FILE}"
    if not (_stamp(storage, scope) and storage.exists(key)):
        return None
    return storage.get(key)
