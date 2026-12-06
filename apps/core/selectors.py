"""طبقة القراءة (Selectors): استعلامات فقط، بلا آثار جانبية، مع select_related لتجنّب N+1."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractBaseUser
from django.db.models import Q, QuerySet

from .models import AuditLog, BoardSnapshot, School, SchoolMembership

Metric = Callable[[], float | None]

NO_SCHOOL_MESSAGE = "حسابك غير مسند إلى مدرسة. راجع مشرف المنصة."


def recent_audit(limit: int = 50) -> QuerySet[AuditLog]:
    return AuditLog.objects.select_related("actor").order_by("-created_at")[:limit]


def plan_metric_sources() -> dict[str, Metric]:
    """مصدر كل مؤشر في docs/innovation_plan.yaml له قياس اليوم. المؤشر الغائب هنا لا جدول له بعد فقيمته null؛
    يُضاف سطره حين يُدمج جدوله (نتائج البنود، الأوراق العلاجية، المدارس...) بقراءة ORM تعيد عددًا أو نسبة."""
    from apps.papers import selectors as papers  # الاستيراد هنا: core لا يحمّل المولّدات عند الإقلاع

    return {
        "tagged_objective_formulas_pct": papers.tagged_objective_formulas_pct,
        "lessons_with_error_spotting": papers.lessons_with_error_spotting,
    }


def _number(key: str, value: object) -> float | None:
    """الملف أعداد ونسب فقط: أي قيمة أخرى (نص، قائمة، صف) خطأ في المصدر لا يُكتب."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"{key}: قيمة المؤشر ليست عددًا ({type(value).__name__})")
    return value if isinstance(value, int) else round(value, 2)


def plan_metrics(keys: Iterable[str]) -> dict[str, float | None]:
    """قيمة كل مؤشر مطلوب: عدد أو نسبة، و`None` لما لا مصدر له بعد."""
    sources = plan_metric_sources()
    return {key: _number(key, sources[key]()) if key in sources else None for key in keys}


def board_snapshot() -> BoardSnapshot | None:
    return BoardSnapshot.objects.filter(pk=1).first()


def membership_of(user: AbstractBaseUser | None) -> SchoolMembership | None:
    """عضوية الحساب بمدرستها من القاعدة في كل قراءة (فيسري سحب صلاحية المنسّق فورًا)، أو None بلا عضوية."""
    if user is None or not getattr(user, "pk", None):
        return None
    return SchoolMembership.objects.select_related("school").filter(user_id=user.pk).first()


def school_of(user: AbstractBaseUser | None) -> School | None:
    """مدرسة الحساب الثابتة، أو None لحساب بلا عضوية (يعمل كما كان قبل M10)."""
    membership = membership_of(user)
    return None if membership is None else membership.school


def school_block(user: AbstractBaseUser | None, membership: SchoolMembership | None) -> str | None:
    """سبب منع الحساب من أدوات المعلم لغياب مدرسته (M10.1 ب: كل معلم في مدرسة)، أو None؛ المشرف العام مستثنى.
    مصدر واحد لرد 403 في `TeacherAuth` ولحقل `/me` الذي تعرضه الواجهة كما هو."""
    if user is None or getattr(user, "is_superuser", False) or membership is not None:
        return None
    return NO_SCHOOL_MESSAGE


def is_coordinator(user: AbstractBaseUser | None) -> bool:
    """منسّق المادة في مدرسته: العلم في عضويته وحده، ولا يملكه المشرف العام ضمنًا."""
    membership = membership_of(user)
    return membership is not None and membership.is_coordinator


def school_members(school: School) -> QuerySet:
    """حسابات المدرسة كلها بترتيب ثابت؛ الحساب في مدرسة واحدة فلا يظهر عضو مدرسة أخرى."""
    return get_user_model().objects.filter(school_membership__school=school).order_by("pk")


def unassigned_staff(group: str) -> QuerySet:
    """أعضاء المجموعة المسمّاة والمشرفون العامّون بلا مدرسة، بترتيب ثابت؛ المجموعة تُمرَّر فلا يستورد core التطبيقات."""
    return (
        get_user_model()
        .objects.filter(Q(groups__name=group) | Q(is_superuser=True), school_membership__isnull=True)
        .distinct()
        .order_by("pk")
    )
