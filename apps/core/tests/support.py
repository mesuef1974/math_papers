"""مساعد الاختبارات الواحد للمعلم في مدرسة (M10.1 ب: كل معلم في مدرسة، والحساب بلا مدرسة يُرفض من `TeacherAuth`).

صريح لا ضمني: `ensure_teacher` ثم مدرسة الاختبار ثم `assign_school` بالخدمات نفسها، فيُسجَّل `school.create` مرة
و`school.assign` لكل معلم. معلمو الاختبار كلهم في مدرسة واحدة، فرفض معلم لبيانات زميله رفض ملكية لا رفض مدرسة؛
وعزل مدرستين في `test_school_isolation.py` بمدرستيه.
"""

from __future__ import annotations

from django.contrib.auth.base_user import AbstractBaseUser

from apps.core.services import assign_school, ensure_school
from apps.papers.access import ensure_teacher

TEST_SCHOOL_SLUG = "test-school"
TEST_SCHOOL_NAME = "مدرسة الاختبار"


def ensure_school_teacher(username: str, password: str | None = None) -> tuple[AbstractBaseUser, bool]:
    """كـ `ensure_teacher` (المعلم وهل أُنشئ) ومعه عضوية مدرسة الاختبار؛ idempotent."""
    teacher, created = ensure_teacher(username, password)
    school, _ = ensure_school(TEST_SCHOOL_SLUG, TEST_SCHOOL_NAME)
    assign_school(teacher, school)
    return teacher, created
