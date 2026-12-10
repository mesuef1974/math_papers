#!/usr/bin/env python3
"""شريط تقدم حي لـ pytest في الطرفية، مع pytest-xdist وبدونه.

    python scripts/pytest_progress.py apps/planning apps/papers         ما بعد اسم الملف يُمرَّر إلى pytest كما هو
    python scripts/pytest_progress.py -n 0 apps/papers/tests/test_x.py  بلا عمّال
    python scripts/pytest_progress.py --json out.json apps/knowledge   ملخص JSON حين ينتهي التشغيل (لمن ينتظره آليًا)

يضيف -q، و-n auto إن كان xdist مثبتًا ولم يُذكر -n أو --pdb. قاعدة البيانات من البيئة كما في pytest نفسه
(وصفة الاختبار المحلية: DATABASE_URL=sqlite:///test.db). مع -v أو --collect-only يعمل pytest كما هو بلا شريط.

في الطرفية سطر واحد يتجدد: تهيئة العمّال وتجميعهم بدوّار وزمن، ثم الشريط بالنسبة والعدد والناجح والفاشل
والمتجاوز والسرعة والمنقضي والمتبقي وآخر ملف، وكل فشل يُطبع فوقه فور وقوعه، وتحت Windows Terminal يُرسل
تسلسل OSC 9;4 لتقدم التبويب وشريط المهام. خارج الطرفية (أنبوب أو CI) سطر عند كل عُشر وسطر لكل فشل، بلا محارف تحكم.
يُعدّ الاختبار مرة واحدة عند تقرير تفكيكه، وفاشلًا إن فشلت أي مرحلة منه، فلا يبقى الشريط دون 100% ولا يخضرّ
تشغيل فشل تفكيك فيه. والخطأ الداخلي في عامل (نفاد الذاكرة) يُضيع اختباره ويُنهي pytest التشغيل بنجاح، فيخرج المشغّل
بـ 3 وسطر بعدد ما لم يُبلَّغ، ويمحو الشريط قبل سطور INTERNALERROR. السرعة من آخر 30 ثانية من النتائج لا من بدء التشغيل، فلا تُحسب تهيئة العمّال زمن اختبار.
نص السطر رموز وأرقام وكلمات إنجليزية قصيرة: الطرفيات لا تصل الحروف العربية ولا تعرضها من اليمين.
"""

from __future__ import annotations

import atexit
import importlib.util
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

REFRESH = 0.1  # أقل فاصل بين رسمتين متتاليتين (ثانية)
TICK = 0.25  # تحديث الدوّار والزمن حين لا ينتهي اختبار (مع xdist وحده)
RATE_WINDOW = 30.0  # نافذة السرعة المنزلقة (ثانية)
MIN_RATE_SPAN = 1.0  # لا سرعة من نتائج أقرب من هذا
MIN_BAR, MAX_BAR = 10, 40
MIN_CURRENT = 12  # أقل عرض يُعرض فيه آخر ملف
PLAIN_STEP = 10  # المئوية بين سطرين خارج الطرفية
SLOWEST = 5  # عدد أبطأ الملفات في الملخص
SLOWEST_AFTER = 60.0  # لا ملخص لأبطأ الملفات في تشغيل أقصر من هذا (ثانية)

PASSED, SKIPPED, FAILED, ERROR = "passed", "skipped", "failed", "error"
PHASES = ("setup", "call", "teardown")

CLEAR_EOL = "\x1b[K"
HIDE_CURSOR, SHOW_CURSOR = "\x1b[?25l", "\x1b[?25h"


@dataclass(frozen=True)
class Glyphs:
    full: str
    empty: str
    ok: str
    fail: str
    skip: str
    ellipsis: str
    spinner: str


UNICODE = Glyphs("█", "░", "✓", "✗", "↷", "…", "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏")
ASCII = Glyphs("#", "-", "+", "x", "s", "~", "|/-\\")


def pick_glyphs(encoding: str | None) -> Glyphs:
    """رموز يقدر ترميز المخرج على كتابتها: أنبوب cp1252 في ويندوز لا يكتب █ ولا ✓."""
    sample = "".join(getattr(UNICODE, name) for name in UNICODE.__dataclass_fields__)
    try:
        sample.encode(encoding or "ascii")
    except (LookupError, UnicodeEncodeError):
        return ASCII
    return UNICODE


def fmt_duration(seconds: float) -> str:
    total = int(max(0.0, round(seconds)))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def truncate_left(text: str, size: int, ellipsis: str) -> str:
    """يقصّ من اليسار فيبقى آخر المسار، وهو اسم الملف."""
    if len(text) <= size:
        return text
    if size <= len(ellipsis):
        return text[len(text) - size :] if size > 0 else ""
    return ellipsis + text[len(text) - (size - len(ellipsis)) :]


@dataclass(frozen=True)
class Snapshot:
    done: int
    total: int
    passed: int
    failed: int  # الفاشل وخطأ التهيئة أو التفكيك أو انهيار العامل
    skipped: int
    elapsed: float
    rate: float | None  # اختبار في الثانية
    current: str = ""
    running: bool = True  # السطر الأخير بلا متبقٍّ ولو توقف التشغيل قبل آخر اختبار

    @property
    def fraction(self) -> float:
        return min(1.0, self.done / self.total) if self.total else 0.0

    @property
    def eta(self) -> float | None:
        if not self.running or not self.rate or not self.total or self.done >= self.total:
            return None
        return (self.total - self.done) / self.rate


def status_fields(snap: Snapshot, glyphs: Glyphs) -> list[tuple[int, str]]:
    """حقول الحالة بترتيبها، ولكل حقل أولوية: الأصغر يُحذف أولًا حين يضيق العرض."""
    eta = snap.eta
    fields = [
        (9, f"{snap.fraction:6.1%}"),
        (8, f"{snap.done}/{snap.total}"),
        (7, f"{glyphs.ok}{snap.passed}"),
        (9, f"{glyphs.fail}{snap.failed}"),
        (4, f"{glyphs.skip}{snap.skipped}" if snap.skipped else ""),
        (2, f"{snap.rate:.1f}/s" if snap.rate else ""),
        (5, fmt_duration(snap.elapsed)),
        (6, f"eta {fmt_duration(eta)}" if eta is not None else ""),
    ]
    return [(priority, text) for priority, text in fields if text]


def join_fields(fields: list[str]) -> str:
    return (" " + "  ".join(fields)) if fields else ""


@dataclass(frozen=True)
class Line:
    filled: int
    empty: int
    fields: tuple[str, ...]
    current: str

    @property
    def status(self) -> str:
        return join_fields(list(self.fields))

    @property
    def width(self) -> int:
        return 2 + self.filled + self.empty + len(self.status) + len(self.current)


def layout(snap: Snapshot, width: int, glyphs: Glyphs) -> Line:
    """يوزّع عرض السطر «[شريط] الحالة  آخر ملف» بلا تجاوز width: يحذف الأقل أولوية حين يضيق، ثم يقصّ."""
    width = max(width, 2)
    fields = status_fields(snap, glyphs)
    while len(fields) > 1 and 2 + MIN_BAR + len(join_fields([t for _, t in fields])) > width:
        fields.remove(min(fields, key=lambda field: field[0]))
    texts = [text for _, text in fields]
    bar = min(MAX_BAR, width - 2 - len(join_fields(texts)))
    if bar < MIN_BAR:
        bar = max(0, min(MIN_BAR, width - 2))
        room = width - 2 - bar
        texts = [join_fields(texts)[1 : max(0, room)]] if room > 1 else []
    filled = min(bar, int(bar * snap.fraction))
    room = width - 2 - bar - len(join_fields(texts))
    current = ""
    if snap.current and room >= MIN_CURRENT + 2:
        current = "  " + truncate_left(snap.current, room - 2, glyphs.ellipsis)
    return Line(filled, bar - filled, tuple(texts), current)


def phase_text(workers: int, ready: int, collected: int, tests: int) -> str:
    """ما يجري قبل أول نتيجة: تهيئة العمّال وتجميعهم مع xdist، والتجميع بدونه."""
    if workers:
        text = f"workers {min(ready, workers)}/{workers}  collected {min(collected, workers)}/{workers}"
        return text + (f"  {tests} tests" if tests else "")
    return f"collecting {tests} tests"


class RateMeter:
    """سرعة النتائج من نافذة منزلقة، وقبل امتلائها من أول نتيجة لا من بدء التشغيل."""

    def __init__(self, window: float = RATE_WINDOW) -> None:
        self.window = window
        self.samples: deque[tuple[float, int]] = deque()

    def add(self, now: float, done: int) -> None:
        self.samples.append((now, done))
        while len(self.samples) > 2 and now - self.samples[1][0] >= self.window:
            self.samples.popleft()

    def rate(self) -> float | None:
        if len(self.samples) < 2:
            return None
        (t0, d0), (t1, d1) = self.samples[0], self.samples[-1]
        if t1 - t0 < MIN_RATE_SPAN:
            return None
        return (d1 - d0) / (t1 - t0)


def phase_outcome(report: pytest.TestReport) -> str | None:
    """نتيجة المرحلة وحدها: None للمرحلة الناجحة التي لا تحدد نتيجة الاختبار."""
    if report.failed:
        return FAILED if report.when == "call" or report.when not in PHASES else ERROR
    if report.skipped:
        return SKIPPED
    return PASSED if report.when == "call" else None


SEVERITY = {None: 0, PASSED: 1, SKIPPED: 2, ERROR: 3, FAILED: 4}


class Tally:
    """يعدّ كل اختبار مرة واحدة حين ينتهي (تقرير التفكيك أو انهيار العامل)، بأشد نتائج مراحله."""

    def __init__(self) -> None:
        self.pending: dict[str, str | None] = {}
        self.counts = dict.fromkeys((PASSED, SKIPPED, FAILED, ERROR), 0)
        self.done = 0

    def add(self, report: pytest.TestReport) -> str | None:
        """يعيد نتيجة الاختبار إن انتهى بهذا التقرير، وإلا None."""
        outcome = phase_outcome(report)
        previous = self.pending.get(report.nodeid)
        worst = outcome if SEVERITY[outcome] > SEVERITY[previous] else previous
        if report.when in ("setup", "call"):
            self.pending[report.nodeid] = worst
            return None
        self.pending.pop(report.nodeid, None)
        final = worst or PASSED
        self.counts[final] += 1
        self.done += 1
        return final

    @property
    def broken(self) -> int:
        return self.counts[FAILED] + self.counts[ERROR]


def terminal_width() -> int:
    return max(20, shutil.get_terminal_size((80, 24)).columns - 1)


class ProgressReporter:
    """إضافة pytest ترسم التقدم من تقارير الاختبارات في المتحكّم (مع xdist تصله تقارير العمّال)."""

    def __init__(self, json_path: Path | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        self.json_path = json_path
        self.clock = clock
        self.start = clock()
        self.lock = threading.RLock()
        self.reporter = None
        self.active = self.tty = self.markup = self.osc = False
        self.glyphs = ASCII
        self.encoding = "ascii"
        self.suppress = False
        self.ready = False  # التجميع اكتمل والعدد نهائي
        self.total = 0
        self.workers = 0
        self.ready_nodes: set[str] = set()
        self.collected_nodes: set[str] = set()
        self.collected = 0
        self.tally = Tally()
        self.failures: list[str] = []
        self.durations: dict[str, float] = {}
        self.current = ""
        self.meter = RateMeter()
        self.last_draw = float("-inf")
        self.last_step = -1
        self.last_plain_done = -1
        self.last_osc: str | None = None
        self.cursor_hidden = False
        self.drawn = False
        self.finished = False
        self.interrupted = False
        self.internal_error = False
        self.exitstatus: int | None = None
        self._stop = threading.Event()
        self._ticker: threading.Thread | None = None

    # ---- إعداد ----

    @pytest.hookimpl(trylast=True)  # بعد أن يسجّل pytest مراسل الطرفية
    def pytest_configure(self, config: pytest.Config) -> None:
        reporter = config.pluginmanager.getplugin("terminalreporter")
        if reporter is None or config.option.verbose > 0 or config.option.collectonly:
            return
        self.reporter = reporter
        self.active = self.suppress = True
        isatty = reporter.isatty  # دالة منذ pytest 8 (CallableBool)، وقيمة قبله
        self.tty = bool(isatty() if callable(isatty) else isatty)
        self.markup = self.tty and bool(reporter.hasmarkup)
        self.osc = self.markup and bool(os.environ.get("WT_SESSION"))
        self.encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        self.glyphs = pick_glyphs(self.encoding)
        atexit.register(self._restore_terminal)

    @pytest.hookimpl(tryfirst=True)
    def pytest_sessionstart(self, session: pytest.Session) -> None:
        if self.active:
            silence_xdist_status(session.config)

    # ---- التهيئة والتجميع ----

    @pytest.hookimpl(trylast=True, optionalhook=True)
    def pytest_xdist_setupnodes(self, config: pytest.Config, specs) -> None:
        self.workers = len(specs)
        if self.active and self.tty:
            self._start_ticker()
        self._draw(force=True)

    @pytest.hookimpl(trylast=True, optionalhook=True)
    def pytest_testnodeready(self, node) -> None:
        self.ready_nodes.add(node.gateway.id)
        self._draw(force=True)

    @pytest.hookimpl(optionalhook=True)
    def pytest_xdist_node_collection_finished(self, node, ids) -> None:
        with self.lock:
            self.collected_nodes.add(node.gateway.id)
            self.total = max(self.total, len(ids))
            complete = len(self.collected_nodes) >= self.workers
            if complete and not self.ready and self.active and self.tty and not self.finished:
                # سطر التهيئة يبقى سجلًا بعلامة اكتمالها: xdist ينهيه بسطر جديد، والشريط يبدأ تحته
                self._render_tty(self.clock(), final=True)
                self.last_draw = self.clock()
            if complete:
                self._begin_running()
        if not complete:
            self._draw(force=True)

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        if report.passed:
            self.collected += sum(isinstance(node, pytest.Item) for node in report.result)
            self._draw()

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        if session.items:
            with self.lock:
                self.total = len(session.items)
                self._begin_running()
            self._draw(force=True)

    def _begin_running(self) -> None:
        if not self.ready:
            self.ready = True
            if self.active and not self.tty:
                self._write_line(
                    f"collected {self.total} tests" + (f" on {self.workers} workers" if self.workers else "")
                )

    # ---- النتائج ----

    @pytest.hookimpl(tryfirst=True)
    def pytest_report_teststatus(self, report: pytest.TestReport, config: pytest.Config):
        """حرف كل اختبار وكلمته فارغان أثناء التشغيل فلا يكسران سطر الشريط؛ وتعود قبل الملخص."""
        if not self.suppress:
            return None
        if hasattr(report, "wasxfail"):
            return ("xfailed" if report.skipped else "xpassed"), "", ""
        if report.passed:
            return (PASSED, "", "") if report.when == "call" else None
        if report.skipped:
            return SKIPPED, "", ""
        return (ERROR if report.when in ("setup", "teardown") else FAILED), "", ""

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        path = report.nodeid.split("::", 1)[0]
        with self.lock:
            self.durations[path] = self.durations.get(path, 0.0) + (report.duration or 0.0)
            if report.failed:
                self.failures.append(f"{report.nodeid} ({report.when})")
            finished = self.tally.add(report)
            if finished is not None:
                if not self.ready:  # تقرير قبل اكتمال التجميع (عامل أُعيد تشغيله)
                    self.ready = True
                self.current = path
                self.meter.add(self.clock(), self.tally.done)
        if report.failed:
            self._announce(report)
        if finished is not None:
            self._draw()

    def pytest_keyboard_interrupt(self, excinfo) -> None:
        self.interrupted = True

    @pytest.hookimpl(tryfirst=True)
    def pytest_internalerror(self, excrepr, excinfo) -> None:
        """الخطأ الداخلي ينهي الجلسة (ومع xdist عامل انهار في pytest نفسه، كنفاد الذاكرة): يقف الدوّار ويُمحى
        الشريط قبل أن يكتب مراسل الطرفية سطور INTERNALERROR فلا تتداخل الرسمة معها، والسطر الأخير لـ sessionfinish."""
        self.internal_error = True
        self._halt()

    @pytest.hookimpl(tryfirst=True)
    def pytest_sessionfinish(self, session: pytest.Session, exitstatus: int) -> None:
        if self.internal_error and int(exitstatus) == pytest.ExitCode.OK:
            # xdist يبلّغ خطأ العامل الداخلي ويُكمل، فيضيع اختباره وينتهي التشغيل بنجاح: لا يخضرّ
            session.exitstatus = exitstatus = pytest.ExitCode.INTERNAL_ERROR
        self.exitstatus = int(exitstatus)
        self._stop_ticker()
        with self.lock:
            self.finished = True
            if self.active:
                if self.ready or self.tally.done:
                    if self.tty:
                        self._render_tty(self.clock(), final=True)
                        self.reporter.write("\n", flush=True)
                    else:
                        self._render_plain(self.clock(), final=True)
                elif self.drawn and self.tty:
                    self.reporter.write("\n", flush=True)
                if self.internal_error:  # هنا لا في الملخص: pytest لا يكتب ملخصًا لتشغيل انتهى بخطأ داخلي
                    total = max(self.total, self.tally.done)
                    self._write_line(
                        f"INTERNALERROR: {total - self.tally.done} of {total} tests never reported"
                        f" (exit status {self.exitstatus})",
                        red=True,
                        bold=True,
                    )
                self._restore_terminal()
            self.suppress = False
        self._write_json()

    def pytest_terminal_summary(self, terminalreporter) -> None:
        elapsed = self.clock() - self.start
        if not self.active or elapsed < SLOWEST_AFTER or len(self.durations) <= SLOWEST:
            return
        terminalreporter.write_sep("-", "slowest test files (summed test time)")
        top = sorted(self.durations.items(), key=lambda item: item[1], reverse=True)[:SLOWEST]
        for path, seconds in top:
            terminalreporter.write_line(f"{fmt_duration(seconds):>8}  {self._safe(path)}")

    def pytest_unconfigure(self, config: pytest.Config) -> None:
        self._stop_ticker()
        self._restore_terminal()

    # ---- الرسم ----

    def snapshot(self, now: float, *, final: bool = False) -> Snapshot:
        counts = self.tally.counts
        return Snapshot(
            done=self.tally.done,
            total=max(self.total, self.tally.done),
            passed=counts[PASSED],
            failed=self.tally.broken,
            skipped=counts[SKIPPED],
            elapsed=now - self.start,
            rate=self.meter.rate(),
            current=self._safe(self.current),
            running=not final,
        )

    def _draw(self, *, force: bool = False, gap: float = REFRESH) -> None:
        if not self.active or self.finished:
            return
        with self.lock:
            now = self.clock()
            if not force and now - self.last_draw < gap:
                return
            self.last_draw = now
            if self.tty:
                self._render_tty(now)
            else:
                self._render_plain(now)

    def _render_tty(self, now: float, final: bool = False) -> None:
        glyphs, width = self.glyphs, terminal_width()
        elapsed = now - self.start
        # آخر سطر أحمر لكل تشغيل لم ينجح: فشل اختبار، أو خطأ تجميع أو مقاطعة أو «لا اختبارات» بلا فشل اختبار
        bad = bool(self.tally.broken) or (final and self.exitstatus not in (None, 0))
        if final:
            mark = glyphs.fail if bad else glyphs.ok
        else:
            mark = glyphs.spinner[int(elapsed / REFRESH) % len(glyphs.spinner)]
        if not self.ready:
            tests = self.total if self.workers else self.collected  # مع xdist لا يجمع المتحكّم شيئًا
            text = (
                f"{mark} {phase_text(self.workers, len(self.ready_nodes), len(self.collected_nodes), tests)}"
            )
            self._emit([(f"{text}  {fmt_duration(elapsed)}"[:width], {"red": True} if bad else {})], width)
            self._progress_osc(None)
            return
        snap = self.snapshot(now, final=final)
        line = layout(snap, width - 2, glyphs)
        colour = {"red": True} if bad else {"green": True}
        segments: list[tuple[str, dict]] = [
            (f"{mark} [", {}),
            (glyphs.full * line.filled, colour),
            (glyphs.empty * line.empty + "]", {}),
        ]
        for index, text in enumerate(line.fields):
            alarm = snap.failed and text.startswith(glyphs.fail)
            segments += [
                (" " if index == 0 else "  ", {}),
                (text, {"red": True, "bold": True} if alarm else {}),
            ]
        segments.append((line.current, {"cyan": True}))
        self._emit(segments, width)
        self._progress_osc(snap)

    def _render_plain(self, now: float, final: bool = False) -> None:
        if not self.ready:
            return
        snap = self.snapshot(now, final=final)
        step = int(snap.fraction * 100) // PLAIN_STEP
        if final:
            if snap.done == self.last_plain_done:  # سطر 100% طُبع مع آخر نتيجة
                return
        elif step <= self.last_step:
            return
        self.last_step, self.last_plain_done = step, snap.done
        texts = [text for _, text in status_fields(snap, self.glyphs)]
        self._write_line("progress" + join_fields(texts))

    def _emit(self, segments: list[tuple[str, dict]], width: int) -> None:
        if self.markup and not self.cursor_hidden:
            self.reporter.write(HIDE_CURSOR)
            self.cursor_hidden = True
        self.reporter.write("\r")
        used = 0
        for text, markup in segments:
            if text:
                self.reporter.write(text, **markup)
                used += len(text)
        self.reporter.write(CLEAR_EOL if self.markup else " " * max(0, width - used), flush=True)
        self.drawn = True

    def _announce(self, report: pytest.TestReport) -> None:
        """سطر الفشل فوق الشريط فور وقوعه، والملخص الكامل يبقى لـ pytest في آخر التشغيل."""
        if not self.active:
            return
        label = "FAILED" if report.when == "call" else f"ERROR at {report.when}"
        text = self._safe(f"{label} {report.nodeid}")
        with self.lock:
            if self.tty:
                self._clear_line()
                self.reporter.write(text + "\n", red=True, flush=True)
                self.last_draw = float("-inf")
            else:
                self._write_line(text, red=True)
        self._draw(force=True)

    def _clear_line(self) -> None:
        self.reporter.write("\r" + (CLEAR_EOL if self.markup else " " * terminal_width()) + "\r", flush=True)

    def _halt(self) -> None:
        """لا رسم بعد الآن: يقف الدوّار ويُمحى سطر الشريط الجاري ليكتب غيره من أول السطر."""
        self._stop_ticker()
        with self.lock:
            if self.active and self.tty and self.drawn and not self.finished:
                self._clear_line()
            self.finished = True

    def crash_line(self, error: BaseException) -> str:
        """سطر واحد لانهيار pytest نفسه خارج الجلسة (xdist لا يغلق عمّاله حين تنفد الذاكرة)، فلا ملخص من pytest:
        ما عُدّ قبله، ونوع الخطأ ورسالته وموضعه الأعمق بدل تتبّع pytest الداخلي كله."""
        counts = self.tally.counts
        frames = traceback.extract_tb(error.__traceback__)
        where = f" ({Path(frames[-1].filename).name}:{frames[-1].lineno})" if frames else ""
        return self._safe(
            f"pytest crashed after {self.tally.done}/{max(self.total, self.tally.done)} tests"
            f" ({counts[PASSED]} passed, {self.tally.broken} failed): {type(error).__name__}: {error}{where}"
        )

    def _write_line(self, text: str, **markup) -> None:
        self.reporter.write_line(self._safe(text), **markup)

    def _progress_osc(self, snap: Snapshot | None) -> None:
        """تقدم التبويب وشريط المهام في Windows Terminal (OSC 9;4): 3 غير محدد، 1 جارٍ، 2 فيه فشل."""
        if not self.osc:
            return
        if snap is None:
            code = "\x1b]9;4;3;0\x07"
        else:
            state = 2 if snap.failed else 1
            code = f"\x1b]9;4;{state};{int(snap.fraction * 100)}\x07"
        if code != self.last_osc:
            self.reporter.write(code, flush=True)
            self.last_osc = code

    def _restore_terminal(self) -> None:
        with self.lock:
            if self.reporter is None:
                return
            if self.last_osc is not None:
                self.reporter.write("\x1b]9;4;0;0\x07", flush=True)
                self.last_osc = None
            if self.cursor_hidden:
                self.reporter.write(SHOW_CURSOR, flush=True)
                self.cursor_hidden = False

    def _safe(self, text: str) -> str:
        try:
            text.encode(self.encoding)
        except (LookupError, UnicodeEncodeError):
            return text.encode(self.encoding, "replace").decode(self.encoding, "replace")
        return text

    # ---- الدوّار (مع xdist وحده) ----

    def _start_ticker(self) -> None:
        """يحدّث الدوّار والزمن أثناء تهيئة العمّال والاختبارات البطيئة. مع xdist وحده: المتحكّم لا يلتقط
        المخرج، أما بدونه فالالتقاط يعمل أثناء الاختبار فتدخل الرسمة في «Captured stdout»."""
        if self._ticker is not None:
            return

        def run() -> None:
            while not self._stop.wait(TICK):
                self._draw(gap=TICK)

        self._ticker = threading.Thread(target=run, name="pytest-progress", daemon=True)
        self._ticker.start()

    def _stop_ticker(self) -> None:
        self._stop.set()
        if self._ticker is not None:
            self._ticker.join(timeout=1)
            self._ticker = None

    # ---- الملخص ----

    def summary(self) -> dict:
        counts = self.tally.counts
        return {
            "exitstatus": self.exitstatus,
            "interrupted": self.interrupted,
            "total": max(self.total, self.tally.done),
            "done": self.tally.done,
            "passed": counts[PASSED],
            "failed": counts[FAILED],
            "errors": counts[ERROR],
            "skipped": counts[SKIPPED],
            "elapsed": round(self.clock() - self.start, 1),
            "failures": self.failures,
            "slowest_files": [
                [path, round(seconds, 1)]
                for path, seconds in sorted(self.durations.items(), key=lambda item: item[1], reverse=True)[
                    :SLOWEST
                ]
            ],
        }

    def _write_json(self) -> None:
        """يُكتب ملفًا مؤقتًا ثم يُستبدل، فمن ينتظر ظهوره لا يقرأ نصف ملف."""
        if self.json_path is None:
            return
        self.json_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.json_path.with_name(self.json_path.name + ".tmp")
        temporary.write_text(json.dumps(self.summary(), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, self.json_path)


def silence_xdist_status(config: pytest.Config) -> None:
    """يُسكت سطر حالة xdist («bringing up nodes...») الذي يعيد كتابته بإرجاع العربة على سطر الشريط نفسه.

    DSession ينادي مراسله مباشرة لا عبر الخطاطيف، فإلغاء تسجيله لا يكفي. سطر التهيئة هنا يحلّ محله،
    وسطر «node down» لانهيار عامل يبقى لأنه من write_line. بلا xdist أو بإصدار بلا هذين لا يتغير شيء.
    """
    status = config.pluginmanager.getplugin("terminaldistreporter")
    if status is None:
        return
    for name in ("rewrite", "ensure_show_status"):
        if callable(getattr(status, name, None)):
            setattr(status, name, lambda *args, **kwargs: None)


def split_runner_args(argv: list[str]) -> tuple[Path | None, list[str]]:
    """يفصل خيارات المشغّل (--json) عمّا يُمرَّر إلى pytest."""
    json_path: Path | None = None
    rest: list[str] = []
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--json":
            if index + 1 >= len(argv):
                raise SystemExit("--json يحتاج مسار ملف")
            json_path = Path(argv[index + 1])
            index += 2
            continue
        if arg.startswith("--json="):
            json_path = Path(arg.split("=", 1)[1])
        else:
            rest.append(arg)
        index += 1
    return json_path, rest


def wants_default_workers(argv: list[str]) -> bool:
    """-n auto افتراضًا إلا إن حدد المستدعي العمّال أو التوزيع، أو طلب منقّحًا لا يعمل مع xdist."""
    for index, arg in enumerate(argv):
        if arg.startswith(("-n", "--numprocesses", "--dist", "--pdb", "--trace")) or arg == "-pno:xdist":
            return False
        if arg == "-p" and index + 1 < len(argv) and argv[index + 1] == "no:xdist":
            return False
    return True


def pytest_args(argv: list[str], *, xdist_available: bool) -> list[str]:
    # classic: لا يلحق pytest «[ 45%]» بالسطر، فالنسبة في الشريط. ومع -v لا -q: الإسهاب يعيد pytest كما هو
    verbose = any(arg == "--verbose" or re.fullmatch(r"-v+", arg) for arg in argv)
    args = ([] if verbose else ["-q"]) + ["-o", "console_output_style=classic"]
    if xdist_available and wants_default_workers(argv):
        args += ["-n", "auto"]
    return [*args, *argv]


def main(argv: list[str] | None = None) -> int:
    json_path, rest = split_runner_args(list(sys.argv[1:] if argv is None else argv))
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    xdist_available = importlib.util.find_spec("xdist") is not None
    args = pytest_args(rest, xdist_available=xdist_available)
    plugin = ProgressReporter(json_path)
    try:
        return int(pytest.main(args, plugins=[plugin]))
    except Exception as error:  # انهيار خارج الجلسة؛ المقاطعة BaseException يعالجها pytest نفسه
        plugin._halt()
        plugin._restore_terminal()
        if plugin.exitstatus is None:  # لم يبلغ sessionfinish فلم يُكتب الملخص
            plugin.exitstatus = int(pytest.ExitCode.INTERNAL_ERROR)
            plugin._write_json()
        print(plugin.crash_line(error), file=sys.stderr, flush=True)
        return int(pytest.ExitCode.INTERNAL_ERROR)


if __name__ == "__main__":
    sys.exit(main())
