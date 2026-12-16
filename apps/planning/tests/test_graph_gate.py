"""فتح البوابة لبنود الرسم (المرحلة 5، 4 و5 من 5) وحارسها.

الحارس مصدر القاعدة الواحد: `GATE` أين يُسمح بكل صيغة موضوعية برسم (معطى أو خياري)، و`lost_graphs` يفشل إن دخل رسم
بند أو خيار أو سؤال «مثّل بيانيًا» مسارًا لا يحمله مخرجه. القيم المثبتة في `gate_pins.py` قيست قبل فتح البوابة.
"""

import random
from collections.abc import Iterator
from dataclasses import replace

import pytest
import sympy as sp

from apps.core.tests.support import ensure_school_teacher
from apps.papers.domain.generators import REGISTRY, skill_example, variant_profile
from apps.papers.domain.graphs import Graph, Window
from apps.papers.domain.item_bank import exit_ticket, exit_ticket_named, open_problems, usable
from apps.planning import selectors
from apps.planning.domain import check_items, package_print
from apps.planning.domain import deck as deck_module
from apps.planning.domain import prep_sheet as sheet_domain
from apps.planning.domain import run_sheet as run_domain
from apps.planning.domain.check_items import (
    OPTION_LETTERS,
    OpenQuestion,
    fits_slide,
    item_stem,
    split_check_questions,
)
from apps.planning.domain.deck import build_period_deck
from apps.planning.domain.deck_checks import check_deck
from apps.planning.domain.item_results import Entry, mark
from apps.planning.domain.lesson_package import (
    EXIT,
    FORMATIVE,
    GeneratedEntry,
    ItemEntry,
    cards_per_page,
    entry_graph,
    package_problems,
)
from apps.planning.domain.prep_checks import FAIL
from apps.planning.pptx_checks import check_pptx
from apps.planning.pptx_export import build_period_pptx
from apps.planning.tests.gate_digests import FIELDS, period_digests, ticket_digest
from apps.planning.tests.gate_pins import PERIODS, TICKETS
from apps.planning.tests.test_period_deck import GRAPHS, fake_clips
from apps.planning.tests.test_period_pptx import CLEAR

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("loaded_courses")]

G10, G12, G12S2 = "g10-s1", "g12-sci-s1", "g12-sci-s2"
# g12-sci-s2 دخل الحارس بإيداع بصماته الأول (قيست على origin/main 871acd3 قبل أي صيغة رسم له)  # pragma: allowlist secret
COURSES = (G10, G12, G12S2)
_X = sp.Symbol("x", real=True)
# منحنى ومنطقة مظلّلة تحته ومحور دوران (واحد في الرسم)، كما يبنيها `Graph` للوحدة 5 من الثاني عشر ف2
SHADED = Graph(Window(-5, 5, -5, 5)).add_curve(_X, -4, 4).add_region(_X, 0, 1, 4).add_axis("y", -2).as_dict()

# مستوى مركب: منحنى ونقطة واسما المحورين «حقيقي» و«تخيلي» بدل x وy (قرار المالك 2026-12-08، تمهيد الوحدة 7 من ف2)
AXIS_NAMED = (
    Graph(Window(-5, 5, -5, 5), label="", axis_names=("حقيقي", "تخيلي"))
    .add_curve(_X, -4, 4)
    .add_dot(2, 2)
    .as_dict()
)

# قطعة بسهم وأخرى متقطعة ونقطة موسومة وقوس زاوية باسمي المحورين (قرار المالك 2026-12-07، تمهيد صيغ الوحدتين 6 و7 من ف2)
VECTORS = (
    Graph(Window(-5, 5, -5, 5), label="", axis_names=("حقيقي", "تخيلي"))
    .add_segment((0, 0), (3, 1), arrow=True)
    .add_segment((3, 1), (4, 4), dashed=True)
    .add_dot(3, 1, label="z₁")
    .add_angle((0, 0), 0, 18.43, "θ")
    .as_dict()
)

SLIDE = "slide"  # في البنك ويتسع للشريحة، فيدخل الحصة والباقة
SEEDED = "seeded"  # يتسع ببعض البذور وحدها: تجرّب الحصة بذورها المتتالية فيدخل ما اتسع منها
TOO_LONG = "dense"  # في البنك، ونصه أكثر من سطرين في موضعه: لا يدخل الحصة
# كل صيغة موضوعية برسم في المقررين: (المقرر، الصيغة) -> أين تصل. بعد الرسم أولًا (2026-12-02) السؤال بعرض الشريحة
# فوق الرسم (سطران بـ60) وكل خيار بجانبه (سطران بـ36)، فاتسعت كل صيغ «dense» السابقة إلا ما بقي خيار أو سؤال أطول
# بهذا القياس (السؤال فوق الرسم) قيمة SLIDE تعني دخول البنائي والتهيئة والخروج معًا
GATE = {
    (G10, "coefficient_from_graph"): SLIDE,
    (G10, "vertex_form_rule_from_graph"): SLIDE,  # كان dense: سؤالها وخياراتها يتسعان والسؤال بعرض الشريحة
    (G10, "graph_of_vertex_form"): SLIDE,
    (G10, "graph_of_standard_form"): SLIDE,
    (G10, "vertex_and_axis_from_graph"): SLIDE,  # كان dense: سؤالها فوق الرسم لا بجانبه
    (G10, "solutions_read_from_graph"): SLIDE,
    (G10, "center_and_radius_from_graph"): SLIDE,  # كان dense: كسابقتها
    (G10, "circle_equation_from_graph"): SLIDE,  # كان dense: كسابقتها
    (G10, "graph_of_circle_equation"): SLIDE,
    (G10, "factored_form_from_graph"): SLIDE,  # كان dense: كسابقتها
    (G10, "graph_after_completing_square"): SLIDE,
    (G10, "discriminant_sign_from_graph"): SLIDE,  # كان dense: كسابقتها
    (G10, "system_solutions_from_graph"): SLIDE,  # كان dense: كسابقتها
    (G10, "inequality_read_from_graph"): SLIDE,
    (G10, "inequality_interval_from_number_line"): SLIDE,  # كان dense: كسابقتها
    (G10, "number_line_of_quadratic_inequality"): SLIDE,
    (G10, "similarity_criterion_from_figure"): SEEDED,  # كان dense: خياراتها طويلة وتتسع ببعض البذور (5 من 8)
    (G10, "similarity_statement_from_figure"): TOO_LONG,  # خياراتها أطول من سطرين بـ36 في كل بذرة
    (G12, "limit_from_graph"): SLIDE,
    (G12, "discontinuity_type_from_graph"): SLIDE,
    (G12, "tangent_slope_from_graph"): SLIDE,  # كان dense: سؤالها فوق الرسم لا بجانبه
    (G12, "monotonic_from_derivative_graph"): SLIDE,
    (G12, "function_from_derivative_graph"): SLIDE,
    (G12, "monotonic_from_piecewise_graph"): SLIDE,  # كان dense: كسابقتها
    (G12, "extremum_from_derivative_graph"): SLIDE,  # كان dense: كسابقتها
    (G12, "extrema_from_corner_graph"): SLIDE,  # كان dense: كسابقتها
    (G12, "concavity_from_derivative_graph"): SLIDE,  # كان dense: كسابقتها
    (G12, "shape_interval_from_derivative_graph"): SLIDE,  # كان dense: كسابقتها
    # الثاني عشر ف2، الوحدة 5 (قرار المالك 2026-12-07): السؤال فوق الرسم بسطرين على الأكثر والخيارات قصيرة
    (G12S2, "semicircle_from_graph"): SLIDE,
    (G12S2, "area_under_parabola_from_graph"): SLIDE,
    (G12S2, "area_below_axis_from_graph"): SLIDE,
    (G12S2, "area_crossing_axis_from_graph"): SLIDE,
    (G12S2, "area_under_two_functions_from_graph"): SLIDE,
    (G12S2, "area_between_separate_curves_from_graph"): SLIDE,
    (G12S2, "area_enclosed_by_two_curves_from_graph"): SLIDE,
    (G12S2, "area_between_switching_curves_from_graph"): SLIDE,
    (G12S2, "composite_area_curve_line_axis_from_graph"): SLIDE,
    (G12S2, "area_by_subtracting_triangle_from_graph"): SLIDE,
    (G12S2, "volume_under_root_from_graph"): SLIDE,
    (G12S2, "volume_under_line_from_graph"): SLIDE,
    (G12S2, "volume_parabola_between_roots_from_graph"): SLIDE,
    (G12S2, "cone_volume_from_graph"): SLIDE,
    (G12S2, "net_gain_until_rates_meet_from_graph"): SLIDE,
    (G12S2, "limited_growth_from_graph"): SLIDE,
    # الثاني عشر ف2، الوحدة 7 (قرار المالك 2026-12-07): المستوى المركب، السؤال فوق الرسم والخيارات أعداد قصيرة أو رسوم
    (G12S2, "complex_point_from_graph"): SLIDE,
    (G12S2, "conjugate_graph_choice"): SLIDE,
    (G12S2, "modulus_from_graph"): SLIDE,
    (G12S2, "parallelogram_sum_from_graph"): SLIDE,
    (G12S2, "parallelogram_difference_from_graph"): SLIDE,
    (G12S2, "distance_from_graph"): SLIDE,
    (G12S2, "standard_to_polar_from_graph"): SLIDE,
    (G12S2, "polar_product_from_graph"): SLIDE,
    (G12S2, "de_moivre_power_from_graph"): SLIDE,
    (G12S2, "negative_root_from_circle"): SLIDE,
    (G12S2, "unity_roots_graph_choice"): SLIDE,
    # الثاني عشر ف2، الوحدة 6 (قرار المالك 2026-12-07): المتجهات في المستوى، السؤال فوق الرسم بسطرين على الأكثر
    (G12S2, "segment_form_from_graph"): SLIDE,
    (G12S2, "equivalent_segment_from_graph"): SLIDE,
    (G12S2, "components_from_arrow_with_angle"): SLIDE,
    (G12S2, "velocity_from_heading_graph"): SLIDE,
    (G12S2, "direction_angle_from_graph"): SLIDE,
    (G12S2, "linear_combination_from_graph"): SLIDE,
    (G12S2, "linear_combination_graph_choice"): SLIDE,
    (G12S2, "parallelogram_vertex_from_graph"): SLIDE,
    (G12S2, "boat_resultant_from_graph"): SLIDE,
    (G12S2, "difference_magnitude_from_graph"): SLIDE,
    (G12S2, "angle_between_from_graph"): SLIDE,
    # الثاني عشر ف2، الوحدة 8 (قرار المالك 2026-12-07): المساحة تحت المنحنى الطبيعي، السؤال فوق الرسم بسطرين على الأكثر
    (G12S2, "shaded_standard_area"): SLIDE,
    (G12S2, "shaded_standard_area_choice"): SLIDE,
    (G12S2, "units_shaded_area"): SLIDE,
    (G12S2, "units_shaded_choice"): SLIDE,
}

# الحصص التي تغيّرت بنودها منذ ما قبل فتح البوابة: (المقرر، الدرس، الحصة) -> حقول `FIELDS` المتغيرة. سبب كل سطر في
# تعليقه: «ب» بند البنائي برسم أولًا (2026-12-02)، «ت» سؤال التهيئة الأول برسم أولًا، «خ» بند الخروج بصيغة الرسم
# أولًا حيث لمثاله صيغة رسم (بطاقة الخروج، 2026-12-02)، «ف» السؤال المفتوح تبدّل لأن بنده الموضوعي صار يتسع. وما تغيّر
# قبلها (1.3 و2.5 و2.9 من العاشر و1.1 و1.4 و3.1 من الثاني عشر) غيّرته البوابة نفسها. وهي الحصص التي فيها رسم، ومفاتيحها
# كلها حصص رسم (`test_every_graph_item_keeps_its_graph_in_every_output`)؛ وما تغيّر بلا رسم في `CHANGED_WITHOUT_GRAPH`.
CHANGED = {
    (G10, "1.1", 1): ("exit", "open"),  # خ (بند الخروج برسم فلا سؤال مفتوح له)
    (G10, "1.1", 2): ("warmup",),  # ت
    (G10, "1.1", 3): ("formative",),  # ب
    (G10, "1.2", 2): ("formative",),  # ب
    (G10, "1.2", 3): ("formative",),  # ب
    (G10, "1.3", 1): ("formative",),  # ب (وقبلها البوابة)
    (G10, "1.3", 2): ("warmup",),  # ت
    (G10, "1.3", 3): ("formative",),  # ب (وقبلها البوابة)
    (G10, "2.1", 1): ("formative",),  # ب
    (G10, "2.1", 3): ("formative",),  # ب
    (G10, "2.2", 1): ("warmup",),  # ت
    (G10, "2.2", 3): ("formative", "exit", "open"),  # ب وخ، وف (وقبلها «مثّل بيانيًا» من البوابة)
    (G10, "2.2", 4): ("formative", "warmup"),  # ب وت
    (G10, "2.3", 1): ("warmup",),  # ت
    (G10, "2.5", 3): ("exit",),  # خ (البنائي عاد كما قبل البوابة: الرسم للخروج)
    (G10, "2.5", 4): ("formative", "warmup"),  # ب (وقبلها البوابة) وت
    (G10, "2.6", 1): ("warmup",),  # ت
    (G10, "2.6", 2): ("formative",),  # ب
    (G10, "2.6", 3): ("formative", "warmup"),  # ب وت
    (G10, "2.7", 1): ("warmup",),  # ت
    (G10, "2.8", 1): ("formative",),  # ب؛ وبقي سؤاله المفتوح كما كان قبل البوابة (ف)
    (G10, "2.8", 2): ("warmup",),  # ت
    (G10, "2.8", 3): ("formative",),  # ب
    (G10, "2.9", 1): ("formative", "exit", "open"),  # ب وخ وف (وقبلها البوابة)
    (G10, "2.9", 2): ("warmup", "exit"),  # ت وخ
    (G10, "2.9", 3): ("formative", "warmup"),  # ب (وقبلها البوابة) وت
    (G10, "2.10", 1): ("formative", "warmup", "exit"),  # ب وت وخ
    (G10, "2.10", 2): ("warmup",),  # ت
    (G10, "2.10", 3): ("formative",),  # ب
    (G10, "3.3", 1): ("formative",),  # ب
    (G10, "3.3", 3): ("formative",),  # ب
    (G12, "1.1", 2): ("formative",),  # ب (وقبلها البوابة)
    (G12, "1.1", 4): ("formative",),  # ب (وقبلها البوابة)
    (G12, "1.4", 1): ("formative",),  # ب (وقبلها البوابة)
    (G12, "1.4", 2): ("warmup",),  # ت (وقبلها البوابة)
    (G12, "1.4", 4): ("formative",),  # ب (وقبلها البوابة)
    (G12, "2.1", 3): ("formative", "exit"),  # ب وخ (صيغتها الوحيدة برسم ولم تتسع بالقياس القديم)
    (G12, "2.1", 4): ("formative", "warmup"),  # ب وت
    (G12, "2.2", 1): ("warmup",),  # ت
    (G12, "3.1", 1): ("formative", "exit"),  # ب وخ (وقبلها البوابة)
    (G12, "3.1", 2): ("warmup",),  # ت
    (G12, "3.1", 4): ("formative",),  # ب (وقبلها البوابة)
    (G12, "3.2", 1): ("formative", "exit"),  # ب وخ
    (G12, "3.2", 2): ("warmup",),  # ت
    (G12, "3.2", 4): ("formative",),  # ب
    (G12, "3.3", 2): ("exit",),  # خ
    (G12, "3.3", 3): ("warmup",),  # ت
    (G12, "3.3", 4): ("formative",),  # ب
    (G12, "3.4", 2): ("exit",),  # خ
    (G12, "3.4", 3): ("formative", "warmup"),  # ب وت
    (G12, "3.5", 1): ("warmup",),  # ت
    (G12, "3.5", 2): ("warmup",),  # ت
    (G12, "3.5", 3): ("warmup",),  # ت
    # الثاني عشر ف2، الوحدة 5 (قرار المالك 2026-12-07، مقيس على 871acd3): صيغ الرسم لأمثلة 5.2 إلى 5.6 البيانية
    (G12S2, "5.2", 1): ("formative", "exit"),  # ب وخ
    (G12S2, "5.2", 2): ("formative", "warmup", "exit"),  # ب وت وخ
    (G12S2, "5.2", 3): ("warmup", "exit"),  # ت وخ
    (G12S2, "5.2", 4): ("formative", "warmup"),  # ب وت
    (G12S2, "5.3", 1): ("formative", "warmup", "exit"),  # ب وت وخ
    (G12S2, "5.3", 2): ("formative", "warmup", "exit"),  # ب وت وخ
    (G12S2, "5.3", 3): ("warmup", "exit"),  # ت وخ
    (G12S2, "5.3", 4): ("formative", "warmup"),  # ب وت
    (G12S2, "5.4", 1): ("formative", "warmup", "exit"),  # ب وت وخ
    (G12S2, "5.4", 2): ("formative", "warmup", "exit"),  # ب وت وخ
    (G12S2, "5.4", 3): ("formative", "warmup", "open"),  # ب وت وف (بنده الموضوعي صار برسم فيتسع فيه)
    (G12S2, "5.5", 1): ("warmup", "exit"),  # ت وخ (بنود مثالها وسابقه من الدرس 5.4 برسم الرسم أولًا)
    (G12S2, "5.5", 2): ("warmup",),  # ت
    (G12S2, "5.5", 5): ("formative",),  # ب
    (G12S2, "5.6", 3): ("exit",),  # خ
    (G12S2, "5.6", 4): ("formative", "warmup"),  # ب وت
    (G12S2, "6.1", 1): ("formative", "warmup"),  # ب وت (استرجاع من درس سابق بصيغة رسم)
    # الثاني عشر ف2، الوحدة 6 (قرار المالك 2026-12-07، مقيس على رأس main بعد #359): صيغ المتجهات لأمثلة 6.1 إلى 6.3
    (G12S2, "6.1", 2): ("exit",),  # خ (بنود مثاله وسابقه 6.1/1 برسم الرسم أولًا)
    (G12S2, "6.1", 3): ("warmup", "exit"),  # ت وخ
    (G12S2, "6.1", 4): ("warmup", "exit"),  # ت وخ
    (G12S2, "6.1", 5): ("formative", "warmup"),  # ب وت
    (G12S2, "6.2", 1): ("formative", "warmup", "exit"),  # ب وت وخ
    (G12S2, "6.2", 2): ("warmup", "exit"),  # ت وخ
    (G12S2, "6.2", 3): ("warmup", "exit"),  # ت وخ
    (G12S2, "6.2", 4): ("warmup", "exit"),  # ت وخ
    (G12S2, "6.2", 5): ("formative", "warmup"),  # ب وت
    (G12S2, "6.3", 1): ("warmup",),  # ت
    (G12S2, "6.3", 3): ("exit",),  # خ
    (G12S2, "6.3", 4): ("warmup",),  # ت
    (G12S2, "6.3", 5): ("formative",),  # ب
    # الثاني عشر ف2، الوحدة 7 (قرار المالك 2026-12-07، مقيس على رأس main بعد #358): صيغ المستوى المركب لأمثلة 7.2 إلى 7.4
    (G12S2, "7.2", 1): ("formative", "exit"),  # ب وخ
    (G12S2, "7.2", 2): ("warmup",),  # ت
    (G12S2, "7.2", 3): ("formative", "exit"),  # ب وخ (بنود مثالها وسابقه 7.2/2 برسم الرسم أولًا)
    (G12S2, "7.2", 4): ("warmup", "exit"),  # ت وخ
    (G12S2, "7.2", 5): ("formative", "warmup"),  # ب وت
    (G12S2, "7.3", 1): ("warmup", "exit"),  # ت وخ
    (G12S2, "7.3", 2): ("warmup",),  # ت
    (G12S2, "7.3", 3): ("exit",),  # خ
    (G12S2, "7.3", 4): ("warmup",),  # ت
    (G12S2, "7.3", 5): ("formative",),  # ب
    (G12S2, "7.4", 1): ("formative",),  # ب
    (G12S2, "7.4", 3): ("exit",),  # خ
    (G12S2, "7.4", 4): ("formative", "warmup", "exit"),  # ب وت وخ، وف مع الصيغة المقالية
    (G12S2, "7.4", 5): ("formative", "warmup"),  # ب وت، وف مع الصيغة المقالية
}

# الحصص التي تغيّرت بنودها بلا رسم: صيغة القاطع صارت تُحوَّل للشريحة برموز \sec و\csc في `plain_math` (2026-12-04)،
# فدخلت بنودها إضافةً وبقيت البنود القائمة.
CHANGED_WITHOUT_GRAPH = {
    (G12, "2.7", 3): ("formative", "exit", "open"),  # بند خروج لمثال القاطع بدل سؤاله المفتوح، وبند تحقق
    (G12, "2.7", 4): ("formative",),  # بند تحقق لمثال القاطع
}

# نصوص بنود تغيّرت بقرارات بنك الأسئلة المرجحة (2026-12-05، البطاقة 20261206-7db218) بلا تغيّر صيغة ولا مثال ولا بذرة
# ولا موضع الصحيح (مقيس على origin/main 31167d7): «و» بين الفترتين، ومموّه عددي بدل «غير موجودة» مع ∞±، وطرف الفترة
# قيمة قصوى، ولا الفترات المغلقة مموّهًا، ونص المشتقة الثانية والوحدات. بعضها حصص غيّرها الرسم أولًا قبلها.
CHANGED_BY_BANK_DECISIONS = {
    (G12, "1.1", 3): ("formative", "warmup"),
    (G12, "1.1", 4): ("formative",),
    (G12, "1.2", 3): ("formative",),
    (G12, "2.9", 3): ("formative",),
    (G12, "2.9", 4): ("formative",),
    (G12, "3.1", 1): ("formative", "exit"),
    (G12, "3.1", 2): ("warmup",),
    (G12, "3.1", 4): ("formative", "open"),
    (G12, "3.2", 1): ("formative",),
    (G12, "3.2", 4): ("formative",),
    (G12, "3.3", 1): ("formative",),
    (G12, "3.3", 2): ("exit",),
    (G12, "3.3", 3): ("warmup", "exit", "open"),
    (G12, "3.3", 4): ("formative", "warmup"),
    (G12, "3.4", 1): ("warmup", "open"),
    (G12, "3.4", 3): ("open",),
}
# بنود خروج الصف بلا صيغة التي تغيّرت نصوص خياراتها بالقرارات نفسها؛ الصحيح في موضعه، والصف المحفوظ يحمل صحته ونوع خطئه
TICKETS_CHANGED_BY_BANK_DECISIONS = {
    (G12, "1.1", 4),
    (G12, "1.1", 5),
    (G12, "1.2", 5),
    (G12, "3.1", 1),
    (G12, "3.1", 2),
    (G12, "3.2", 1),
    (G12, "3.3", 1),
    (G12, "3.3", 4),
}

# نصوص تغيّرت بقرار معامل الواحد (2026-12-07، `generators.coefficient` و`signed_coefficient`) بلا تغيّر صيغة ولا مثال
# ولا بذرة ولا خيار ولا موضع الصحيح (مقيس على main 1e5245e): «$\left[-f(x)+2g(x)\right]$» بدل «$-1f(x)$» في سؤال
# المثال 1.2/1، في بند الخروج بلا صيغة لثلاث بذور وفي السؤال المفتوح لحصته الأولى.
CHANGED_BY_UNIT_COEFFICIENT = {
    (G12, "1.2", 1): ("open",),
}
TICKETS_CHANGED_BY_UNIT_COEFFICIENT = {
    (G12, "1.2", 1),
}

# بندا التقييم البنائي والسؤال المفتوح تغيّرا بصيغتين مقاليتين جديدتين (قرار المالك 2026-12-09): `find_an_antiderivative`
# للمثال 4.1/1 و`unity_root_standard_form` للمثال 7.4/5 تُسجَّلان بعد الصيغتين القائمتين فتبقى بطاقة الخروج كما هي
# ويأخذ البنائي غير صيغتها؛ وتغيّرت معهما حصتا 4.1/4 و7.4/4 (مقيس على الفرع).
CHANGED_BY_ESSAY_FORMS = {
    (G12S2, "4.1", 1): ("formative", "open"),
    (G12S2, "4.1", 4): ("formative", "open"),
    (G12S2, "7.4", 4): ("formative", "open"),
    (G12S2, "7.4", 5): ("formative", "open"),
}


# السؤال المفتوح لحصة 2.9/3 تغيّر نصه بقرار الفترة برموز الكتاب (2026-12-12، `interval()` يكتب `\left]…\right[`) بلا
# تغيّر صيغة ولا مثال ولا بذرة ولا خيار (مقيس على الفرع).
CHANGED_BY_INTERVAL_NOTATION = {
    (G10, "2.9", 3): ("open",),
}


# سؤال الجدول والدالة متعددة التعريف يُعرض جملًا (`plain_math.linear_math`، طلب المالك 2026-12-16) فصار سؤالًا مفتوحًا
# بإجابته بدل تمرين الكتاب المحلول في الصف، ولا حاجة لحجز تمرين للخروج؛ وبند تحقّق 2.7/2 لا يطابق بطاقة خروجه (مقيس على الفرع).
CHANGED_BY_LINEAR_MATH = {
    (G10, "1.1", 2): ("open",),
    (G10, "1.1", 3): ("open",),
    (G12, "1.1", 1): ("open",),
    (G12, "1.1", 4): ("open",),
    (G12, "1.4", 1): ("open",),
    (G12, "1.4", 3): ("open",),
    (G12, "1.4", 4): ("open",),
    (G12, "2.1", 1): ("open",),
    (G12, "2.1", 4): ("open",),
    (G12, "2.2", 3): ("open",),
    (G12, "2.7", 2): ("formative",),
}


def merged(*changes: dict) -> dict:
    """الحصص المتغيرة من كل سبب، وحقول الحصة الواحدة اتحاد حقول أسبابها بترتيب `FIELDS`."""
    result: dict = {}
    for change in changes:
        for key, fields in change.items():
            result[key] = tuple(f for f in FIELDS if f in (*result.get(key, ()), *fields))
    return result


def drawn_forms() -> Iterator[tuple[str, str, int, object]]:
    """(المقرر، الدرس، المثال، الصيغة) لكل صيغة موضوعية برسم."""
    for (course, lesson), fns in REGISTRY.items():
        if course not in COURSES:
            continue
        for fn in fns:
            sample = fn(random.Random(0))  # noqa: S311
            if variant_profile(fn)[1] and (sample.graph is not None or sample.option_graphs):
                yield course, lesson, skill_example(course, lesson, fn.__name__), fn


def test_every_drawn_form_is_allowed_where_the_gate_says():
    found = {}
    for course, lesson, example, fn in drawn_forms():
        assert usable(fn), fn.__name__
        pool = [
            f
            for f in REGISTRY[course, lesson]
            if usable(f) and skill_example(course, lesson, f.__name__) == example
        ]
        items = [exit_ticket(course, lesson, example, seed=s, variant=pool.index(fn)) for s in range(8)]
        assert all(item.graph is not None or len(item.option_graphs) == 4 for item in items)
        # القياس بالسؤال فوق الرسم لكل بنود الحصة: SLIDE تعني دخول البنائي والتهيئة والخروج معًا (بطاقة الخروج ب)
        fits = {fits_slide(item) for item in items}
        found[course, fn.__name__] = SEEDED if len(fits) == 2 else SLIDE if fits.pop() else TOO_LONG
    assert found == GATE


def figures(graph, options) -> tuple | None:
    """رسوم سؤال في مخرج: (رسمه، رسوم خياراته)، وNone لسؤال بلا رسم."""
    return None if graph is None and not options else (graph, tuple(options))


def item_figures(items) -> list[tuple]:
    return [f for i in items if (f := figures(i.graph, i.option_graphs))]


def shown(prep) -> dict[str, list]:
    """(المسار، رسوم أسئلته) كما يختارها كل مخرج من `period_items`."""
    items = check_items.period_items(prep)
    asked, as_open = split_check_questions(prep, items)
    checks = [items.formative[n] for n in asked]
    exits = [items.exit] if items.exit else []
    open_checks = [q for n in as_open if (q := items.open.get(n)) and q.problem.answer_graph]
    exit_open = items.exit_open if prep.exit_ticket and items.exit is None else None
    open_exit = [exit_open] if exit_open and exit_open.problem.answer_graph else []

    def blank(questions):
        return [(q.problem.graph, ()) for q in questions]

    # الباقة: بند المثال إن وُجد، وإلا سؤاله المفتوح نفسه
    cards = [items.formative.get(n) or items.open.get(n) for n in sorted(prep.formative)]
    cards.append(items.exit or exit_open)
    return {
        "slide": [
            *item_figures(items.warmup),
            *item_figures(checks),
            *blank(open_checks),
            *item_figures(exits),
            *blank(open_exit),
        ],
        "entry": item_figures(exits),
        "package": [
            f
            for card in cards
            if card is not None
            and (
                f := (card.problem.graph, card.problem.answer_graph)
                if isinstance(card, OpenQuestion) and card.problem.answer_graph
                else None
                if isinstance(card, OpenQuestion)
                else figures(card.graph, card.option_graphs)
            )
        ],
    }


def sheet_graphs_by_text(prep, sheet) -> list[dict]:
    """رسوم ورقة التحضير المتوقعة من نصها: كل سؤال يظهر في خانة منها يحمل رسمه فيها (ورسوم خياراته بحروفها، ورسم
    إجابة «مثّل بيانيًا»). لا يعيد منطق اختيار الورقة لأسئلتها، فيبقى صحيحًا إن تغيّر."""
    return graphs_by_text(
        prep, [sheet.warmup, *(r.check_assessment for r in sheet.objectives), sheet.closing]
    )


def graphs_by_text(prep, fields: list[str]) -> list[dict]:
    """رسوم الأسئلة التي تظهر نصوصها في خانات مخرج بترتيبها، وآخر خانة خانة الإغلاق."""
    items = check_items.period_items(prep)
    pool = [*items.warmup, *items.formative.values(), *([items.exit] if items.exit else [])]
    opened = [*items.open.values(), *([items.exit_open] if items.exit_open else [])]
    found = []
    for at, text in enumerate(fields):
        seen = set()  # بندان بنص واحد ورسمين (الرسم أولًا) يظهر أولهما في الخانة وحده: يقدَّم ما في التهيئة
        # وبطاقة الخروج لا نصَّ لها في الخانة غير نص بندها: فيقدَّم بند الخروج في خانة الإغلاق (الأخيرة)
        for item in pool[::-1] if at == len(fields) - 1 else pool:
            if item_stem(item) not in text or item_stem(item) in seen:
                continue
            seen.add(item_stem(item))
            found.extend([item.graph] if item.graph is not None else [])
            found.extend({**g, "option": OPTION_LETTERS[i]} for i, g in enumerate(item.option_graphs))
        found.extend(
            q.problem.answer_graph for q in opened if q.problem.answer_graph and item_stem(q.problem) in text
        )
    return found


def lost_graphs(row, teacher) -> list[str]:
    """المسارات التي دخلها سؤال برسم ولا يحمل مخرجها رسمه."""
    prep = row.prep
    course, lesson, k = prep.course, prep.lesson, prep.k
    expected = shown(prep)
    lost = []

    deck = build_period_deck(prep, fake_clips(prep))
    if [f for s in deck.slides if (f := figures(s.graph, s.option_graphs))] != expected["slide"] or any(
        s.graph is not None and not s.alt for s in deck.slides
    ):
        lost.append("slide")

    sheet = selectors.period_sheet(course, lesson, k)
    on_sheet = [
        *sheet.warmup_graphs,
        *(g for r in sheet.objectives for g in r.check_assessment_graphs),
        *sheet.closing_graphs,
    ]
    if on_sheet != sheet_graphs_by_text(prep, sheet):
        lost.append("sheet")

    # صفحة سير الحصة (حزمة المعلم البديل): كل سؤال يظهر نصه في مرحلة يحمل رسمه فيها
    run = run_domain.run_sheet(sheet, ())
    if [g for r in run.rows for g in r.graphs] != graphs_by_text(prep, [" ".join(r.tasks) for r in run.rows]):
        lost.append("run")

    entries = selectors.entry_items(teacher, course, lesson)["items"]
    if [f for e in entries if e["k"] == k and (f := figures(e["graph"], e["option_graphs"]))] != expected[
        "entry"
    ]:
        lost.append("entry")

    siblings = [p for p in selectors.lesson_preps(course) if p.prep.lesson == lesson]
    package = selectors.period_package(row, siblings)
    cards = []
    for kind in (FORMATIVE, EXIT):
        for entry in sheet_entries(package, kind):
            if not isinstance(entry, ItemEntry | GeneratedEntry):
                continue
            snapshot = package_print.entry_snapshot(entry)
            if snapshot.get("answer_graph"):
                cards.append((snapshot["graph"], snapshot["answer_graph"]))
            elif found := figures(snapshot["graph"], snapshot.get("option_graphs", ())):
                cards.append(found)
    if cards != expected["package"]:
        lost.append("package")
    return lost


def sheet_entries(package, kind):
    found = package.sheet(kind)
    return found.entries if found else ()


@pytest.fixture
def teacher(db):
    return ensure_school_teacher("gate", "Rasm-Bayani-2026")[0]  # pragma: allowlist secret


def rows():
    return [row for course in COURSES for row in selectors.lesson_preps(course)]


def has_graph(row) -> bool:
    return any(shown(row.prep).values())


def test_every_graph_item_keeps_its_graph_in_every_output(teacher):
    drawn = [row for row in rows() if has_graph(row)]
    assert {(r.prep.course, r.prep.lesson, r.prep.k) for r in drawn} == set(CHANGED)
    for row in drawn:
        assert lost_graphs(row, teacher) == [], (row.prep.course, row.prep.lesson, row.prep.k)


def test_all_decks_preps_and_packages_pass_their_criteria():
    for row in rows():
        prep = row.prep
        where = (prep.course, prep.lesson, prep.k)
        clips = fake_clips(prep, CLEAR)
        deck = build_period_deck(prep, clips)
        failed = [r for r in check_deck(deck, prep, clips, row.checks) if r.status == FAIL and r.blocking]
        assert not failed, (where, failed)
        assert not [c for c in row.checks if c.status == FAIL and c.blocking], where
        siblings = [p for p in selectors.lesson_preps(prep.course) if p.prep.lesson == prep.lesson]
        package = selectors.period_package(row, siblings)
        blocked = selectors.blocked_exercises(prep.course, prep.lesson)
        assert not any(package_problems(prep, check_items.period_items(prep), package, blocked).values()), (
            where
        )
        if where in CHANGED | CHANGED_WITHOUT_GRAPH:
            data = build_period_pptx(deck)
            assert not [r for r in check_pptx(data, build_period_pptx(deck)) if r.status == FAIL], where


def test_row_without_a_variant_rebuilds_the_variant_zero_item_byte_for_byte():
    """الصف القديم (بلا صيغة) يعيد بند الصيغة 0 نفسه بايتًا ببايت: البصمات المثبتة قبل البوابة وتطابق `exit_ticket`،
    إلا ما غيّرت قرارات البنك نصوص خياراته وحده."""
    changed = {key for key in TICKETS if ticket_digest(*key) != TICKETS[key]}
    assert changed == TICKETS_CHANGED_BY_BANK_DECISIONS | TICKETS_CHANGED_BY_UNIT_COEFFICIENT
    for course, lesson, example in TICKETS:
        for seed in range(0, 20, 7):
            old = exit_ticket(course, lesson, example, seed=seed)
            assert exit_ticket_named(course, lesson, example, seed=seed) == old
            assert exit_ticket_named(course, lesson, example, seed=seed, variant=None) == old
            assert exit_ticket_named(course, lesson, example, seed=seed, variant="") == old


def test_only_the_listed_periods_changed():
    found = {}
    for row in rows():
        prep = row.prep
        key = (prep.course, prep.lesson, prep.k)
        changed = tuple(
            f for f, a, b in zip(FIELDS, period_digests(prep), PERIODS[key], strict=True) if a != b
        )
        if changed:
            found[key] = changed
    assert len(list(rows())) == len(PERIODS)
    assert not CHANGED.keys() & CHANGED_WITHOUT_GRAPH.keys()
    assert found == merged(
        CHANGED,
        CHANGED_WITHOUT_GRAPH,
        CHANGED_BY_BANK_DECISIONS,
        CHANGED_BY_UNIT_COEFFICIENT,
        CHANGED_BY_ESSAY_FORMS,
        CHANGED_BY_INTERVAL_NOTATION,
        CHANGED_BY_LINEAR_MATH,
    )


# (المقرر، الدرس، المثال، البذرة، رقم الصحيح، أنواع أخطاء الخيارات): قيست على main (3a50016) قبل فتح البوابة
SAVED = [
    (G10, "1.1", 2, 3, 0, ("", "partial", "direction", "partial")),
    (G10, "2.9", 2, 11, 2, ("concept", "concept", "", "concept")),
    (G12, "1.1", 2, 5, 3, ("concept", "concept", "nearby", "")),
]


@pytest.mark.parametrize(("course", "lesson", "example", "seed", "answer", "kinds"), SAVED)
def test_saved_result_is_marked_as_before_the_gate(course, lesson, example, seed, answer, kinds):
    """النتيجة المحفوظة (مثال وبذرة وخيار) تُصحَّح بعد فتح البوابة كما كانت تُصحَّح قبله: الصحيح وأنواع الأخطاء مثبتة."""
    marked = mark(course, lesson, [Entry("1", "س", "م", example, seed, i) for i in range(4)])
    assert [m.correct for m in marked] == [i == answer for i in range(4)]
    assert [m.error_kind for m in marked] == list(kinds)
    assert exit_ticket(course, lesson, example, seed=seed).graph is None


# ---- الحارس يفشل حين يسقط الرسم من مسار ----


def _inject(monkeypatch, change):
    """لا بطاقة خروج برسم في الخطة اليوم، فتُغيَّر خروج حصة لتُختبر مساراتها كلها."""
    build = check_items.period_items
    row = next(r for r in selectors.lesson_preps(G10) if build(r.prep).exit and not r.prep.is_last)

    def injected(prep):
        items = build(prep)
        return change(prep, items) if items.exit else items

    for module in (check_items, deck_module, sheet_domain, selectors):
        monkeypatch.setattr(module, "period_items", injected)
    return row


def given_graph(prep, items):
    return replace(items, exit=replace(items.exit, graph=GRAPHS["plane"]))


def shaded_graph(prep, items):
    """خروج الحصة برسم فيه منطقة مظلّلة ومحور دوران: مفتاحاهما يمران بكل المسارات كما يمر المنحنى."""
    return replace(items, exit=replace(items.exit, graph=SHADED))


def axis_named_graph(prep, items):
    """خروج الحصة برسم باسمي المحورين «حقيقي» و«تخيلي»: مفتاحه يمر بكل المسارات كما يمر المنحنى."""
    return replace(items, exit=replace(items.exit, graph=AXIS_NAMED))


def vectors_graph(prep, items):
    """خروج الحصة برسم فيه قطعتان وتسمية نقطة وقوس زاوية: مفاتيحها الأربعة تمر بكل المسارات كما يمر المنحنى."""
    return replace(items, exit=replace(items.exit, graph=VECTORS))


def option_graphs(prep, items):
    """خيارات الخروج رسومًا."""
    graphs = (GRAPHS["plane"], GRAPHS["number_line"], GRAPHS["triangle"], GRAPHS["rectangle"])
    options = tuple(replace(o, text="", graph=g) for o, g in zip(items.exit.options, graphs, strict=True))
    return replace(items, exit=replace(items.exit, options=options))


def drawn_exit_open(prep, items):
    """خروج الحصة سؤال «مثّل بيانيًا» مفتوح."""
    problem, seed = next(
        found for found in open_problems(G10, "1.2", 3, seed="gate") if found[0].answer_graph
    )
    question = OpenQuestion(prep.exit_ticket.example, seed, problem)
    return replace(items, exit=None, exit_seed=None, exit_open=question)


# (التغيير، المسارات التي يدخلها رسمه)
INJECTED = {
    "given": (given_graph, ("slide", "sheet", "run", "entry", "package")),
    "shaded": (shaded_graph, ("slide", "sheet", "run", "entry", "package")),
    "axis_names": (axis_named_graph, ("slide", "sheet", "run", "entry", "package")),
    "vectors": (vectors_graph, ("slide", "sheet", "run", "entry", "package")),
    "options": (option_graphs, ("slide", "sheet", "run", "entry", "package")),
    "drawn": (drawn_exit_open, ("slide", "sheet", "run", "package")),
}
# صفحة سير الحصة تأخذ رسومها من ورقة التحضير، فما يسقط من الورقة يسقط منها
DOWNSTREAM = {"sheet": ("run",)}


def _drop_slide(monkeypatch):
    build = deck_module._slide
    monkeypatch.setattr(
        deck_module,
        "_slide",
        lambda *a, **kw: replace(build(*a, **kw), graph=None, option_graphs=(), alt=""),
    )


def _drop_sheet(monkeypatch):
    monkeypatch.setattr(sheet_domain, "_graphs", lambda *sources: ())
    monkeypatch.setattr(sheet_domain, "_item_graphs", lambda *items: ())
    question = sheet_domain._open_question
    monkeypatch.setattr(sheet_domain, "_open_question", lambda q: (question(q)[0], ()))


def _drop_entry(monkeypatch):
    build = selectors.entry_items

    def bare(*args):
        found = build(*args)
        return {**found, "items": [{**item, "graph": None, "option_graphs": []} for item in found["items"]]}

    monkeypatch.setattr(selectors, "entry_items", bare)


def _drop_package(monkeypatch):
    build = package_print.entry_snapshot
    monkeypatch.setattr(
        package_print,
        "entry_snapshot",
        lambda entry: {**build(entry), "graph": None, "option_graphs": [], "answer_graph": None},
    )


def _drop_run(monkeypatch):
    monkeypatch.setattr(run_domain, "stage_graphs", lambda sheet, name: ())


DROPS = {
    "slide": _drop_slide,
    "sheet": _drop_sheet,
    "run": _drop_run,
    "entry": _drop_entry,
    "package": _drop_package,
}


@pytest.mark.parametrize("name", INJECTED)
def test_injected_graph_passes_every_path(monkeypatch, teacher, name):
    row = _inject(monkeypatch, INJECTED[name][0])
    assert lost_graphs(row, teacher) == []


@pytest.mark.parametrize(
    ("name", "path"), [(name, path) for name, (_, paths) in INJECTED.items() for path in paths]
)
def test_guard_fails_when_a_path_drops_the_graph(monkeypatch, teacher, name, path):
    row = _inject(monkeypatch, INJECTED[name][0])
    DROPS[path](monkeypatch)
    assert lost_graphs(row, teacher) == [path, *DOWNSTREAM.get(path, ())]


@pytest.mark.parametrize(
    ("name", "per_page"),
    [("given", 2), ("shaded", 2), ("axis_names", 2), ("vectors", 2), ("options", 1), ("drawn", 2)],
)
def test_exit_cards_with_a_graph_take_fewer_copies(monkeypatch, name, per_page):
    row = _inject(monkeypatch, INJECTED[name][0])
    siblings = [p for p in selectors.lesson_preps(G10) if p.prep.lesson == row.prep.lesson]
    sheet = selectors.period_package(row, siblings).sheet(EXIT)
    if name == "given":
        assert entry_graph(sheet.entries[0]) == GRAPHS["plane"]
    if name == "shaded":
        assert entry_graph(sheet.entries[0]) == SHADED
    if name == "vectors":
        assert entry_graph(sheet.entries[0]) == VECTORS
    if name == "axis_names":
        assert entry_graph(sheet.entries[0]) == AXIS_NAMED
        assert entry_graph(sheet.entries[0])["axis_names"] == ["حقيقي", "تخيلي"]
    assert sheet.per_page == per_page == cards_per_page(EXIT, sheet.entries)


@pytest.mark.parametrize("name", INJECTED)
def test_package_criteria_fail_when_the_snapshot_drops_the_graph(monkeypatch, name):
    row = _inject(monkeypatch, INJECTED[name][0])
    siblings = [p for p in selectors.lesson_preps(G10) if p.prep.lesson == row.prep.lesson]
    package = selectors.period_package(row, siblings)
    items = selectors.period_items(row.prep)
    _drop_package(monkeypatch)
    assert package_problems(row.prep, items, package)["B6"]
