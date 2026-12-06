"""رمز الورقة الموقَّع (M7.1): الوصفة تعود كما هي من رمزها، والرمز المعدَّل أو المختلق أو المخالف للشكل يُرفض بالتوقيع.

قراءته من نص Word ومن حمولة صفحة الطباعة، وخلوّه من الاسم ورقم القيد، ورفض طالب معلم آخر: `apps/planning/tests/test_exit_cards.py`.
"""

from dataclasses import replace

import pytest
import segno

from apps.papers import sheet_code
from apps.papers.sheet_code import InvalidSheetCodeError, SavedCopy, SheetRecipe, StudentSheet

GENERATOR = "a1b2c3d4e5f6"  # pragma: allowlist secret — بصمة مولّد مختلقة للاختبار لا سرّ
RECIPE = SheetRecipe("exit", "g10-s1", "3.1", 2, 3, 123456, 987, GENERATOR, "vertex_from_graph")
REMEDIAL = StudentSheet("remedial", "g12-sci-s2", "4.2", 987, GENERATOR)
DIGEST = "0f1e2d3c4b5a"  # pragma: allowlist secret — بصمة نسخة مختلقة للاختبار لا سرّ
COPY = SavedCopy("quiz", 17, "B", 987, GENERATOR, DIGEST)


def test_code_round_trips_the_recipe():
    code = sheet_code.encode(RECIPE)
    assert sheet_code.decode(code) == RECIPE
    assert sheet_code.decode(f"  {code}\n") == RECIPE  # كما يُقرأ من سطر نص
    assert sheet_code.encode(RECIPE) == code  # حتمي: الوصفة نفسها رمز واحد في PDF وWord وكل إعادة بناء
    assert sheet_code.find_codes(f"الاسم: سالم\n{code}\nالشعبة") == [code]


def test_exit_code_layout_is_unchanged():
    """رموز بطاقات الخروج المطبوعة قبل تخطيط الورقة العلاجية: النص نفسه بايتًا بايتًا، فتُقرأ كما هي."""
    body = sheet_code.encode(RECIPE).rsplit(":", 1)[0]
    assert body == f"1/X/g10-s1/3.1/2/3/123456/987/{GENERATOR}/vertex_from_graph"


def test_remedial_code_identifies_student_and_sheet_only():
    """الورقة العلاجية (M7.1 ب): تخطيطها الثاني صاحبها ودرسها وبصمة المولّد، بلا بذرة ولا أجزاء ولا اسم."""
    code = sheet_code.encode(REMEDIAL)
    assert code.rsplit(":", 1)[0] == f"2/R/g12-sci-s2/4.2/987/{GENERATOR}"
    assert sheet_code.decode(code) == REMEDIAL
    assert sheet_code.encode(REMEDIAL) == code
    exit_code = sheet_code.encode(RECIPE)
    assert sheet_code.find_codes(f"{exit_code}\nسالم\n{code}") == [exit_code, code]
    with pytest.raises(InvalidSheetCodeError):
        sheet_code.decode(code.replace("/987/", "/988/", 1))


def test_saved_copy_code_identifies_paper_form_student_and_print():
    """نسخة الطالب من ورقة محفوظة (M7.1 ب2): تخطيطها الثالث رقم الورقة والنموذج والطالب وبصمتا المولّد والنسخة."""
    code = sheet_code.encode(COPY)
    assert code.rsplit(":", 1)[0] == f"3/Q/17/B/987/{GENERATOR}/{DIGEST}"
    assert sheet_code.decode(code) == COPY
    remedial = sheet_code.encode(REMEDIAL)
    assert sheet_code.find_codes(f"{remedial}\nسالم\n{code}") == [remedial, code]
    for tampered in (
        code.replace("/B/", "/A/", 1),  # نموذج آخر
        code.replace("/17/", "/18/", 1),  # ورقة أخرى
        code.replace(f"/{DIGEST}:", "/0f1e2d3c4b5b:", 1),  # نسخة أخرى  pragma: allowlist secret
    ):
        with pytest.raises(InvalidSheetCodeError):
            sheet_code.decode(tampered)
    for bad in (
        SavedCopy("quiz", 17, "C", 987, GENERATOR, DIGEST),
        SavedCopy("exit", 17, "A", 987, GENERATOR, DIGEST),
    ):
        with pytest.raises(ValueError):
            sheet_code.encode(bad)


def test_saved_exam_copy_code_shares_the_copy_layout():
    """نسخة الاختبار التجريبي (M7.1 ب3): تخطيط النسخ نفسه برمز نوعها E، ورموز القصير `3/Q` كما هي."""
    exam = replace(COPY, kind="exam")
    code = sheet_code.encode(exam)
    assert code.rsplit(":", 1)[0] == f"3/E/17/B/987/{GENERATOR}/{DIGEST}"
    assert sheet_code.decode(code) == exam
    assert sheet_code.encode(COPY).rsplit(":", 1)[0] == f"3/Q/17/B/987/{GENERATOR}/{DIGEST}"
    with pytest.raises(InvalidSheetCodeError):
        sheet_code.decode(code.replace("3/E/", "3/Q/", 1))  # النوع داخل التوقيع
    for kind in ("worksheet", "remedial"):
        with pytest.raises(ValueError):
            sheet_code.encode(replace(COPY, kind=kind))


@pytest.mark.parametrize(
    "change",
    [
        lambda code: code.replace("/987/", "/988/", 1),  # طالب آخر
        lambda code: code.replace("/123456/", "/123457/", 1),  # بذرة أخرى
        lambda code: code.replace("/3.1/", "/3.2/", 1),  # درس آخر
        lambda code: code[:-1] + ("A" if code[-1] != "A" else "B"),  # توقيع معدَّل
        lambda code: code.rsplit(":", 1)[0] + ":" + "A" * sheet_code.SIGNATURE_CHARS,  # توقيع مختلق
    ],
)
def test_tampered_code_is_rejected(change):
    code = sheet_code.encode(RECIPE)
    tampered = change(code)
    assert tampered != code
    with pytest.raises(InvalidSheetCodeError):
        sheet_code.decode(tampered)


def test_code_signed_with_another_key_is_rejected(settings):
    settings.SECRET_KEY = "another-key-" + "x" * 40  # pragma: allowlist secret
    forged = sheet_code.encode(replace(RECIPE, student=1))
    settings.SECRET_KEY = "the-real-key-" + "y" * 40  # pragma: allowlist secret
    with pytest.raises(InvalidSheetCodeError):
        sheet_code.decode(forged)


def test_printed_code_survives_key_rotation(settings):
    settings.SECRET_KEY = "old-key-" + "x" * 40  # pragma: allowlist secret
    printed = sheet_code.encode(RECIPE)
    settings.SECRET_KEY = "new-key-" + "y" * 40  # pragma: allowlist secret
    settings.SECRET_KEY_FALLBACKS = ["old-key-" + "x" * 40]  # pragma: allowlist secret
    assert sheet_code.decode(printed) == RECIPE


def test_code_is_signed_under_its_own_salt(settings):
    """توقيع Django لغرض آخر بالمفتاح نفسه (رمز صفحة الطباعة مثلًا) لا يصلح رمز ورقة."""
    from django.core import signing

    value = sheet_code.encode(RECIPE).rsplit(":", 1)[0]
    other = signing.Signer(salt="papers.pdf.print", algorithm="sha256").sign(value)
    with pytest.raises(InvalidSheetCodeError):
        sheet_code.decode(other[: len(value) + 1 + sheet_code.SIGNATURE_CHARS])


@pytest.mark.parametrize(
    "body",
    [
        "1/X/g10-s1/3.1/02/3/123456/987/a1b2c3d4e5f6/v",  # صفر بادئ: الرقم بصيغته الوحيدة
        "1/Z/g10-s1/3.1/2/3/123456/987/a1b2c3d4e5f6/v",  # نوع بلا ورقة
        "2/X/g10-s1/3.1/2/3/123456/987/a1b2c3d4e5f6/v",  # إصدار شكل آخر
        "1/X/g10-s1/3.1/2/3/123456/987/A1B2/v",  # بصمة مولّد خارج شكلها
        "2/R/g12-sci-s2/4.2/987/a1b2c3d4e5f6/v",  # حقل زائد على تخطيط العلاجية
        "2/R/g12-sci-s2/4.2/a1b2c3d4e5f6",  # حقل ناقص
        "2/X/g12-sci-s2/4.2/987/a1b2c3d4e5f6",  # نوع ليس من أنواع التخطيط
        "1/R/g10-s1/3.1/2/3/123456/987/a1b2c3d4e5f6/v",  # العلاجية بتخطيط البند
        "3/R/g12-sci-s2/4.2/987/a1b2c3d4e5f6",  # إصدار لا تخطيط له
    ],
)
def test_signed_but_malformed_code_is_rejected(body):
    signed = sheet_code._signer().sign(body)
    with pytest.raises(InvalidSheetCodeError):
        sheet_code.decode(signed)


@pytest.mark.parametrize("text", ["", "1/X:abc", "سالم المري", "1/X/g10-s1/3.1/2/3/1/9/a1b2c3d4e5f6/v"])
def test_garbage_is_rejected(text):
    with pytest.raises(InvalidSheetCodeError):
        sheet_code.decode(text)


def test_recipe_outside_the_code_shape_is_not_encoded():
    with pytest.raises(ValueError, match="شكل الرمز"):
        sheet_code.encode(replace(RECIPE, variant="اسم عربي"))
    with pytest.raises(ValueError, match="نوع ورقة"):
        sheet_code.encode(replace(RECIPE, kind="quiz"))
    with pytest.raises(ValueError, match="نوع ورقة"):
        sheet_code.encode(replace(RECIPE, kind="remedial"))  # لكل نوع تخطيطه
    with pytest.raises(ValueError, match="نوع ورقة"):
        sheet_code.encode(replace(REMEDIAL, kind="exit"))
    with pytest.raises(ValueError, match="شكل الرمز"):
        sheet_code.encode(replace(REMEDIAL, lesson="٤.٢"))


def test_qr_rows_are_segnos_matrix_of_the_code():
    code = sheet_code.encode(RECIPE)
    rows = sheet_code.qr_rows(code)
    expected = segno.make(code, error=sheet_code.QR_ERROR, micro=False)
    assert len(rows) == expected.symbol_size(border=0)[0] and {len(row) for row in rows} == {len(rows)}
    assert rows == tuple("".join(str(int(bool(m))) for m in row) for row in expected.matrix_iter(border=0))
    assert len(rows) <= 41  # الإصدار 6 فأقل: وحدات تقرؤها الكاميرا في QR بعرض 2.8 سم
    png = sheet_code.qr_png(code)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
