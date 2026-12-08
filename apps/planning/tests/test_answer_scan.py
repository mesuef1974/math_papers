"""تصحيح ورقة تظليل التجريبي من صورتها لمعلمها (M7.2 ج): نسخة الطالب من حمولة النسخ نفسها وإطارها من ملف Word نفسه،
ثم تظليل قلم مصطنع وتشويه هاتف، فتُصحَّح بمفتاح نسختها المطبوعة؛ والرمز المرفوض إحالة واحدة؛ ولا يُكتب شيء.

فحص انحدار مصطنع لا يُحسب لبوابة الدقة (صور هواتف حقيقية خارج المستودع، قرار المالك 2026-12-06).
"""

import dataclasses

import cv2
import numpy as np
import pytest
from django.contrib.auth import get_user_model

from apps.core.models import AuditLog
from apps.papers.api import PaperOut
from apps.papers.domain import answer_grid as g
from apps.papers.domain import answer_sheets
from apps.papers.domain.sheet_reader import MarkState, Reason
from apps.papers.models import SavedPaper
from apps.papers.services import copy_paper
from apps.papers.tests.photo import HEAVY, PENCIL, as_photo, docx_frames, jpeg, shade
from apps.papers.word.builder import ANSWER_GRID_CM, build_docx
from apps.planning import answer_scan, student_copies
from apps.planning.models import ItemResult, SectionStudent

from .test_student_copies import SECTION, exam, quiz, roster, teacher  # noqa: F401

pytestmark = pytest.mark.django_db


def _key(pk: int, form: str) -> list[tuple[int, int]]:
    return answer_sheets.rows(PaperOut.model_validate(copy_paper(SavedPaper.objects.get(pk=pk), form)).dict())


def _sheets(teacher, pk):  # noqa: F811
    """حمولة نسخ الشعبة بالتناوب، وإطار ورقة تظليل كل طالب من ملف Word نفسه بترتيب الحمولة (المفتاحان بعدها)."""
    payload = student_copies.payload(teacher, pk, SECTION, "alternate")
    frames = docx_frames(build_docx(payload), ANSWER_GRID_CM)
    return payload, frames[: len(payload["codes"])]


def _photo(frame: np.ndarray, choices: list[set[int]], pen=HEAVY) -> bytes:
    """تظليل الخيارات المطلوبة في إطار Word (بدقته نفسها) على صفحة بيضاء، ثم صورة هاتف مشوَّهة."""
    s = frame.shape[1] / g.WIDTH
    pad = round(20 * s)
    page = np.pad(frame, pad, constant_values=255)
    centers = [
        (slot.bubbles[o].cx * s + pad, slot.bubbles[o].cy * s + pad)
        for slot, options in zip(g.slots(), choices, strict=False)
        for o in sorted(options)
    ]
    photo, _ = as_photo(shade(page, centers, g.BUBBLE_RADIUS * s, pen))
    return jpeg(photo)


def _answers(key: list[tuple[int, int]]) -> list[set[int]]:
    """إجابات طالب: الصحيح في الأسئلة الفردية الترتيب، وخطأ في الزوجية، ومتروك ومزدوج في آخرين."""
    choices = []
    for index, (_, answer) in enumerate(key):
        correct = max(answer, 0)
        choices.append({correct} if index % 2 == 0 else {(correct + 1) % len(g.OPTIONS)})
    choices[1] = set()
    choices[3] = {0, 2}
    return choices


@pytest.mark.parametrize("pen", [HEAVY, PENCIL], ids=lambda pen: pen.name)
def test_student_sheet_is_graded_with_its_printed_copy_key(teacher, roster, exam, pen):  # noqa: F811
    pk, _ = exam
    payload, frames = _sheets(teacher, pk)
    students = list(SectionStudent.objects.filter(owner=teacher).order_by("enrollment_no"))
    for index, frame in enumerate(frames[:2]):  # أ ثم ب بالتناوب
        form = payload["papers"][index]["form"]
        key = _key(pk, form)
        choices = _answers(key)
        scan = answer_scan.scan_sheet(teacher, _photo(frame, choices, pen))
        assert scan.referral is None, scan.message
        assert (scan.student, scan.paper, scan.form) == (students[index].pk, pk, form)
        assert [q.number for q in scan.questions] == [number for number, _ in key]
        assert scan.questions[1].state is MarkState.BLANK and not scan.questions[1].correct
        assert scan.questions[3].state is MarkState.CANCELLED and not scan.questions[3].correct
        for question, (_, answer), options in zip(scan.questions, key, choices, strict=True):
            assert question.answer == answer
            if len(options) == 1:
                assert question.state is MarkState.ANSWERED and {question.chosen} == options
                assert question.correct == (question.chosen == answer)
        assert scan.score == sum(1 for i in range(len(key)) if i % 2 == 0 and i != 1 and i != 3)
        assert scan.total == len(key)


def test_code_of_another_teacher_or_an_edited_paper_is_one_rejection(teacher, roster, exam):  # noqa: F811
    pk, _ = exam
    _, frames = _sheets(teacher, pk)
    data = _photo(frames[0], [])
    other = get_user_model().objects.create_user("other-teacher")
    assert answer_scan.scan_sheet(other, data).referral is Reason.CODE_REJECTED
    row = SavedPaper.objects.get(pk=pk)
    row.snapshot = {**row.snapshot, "title": row.snapshot["title"] + " (معدّل)"}
    row.save(update_fields=["snapshot"])
    rejected = answer_scan.scan_sheet(teacher, data)
    assert rejected.referral is Reason.CODE_REJECTED
    assert (rejected.student, rejected.paper, rejected.questions) == (None, None, ())


def test_key_sheet_without_a_code_is_referred(teacher, roster, exam):  # noqa: F811
    pk, _ = exam
    payload = student_copies.payload(teacher, pk, SECTION, "alternate")
    key_frame = docx_frames(build_docx(payload), ANSWER_GRID_CM)[-1]
    assert answer_scan.scan_sheet(teacher, _photo(key_frame, [])).referral is Reason.CODE_UNREADABLE


def test_quiz_copy_code_is_not_an_answer_sheet(teacher, roster, quiz):  # noqa: F811
    """رمز نسخة الاختبار القصير صالح لمعلمه، لكن لا ورقة تظليل له: يُحال ولا يُقرأ."""
    pk, _ = quiz
    code = student_copies.payload(teacher, pk, SECTION, "A")["codes"][0]["code"]
    from apps.papers import sheet_code

    img = g.render([1, 2, 3], qr_rows=sheet_code.qr_rows(code, border=sheet_code.QR_QUIET), code_text=code)
    frame = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    assert answer_scan.scan_sheet(teacher, _photo(frame, [{0}])).referral is Reason.NOT_ANSWER_SHEET


def test_ambiguous_sheet_keeps_its_clear_readings(teacher, roster, exam):  # noqa: F811
    """سؤال باهت يُحيل الورقة، وتبقى قراءة أسئلتها الواضحة وأرقام الملتبسة للمعلم."""
    pk, _ = exam
    _, frames = _sheets(teacher, pk)
    frame = frames[0]
    key = _key(pk, "A")
    s = frame.shape[1] / g.WIDTH
    pad = round(20 * s)
    page = np.pad(frame, pad, constant_values=255)
    clear = [(slot.bubbles[0].cx * s + pad, slot.bubbles[0].cy * s + pad) for slot in g.slots()[1 : len(key)]]
    page = shade(page, clear, g.BUBBLE_RADIUS * s, HEAVY)
    first = g.slots()[0].bubbles[2]
    center = (round(first.cx * s) + pad, round(first.cy * s) + pad)
    cv2.circle(page, center, round(2.3 * s), 215, -1)  # قرص رمادي فاتح (قتامة نحو 0.15): لا فارغ ولا مظلَّل
    photo, _ = as_photo(page)
    scan = answer_scan.scan_sheet(teacher, jpeg(photo))
    assert scan.referral is Reason.AMBIGUOUS and scan.ambiguous == (key[0][0],)
    assert all(q.state is MarkState.ANSWERED and q.chosen == 0 for q in scan.questions[1:])
    assert scan.student is not None and scan.message


def test_scanning_writes_nothing_and_returns_no_image(teacher, roster, exam):  # noqa: F811
    pk, _ = exam
    _, frames = _sheets(teacher, pk)
    data = _photo(frames[0], [{0}] * 3)
    before = (AuditLog.objects.count(), ItemResult.objects.count(), SectionStudent.objects.count())
    scan = answer_scan.scan_sheet(teacher, data)
    assert (AuditLog.objects.count(), ItemResult.objects.count(), SectionStudent.objects.count()) == before

    def walk(value):
        assert not isinstance(value, (np.ndarray, bytes, bytearray))
        if dataclasses.is_dataclass(value):
            for field in dataclasses.fields(value):
                walk(getattr(value, field.name))
        elif isinstance(value, (tuple, list)):
            for item in value:
                walk(item)

    walk(scan)
