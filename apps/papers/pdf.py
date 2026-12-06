"""توليد PDF في الخادم: Chromium (عبر Playwright) يفتح صفحة الطباعة نفسها من واجهة Vue ويطبعها A4.

لا عارض ثانٍ للورقة: ما يراه المعلم على الشاشة هو ما يُطبع، وترقيم الصفحات من قواعد @page نفسها لكن بمحرك
واحد معروف بدل متصفح كل معلم. المهمة خلفية داخل عملية الويب (خيط واحد وطابور قصير) لأن التوليد ثوانٍ، وحالتها
وملفها في الكاش بمهلة قصيرة فيجيب أي عامل gunicorn الاستطلاع. صفحة الطباعة تقرأ حمولتها برمز موقّع قصير العمر
بلا جلسة، فلا تصل كوكي المعلم إلى المتصفح الخادمي.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import cache as memoize
from typing import Any

from django.conf import settings
from django.core import signing
from django.core.cache import cache

log = logging.getLogger(__name__)

TTL = 600  # ثوانٍ يبقى فيها الملف والحالة في الكاش
TOKEN_MAX_AGE = 300  # عمر رمز صفحة الطباعة
TOKEN_SALT = "papers.pdf.print"
RENDER_TIMEOUT_MS = 30_000
STALE_AFTER = 90  # مهمة لم تنتهِ بعد هذه الثواني فشل عاملها، فتُبلَّغ خطأً بدل انتظار بلا نهاية
WORKER_STALE_AFTER = 300  # مهمة عامل Celery (`register_job`) قد تنتظر دورها خلف باقات تُبنى
MAX_QUEUE = 4  # أقصى مهام بانتظار الخيط الواحد؛ فوقها يُطلب من المعلم المحاولة لاحقًا
BUSY = "الخادم مشغول بتوليد ملفات أخرى. حاول بعد قليل."
UNAVAILABLE = "توليد PDF في الخادم غير مفعّل هنا. استعمل «طباعة أو حفظ PDF» من المتصفح."
FAILED = "تعذر توليد الملف. حاول مرة أخرى، أو اطبع من المتصفح."
PAGINATION = "تعذّر ترتيب صفحات الطلاب للطباعة على الوجهين: أعد الطلب"


class BusyError(RuntimeError):
    pass


class UnavailableError(RuntimeError):
    pass


class PaginationError(RuntimeError):
    """جزء من ملف الطلاب لم تُعدّ صفحاته، أو ملف لا يطابق عدد صفحاته المنتظر: لا يُرتَّب للطباعة على الوجهين."""


def base_url() -> str:
    """عنوان الخادم نفسه كما يراه Chromium في الحاوية (الصحة تفحص localhost أيضًا، فهو في ALLOWED_HOSTS)."""
    configured = getattr(settings, "PDF_RENDER_BASE_URL", "") or os.environ.get("PDF_RENDER_BASE_URL", "")
    return configured.rstrip("/") or f"http://localhost:{os.environ.get('PORT', '8000')}"


@memoize
def available() -> bool:
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return False
    return True


@contextmanager
def _printer() -> Iterator[Callable[[str], bytes]]:
    """متصفح واحد بصفحة واحدة يطبع عنوانًا بعد عنوان: يفتح صفحة الطباعة وينتظر إشارة جاهزيتها (الخطوط والرياضيات)
    ثم يطبع A4 بخلفياتها."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        # لا رمل (sandbox) لأن الحاوية بلا user namespaces، والصفحة صفحتنا وحدها.
        browser = playwright.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        try:
            # خلف وكيل Railway يُعاد توجيه http إلى https؛ الطلب الداخلي يحمل الترويسة نفسها التي يحملها الوكيل.
            context = browser.new_context(extra_http_headers={"X-Forwarded-Proto": "https"}, locale="ar-QA")
            page = context.new_page()
            page.emulate_media(media="print")

            def print_url(url: str) -> bytes:
                page.goto(url, wait_until="networkidle", timeout=RENDER_TIMEOUT_MS)
                # بمحدِّد لا بنص JavaScript: `wait_for_function` يستعمل eval فتمنعه سياسة CSP وتفشل الطباعة
                page.wait_for_selector(
                    'html[data-print-ready="1"], html[data-print-ready="error"]',
                    state="attached",
                    timeout=RENDER_TIMEOUT_MS,
                )
                if page.get_attribute("html", "data-print-ready") == "error":
                    raise RuntimeError("print page reported an error")
                return page.pdf(format="A4", print_background=True, prefer_css_page_size=True)

            yield print_url
        finally:
            browser.close()


def render_pdf(url: str) -> bytes:
    """صفحة الطباعة بعنوانها في متصفح خاص بها."""
    with _printer() as print_url:
        return print_url(url)


@contextmanager
def _payload_url(payload: dict[str, Any]) -> Iterator[str]:
    """عنوان صفحة الطباعة لحمولة: الحمولة في الكاش المشترك مدة الطباعة وحدها برمز موقّع قصير العمر."""
    job_id = uuid.uuid4().hex
    cache.set(_key(job_id, "payload"), payload, TTL)
    try:
        token = signing.dumps({"job": job_id}, salt=TOKEN_SALT)
        yield f"{base_url()}/print/{token}"
    finally:
        cache.delete(_key(job_id, "payload"))


def render_payload(payload: dict[str, Any]) -> bytes:
    """PDF من حمولة طباعة داخل العملية المستدعية (مهمة Celery): صفحة الطباعة تقرأ الحمولة من خادم الويب. في خدمة
    العامل يلزم `PDF_RENDER_BASE_URL` بعنوان الويب وكاش Redis نفسه."""
    with _payload_url(payload) as url:
        return render_pdf(url)


def render_payloads(payloads: Iterable[dict[str, Any]]) -> list[bytes]:
    """ملف لكل حمولة بترتيبها في متصفح واحد: أرخص من `render_payload` لكل حمولة حين تكثر (عدّ صفحات أجزاء ملف)."""
    with _printer() as print_url:
        out = []
        for payload in payloads:
            with _payload_url(payload) as url:
                out.append(print_url(url))
        return out


def part_pages(parts: Sequence[dict[str, Any]]) -> list[int]:
    """صفحات كل جزء من ملف الطلاب (طالب يبدأ صفحة جديدة) مطبوعًا منفردًا بحمولته في متصفح واحد (`render_payloads`)،
    فعدده منفردًا عدده في الملف الكامل. PaginationError لجزء بلا صفحات. (Chromium لا يحترم `break-before: right`،
    فالطباعة على الوجهين تُرتَّب بالعدّ.)"""
    pages = [count_pages(single) for single in render_payloads(parts)]
    if not all(pages):
        raise PaginationError(PAGINATION)
    return pages


def duplex_blanks(pages: Sequence[int], *, followed: bool = False) -> tuple[list[bool], int]:
    """الطباعة على الوجهين (تقارير الأسبوع ونسخ الطلاب) من صفحات كل جزء (`part_pages`): صفحة فارغة عمدًا بعد كل جزء
    صفحاته فردية فيبدأ ما بعده ورقة جديدة، وبعد الأخير أيضًا إن تلاه شيء في الملف (`followed`: مفاتيح النسخ)، فلا يقع
    على ظهر ورقة طالب ما ليس له. يعيد (الفراغ بعد كل جزء، صفحات الأجزاء بفراغها). Word يبدأ القسم بصفحة فردية بنفسه."""
    blanks = [bool(count % 2) and (followed or index < len(pages) - 1) for index, count in enumerate(pages)]
    return blanks, sum(pages) + sum(blanks)


_PAGE_OBJECT = re.compile(rb"/Type\s*/Page(?![A-Za-z])")


def count_pages(data: bytes) -> int:
    """عدد صفحات ملف PDF من Chromium: كائنات الصفحات (‎/Type /Page‎) لا عقدة الشجرة (‎/Pages‎).
    تقدير للتقليب في المعاينة فقط؛ الصفر يعني «غير معروف» فيُعرض العارض بلا أزرار."""
    return len(_PAGE_OBJECT.findall(data))


def safe_filename(title: str, extension: str = "pdf") -> str:
    cleaned = re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title)).strip() or "ورقة"
    return f"{cleaned[:120]}.{extension}"


def _key(job_id: str, part: str = "") -> str:
    return f"papers:pdf:{job_id}:{part}" if part else f"papers:pdf:{job_id}"


_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="papers-pdf")
_lock = threading.Lock()
_queued = 0


def _submit(job_id: str) -> None:
    global _queued
    with _lock:
        if _queued >= MAX_QUEUE:
            raise BusyError(BUSY)
        _queued += 1
    _executor.submit(_run, job_id)


def _run(job_id: str) -> None:
    global _queued
    try:
        _render_job(job_id)
    finally:
        with _lock:
            _queued -= 1


def _render_job(job_id: str) -> None:
    meta = cache.get(_key(job_id))
    if meta:
        _render(job_id, meta)


def _render(job_id: str, meta: dict[str, Any], expected: int = 0) -> None:
    """يطبع حمولة المهمة المحفوظة في الكاش (PDF بصفحة الطباعة أو Word) ويضع الملف والحالة بجانبها. ومع `expected`
    (صفحات ملف رُتّب للوجهين بـ `duplex_blanks`) يُرفض الملف الذي يخالفه قبل أن يُحفظ، فلا يُنزَّل ملف تقع فيه صفحة
    طالب على ظهر ورقة غيره."""
    cache.set(_key(job_id), {**meta, "status": "running", "started": time.time()}, TTL)
    token = signing.dumps({"job": job_id}, salt=TOKEN_SALT)
    try:
        if meta.get("format") == "docx":
            from .word.builder import build_docx

            data = build_docx(cache.get(_key(job_id, "payload")))
        else:
            data = render_pdf(f"{base_url()}/print/{token}")
    except Exception:  # noqa: BLE001 — أي عطل في المتصفح يُبلَّغ للمعلم كرسالة واحدة ويُسجَّل كاملًا
        log.exception("pdf render failed for job %s", job_id)
        cache.set(_key(job_id), {**meta, "status": "error", "error": FAILED}, TTL)
        return
    pages = count_pages(data) if meta.get("format") != "docx" else 0
    if expected and pages != expected:
        log.error("job %s: %s pages, expected %s for duplex", job_id, pages, expected)
        cache.set(_key(job_id), {**meta, "status": "error", "error": PAGINATION}, TTL)
        return
    cache.set(_key(job_id, "file"), data, TTL)
    cache.set(_key(job_id), {**meta, "status": "done", "size": len(data), "pages": pages}, TTL)


def create_job(owner_id: int, payload: dict[str, Any], title: str, fmt: str = "pdf") -> dict[str, Any]:
    """يسجّل الحمولة والحالة ثم يسلّم المهمة للخيط الخلفي. يرفع UnavailableError أو BusyError.
    fmt: pdf (Chromium) أو docx (python-docx، لا يحتاج المتصفح)."""
    meta = _new_job(owner_id, title, fmt)
    job_id = meta["id"]
    cache.set(_key(job_id, "payload"), payload, TTL)
    cache.set(_key(job_id), meta, TTL)
    try:
        _submit(job_id)
    except BusyError:
        cache.delete_many([_key(job_id), _key(job_id, "payload")])
        raise
    return cache.get(_key(job_id)) or meta  # قد يكون الخيط أنهى المهمة قبل الرد


def _new_job(owner_id: int, title: str, fmt: str) -> dict[str, Any]:
    if fmt == "pdf" and not available():
        raise UnavailableError(UNAVAILABLE)
    return {
        "id": uuid.uuid4().hex,
        "owner": owner_id,
        "status": "queued",
        "error": "",
        "format": fmt,
        "filename": safe_filename(title, fmt),
        "created": time.time(),
    }


def register_job(owner_id: int, title: str, fmt: str = "pdf") -> dict[str, Any]:
    """مهمة تُبنى حمولتها في عامل Celery لا في طلب الويب (تقرأ القاعدة أو تتجاوز زمن الطلب): تُسجَّل حالتها وحدها
    فيستطلعها المعلم بمسارات /pdf نفسها، ويكملها العامل بـ `complete_job` أو `fail_job`. UnavailableError كـ create_job."""
    meta = {**_new_job(owner_id, title, fmt), "stale_after": WORKER_STALE_AFTER}
    cache.set(_key(meta["id"]), meta, TTL)
    return meta


def complete_job(job_id: str, payload: dict[str, Any], pages: int = 0) -> None:
    """يطبع حمولة مهمة مسجَّلة داخل العامل ثم يحذفها (قد تحمل أسماء طلاب)؛ الملف يبقى في الكاش مهلته وحدها.
    مهمة انتهت مهلتها لا تُطبع. و`pages` عدد صفحات PDF المنتظر من `duplex_blanks` (الصفر بلا فحص). idempotent:
    إعادتها تطبع الحمولة نفسها في المفتاح نفسه."""
    meta = cache.get(_key(job_id))
    if not meta:
        return
    cache.set(_key(job_id, "payload"), payload, TTL)
    try:
        _render(job_id, meta, pages)
    finally:
        cache.delete(_key(job_id, "payload"))


def fail_job(job_id: str, message: str = FAILED) -> None:
    """مهمة مسجَّلة لم تُبنَ حمولتها: رسالتها للمعلم (بلا بيان طالب)."""
    meta = cache.get(_key(job_id))
    if meta:
        cache.set(_key(job_id), {**meta, "status": "error", "error": message}, TTL)


def job_status(owner_id: int, job_id: str) -> dict[str, Any] | None:
    """حالة مهمة المالك نفسه؛ غيره لا يرى حتى وجودها."""
    meta = cache.get(_key(job_id))
    if not meta or meta["owner"] != owner_id:
        return None
    waited = time.time() - meta.get("started", meta["created"])
    if meta["status"] in ("queued", "running") and waited > meta.get("stale_after", STALE_AFTER):
        meta = {**meta, "status": "error", "error": FAILED}
        cache.set(_key(job_id), meta, TTL)
    return meta


def job_file(owner_id: int, job_id: str) -> tuple[bytes, str] | None:
    meta = job_status(owner_id, job_id)
    if not meta or meta["status"] != "done":
        return None
    data = cache.get(_key(job_id, "file"))
    return (data, meta["filename"]) if data else None


def payload_for_token(token: str) -> dict[str, Any] | None:
    """حمولة صفحة الطباعة برمزها الموقّع: صالح لدقائق ولمهمة قائمة فقط."""
    try:
        job_id = signing.loads(token, salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE)["job"]
    except (signing.BadSignature, KeyError, TypeError):
        return None
    return cache.get(_key(job_id, "payload"))
