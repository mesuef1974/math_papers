"""ثوابت المقررات بلا استيراد من Django، ليقرأها طبقة المولّدات والهجرات والاختبارات معًا."""

# المقرر الذي نشأت عليه كل بيانات الإنتاج: الرياضيات للثاني عشر العلمي والتكنولوجي، الفصل الأول.
# بذور الأوراق المحفوظة وبصمة الصيغ (generator_version) لهذا المقرر لا تتغير بإضافة مقررات أخرى.
GRADE12_SLUG = "g12-sci-s1"
GRADE12_TITLE = "الرياضيات: الثاني عشر العلمي والتكنولوجي، الفصل الأول"
DEFAULT_COURSE = GRADE12_SLUG
# الثاني عشر العلمي، الفصل الثاني: صيغه في `apps/papers/domain/integration_problems.py` وما بعدها.
GRADE12_S2_SLUG = "g12-sci-s2"
# العاشر، الفصل الأول: كتابه الثاني في المنصة؛ معرفته عددية مشتقة (apps/knowledge/domain/contract.py).
GRADE10_SLUG = "g10-s1"


# اسم الفصل الدراسي (Course.semester من 1 إلى 3) كما يُكتب في التقويم وغلاف حزمة أوراق العمل
TERM_NAMES = {1: "الفصل الأول", 2: "الفصل الثاني", 3: "الفصل الثالث"}


def term_label(semester: int) -> str:
    return TERM_NAMES.get(semester, f"الفصل {semester}")


def grade_label(grade: int, track: str = "") -> str:
    """سطر الصف في ترويسة الورقة وغلافها وتذييلها، من مقرر الورقة لا من ملف طباعة المعلم."""
    return f"الصف {grade}: المسار {track}" if track else f"الصف {grade}"
