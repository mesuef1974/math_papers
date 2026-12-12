"""حارس عزل المدارس (M10.1 أ، قرار المالك 2026-12-06): نشر واحد وقاعدة واحدة بعزل منطقي.

مدرستان ومعلم في كل منهما ببيانات كاملة في المقرر والدرس والحصة والشعبة أنفسها: طلاب ونتائج وموافقات وقرار تهيئة
وورقة محفوظة ومهمة ملف، وملفات العامل (الباقة والحزمة وبطاقات الخروج والحزمة العلاجية وتقارير الأسبوع والعرض) بالتخزين
المحلي. المسارات تُعدَّد من الموجّهات المركّبة على `apps.core.api.api` لا من قائمة يدوية، فلا يمرّ مسار جديد بلا حالة:
كل معامل يُملأ من `VALUES` وكل جسم من `BODIES`، والغائب يُفشل الاختبار باسم المسار.

لكل مسار طلب بجلسة المعلم الأول (الضابط: 2xx، ولمسارات البيانات علامته، فالمعرّفات صحيحة) ثم بجلسة معلم المدرسة
الثانية بمعرّفات بيانات الأول. الرد 403 أو 404 أو 2xx خالٍ من بياناته: لا علامة نصية (اسم طالب ولا رقم قيد ولا عنوان
ورقة ولا اسم مدرسته)، ولا ملف من ملفاته بتجزئته، ولا عدد نتائج: رد القراءة نفسه قبل حذف بيانات الأول وبعده (داخل
savepoint يُرجَع). والكتابة على معرّفاته لا تغيّر صفوفه ولا ملفاته. المستثنى `EXEMPT` بسببه.

والمعلمان منسّقا مادة في مدرستيهما (M10.2): لوحة المقارنة الوحيدة التي تقرأ صفوف حسابات أخرى، فلوحة الثاني لا تحمل اسم
الأول المعروض ولا شيئًا من شعبه، ولوحة الأول تحمله (ضابط).
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import tempfile
import zipfile
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import models, transaction
from django.test import Client
from django.utils import timezone
from pydantic import BaseModel

from apps.assets.models import Asset
from apps.assets.services import link_token
from apps.assets.storage import get_storage
from apps.assets.tests.conftest import make_png
from apps.core.services import assign_school, ensure_school, set_coordinator
from apps.curriculum.courses import GRADE10_SLUG
from apps.curriculum.models import Lesson
from apps.papers import pdf
from apps.papers.access import ensure_teacher
from apps.planning.domain.guardian_report import week_of
from apps.planning.selectors import lesson_preps

pytestmark = [pytest.mark.django_db(transaction=False), pytest.mark.usefixtures("loaded_courses")]

PASSWORD = "Rasm-Bayani-2026"  # pragma: allowlist secret
COURSE = GRADE10_SLUG
LESSON = "1.1"
K = 2
SECTION = "10/3"
FINAL = "g10-s1-2026-27-final"
OK = range(200, 300)
DENIED = (403, 404)


# ---------- التعداد ----------


@dataclass(frozen=True)
class Route:
    method: str
    path: str  # كما سُجّل في الموجّه، بشرطة بادئة موحدة
    operation: Any = field(compare=False, hash=False, repr=False)

    @property
    def name(self) -> str:
        return f"{self.method} {self.path}"


def mounted_routes() -> list[Route]:
    """كل عملية على الموجّهات المركّبة. `config.urls` يركّبها فيُستورد أولًا، وإلا عُدَّت مسارات core وحدها."""
    import config.urls  # noqa: F401
    from apps.core.api import api

    routes = []
    for prefix, router in api._routers:
        for path, view in router.path_operations.items():
            for operation in view.operations:
                for method in operation.methods:
                    routes.append(Route(method, "/" + (prefix + path).lstrip("/"), operation))
    return sorted(routes, key=lambda r: (r.path, r.method))


def test_enumeration_covers_every_mounted_router_and_url():
    import config.urls  # noqa: F401
    from apps.assets.api import router as assets_router
    from apps.core.api import api
    from apps.knowledge.api import router as knowledge_router
    from apps.papers.api import router as papers_router
    from apps.planning.api import router as planning_router

    routes = mounted_routes()
    owners = {id(router) for _, router in api._routers}
    for router in (papers_router, assets_router, planning_router, knowledge_router):
        assert id(router) in owners, "موجّه غير مركّب على api"
        assert router.path_operations, "موجّه بلا مسارات"
    patterns = {p.pattern._route for p in api.urls[0]} - {
        "",
        "docs/",
        "openapi.json",
    }  # الجذر والتوثيق للطاقم
    paths = {r.path.lstrip("/").replace("{int:", "<int:").replace("{", "<").replace("}", ">") for r in routes}
    assert patterns == paths
    assert len(routes) >= 75


# ---------- العالمان ----------


@dataclass
class World:
    tag: str
    user: Any
    school: str
    students: dict[str, tuple[str, str]]
    title: str
    teacher_name: str
    display: str  # اسم الحساب الأول والأخير كما تعرضه لوحة المنسّق
    job_id: str = ""
    saved_pk: int = 0
    example: int = 0
    files: set[str] = field(default_factory=set)  # تجزئات ملفاته في التخزين وملف مهمته
    paths: set[str] = field(default_factory=set)  # مسارات ملفاته في التخزين

    def client(self) -> Client:
        client = Client()
        client.force_login(self.user)
        return client

    @property
    def markers(self) -> set[str]:
        names = {part for pair in self.students.values() for part in pair}
        return {*self.students, *names, self.title, self.teacher_name, self.display, self.school}


A_STUDENTS = {
    "70019001": ("مرزوق", "الهاجري"),
    "70019002": ("جاسم", "البوعينين"),
    "70019003": ("عبدالرزاق", "الخليفي"),
}
B_STUDENTS = {"80028001": ("مشعل", "المهندي"), "80028002": ("ثامر", "السليطي")}


def fingerprint(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def body_of(response) -> bytes:
    if not hasattr(response, "_isolation_body"):
        response._isolation_body = (
            b"".join(response.streaming_content) if response.streaming else response.content
        )
    return response._isolation_body


def fake_render(payload: dict) -> bytes:
    """ملف PDF مصطنع يختلف باختلاف ما يُطبع (فملف كل معلم بتجزئة غير الآخر)، وبعدد صفحات تقرير الأسبوع المنتظر."""
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest().encode()
    pages = 1
    if "guardian" in payload:
        pages = sum(
            1 + 4 * bool(report["paper"]) + report.get("blank_after", False)
            for report in payload["guardian"]["reports"]
        )
    return b"%PDF-1.7 " + digest + b" /Type /Page" * pages


@pytest.fixture(autouse=True)
def rendering(monkeypatch):
    cache.clear()
    monkeypatch.setattr(pdf, "render_payload", fake_render)
    monkeypatch.setattr(pdf, "render_payloads", lambda payloads: [fake_render(one) for one in payloads])
    monkeypatch.setattr(pdf, "_submit", lambda job_id: None)  # مهمة PDF تبقى في الطابور: لا متصفح في الاختبار
    monkeypatch.setattr(pdf, "render_pdf", lambda url: b"%PDF-1.7 page")
    yield
    cache.clear()


def post(client: Client, url: str, body: dict | None = None, method: str = "post"):
    data = json.dumps(body) if body is not None else ""
    return getattr(client, method)(url, data, content_type="application/json")


def ok(response, what: str):
    assert response.status_code in OK, f"{what}: {response.status_code} {body_of(response)[:300]!r}"
    return response


def populate(world: World) -> None:
    """بيانات المعلم كاملة بطلباته هو: ترويسة، نتائج طلاب الشعبة، موافقاتهم، قرار التهيئة، ورقة محفوظة، مهمة ملف،
    وملفات العامل."""
    client = world.client()
    profile = client.get("/api/v1/print-profile").json()
    profile.pop("school_locked")
    ok(
        post(client, "/api/v1/print-profile", {**profile, "teacher_name": world.teacher_name}, "put"),
        "الترويسة",
    )

    # نتائج الدرس وكل درس في جدول المواصفات، فتقع في خانات الجاهزية وخطة المراجعة ويظهر فيها أي عدد مسرَّب
    cells = ok(client.get(f"/api/v1/readiness/{FINAL}"), "الجاهزية").json()["cells"]
    for lesson in sorted({LESSON, *(cell["lesson"] for cell in cells)}):
        items = ok(client.get(f"/api/v1/results/{COURSE}/{lesson}/items"), f"بنود {lesson}").json()["items"]
        results = [
            {
                "enrollment_no": number,
                "first_name": first,
                "last_name": last,
                "example": item["example"],
                "seed": item["seed"],
                "choice": (index + position) % 2,  # صحيح وخطأ متناوبان: سوء فهم وحزمة علاجية ونسب إتقان
            }
            for index, (number, (first, last)) in enumerate(world.students.items())
            for position, item in enumerate(items)
        ]
        if results:
            body = {"section": SECTION, "results": results}
            ok(post(client, f"/api/v1/results/{COURSE}/{lesson}", body), f"نتائج {lesson}")
    ok(
        post(
            client,
            f"/api/v1/consents/{COURSE}",
            {
                "section": SECTION,
                "received_on": timezone.localdate().isoformat(),
                "enrollment_nos": [*world.students],
            },
        ),
        "الموافقات",
    )
    warmup = ok(
        client.get(f"/api/v1/preps/{COURSE}/{LESSON}/{K}/warmup", {"section": SECTION}), "التهيئة"
    ).json()
    ok(
        post(
            client,
            f"/api/v1/preps/{COURSE}/{LESSON}/{K}/warmup",
            {"section": SECTION, "approve": bool(warmup.get("digest")), "digest": warmup.get("digest")},
        ),
        "قرار التهيئة",
    )
    paper = ok(
        client.get("/api/v1/papers/worksheet", {"lesson": LESSON, "count": 2, "seed": 5}), "ورقة"
    ).json()
    # المحفوظة اختبار قصير: النوع الذي تُطلب له نسخ الطلاب، فيصيب ضابط الأول مسار النسخ لا رفض النوع
    quiz = ok(
        client.get("/api/v1/papers/quiz", {"lessons": LESSON, "seed": 4, "course": COURSE}), "اختبار قصير"
    ).json()
    recipe = {
        "kind": quiz["kind"],
        "blueprint": quiz["blueprint"],
        "lesson_code": quiz["lesson_code"],
        "level": quiz["level"],
        "seed": quiz["seed"],
        "course": COURSE,
    }
    saved = ok(
        post(client, "/api/v1/saved", {"title": world.title, "paper": quiz, "recipe": recipe}), "الحفظ"
    )
    world.saved_pk = saved.json()["id"]
    world.job_id = pdf.register_job(world.user.pk, world.title, "docx")["id"]
    own = {k: v for k, v in client.get("/api/v1/print-profile").json().items() if k != "school_locked"}
    pdf.complete_job(world.job_id, {"papers": [paper], "profile": own})
    prep = ok(client.get(f"/api/v1/preps/{COURSE}/{LESSON}/{K}"), "التحضير").json()
    world.example = first_example(prep)

    week = week_of(timezone.localdate()).isoformat()
    builds = [
        ("post", "/api/v1/decks/", {"course": COURSE, "lesson": LESSON, "k": K, "section": SECTION}),
        ("post", f"/api/v1/preps/{COURSE}/{LESSON}/{K}/package?section={SECTION}", None),
        ("post", f"/api/v1/preps/{COURSE}/{LESSON}/{K}/cover-pack?section={SECTION}", None),
        ("post", f"/api/v1/preps/{COURSE}/{LESSON}/{K}/exit-cards", {"section": SECTION}),
        ("post", f"/api/v1/remedial-packs/{COURSE}/{LESSON}", {"section": SECTION}),
        ("post", f"/api/v1/guardian-reports/{COURSE}", {"section": SECTION, "week": week}),
    ]
    for method, url, body in builds:
        ok(post(client, url, body, method), f"بناء {url}")


def first_example(prep: dict) -> int:
    for key in ("objectives", "examples"):
        for entry in prep.get(key) or []:
            if isinstance(entry, dict) and entry.get("example"):
                return int(entry["example"])
    raise AssertionError("لا مثال في تحضير الحصة")


def publish_clips() -> None:
    """مقطع بدقة تجتاز S7 لكل مثال في حصص الدرس وتتماته، فيُبنى العرض والباقة بمقاطعها (كما في test_deck_jobs)."""
    lesson = Lesson.objects.get(course__slug=COURSE, code=LESSON)
    for item in lesson_preps(COURSE):
        if item.prep.lesson != LESSON:
            continue
        for example in item.prep.examples:
            for part in range(example.continuations or 1):
                if Asset.objects.filter(lesson=lesson, number=example.n, part=part).exists():
                    continue
                png = make_png(1600, 900, shade=example.n * 7 + part)
                sha = hashlib.sha256(png).hexdigest()
                key = f"assets/{COURSE}/{LESSON}/example{example.n}-{part}-{sha[:16]}.png"
                get_storage().put(key, png, "image/png")
                Asset.objects.create(
                    course=lesson.course,
                    lesson=lesson,
                    kind=Asset.Kind.EXAMPLE,
                    number=example.n,
                    part=part,
                    key=key,
                    sha256=sha,
                    size=len(png),
                    width=1600,
                    height=900,
                )


@pytest.fixture
def worlds(local_store) -> tuple[World, World]:
    publish_clips()

    teachers = []
    for tag, slug, school, students, name, (first, last) in (
        ("A", "alif", "مدرسة ألف الثانوية", A_STUDENTS, "أ. منيرة الألفية", ("هيا", "الكواري")),
        ("B", "baa", "مدرسة باء الثانوية", B_STUDENTS, "أ. سعاد البائية", ("لولوة", "النعيمي")),
    ):
        user = ensure_teacher(f"teacher-{tag.lower()}", PASSWORD)[0]
        user.first_name, user.last_name = first, last
        user.save(update_fields=["first_name", "last_name"])
        assign_school(user, ensure_school(slug, school)[0])
        set_coordinator(user, True)
        teachers.append(World(tag, user, school, students, f"ورقة-{tag}-سرية", name, f"{first} {last}"))
    a, b = teachers
    populate(b)
    before = stored_files(local_store)
    populate(a)
    # ملفات الأول: ما كتبته طلباته هو في التخزين، وملف مهمته؛ الأصول المشتركة قبله ليست من بياناته
    written = {
        path: digest for path, digest in stored_files(local_store).items() if before.get(path) != digest
    }
    a.paths, a.files = set(written), set(written.values())
    a.files.add(fingerprint(pdf.job_file(a.user.pk, a.job_id)[0]))
    return a, b


@pytest.fixture
def local_store(settings, tmp_path) -> Path:
    settings.ASSETS_STORAGE = "local"
    settings.ASSETS_LOCAL_ROOT = tmp_path / "store"
    return settings.ASSETS_LOCAL_ROOT


# ---------- المعاملات والأجسام ----------

OMIT = object()

# قيمة كل معامل مسار أو استعلام باسمه، من عالم المعلم الأول. اسم جديد بلا قيمة يُفشل الحارس باسم مساره.
VALUES: dict[str, Callable[[World], Any] | Any] = {
    "course": COURSE,
    "lesson": LESSON,
    "lessons": LESSON,
    "k": K,
    "example": lambda w: w.example,
    "section": SECTION,
    "week": lambda w: week_of(timezone.localdate()).isoformat(),
    "pk": lambda w: w.saved_pk,
    "job_id": lambda w: w.job_id,
    "asset_id": lambda w: Asset.objects.filter(lesson__code=LESSON).order_by("pk").first().pk,
    "token": lambda w: link_token(Asset.objects.filter(lesson__code=LESSON).order_by("pk").first()),
    "blueprint": FINAL,
    "kind": "try",
    "number": 1,
    "seed": 7,
    "form": "A",
    "count": 2,
    "format": "pdf",
    "periods": OMIT,
    "inline": OMIT,
    "limit": OMIT,
    "level": OMIT,
    "purpose": OMIT,
    "spotting": OMIT,
    "contexts": OMIT,
}


def worksheet(world: World) -> dict:
    return world.client().get("/api/v1/papers/worksheet", {"lesson": LESSON, "count": 2, "seed": 5}).json()


# ترويسة محايدة: جسم طلب الثاني لا يحمل علامة للأول، فما يعود في رده منها تسريب لا صدى
NEUTRAL_PROFILE = {
    "school": "",
    "teacher_name": "",
    "subject": "الرياضيات",
    "grade": "",
    "exam_minutes": 90,
    "exam_instructions": "",
    "worksheet_instructions": "",
}


def print_body(world: World) -> dict:
    return {"papers": [worksheet(world)], "profile": NEUTRAL_PROFILE}


# جسم كل عملية كتابة بمعرّفات بيانات المعلم الأول (أرقام قيد طلابه وشعبته وحصته). جسم مطلوب بلا حالة يُفشل الحارس.
BODIES: dict[str, Callable[[World], dict]] = {
    "POST /auth/logout": lambda w: {},
    "POST /docx": print_body,
    "POST /pdf": print_body,
    "PUT /exercise-links/{course}/{lesson}/{kind}/{number}": lambda w: {"examples": [1]},
    "POST /papers/replace-part": lambda w: {
        "lesson": LESSON,
        "slot": {"kind": "mcq", "level": "K", "needs_graph": False},
        "course": COURSE,
        "seed": 3,
    },
    "PUT /print-profile": lambda w: NEUTRAL_PROFILE,
    "POST /saved": lambda w: {
        "title": "ورقة من الثاني",
        "paper": worksheet(w),
        "recipe": {"kind": "worksheet", "lesson_code": LESSON, "count": 2, "seed": 5, "course": COURSE},
    },
    "PATCH /saved/{int:pk}": lambda w: {"title": "عنوان من الثاني"},
    "POST /saved/{int:pk}/copies": lambda w: {"section": SECTION, "form": "A", "format": "pdf"},
    "POST /consents/{course}": lambda w: {
        "section": SECTION,
        "received_on": timezone.localdate().isoformat(),
        "enrollment_nos": [*w.students],
    },
    "POST /consents/{course}/withdraw": lambda w: {
        "section": SECTION,
        "enrollment_no": next(iter(w.students)),
    },
    "POST /decks/": lambda w: {"course": COURSE, "lesson": LESSON, "k": K, "section": SECTION},
    "POST /guardian-reports/{course}": lambda w: {
        "section": SECTION,
        "week": week_of(timezone.localdate()).isoformat(),
    },
    "POST /preps/{course}/{lesson}/{k}/exit-cards": lambda w: {"section": SECTION},
    "PUT /preps/{course}/{lesson}/{k}/objectives/{example}": lambda w: {
        "condition": "شرط",
        "criterion": "معيار",
    },
    "PUT /preps/{course}/{lesson}/{k}/override": lambda w: {"strategies": {}, "removed": []},
    "POST /preps/{course}/{lesson}/{k}/warmup": lambda w: {"section": SECTION, "approve": False},
    "POST /preps/{course}/{lesson}/{k}/run/replan": lambda w: {
        "section": SECTION,
        "closed": [],
        "elapsed": 60,
    },
    # تقرير حصة الثاني على شعبته بالاسم نفسه: سجله له ولا يمسّ سجل الأول
    "POST /preps/{course}/{lesson}/{k}/run/report": lambda w: {
        "section": SECTION,
        "started_at": "2026-11-16T07:00:00+03:00",
        "closed": [{"phase": "warmup", "seconds": 300}],
    },
    "POST /remedial-packs/{course}/{lesson}": lambda w: {"section": SECTION},
    # رقم قيد جديد لا رقم الأول: الإدخال ينشئ طالبًا في شعبة صاحب الجلسة، فلا يحمل رد بعده علامة للأول
    "POST /results/{course}/{lesson}": lambda w: {
        "section": SECTION,
        "results": [
            {
                "enrollment_no": "90039003",
                "first_name": "سالم",
                "last_name": "الكبيسي",
                "example": 1,
                "seed": 0,
                "choice": 0,
            }
        ],
    },
}

# خارج الحارس بسببه (قرار البطاقة): الدخول والصحة وتذكرة المتصفح الخادمي ومفتاح جهاز المالك.
EXEMPT = {
    "POST /auth/login": "الدخول نفسه بلا جلسة",
    "GET /ping": "الصحة: لا بيانات معلم",
    "GET /pdf/print/{token}": "تذكرة موقّعة قصيرة العمر للمتصفح الخادمي، لا جلسة",
    "POST /automation/snapshot": "مفتاح جهاز المالك (BoardPushAuth) لا جلسة معلم",
}

# رد المعلم الأول نفسه حين لا يكون 2xx، بسببه؛ ويُقبل للثاني أيضًا.
EXPECTED: dict[str, tuple[set[int], str]] = {
    "GET /audit": ({403}, "للطاقم وحده"),
    "GET /automation/board": ({403}, "للمشرف العام وحده"),
    "GET /automation/plan": ({403}, "للمشرف العام وحده"),
    "GET /exercise-links/{course}": ({403}, "للمشرف العام وحده"),
    "GET /exercise-links/{course}/{lesson}": ({403}, "للمشرف العام وحده"),
    "POST /exercise-links/{course}/{lesson}/approve": ({403}, "للمشرف العام وحده"),
    "PUT /exercise-links/{course}/{lesson}/{kind}/{number}": ({403}, "للمشرف العام وحده"),
}

# الردود التي تحمل علامة المعلم الأول لصاحبها: ضابط أن المعرّفات تصيب بياناته فعلًا.
MARKED = {
    "GET /print-profile",
    "GET /me",
    "GET /saved",
    "GET /saved/{int:pk}",
    "GET /pdf/{job_id}",
    "GET /results/{course}/{lesson}",
    "GET /consents/{course}",
    "GET /coordinator/readiness/{blueprint}",
}

# تنزيلات الملفات المخزّنة وملف المهمة: ضابط أن رد الأول ملف من ملفاته بتجزئته، فلا يمرّ فحص الملفات في رد الثاني
# على رد لم يُصب ملفًا للأول أصلًا.
STORED_DOWNLOADS = {
    "GET /pdf/{job_id}/file",
    "GET /decks/download",
    "GET /preps/{course}/{lesson}/{k}/package/download",
    "GET /preps/{course}/{lesson}/{k}/cover-pack/download",
    "GET /remedial-packs/{course}/{lesson}/download",
    "GET /guardian-reports/{course}/download",
}


def test_every_named_route_is_mounted():
    """اسم مسار مكتوب خطأً في جداول الحارس يُسقط فحصه بصمت؛ فكل اسم فيها مسار مركّب."""
    names = {route.name for route in mounted_routes()}
    for table in (EXEMPT, EXPECTED, MARKED, STORED_DOWNLOADS, BODIES):
        assert set(table) <= names, sorted(set(table) - names)


def request_for(route: Route, world: World) -> tuple[str, dict, dict | None]:
    """المسار والاستعلام والجسم من توقيع العملية في Ninja (path وquery وbody)، لا من نص المسار."""
    path, query, body = route.path, {}, None
    for model in route.operation.signature.models:
        source = model.__ninja_param_source__
        if source == "body":
            if route.name not in BODIES:
                pytest.fail(f"{route.name}: جسم مطلوب بلا حالة في BODIES")
            body = BODIES[route.name](world)
            continue
        for name, info in flat_fields(model):
            if name not in VALUES:
                pytest.fail(f"{route.name}: المعامل {name} ({source}) بلا قيمة في VALUES")
            value = VALUES[name](world) if callable(VALUES[name]) else VALUES[name]
            if source == "path":
                path = path.replace(f"{{int:{name}}}", str(value)).replace(f"{{{name}}}", str(value))
            elif value is not OMIT:
                query[name] = value
            elif info.is_required():
                pytest.fail(f"{route.name}: المعامل المطلوب {name} لا يُحذف")
    if route.method != "GET" and body is None and route.name in BODIES:
        body = BODIES[route.name](world)
    return "/api/v1" + path, query, body


def flat_fields(model: type[BaseModel]):
    for name, info in model.model_fields.items():
        annotation = info.annotation
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            yield from flat_fields(annotation)
        else:
            yield info.alias or name, info


def send(client: Client, route: Route, url: str, query: dict, body: dict | None):
    if route.method == "GET":
        return client.get(url, query)
    if query:
        url = f"{url}?{'&'.join(f'{k}={v}' for k, v in query.items())}"
    return post(client, url, body, route.method.lower())


# ---------- دالة الفحص ----------


@dataclass
class Leak:
    markers: set[str]
    files: set[str]


def leaks(response, secret: Leak) -> list[str]:
    """ما في رد ناجح من بيانات المعلم الأول: علامة نصية بعد فك JSON (فالعربية المكتوبة \\uXXXX لا تخفيها) أو نصًّا،
    أو ملف من ملفاته بتجزئته. الرد الممنوع (403 و404) لا يُفحص."""
    if response.status_code in DENIED:
        return []
    raw = body_of(response)
    found = [f"ملف بتجزئة {fingerprint(raw)[:12]}"] if raw and fingerprint(raw) in secret.files else []
    kind = response.get("Content-Type", "")
    if "json" in kind:
        text = json.dumps(json.loads(raw or b"null"), ensure_ascii=False)
    elif kind.startswith("text/"):
        text = raw.decode("utf-8", "replace")
    else:
        return found
    return found + sorted(marker for marker in secret.markers if marker and marker in text)


class FakeResponse:
    streaming = False

    def __init__(self, status: int, content: bytes, kind: str):
        self.status_code, self.content, self._headers = status, content, {"Content-Type": kind}

    def get(self, name: str, default: str = "") -> str:
        return self._headers.get(name, default)


def test_the_check_catches_a_fabricated_leak():
    secret = Leak({"مرزوق", "70019001", "ورقة-A-سرية"}, {fingerprint(b"PK zip of A")})
    escaped = json.dumps({"rows": [{"name": "مرزوق", "no": "70019001"}]}).encode()  # ensure_ascii كرد Ninja
    assert b"\\u" in escaped
    assert leaks(FakeResponse(200, escaped, "application/json; charset=utf-8"), secret) == [
        "70019001",
        "مرزوق",
    ]
    assert leaks(FakeResponse(200, b"PK zip of A", "application/zip"), secret)
    assert leaks(FakeResponse(200, "ورقة-A-سرية".encode(), "text/plain"), secret) == ["ورقة-A-سرية"]
    assert leaks(FakeResponse(200, json.dumps({"rows": []}).encode(), "application/json"), secret) == []
    assert leaks(FakeResponse(200, b"PK zip of B", "application/zip"), secret) == []
    assert leaks(FakeResponse(404, escaped, "application/json"), secret) == []


VOLATILE = {"url", "link", "token", "expires_at", "server_time"}  # الروابط الموقّعة وساعة الخادم في خطة الحصة


def canonical(response) -> tuple:
    """الرد بلا ما يتغير بين طلبين متتاليين (الروابط الموقّعة بختم زمني وساعة الخادم)؛ الملف المضغوط (Word والعرض والحزم) تجزئة
    كل عضو فيه، فيسمّي الفرق العضو الذي تغيّر."""
    raw = body_of(response)
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            members = {name: fingerprint(archive.read(name)) for name in sorted(archive.namelist())}
        return response.status_code, members
    if "json" not in response.get("Content-Type", ""):
        return response.status_code, fingerprint(raw)

    def strip(value):
        if isinstance(value, dict):
            return {k: "<متغير>" if k in VOLATILE else strip(v) for k, v in sorted(value.items())}
        if isinstance(value, list):
            return [strip(v) for v in value]
        return value

    return response.status_code, json.dumps(
        strip(json.loads(raw or b"null")), ensure_ascii=False, sort_keys=True
    )


def difference(left: tuple, right: tuple) -> str:
    if left[0] != right[0]:
        return f"الحالة {left[0]} ثم {right[0]}"
    if isinstance(left[1], dict) and isinstance(right[1], dict):
        names = sorted(n for n in left[1].keys() | right[1].keys() if left[1].get(n) != right[1].get(n))
        return f"الأعضاء {names}"
    return ""


def owned_rows(user) -> dict[str, list]:
    """كل صف يملكه المعلم: نموذج بمفتاح إلى المستخدم، أو بمفتاح إلى نموذج له مفتاح إليه (نتائج الطالب وموافقته)."""
    user_model = get_user_model()
    rows = {}
    for model in django_apps.get_models():
        if model._meta.label in {"core.AuditLog", "sessions.Session"}:
            continue
        lookups = []
        for fk in model._meta.get_fields():
            if not isinstance(fk, models.ForeignKey | models.OneToOneField) or fk.auto_created:
                continue
            if fk.related_model is user_model:
                lookups.append(fk.name)
            else:
                lookups += [
                    f"{fk.name}__{inner.name}"
                    for inner in fk.related_model._meta.get_fields()
                    if isinstance(inner, models.ForeignKey | models.OneToOneField)
                    and not inner.auto_created
                    and inner.related_model is user_model
                    and fk.related_model is not user_model
                ]
        for lookup in lookups:
            values = list(model.objects.filter(**{lookup: user}).order_by("pk").values())
            if values:
                rows[f"{model._meta.label}.{lookup}"] = json.loads(json.dumps(values, default=str))
    return rows


@contextmanager
def store_restored(root: Path):
    """ضابط الكتابة يُرجَع كله: الصفوف بـ savepoint والتخزين بنسخة قبله، فلا يحذف ضابطٌ (سحب الموافقة مثلًا) ملفًا
    للأول تقيس عليه كتابات الثاني بعده."""
    with tempfile.TemporaryDirectory() as backup:
        copy = Path(backup) / "store"
        shutil.copytree(root, copy)
        try:
            yield
        finally:
            shutil.rmtree(root)
            shutil.copytree(copy, root)


def stored_files(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): fingerprint(p.read_bytes()) for p in root.rglob("*") if p.is_file()}


# ---------- الحارس ----------


def test_no_cross_school_read(worlds, local_store):
    a, b = worlds
    failures: list[str] = []
    routes = [r for r in mounted_routes() if r.name not in EXEMPT]
    reads = [r for r in routes if r.method == "GET"]
    writes = [r for r in routes if r.method != "GET"]

    for route in reads:
        url, query, body = request_for(route, a)
        failures += control(route, a, send(a.client(), route, url, query, body))
    secret = Leak(a.markers, a.files)
    for route in reads:
        url, query, body = request_for(route, a)
        failures += intruder(route, send(b.client(), route, url, query, body), secret)
        with_a = canonical(send(b.client(), route, url, query, body))
        with transaction.atomic():
            get_user_model().objects.filter(pk=a.user.pk).delete()  # الكائن نفسه يبقى بمعرّفه بعد الإرجاع
            without_a = canonical(send(b.client(), route, url, query, body))
            transaction.set_rollback(True)
        if with_a != without_a:
            failures.append(
                f"{route.name}: رد الثاني يتغير ببيانات الأول (عدد أو صف) {difference(with_a, without_a)}"
            )

    for route in writes:
        url, query, body = request_for(route, a)
        rows = owned_rows(a.user)
        files = {path: digest for path, digest in stored_files(local_store).items() if path in a.paths}
        failures += intruder(route, send(b.client(), route, url, query, body), secret)
        if owned_rows(a.user) != rows:
            failures.append(f"{route.name}: كتابة الثاني غيّرت صفوف الأول")
        after = stored_files(local_store)
        changed = sorted(path for path, digest in files.items() if after.get(path) != digest)
        if changed:
            failures.append(f"{route.name}: كتابة الثاني غيّرت ملفات الأول {changed}")
        with transaction.atomic(), store_restored(local_store):
            failures += control(route, a, send(a.client(), route, url, query, body))
            transaction.set_rollback(True)

    assert not failures, "\n".join(failures)


def control(route: Route, world: World, response) -> list[str]:
    """ضابط المعلم الأول: 2xx أو ما يتوقعه EXPECTED بسببه، ولمسارات البيانات علامته، وللتنزيلات ملف من ملفاته."""
    allowed = EXPECTED.get(route.name, (set(OK), ""))[0]
    if response.status_code not in allowed:
        return [f"{route.name}: ضابط الأول {response.status_code} {body_of(response)[:200]!r}"]
    if route.name in MARKED and not leaks(response, Leak(world.markers, set())):
        return [f"{route.name}: رد الأول بلا علامته: المعرّفات لا تصيب بياناته"]
    if route.name in STORED_DOWNLOADS and fingerprint(body_of(response)) not in world.files:
        return [f"{route.name}: رد الأول ليس ملفًا من ملفاته: المعرّفات لا تصيب ملفه المخزّن"]
    return []


def intruder(route: Route, response, secret: Leak) -> list[str]:
    """معلم المدرسة الثانية: 403 أو 404 أو 2xx (أو ما يقبله EXPECTED) بلا شيء من بيانات الأول."""
    allowed = {*OK, *DENIED, *EXPECTED.get(route.name, (set(), ""))[0]}
    if response.status_code not in allowed:
        return [
            f"{route.name}: رد الثاني {response.status_code} ليس منعًا ولا نجاحًا {body_of(response)[:200]!r}"
        ]
    found = leaks(response, secret)
    return [f"{route.name}: تسريب {', '.join(found)}"] if found else []
