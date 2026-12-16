"""لقطة باقة الحصة (المرحلة 2): الحفظ idempotent، واللقطة تبقى ما لم يتغير التحضير، وحمولة الطباعة يقبلها المخطط."""

import pytest
from django.contrib.auth import get_user_model

from apps.curriculum.courses import GRADE10_SLUG
from apps.papers.api import PrintPayload
from apps.planning.models import Assignment, AssignmentItem
from apps.planning.services import lesson_package_payload, save_lesson_package


@pytest.fixture
def teacher(loaded_courses):
    return get_user_model().objects.create_user("package-teacher")


def _rows():
    return list(Assignment.objects.values_list("pk", "kind")), list(AssignmentItem.objects.values_list("pk"))


@pytest.mark.django_db
def test_saving_twice_changes_nothing_and_a_new_digest_replaces(teacher):
    first = save_lesson_package(teacher, GRADE10_SLUG, "1.1", 2)
    assert first and AssignmentItem.objects.count() >= len(first)
    before = _rows()
    save_lesson_package(teacher, GRADE10_SLUG, "1.1", 2)
    assert _rows() == before
    Assignment.objects.update(prep_digest="old")
    again = save_lesson_package(teacher, GRADE10_SLUG, "1.1", 2)
    assert [a.kind for a in again] == [a.kind for a in first]
    assert Assignment.objects.count() == len(first)
    assert not Assignment.objects.filter(prep_digest="old").exists()


def _sizes():
    return {a.kind: a.items.count() for a in Assignment.objects.all()}


@pytest.mark.django_db
def test_a_gap_the_generators_now_fill_replaces_the_snapshot(teacher):
    """قرار المالك 2026-12-09: اللقطة التي نقصها بند أو ورقة والتحضير كما هو تُعاد حين يملؤه التأليف الحالي."""
    first = save_lesson_package(teacher, GRADE10_SLUG, "1.1", 2)
    full = _sizes()
    AssignmentItem.objects.filter(assignment=first[0], order=1).delete()
    save_lesson_package(teacher, GRADE10_SLUG, "1.1", 2)
    assert _sizes() == full
    Assignment.objects.filter(kind=first[-1].kind).delete()
    again = save_lesson_package(teacher, GRADE10_SLUG, "1.1", 2)
    assert [a.kind for a in again] == [a.kind for a in first] and _sizes() == full


@pytest.mark.django_db
def test_a_complete_snapshot_stays_as_delivered(teacher):
    """تغيّر الصياغة مع تساوي الأعداد، وزيادة اللقطة على التأليف، لا يعيدانها."""
    first = save_lesson_package(teacher, GRADE10_SLUG, "1.1", 2)
    item = AssignmentItem.objects.filter(assignment=first[0]).first()
    AssignmentItem.objects.filter(pk=item.pk).update(snapshot={"delivered": True})
    extra = AssignmentItem.objects.create(assignment=first[0], order=999, snapshot={"extra": True})
    before = _rows()
    save_lesson_package(teacher, GRADE10_SLUG, "1.1", 2)
    assert _rows() == before
    assert AssignmentItem.objects.get(pk=item.pk).snapshot == {"delivered": True}
    assert AssignmentItem.objects.filter(pk=extra.pk).exists()


@pytest.mark.django_db
def test_a_card_repeating_a_class_exercise_replaces_the_snapshot(teacher):
    """قرار المالك 2026-12-16: اللقطة التي يعيد فحصها أو خروجها تمرينًا من التدريب الصفي تُجدَّد مرة، والأعداد كما هي."""
    first = {a.kind: a for a in save_lesson_package(teacher, "g12-sci-s1", "2.1", 1)}
    sizes = _sizes()
    solved = first["classwork"].items.order_by("order").last().snapshot
    assert solved["number"] == 7
    AssignmentItem.objects.filter(assignment=first["exit"]).update(snapshot=solved)
    save_lesson_package(teacher, "g12-sci-s1", "2.1", 1)
    assert _sizes() == sizes
    assert "number" not in AssignmentItem.objects.get(assignment__kind="exit").snapshot
    before = _rows()
    save_lesson_package(teacher, "g12-sci-s1", "2.1", 1)
    assert _rows() == before


@pytest.mark.django_db
def test_print_payload_passes_the_schema_and_keeps_book_exercises_to_numbers(teacher):
    # الحصة الأخيرة من درس ممتلئ: هدف المثال 5 مع تدريبات الدرس كله، وفيها المصادر الثلاثة
    payload = lesson_package_payload(teacher, GRADE10_SLUG, "1.1", 3, section="10-1")
    parsed = PrintPayload.model_validate(payload)
    assert parsed.package and not parsed.papers
    assert parsed.package.grade.startswith("الصف 10")
    entries = [e for s in parsed.package.sheets for e in s.entries]
    assert {e.source for e in entries} == {"book", "generated", "item"}
    assert all(not e.stem and e.number for e in entries if e.source == "book")
    assert all(e.stem and (e.answer or e.answer_index >= 0) for e in entries if e.source != "book")
