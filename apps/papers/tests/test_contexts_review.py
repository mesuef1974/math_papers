"""ملف مراجعة قوالب السياق (M8.2): كل قالب ببصمته وحالته، وكل مشهد بنوعيه وخطوة نمذجته، ومسألتان مولَّدتان."""

import io
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command
from docx import Document

from apps.papers.domain.contexts import CONTEXTS, Context, is_approved, wording_digest
from apps.papers.word.contexts_review import review_document


def text_of(data: bytes) -> str:
    return "\n".join(paragraph.text for paragraph in Document(io.BytesIO(data)).paragraphs)


def status(context: Context) -> str:
    return "معتمد" if is_approved(context) else "مسودة"


def test_review_document_shows_every_scene_of_every_context_with_its_digest():
    chosen = [context for context in CONTEXTS.values() if context.lesson == "2.10"]
    text = text_of(review_document(chosen, "الدرس 2.10"))
    for context in chosen:
        assert f"البصمة {wording_digest(context)} — {status(context)}" in text and context.name in text
    scenes = sum(len(context.scenes) for context in chosen)
    assert text.count("المشهد ") == scenes
    assert text.count("النص المقالي:") == text.count("النص الموضوعي:") == scenes
    assert text.count("خطوة النمذجة:") == scenes + 2 * len(chosen)
    assert text.count("الجواب:") == 2 * len(chosen)


def test_review_document_is_deterministic():
    chosen = [CONTEXTS["service_circle"]]
    assert text_of(review_document(chosen, "د")) == text_of(review_document(chosen, "د"))


def test_command_writes_the_review_and_prints_each_digest(tmp_path: Path):
    out, stdout = tmp_path / "review.docx", io.StringIO()
    call_command(
        "contexts_review", "--out", str(out), "--lessons", "1.1", "--batch", "الوحدة 1", stdout=stdout
    )
    chosen = [context for context in CONTEXTS.values() if context.lesson == "1.1"]
    printed = stdout.getvalue()
    for context in chosen:
        assert f"{context.name}\t{wording_digest(context)}\t{status(context)}" in printed
    assert "الوحدة 1" in text_of(out.read_bytes())


def test_command_refuses_a_lesson_without_contexts(tmp_path: Path):
    with pytest.raises(CommandError):
        call_command("contexts_review", "--out", str(tmp_path / "r.docx"), "--lessons", "9.9")
