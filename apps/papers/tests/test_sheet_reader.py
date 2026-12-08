"""قارئ ورقة التظليل (M7.2 ج): العلامات والرمز والدوائر من صورة هاتف مصطنعة، وكل فشل إحالة بسببها.

فحص انحدار مصطنع لا يُحسب لبوابة الدقة: البوابة صور هواتف حقيقية خارج المستودع (قرار المالك 2026-12-06)، والصور هنا
مرسومة من هندسة القارئ نفسها بتظليل قلم مصطنع (`photo.shade`) وتشويه هاتف (`photo.as_photo`).
"""

import cv2
import numpy as np
import pytest

from apps.papers import sheet_code
from apps.papers.domain import answer_grid as g
from apps.papers.domain import sheet_reader as r
from apps.papers.domain.sheet_reader import MarkState, Reason
from apps.papers.sheet_code import SavedCopy
from apps.papers.tests.photo import FAINT, PENS, as_photo, jpeg, shade

DPI = g.DEFAULT_DPI
S = DPI / 25.4
PAD = round(20 * S)
GENERATOR = "a1b2c3d4e5f6"  # pragma: allowlist secret — بصمة مولّد مختلقة للاختبار لا سرّ
DIGEST = "0f1e2d3c4b5a"  # pragma: allowlist secret — بصمة نسخة مختلقة للاختبار لا سرّ
CODE = sheet_code.encode(SavedCopy(sheet_code.EXAM, 9_999_999_999, "B", 9_999_999_999, GENERATOR, DIGEST))
# بصمتا مولّد ونسخة مختلقتان من قياس محلي (الورقة 1)، بهما أربعة رموز في أول 80 يفوتها الكاشف التقليدي
SECTION_PRINT = ("9ccf7c0c58c2", "d463f36ffb81")  # pragma: allowlist secret — بصمات مختلقة للاختبار لا سرّ
N = g.CAPACITY
BLANK_SLOT, DOUBLE_SLOT = 9, 19  # الخانة العاشرة متروكة، والأخيرة بتظليلين


def _want() -> list[set[int]]:
    """التظليل المطلوب: خيار يتنقّل في كل خانة، وخانة متروكة، وخانة مزدوجة."""
    want = [{i % len(g.OPTIONS)} for i in range(N)]
    want[BLANK_SLOT] = set()
    want[DOUBLE_SLOT] = {1, 3}
    return want


def _frame(*, code: bool = True, answers=None) -> np.ndarray:
    rows = sheet_code.qr_rows(CODE, border=sheet_code.QR_QUIET) if code else ()
    img = g.render(list(range(1, N + 1)), answers, qr_rows=rows, code_text=CODE if code else "", dpi=DPI)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _page(frame: np.ndarray) -> np.ndarray:
    return np.pad(frame, PAD, constant_values=255)


def _centers(want: list[set[int]]) -> list[tuple[float, float]]:
    return [
        (slot.bubbles[o].cx * S + PAD, slot.bubbles[o].cy * S + PAD)
        for slot, options in zip(g.slots(), want, strict=False)
        for o in sorted(options)
    ]


def _photo(page: np.ndarray, *, upside_down: bool = False) -> bytes:
    if upside_down:
        page = np.ascontiguousarray(np.rot90(page, 2))
    photo, _ = as_photo(page)
    return jpeg(photo)


def _read(data: bytes, count: int = N):
    page = r.locate(data)
    assert not isinstance(page, r.Referral), page
    return page, r.read_marks(page, count)


def _expected(options: set[int]) -> tuple[MarkState, int | None]:
    if not options:
        return MarkState.BLANK, None
    if len(options) > 1:
        return MarkState.CANCELLED, None
    return MarkState.ANSWERED, next(iter(options))


# ---------- القراءة ----------


def test_clean_key_frame_reads_as_drawn():
    """المفتاح المرسوم (دوائره الصحيحة مملوءة حبرًا) يُقرأ خيارًا خيارًا، والسؤال بلا خيار صحيح متروك."""
    key = [i % len(g.OPTIONS) for i in range(N)]
    key[3] = -1
    _, marks = _read(jpeg(cv2.cvtColor(_page(_frame(answers=key)), cv2.COLOR_GRAY2BGR)))
    for mark, answer in zip(marks, key, strict=True):
        if answer < 0:
            assert mark.state is MarkState.BLANK
        else:
            assert (mark.state, mark.option) == (MarkState.ANSWERED, answer)


@pytest.mark.parametrize("upside_down", [False, True], ids=["upright", "upside-down"])
@pytest.mark.parametrize("pen", PENS, ids=lambda pen: pen.name)
def test_phone_photo_reads_every_question(pen, upside_down):
    """صورة الهاتف المشوَّهة (ومقلوبة 180°) بالتظليل الثقيل والأزرق والرصاص: الرمز ثم كل سؤال بلا خطأ، والمزدوج
    ملغى، والمتروك متروك لا إحالة."""
    want = _want()
    page = shade(_page(_frame()), _centers(want), g.BUBBLE_RADIUS * S, pen)
    located, marks = _read(_photo(page, upside_down=upside_down))
    assert located.code == CODE
    assert [(m.state, m.option) for m in marks] == [_expected(options) for options in want]
    assert marks[BLANK_SLOT].state is MarkState.BLANK
    assert marks[DOUBLE_SLOT].state is MarkState.CANCELLED


def test_every_code_of_a_section_is_read_from_its_code_box():
    """رموز 80 طالبًا بالنموذجين تُقرأ من قصاصة صندوقها بدقة الصورة المصحَّحة: الكاشف التقليدي وحده يفوته بعضها
    (أربعة منها بمفتاح الاختبار، ورمز في إطار Word مقيس) ولو بعد التكبير، فيسبقه كاشف ArUco."""
    k = r.RECTIFIED_PX_PER_MM
    box = g.code_box()
    for student in range(1, 81):
        code = sheet_code.encode(SavedCopy(sheet_code.EXAM, 1, "AB"[student % 2], student, *SECTION_PRINT))
        rows = sheet_code.qr_rows(code, border=sheet_code.QR_QUIET)
        img = cv2.cvtColor(
            g.render([1, 2, 3], qr_rows=rows, code_text=code, dpi=round(k * 25.4)), cv2.COLOR_BGR2GRAY
        )
        crop = img[round(box.y0 * k) : round(box.y1 * k), round(box.x0 * k) : round(box.x1 * k)]
        assert r.read_code(crop) == code, student


def test_count_reads_only_the_first_slots():
    """القارئ يقرأ أول `count` خانة: عدد أسئلة النسخة، لا السعة."""
    want = _want()
    page = shade(_page(_frame()), _centers(want), g.BUBBLE_RADIUS * S, PENS[0])
    _, marks = _read(_photo(page), count=3)
    assert [(m.state, m.option) for m in marks] == [_expected(options) for options in want[:3]]


def test_faint_shading_is_referred_never_guessed():
    """التظليل الباهت: أسئلة ملتبسة تُحيل الورقة، وما قُرئ منها قُرئ صحيحًا لا متروكًا ولا خيارًا آخر."""
    want = [{i % len(g.OPTIONS)} for i in range(N)]
    page = shade(_page(_frame()), _centers(want), g.BUBBLE_RADIUS * S, FAINT)
    _, marks = _read(_photo(page))
    assert any(m.state is MarkState.AMBIGUOUS for m in marks)
    for mark, options in zip(marks, want, strict=True):
        assert mark.state in (MarkState.AMBIGUOUS, MarkState.ANSWERED)
        if mark.state is MarkState.ANSWERED:
            assert {mark.option} == options


def test_scores_are_returned_for_every_bubble():
    _, marks = _read(_photo(_page(_frame())))
    assert all(len(m.scores) == len(g.OPTIONS) and all(0 <= s <= 1 for s in m.scores) for m in marks)
    assert all(m.state is MarkState.BLANK for m in marks)


# ---------- قواعد الحالة والعتبتين ----------


def test_thresholds_are_ordered_in_one_place():
    assert 0 < r.EMPTY_MAX < r.FILLED_MIN < 1


@pytest.mark.parametrize(
    ("scores", "state", "option"),
    [
        ((0.80, 0.02, 0.01, 0.03), MarkState.ANSWERED, 0),
        ((0.01, 0.02, 0.45, 0.03), MarkState.ANSWERED, 2),
        ((0.01, 0.02, 0.01, 0.03), MarkState.BLANK, None),
        ((0.80, 0.02, 0.60, 0.03), MarkState.CANCELLED, None),
        ((0.80, 0.12, 0.01, 0.03), MarkState.AMBIGUOUS, None),  # أثر ممحاة أو تظليل ثانٍ باهت
        ((0.15, 0.02, 0.01, 0.03), MarkState.AMBIGUOUS, None),  # باهت وحده
    ],
)
def test_question_state_from_bubble_scores(scores, state, option):
    mark = r.classify(scores)
    assert (mark.state, mark.option) == (state, option)


def test_count_beyond_capacity_is_an_error():
    located, _ = _read(_photo(_page(_frame())))
    with pytest.raises(ValueError):
        r.read_marks(located, g.CAPACITY + 1)


# ---------- الإحالة بسببها ----------


def _blank_marker(page: np.ndarray, corner: int) -> np.ndarray:
    marker = g.markers()[corner]
    box = marker.box
    page = page.copy()
    page[
        round(box.y0 * S) + PAD : round(box.y1 * S) + PAD + 1,
        round(box.x0 * S) + PAD : round(box.x1 * S) + PAD + 1,
    ] = 255
    return page


def _repaint_markers(page: np.ndarray, version: int) -> np.ndarray:
    """العلامات الأربع بمعرّفات إصدار آخر في مواضعها نفسها: ورقة طُبعت بتخطيط غير هذا."""
    page = page.copy()
    for k, marker in enumerate(g.markers()):
        cells = g.marker_cells(g.marker_id(k, version))
        cell = (marker.size / g.MARKER_CELLS) * S
        for row, line in enumerate(cells):
            for col, dark in enumerate(line):
                y0, x0 = round(marker.y * S + row * cell) + PAD, round(marker.x * S + col * cell) + PAD
                y1, x1 = (
                    round(marker.y * S + (row + 1) * cell) + PAD,
                    round(marker.x * S + (col + 1) * cell) + PAD,
                )
                page[y0:y1, x0:x1] = 0 if dark == "1" else 255
    return page


@pytest.mark.parametrize("corner", range(len(g.CORNERS)))
def test_covered_marker_is_referred(corner):
    assert r.locate(_photo(_blank_marker(_page(_frame()), corner))).reason is Reason.MARKERS_MISSING


def test_markers_of_another_version_are_referred():
    assert r.locate(_photo(_repaint_markers(_page(_frame()), 2))).reason is Reason.OTHER_LAYOUT


def test_code_without_markers_is_an_old_layout():
    """الورقة المطبوعة قبل إطار العلامات: رمز بلا علامات يُحال ولا يُخمَّن."""
    qr = cv2.imdecode(np.frombuffer(sheet_code.qr_png(CODE), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    page = np.full((qr.shape[0] * 3, qr.shape[1] * 3), 255, dtype=np.uint8)
    page[qr.shape[0] : 2 * qr.shape[0], qr.shape[1] : 2 * qr.shape[1]] = qr
    assert r.locate(_photo(page)).reason is Reason.OLD_LAYOUT


def test_frame_without_code_is_unreadable():
    assert r.locate(_photo(_page(_frame(code=False)))).reason is Reason.CODE_UNREADABLE


@pytest.mark.parametrize(
    "data", [b"", b"not an image", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, b"\xff" * (r.MAX_BYTES + 1)]
)
def test_bytes_that_are_not_an_image_are_referred(data):
    assert r.locate(data).reason is Reason.NOT_IMAGE


def test_every_reason_has_one_message():
    assert set(r.MESSAGES) == set(Reason) and all(r.MESSAGES.values())


def test_page_holds_no_image_beyond_reading():
    """الورقة المصحَّحة للقراءة وحدها: لا تُعدَّل، والنتيجة أرقام بلا مصفوفة صورة."""
    located, marks = _read(_photo(_page(_frame())))
    assert not located.rectified.flags.writeable
    assert all(isinstance(s, float) for m in marks for s in m.scores)
