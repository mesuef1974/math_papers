"""لوحة الإدارة: أهداف الأمثلة تُرى ولا تُعدَّل، وعدّها في قائمة ملفات الدروس باستعلام واحد."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils.html import escape

from apps.curriculum.courses import GRADE10_SLUG
from apps.knowledge.models import ExampleObjective, LessonProfile

pytestmark = pytest.mark.django_db

CHANGELIST = "admin:knowledge_exampleobjective_changelist"


def grade10_objective() -> ExampleObjective:
    return ExampleObjective.objects.filter(lesson__course__slug=GRADE10_SLUG).select_related("lesson").first()


def test_grade_ten_example_objectives_are_listed(admin_client, loaded_courses):
    objective = grade10_objective()
    assert objective is not None
    response = admin_client.get(reverse(CHANGELIST), {"q": objective.lesson.code})
    assert response.status_code == 200
    assert escape(objective.behavior) in response.content.decode()


def test_course_filter_keeps_only_that_course(admin_client, loaded_courses):
    objective = grade10_objective()
    response = admin_client.get(
        reverse(CHANGELIST), {"lesson__course__id__exact": objective.lesson.course_id}
    )
    assert response.status_code == 200
    expected = ExampleObjective.objects.filter(lesson__course__slug=GRADE10_SLUG).count()
    assert response.context["cl"].result_count == expected
    assert 0 < expected < ExampleObjective.objects.count()


def test_example_objectives_are_read_only(admin_client, loaded_courses):
    objective = grade10_objective()
    before = ExampleObjective.objects.count()
    add = admin_client.post(reverse("admin:knowledge_exampleobjective_add"), {})
    change = admin_client.post(
        reverse("admin:knowledge_exampleobjective_change", args=[objective.pk]), {"behavior": "غير ذلك"}
    )
    delete = admin_client.post(
        reverse("admin:knowledge_exampleobjective_delete", args=[objective.pk]), {"post": "yes"}
    )
    assert (add.status_code, change.status_code, delete.status_code) == (403, 403, 403)
    assert ExampleObjective.objects.count() == before
    objective.refresh_from_db()
    assert objective.behavior != "غير ذلك"
    # المشرف يفتح الصف للاطلاع.
    assert (
        admin_client.get(reverse("admin:knowledge_exampleobjective_change", args=[objective.pk])).status_code
        == 200
    )


def test_lesson_profile_list_counts_objectives_without_a_query_per_row(admin_client, loaded_courses):
    url = reverse("admin:knowledge_lessonprofile_changelist")
    profile = LessonProfile.objects.filter(lesson__course__slug=GRADE10_SLUG).select_related("lesson").first()
    expected = ExampleObjective.objects.filter(lesson=profile.lesson).count()
    assert expected > 0

    def queries(params: dict) -> int:
        with CaptureQueriesContext(connection) as captured:
            response = admin_client.get(url, params)
        assert response.status_code == 200
        return len(captured)

    rows = LessonProfile.objects.count()
    assert rows > 20
    # صفحة بصف واحد وصفحة بكل الصفوف: العدد نفسه من الاستعلامات.
    assert queries({"lesson__id__exact": profile.lesson_id}) == queries({})

    response = admin_client.get(url, {"lesson__id__exact": profile.lesson_id})
    (listed,) = response.context["cl"].result_list
    assert listed._example_objectives == expected
