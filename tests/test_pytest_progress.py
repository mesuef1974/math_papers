"""مشغّل الاختبارات بشريط التقدم: السطر لا يتجاوز العرض، والسرعة من نافذة النتائج، والاختبار يُعدّ مرة واحدة
بأشد نتائج مراحله، وملخص pytest وأسماء الفاشلين باقية، وخارج الطرفية بلا محارف تحكم ولا سطر حالة xdist."""

import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from scripts import pytest_progress as pp

SCRIPT = Path(pp.__file__)
U = pp.UNICODE


def snap(**overrides) -> pp.Snapshot:
    values = {
        "done": 3036,
        "total": 6718,
        "passed": 3030,
        "failed": 2,
        "skipped": 4,
        "elapsed": 133.0,
        "rate": 52.3,
        "current": "apps/papers/tests/test_generators.py",
    }
    return pp.Snapshot(**{**values, **overrides})


def report(nodeid: str, when: str, outcome: str) -> pytest.TestReport:
    longrepr = ("f.py", 1, "skip") if outcome == "skipped" else None
    return pytest.TestReport(nodeid, ("f.py", 0, nodeid), {}, outcome, longrepr, when)


def test_fmt_duration():
    assert pp.fmt_duration(0) == "0:00"
    assert pp.fmt_duration(-3) == "0:00"
    assert pp.fmt_duration(59.6) == "1:00"
    assert pp.fmt_duration(842) == "14:02"
    assert pp.fmt_duration(3725) == "1:02:05"


@pytest.mark.parametrize("width", [2, 10, 20, 27, 40, 55, 80, 101, 140, 200])
def test_line_never_exceeds_width(width):
    for case in (snap(), snap(done=0, rate=None, current=""), snap(done=6718, failed=0), snap(skipped=0)):
        for glyphs in (pp.UNICODE, pp.ASCII):
            assert pp.layout(case, width, glyphs).width <= max(width, 2)


def test_bar_is_full_only_when_every_test_finished():
    assert pp.layout(snap(done=6717), 120, U).empty > 0
    assert pp.layout(snap(done=6718), 120, U).empty == 0


def test_narrow_line_keeps_percent_count_and_failures_and_drops_the_rest():
    line = pp.layout(snap(done=10, total=100, passed=5, failed=3, skipped=2, rate=5.0), 40, U)
    text = " ".join(line.fields)
    assert "10.0%" in text and "✗3" in text
    assert "/s" not in text and line.current == ""


def test_wide_line_shows_every_field_and_the_file_cut_from_the_left():
    long_path = "apps/papers/tests/" + "nested/" * 12 + "test_generators.py"
    line = pp.layout(snap(current=long_path), 160, U)
    text = " ".join(line.fields)
    for part in ("45.2%", "3036/6718", "✓3030", "✗2", "↷4", "52.3/s", "2:13", "eta 1:10"):
        assert part in text
    assert line.current.strip().startswith("…") and line.current.endswith("test_generators.py")
    assert line.filled + line.empty == pp.MAX_BAR


def test_eta_from_rate_and_hidden_when_unknown_or_done():
    assert snap(done=100, total=200, rate=10.0).eta == pytest.approx(10.0)
    assert snap(rate=None).eta is None
    assert snap(done=6718).eta is None
    # السطر الأخير لتشغيل توقف قبل آخر اختبار (خطأ داخلي أو مقاطعة) بلا متبقٍّ
    assert snap(done=100, total=200, rate=10.0, running=False).eta is None


def test_rate_comes_from_the_recent_window_not_the_whole_run():
    meter = pp.RateMeter(window=10)
    meter.add(0, 0)
    assert meter.rate() is None
    meter.add(0.5, 5)
    assert meter.rate() is None  # أقل من ثانية
    for second in range(1, 21):
        meter.add(second, second * 10)
    assert meter.rate() == pytest.approx(10)
    for second in range(21, 41):
        meter.add(second, 200 + (second - 20) * 2)
    assert meter.rate() == pytest.approx(2)


def test_phase_text():
    assert pp.phase_text(20, 8, 3, 0) == "workers 8/20  collected 3/20"
    assert pp.phase_text(20, 25, 20, 6718) == "workers 20/20  collected 20/20  6718 tests"
    assert pp.phase_text(0, 0, 0, 120) == "collecting 120 tests"


def test_glyphs_fall_back_to_ascii_when_the_encoding_cannot_write_them():
    assert pp.pick_glyphs("utf-8") is pp.UNICODE
    assert pp.pick_glyphs("cp1252") is pp.ASCII
    assert pp.pick_glyphs(None) is pp.ASCII
    assert pp.pick_glyphs("no-such-codec") is pp.ASCII


def test_tally_counts_each_test_once_with_its_worst_phase():
    tally = pp.Tally()
    phases = [
        ("t::ok", "passed", "passed", "passed"),
        ("t::bad", "passed", "failed", "passed"),
        ("t::teardown", "passed", "passed", "failed"),
        ("t::setup", "failed", None, "passed"),
        ("t::skip", "skipped", None, "passed"),
    ]
    finished = []
    for nodeid, setup, call, teardown in phases:
        assert tally.add(report(nodeid, "setup", setup)) is None
        if call:
            assert tally.add(report(nodeid, "call", call)) is None
        finished.append(tally.add(report(nodeid, "teardown", teardown)))
    assert finished == [pp.PASSED, pp.FAILED, pp.ERROR, pp.ERROR, pp.SKIPPED]
    assert tally.done == 5 and tally.broken == 3 and not tally.pending


def test_tally_counts_a_worker_crash_as_a_failed_test():
    tally = pp.Tally()
    tally.add(report("t::crash", "setup", "passed"))
    assert tally.add(report("t::crash", "???", "failed")) == pp.FAILED
    assert tally.done == 1 and not tally.pending


def test_runner_args():
    assert pp.split_runner_args(["--json", "o.json", "-k", "x"]) == (Path("o.json"), ["-k", "x"])
    assert pp.split_runner_args(["--json=a/b.json", "apps"]) == (Path("a/b.json"), ["apps"])
    with pytest.raises(SystemExit):
        pp.split_runner_args(["--json"])
    assert pp.pytest_args(["apps"], xdist_available=True)[-3:] == ["-n", "auto", "apps"]
    for explicit in (
        ["-n", "4"],
        ["-n0"],
        ["--numprocesses=2"],
        ["-p", "no:xdist"],
        ["-pno:xdist"],
        ["--pdb"],
    ):
        assert "auto" not in pp.pytest_args(explicit, xdist_available=True)
    assert "auto" not in pp.pytest_args(["apps"], xdist_available=False)
    assert "-p" not in pp.pytest_args(["apps"], xdist_available=True)  # لا يعطّل ذاكرة --lf
    assert "-q" in pp.pytest_args(["apps"], xdist_available=True)
    for verbose in (["-v"], ["-vv"], ["--verbose"]):
        assert "-q" not in pp.pytest_args([*verbose, "apps"], xdist_available=True)


class FakeReporter:
    def __init__(self) -> None:
        self.writes: list[tuple[str, dict]] = []

    def write(self, text: str, flush: bool = False, **markup) -> None:
        self.writes.append((text, markup))

    def write_line(self, text: str, **markup) -> None:
        self.writes.append((text + "\n", markup))


def render_final(monkeypatch, exitstatus: int, outcomes: list[str]) -> list[tuple[str, dict]]:
    monkeypatch.setattr(pp, "terminal_width", lambda: 120)
    plugin = pp.ProgressReporter(clock=lambda: 10.0)
    plugin.reporter = FakeReporter()
    plugin.active = plugin.tty = True
    plugin.glyphs, plugin.encoding = pp.UNICODE, "utf-8"
    plugin.ready, plugin.total = True, len(outcomes)
    for index, outcome in enumerate(outcomes):
        for when, result in (("setup", "passed"), ("call", outcome), ("teardown", "passed")):
            plugin.pytest_runtest_logreport(report(f"t.py::t{index}", when, result))
    plugin.exitstatus = exitstatus
    plugin.reporter.writes.clear()
    plugin._render_tty(10.0, final=True)
    return plugin.reporter.writes


def test_final_line_is_green_only_for_a_successful_run(monkeypatch):
    full = "█" * pp.MAX_BAR
    assert render_final(monkeypatch, 0, ["passed"] * 3)[1:3] == [("✓ [", {}), (full, {"green": True})]
    assert render_final(monkeypatch, 1, ["passed", "failed", "passed"])[1:3] == [
        ("✗ [", {}),
        (full, {"red": True}),
    ]
    # خطأ تجميع أو مقاطعة بلا اختبار فاشل: الشريط ممتلئ بما عُدّ لكنه أحمر
    assert render_final(monkeypatch, 2, ["passed"] * 3)[1:3] == [("✗ [", {}), (full, {"red": True})]


def test_internal_error_clears_the_bar_and_nothing_is_drawn_over_its_lines(monkeypatch):
    """xdist ينقل خطأ العامل الداخلي (نفاد الذاكرة) إلى المتحكّم، فيكتب مراسل الطرفية سطور INTERNALERROR."""
    monkeypatch.setattr(pp, "terminal_width", lambda: 120)
    plugin = pp.ProgressReporter(clock=lambda: 10.0)
    plugin.reporter = FakeReporter()
    plugin.active = plugin.tty = plugin.markup = True
    plugin.glyphs, plugin.encoding = pp.UNICODE, "utf-8"
    plugin.ready, plugin.total = True, 4
    plugin._start_ticker()
    plugin._draw(force=True)
    assert plugin.drawn
    plugin.reporter.writes.clear()
    plugin.pytest_internalerror(excrepr=None, excinfo=None)
    assert plugin.reporter.writes == [("\r" + pp.CLEAR_EOL + "\r", {})]
    assert plugin._ticker is None
    plugin.reporter.writes.clear()
    plugin._draw(force=True)
    for when in pp.PHASES:
        plugin.pytest_runtest_logreport(report("t.py::late", when, "passed"))
    assert plugin.tally.done == 1 and plugin.reporter.writes == []


def test_crash_outside_the_session_is_one_line_with_what_was_counted(monkeypatch, capsys, tmp_path):
    """تفكيك xdist ينهار بعد الجلسة حين تنفد الذاكرة (RuntimeError: can't start new thread) فلا ملخص من pytest."""

    def crashing_main(args, plugins):
        plugin = plugins[0]
        plugin.total = 3
        for index, outcome in enumerate(("passed", "failed")):
            for when, result in (("setup", "passed"), ("call", outcome), ("teardown", "passed")):
                plugin.pytest_runtest_logreport(report(f"t.py::t{index}", when, result))
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(pp.pytest, "main", crashing_main)
    summary_path = tmp_path / "summary.json"
    assert pp.main(["-n", "0", "--json", str(summary_path)]) == pytest.ExitCode.INTERNAL_ERROR
    err = capsys.readouterr().err
    assert err.startswith(
        "pytest crashed after 2/3 tests (1 passed, 1 failed): RuntimeError: can't start new thread ("
    ), err
    assert "Traceback" not in err and len(err.strip().splitlines()) == 1
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["exitstatus"] == pytest.ExitCode.INTERNAL_ERROR and summary["done"] == 2


SAMPLE = textwrap.dedent(
    """
    import pytest

    def test_ok():
        pass

    @pytest.mark.skip
    def test_skip():
        pass

    def test_bad():
        assert 1 == 2

    @pytest.fixture
    def broken_setup():
        raise RuntimeError("setup")

    def test_setup_error(broken_setup):
        pass

    @pytest.fixture
    def broken_teardown():
        yield
        raise RuntimeError("teardown")

    def test_teardown_error(broken_teardown):
        pass

    @pytest.mark.xfail
    def test_xfail():
        assert False
    """
)


def run_piped(
    tmp_path: Path,
    *extra: str,
    encoding: str = "utf-8",
    broken: bool = False,
    sample: str = SAMPLE,
    conftest: str = "",
) -> tuple[subprocess.CompletedProcess, dict]:
    """تشغيل حقيقي في مجلد مستقل بإعداد فارغ فلا يسري --reuse-db ولا إعدادات Django للمشروع."""
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (tmp_path / "test_sample.py").write_text(sample, encoding="utf-8")
    if conftest:
        (tmp_path / "conftest.py").write_text(conftest, encoding="utf-8")
    if broken:
        (tmp_path / "test_broken.py").write_text("import no_such_module_for_progress\n", encoding="utf-8")
    result = tmp_path / "out" / "result.json"
    inherited = ("PYTEST_", "DJANGO_", "PY_COLORS", "FORCE_COLOR", "NO_COLOR")
    env = {key: value for key, value in os.environ.items() if not key.startswith(inherited)}
    env["PYTHONIOENCODING"] = encoding
    command = [
        sys.executable,
        str(SCRIPT),
        "--json",
        str(result),
        "-p",
        "no:django",
        "-p",
        "no:cacheprovider",
    ]
    proc = subprocess.run(
        [*command, *extra, "."],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding=encoding,
        env=env,
        timeout=300,
    )
    assert result.exists(), proc.stdout + proc.stderr
    return proc, json.loads(result.read_text(encoding="utf-8"))


@pytest.mark.parametrize(("workers", "encoding"), [("0", "utf-8"), ("2", "utf-8"), ("0", "cp1252")])
def test_piped_run_reports_every_failure_and_keeps_the_pytest_summary(tmp_path, workers, encoding):
    proc, summary = run_piped(tmp_path, "-n", workers, encoding=encoding)
    out = proc.stdout
    glyphs = pp.pick_glyphs(encoding)
    assert proc.returncode == 1, out + proc.stderr
    assert "INTERNALERROR" not in out + proc.stderr
    assert {key: summary[key] for key in ("total", "done", "passed", "failed", "errors", "skipped")} == {
        "total": 6,
        "done": 6,
        "passed": 1,
        "failed": 1,
        "errors": 2,
        "skipped": 2,
    }
    assert summary["exitstatus"] == 1 and not summary["interrupted"]
    assert "\r" not in out and "\x1b" not in out
    lines = out.splitlines()
    assert "FAILED test_sample.py::test_bad" in lines
    assert "ERROR at setup test_sample.py::test_setup_error" in lines
    assert "ERROR at teardown test_sample.py::test_teardown_error" in lines
    ok, fail, skip = (re.escape(getattr(glyphs, name)) for name in ("ok", "fail", "skip"))
    assert any(re.match(rf"progress +100\.0% +6/6 +{ok}1 +{fail}3 +{skip}2", line) for line in lines), out
    # الكلمات تعود قبل الملخص: «FAILED» و«ERROR» في سطور «short test summary info»
    assert any(re.match(r"FAILED test_sample\.py::test_bad - ", line) for line in lines), out
    assert any(re.match(r"ERROR test_sample\.py::test_setup_error - ", line) for line in lines), out
    assert not any(re.fullmatch(r"[.sFExX]+", line) for line in lines), out
    assert "bringing up nodes" not in out
    if workers == "2":
        assert "collected 6 tests on 2 workers" in lines


def test_collection_error_ends_unsuccessfully_without_an_internal_error(tmp_path):
    proc, summary = run_piped(tmp_path, "-n", "0", broken=True)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "INTERNALERROR" not in proc.stdout + proc.stderr
    assert summary["exitstatus"] == 2 and summary["done"] == 0
    assert any(line.startswith("ERROR test_broken.py") for line in proc.stdout.splitlines()), proc.stdout


def test_verbose_run_is_plain_pytest_and_still_writes_the_summary(tmp_path):
    proc, summary = run_piped(tmp_path, "-n", "0", "-v")
    assert "progress" not in proc.stdout
    assert "test_sample.py::test_ok PASSED" in proc.stdout
    assert summary["done"] == 6 and summary["exitstatus"] == 1


PASSING = "def test_a():\n    pass\n\n\ndef test_b():\n    pass\n\n\ndef test_c():\n    pass\n"

WORKER_INTERNAL_ERROR = textwrap.dedent(
    """
    import pytest

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(item, call):
        if item.name == "{victim}" and call.when == "call":
            raise MemoryError("worker out of memory")
        yield
    """
)


@pytest.mark.parametrize(
    ("victim", "done"),
    [
        ("test_c", 2),  # آخر ما في العامل: xdist يُكمل ويخرج pytest وحده بـ 0 وقد ضاع الاختبار
        ("test_a", 0),  # وبعده اختبارات معلّقة: ينهار المتحكّم ويخرج pytest نفسه بـ 3 بلا ملخص
    ],
)
def test_worker_internal_error_is_never_a_green_run(tmp_path, victim, done):
    conftest = WORKER_INTERNAL_ERROR.replace("{victim}", victim)
    proc, summary = run_piped(tmp_path, "-n", "1", sample=PASSING, conftest=conftest)
    out = proc.stdout + proc.stderr
    assert proc.returncode == pytest.ExitCode.INTERNAL_ERROR, out
    assert "MemoryError: worker out of memory" in out
    assert summary["exitstatus"] == pytest.ExitCode.INTERNAL_ERROR
    assert (summary["done"], summary["total"]) == (done, 3)
    assert f"INTERNALERROR: {3 - done} of 3 tests never reported (exit status 3)" in out, out
