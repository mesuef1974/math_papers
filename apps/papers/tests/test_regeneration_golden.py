"""إعادة توليد أوراق قبل مقرر-الدرس: البصمات مثبتة من الشيفرة السابقة للمرحلة 1، فأي انزياح في البذرة أو الصيغ يكسرها."""

import hashlib
import json
from pathlib import Path

import pytest
from django.core.cache import cache

from apps.papers import services
from apps.papers.domain.generators import Problem, available_lessons, generator_version
from apps.papers.domain.ideas import IdeaPlan

GOLDEN = Path(__file__).with_name("golden_papers.json")
SLUG = "g12-sci-s1-2026-27-forecast"
SEED = 20261116


def without_display(value):
    """نسخة بلا مفتاح source في أي جزء."""
    if isinstance(value, dict):
        return {k: without_display(v) for k, v in value.items() if k != "source"}
    if isinstance(value, list):
        return [without_display(v) for v in value]
    return value


def digest(paper: dict) -> int:
    """أول 64 بتًا من SHA-1 رقمًا عشريًا: كاشف الأسرار يعدّ السداسي العشري الطويل سرًّا.
    سطر الصف (grade) وعنوان غلاف الحزمة (bundle_title) ومصدر الجزء في الكتاب (source، من رقم مثال الصيغة) حقول عرض
    أُضيفت بعد التثبيت ولا تمسّ المسائل، فلا تدخل البصمة."""
    text = json.dumps(
        without_display({k: v for k, v in paper.items() if k not in ("grade", "bundle_title")}),
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return int(hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:16], 16)


def current_digests() -> dict[str, int]:
    cache.clear()
    result = {"generator_version": int(generator_version()[:16], 16)}
    result["exam:A"] = digest(services.build_exam(SLUG, SEED, "A"))
    result["exam:B"] = digest(services.build_exam(SLUG, SEED, "B"))
    for code in sorted(available_lessons()):
        result[f"worksheet:{code}"] = digest(services.build_worksheet(code, 6, SEED))
        result[f"worksheet-B:{code}"] = digest(services.build_worksheet(code, 6, SEED, form="B"))
        result[f"quiz:{code}"] = digest(services.build_quiz([code], SEED))
        result[f"bundle:{code}"] = digest(services.build_bundle_item(SLUG, code, SEED))
    return result


@pytest.mark.django_db
def test_papers_regenerate_identically_after_course_keys(monkeypatch):
    # توزيع مواضع الإجابة (بعد التثبيت) ينقل الخيار الصحيح وحده بمولّد أعداد خاص؛ بتعطيله تعود الأوراق المثبتة حرفيًا،
    # فالبصمات تبقى شاهدًا على البذرة والصيغ. ما يفعله التوزيع نفسه في test_answer_positions.
    monkeypatch.setattr(services, "balance_answers", lambda questions, rng: None)
    # والصياغة الموضوعية (بعد التثبيت) تبدّل نص السؤال المعروض ببدائل وحده، لا المسألة ولا بصمتها؛ ما تفعله في
    # test_mcq_wording.
    monkeypatch.setattr(Problem, "stem_for", lambda problem, kind: problem.stem)
    # وخطة الأفكار (بعد التثبيت) تمنع تكرار الفكرة بين خانات الاختبار، فتغيّر صيغة خانة في البذور التي كررتها؛
    # بتعطيلها يعود الاختيار خانةً خانةً كما ثُبّت. ما تفعله الخطة نفسها في test_idea_repetition.
    monkeypatch.setattr(IdeaPlan, "allowed", IdeaPlan.unplanned)
    # وترتيب ورقة العمل بالمستوى K ثم A ثم R (بعد التثبيت) يعيد ترتيب مسائلها بعد توليدها ويرقّمها من جديد وحده، لا
    # المسائل ولا بذرتها؛ بتعطيله تعود بترتيب توليدها كما ثُبّتت. ما يفعله الترتيب نفسه في
    # test_api.test_worksheet_goes_from_easy_to_hard_and_form_b_follows.
    monkeypatch.setattr(services, "by_level", lambda questions, course: list(questions))
    expected = json.loads(GOLDEN.read_text(encoding="utf-8"))
    actual = current_digests()
    assert actual.keys() == expected.keys()
    assert [key for key in expected if actual[key] != expected[key]] == []
