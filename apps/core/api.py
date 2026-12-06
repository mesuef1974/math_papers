"""API مُنمَّط بـ Django Ninja تحت /api/v1/. المصادقة: جلسة Django (كوكي HttpOnly) + CSRF.

مخطط الأخطاء موحد: {"detail": رسالة عربية} وقد يرافقه "errors" بتفاصيل حقول المدخلات.
"""

from __future__ import annotations

import hmac
from typing import Annotated, Literal

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpRequest
from ninja import Field, NinjaAPI, Query, Schema, Status
from ninja.errors import HttpError, ValidationError
from ninja.security import HttpBearer, django_auth
from ninja.utils import check_csrf

from . import selectors, services
from .middleware import request_id_of

api = NinjaAPI(
    title="مولّد أوراق الرياضيات",
    version="1",
    docs_url="/docs/",
    docs_decorator=staff_member_required,  # التوثيق ومخطط OpenAPI للطاقم فقط
)


@api.exception_handler(ValidationError)
def invalid_input(request: HttpRequest, exc: ValidationError):
    return api.create_response(
        request, {"detail": "مدخلات غير صالحة. راجع القيم وحاول مرة أخرى.", "errors": exc.errors}, status=422
    )


class MeOut(Schema):
    id: int
    username: str
    is_staff: bool
    is_superuser: bool
    admin_url: str = ""  # يظهر للطاقم فقط
    permissions: list[str]
    school: str | None = None  # اسم مدرسة الحساب (M10)، وnull لحساب بلا مدرسة
    is_coordinator: bool = False  # منسّق المادة في مدرسته (M10.2): لوحة مقارنة شعب المدرسة
    school_block: str | None = None  # سبب منع الحساب بلا مدرسة (M10.1 ب) كما يرد في 403، وnull للمسموح


class LoginIn(Schema):
    username: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=256)


class AuditOut(Schema):
    id: int
    action: str
    target: str
    created_at: str


class PingOut(Schema):
    ok: bool
    site: str
    subtitle: str


@api.get("/ping", response=PingOut)
def ping(request: HttpRequest):
    return {"ok": True, "site": settings.SITE_TITLE, "subtitle": settings.SITE_SUBTITLE}


def me_payload(user) -> dict:
    membership = selectors.membership_of(user)
    return {
        "school": None if membership is None else membership.school.name,
        "is_coordinator": membership is not None and membership.is_coordinator,
        "school_block": selectors.school_block(user, membership),
        "admin_url": f"/{settings.ADMIN_URL}" if user.is_staff else "",
        "id": user.pk,
        "username": user.get_username(),
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        "permissions": sorted(user.get_all_permissions()),
    }


@api.get("/me", response=MeOut, auth=django_auth)
def me(request: HttpRequest):
    return me_payload(request.user)


@api.post("/auth/login", response=MeOut)
def auth_login(request: HttpRequest, payload: LoginIn):
    # الدخول بلا مصادقة سابقة، فـ Ninja لا يفحص CSRF تلقائيًا هنا: نفحصه صراحة ضد login CSRF.
    if check_csrf(request) is not None:
        raise HttpError(403, "انتهت صلاحية الصفحة. أعد تحميلها.")
    try:
        user = services.sign_in(request, payload.username, payload.password)
    except services.LockedOutError as error:
        raise HttpError(429, "محاولات كثيرة. حاول بعد ساعة.") from error
    if user is None:
        raise HttpError(401, "اسم المستخدم أو كلمة المرور غير صحيحة")
    return me_payload(user)


@api.post("/auth/logout", response={204: None}, auth=django_auth)
def auth_logout(request: HttpRequest):
    services.sign_out(request)
    return Status(204, None)


@api.get("/audit", response=list[AuditOut], auth=django_auth)
def audit(request: HttpRequest, limit: int = Query(50, ge=1, le=200)):
    if not request.user.is_staff:
        raise HttpError(403, "للمشرفين فقط")
    services.record_audit(action="audit.view", actor=request.user, request_id=request_id_of(request))
    return [
        {"id": row.pk, "action": row.action, "target": row.target, "created_at": row.created_at.isoformat()}
        for row in selectors.recent_audit(limit)
    ]


class BoardPushAuth(HttpBearer):
    """مفتاح سري ثابت لجهاز المالك وحده؛ المقارنة بزمن ثابت."""

    def authenticate(self, request: HttpRequest, token: str) -> bool | None:
        expected = settings.BOARD_PUSH_TOKEN
        return True if expected and hmac.compare_digest(token.encode(), expected.encode()) else None


class BoardRow(Schema):
    id: str = Field(max_length=40)
    title: str = Field("", max_length=300)
    group: Literal["running", "approval", "queued", "stuck", "done", "backlog"]
    at_stage: int = Field(ge=0, le=5)
    age: str = Field("", max_length=40)
    url: str = Field("", max_length=200, pattern=r"^(https://github\.com/.*)?$")
    note: str = Field("", max_length=300)


class BoardPulse(Schema):
    text: str = Field(max_length=500)
    warn: bool


class BoardView(Schema):
    stages: list[str] = Field(max_length=10)
    cards: list[BoardRow] = Field(max_length=500)
    pulse: BoardPulse


# حالة خطة المبادرات كما يقيسها scripts/plan_status.py على جهاز المالك (as_view): الدفتر محلي فلا تُحسب هنا.
PlanStatus = Literal["done", "active", "blocked", "todo"]
PlanId = Annotated[str, Field(max_length=20)]
PlanText = Annotated[str, Field(max_length=600)]
IsoDate = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class PlanCard(Schema):
    id: str = Field(max_length=40)
    state: str = Field(max_length=40)


class PlanMilestone(Schema):
    id: PlanId
    title: PlanText
    done_when: PlanText
    status: PlanStatus
    late: bool
    probes_ok: int = Field(ge=0, le=50)
    probes_total: int = Field(ge=0, le=50)
    cards: list[PlanCard] = Field(max_length=20)


class PlanKpi(Schema):
    key: str = Field(max_length=80)
    title: PlanText
    unit: str = Field(max_length=20)
    baseline: float | None
    target: float
    value: float | None
    met: bool | None


class PlanDecision(Schema):
    text: PlanText
    status: str = Field(max_length=20)


class PlanInitiative(Schema):
    id: PlanId
    title: PlanText
    wave: PlanId
    goal: PlanText
    status: PlanStatus
    ready: bool
    waiting_on: list[PlanId] = Field(max_length=30)
    milestones: list[PlanMilestone] = Field(max_length=30)
    kpis: list[PlanKpi] = Field(max_length=20)
    decisions: list[PlanDecision] = Field(max_length=30)
    risks: list[PlanText] = Field(max_length=20)


class PlanWave(Schema):
    id: PlanId
    title: PlanText
    due: IsoDate
    initiatives: list[PlanId] = Field(max_length=40)
    done: int = Field(ge=0)
    total: int = Field(ge=0)


class PlanSummary(Schema):
    milestones_done: int = Field(ge=0)
    milestones_total: int = Field(ge=0)
    late: list[PlanId] = Field(max_length=200)
    kpis_met: int = Field(ge=0)
    kpis_unmeasured: int = Field(ge=0)
    kpis_total: int = Field(ge=0)
    open_decisions: int = Field(ge=0)


class PlanView(Schema):
    title: PlanText
    date: IsoDate
    summary: PlanSummary
    principles: list[PlanText] = Field(max_length=30)
    waves: list[PlanWave] = Field(max_length=20)
    next: list[PlanId] = Field(max_length=200)
    initiatives: list[PlanInitiative] = Field(max_length=40)


class BoardIn(BoardView):
    plan: PlanView | None = None  # تعذّر قياس الخطة على الجهاز لا يمنع وصول اللوحة


class BoardOut(Schema):
    received_at: str | None
    board: BoardView | None


class PlanOut(Schema):
    received_at: str | None
    plan: PlanView | None


@api.post("/automation/snapshot", response={204: None}, auth=BoardPushAuth())
def automation_push(request: HttpRequest, payload: BoardIn):
    services.store_board_snapshot(payload.dict())
    return Status(204, None)


@api.get("/automation/board", response=BoardOut, auth=django_auth)
def automation_board(request: HttpRequest):
    if not request.user.is_superuser:
        raise HttpError(403, "للمشرف العام فقط")
    row = selectors.board_snapshot()
    if row is None:
        return {"received_at": None, "board": None}
    return {"received_at": row.updated_at.isoformat(), "board": row.payload}


@api.get("/automation/plan", response=PlanOut, auth=django_auth)
def automation_plan(request: HttpRequest):
    """صفحة «الخطة»: فيها الترخيص وقرارات المالك، فللمشرف العام وحده."""
    if not request.user.is_superuser:
        raise HttpError(403, "للمشرف العام فقط")
    row = selectors.board_snapshot()
    if row is None:
        return {"received_at": None, "plan": None}
    return {"received_at": row.updated_at.isoformat(), "plan": row.payload.get("plan")}
