"""توقع الثاني عشر بعد إدخال التجريبيات الوزارية: السؤال 13 بست خانات، ومستوى السؤالين 2 و7 متوسط.

أرقام فقط. توزيع المستويات من 40: سهل 3، متوسط 28، مهارات عليا 9، وخانات الرسم خمس. قابلة للإعادة وللعكس.
"""

from django.db import migrations

SLUG = "g12-sci-s1-2026-27-forecast"

# السؤال 13 بالترتيب: (الدرس، الدرجة، المستوى، رسم)
NEW_Q13 = [
    ("2.1", 1, "A", True),
    ("2.5", 1, "A", False),
    ("3.1", 2, "A", False),
    ("3.2", 2, "R", True),
    ("3.3", 2, "A", False),
    ("3.5", 2, "R", False),
]
OLD_Q13 = [
    ("2.1", 1, "A", True),
    ("3.1", 2, "A", False),
    ("3.2", 2, "R", True),
    ("3.3", 3, "A", False),
    ("3.5", 2, "R", False),
]
# رقم السؤال الموضوعي: المستوى
NEW_LEVELS = {2: "A", 7: "A"}
OLD_LEVELS = {2: "K", 7: "R"}


def write(apps, parts, levels):
    Blueprint = apps.get_model("curriculum", "Blueprint")
    Lesson = apps.get_model("curriculum", "Lesson")
    Item = apps.get_model("curriculum", "BlueprintItem")
    blueprint = Blueprint.objects.filter(slug=SLUG).first()
    if blueprint is None:
        return
    question = Item.objects.filter(blueprint=blueprint, question_number=13)
    group = question.values_list("group", flat=True).first() or ""
    for position, (code, marks, level, needs_graph) in enumerate(parts, start=1):
        Item.objects.update_or_create(
            blueprint=blueprint,
            question_number=13,
            position=position,
            defaults={
                "lesson": Lesson.objects.get(course_id=blueprint.course_id, code=code),
                "kind": "essay",
                "marks": marks,
                "level": level,
                "needs_graph": needs_graph,
                "group": group,
            },
        )
    question.filter(position__gt=len(parts)).delete()
    for number, level in levels.items():
        Item.objects.filter(blueprint=blueprint, question_number=number, position=1).update(level=level)


def forward(apps, schema_editor):
    write(apps, NEW_Q13, NEW_LEVELS)


def backward(apps, schema_editor):
    write(apps, OLD_Q13, OLD_LEVELS)


class Migration(migrations.Migration):
    dependencies = [("curriculum", "0018_planentry_competencies_planentry_core_values")]
    operations = [migrations.RunPython(forward, backward)]
