from datetime import date

import pytest

from apps.core.models import BoardSnapshot
from scripts import plan_status

pytestmark = pytest.mark.django_db

PUSH = "/api/v1/automation/snapshot"
BOARD = "/api/v1/automation/board"
PLAN = "/api/v1/automation/plan"
CARD = {"id": "20261126-abc123", "title": "بطاقة", "group": "running", "at_stage": 1}
PAYLOAD = {"stages": ["في الطابور", "البرمجة"], "cards": [CARD], "pulse": {"text": "نبض", "warn": False}}


def push(client, token, payload=PAYLOAD):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    return client.post(PUSH, payload, content_type="application/json", **headers)


@pytest.mark.parametrize(("configured", "sent"), [("s3cret", None), ("s3cret", "wrong"), ("", "anything")])
def test_push_refused_without_the_configured_key(client, settings, configured, sent):
    settings.BOARD_PUSH_TOKEN = configured
    assert push(client, sent).status_code == 401
    assert not BoardSnapshot.objects.exists()


def test_push_replaces_single_row_and_superuser_reads_it(client, settings, admin_user):
    settings.BOARD_PUSH_TOKEN = "s3cret"
    assert push(client, "s3cret", PAYLOAD | {"cards": []}).status_code == 204
    assert push(client, "s3cret").status_code == 204
    assert BoardSnapshot.objects.count() == 1
    client.force_login(admin_user)
    body = client.get(BOARD).json()
    assert body["received_at"]
    assert body["board"]["cards"][0]["id"] == CARD["id"]


def test_foreign_link_rejected(client, settings):
    settings.BOARD_PUSH_TOKEN = "s3cret"
    bad = PAYLOAD | {"cards": [CARD | {"url": "javascript:alert(1)"}]}
    assert push(client, "s3cret", bad).status_code == 422


def test_board_is_for_superuser_only(client, django_user_model):
    assert client.get(BOARD).status_code == 401
    client.force_login(django_user_model.objects.create_user("staff", password="x", is_staff=True))
    assert client.get(BOARD).status_code == 403


def test_empty_board(client, admin_user):
    client.force_login(admin_user)
    assert client.get(BOARD).json() == {"received_at": None, "board": None}


def real_plan_view() -> dict:
    """حالة الخطة الحقيقية كما يرسلها المشغّل، ببطاقات مدموجة كلها (الدفتر محلي لا في CI)."""
    tree = plan_status.WorkTree(plan_status.ROOT)
    return plan_status.view(tree, date(2026, 12, 5), lambda card: "merged", local=plan_status.ROOT)


def test_plan_round_trips_for_the_superuser_and_stays_off_the_board(client, settings, admin_user):
    settings.BOARD_PUSH_TOKEN = "s3cret"
    view = real_plan_view()
    assert push(client, "s3cret", PAYLOAD | {"plan": view}).status_code == 204
    client.force_login(admin_user)
    body = client.get(PLAN).json()
    assert body["received_at"]
    assert body["plan"] == view, "الصفحة تعرض قياس الوثيقة كما أُرسل"
    assert "plan" not in client.get(BOARD).json()["board"], "البث الحي يُقرأ كل عشر ثوانٍ فلا يحمل الخطة"


def test_board_without_plan_still_arrives(client, settings, admin_user):
    settings.BOARD_PUSH_TOKEN = "s3cret"
    assert push(client, "s3cret", PAYLOAD | {"plan": None}).status_code == 204
    client.force_login(admin_user)
    assert client.get(PLAN).json()["plan"] is None
    assert client.get(BOARD).json()["board"]["cards"][0]["id"] == CARD["id"]


def test_plan_status_outside_its_vocabulary_is_rejected(client, settings):
    settings.BOARD_PUSH_TOKEN = "s3cret"
    view = real_plan_view()
    view["initiatives"][0]["status"] = "<script>"
    assert push(client, "s3cret", PAYLOAD | {"plan": view}).status_code == 422
    assert not BoardSnapshot.objects.exists()


def test_plan_is_for_superuser_only(client, django_user_model):
    assert client.get(PLAN).status_code == 401
    client.force_login(django_user_model.objects.create_user("staff", password="x", is_staff=True))
    assert client.get(PLAN).status_code == 403


def test_empty_plan(client, admin_user):
    client.force_login(admin_user)
    assert client.get(PLAN).json() == {"received_at": None, "plan": None}
