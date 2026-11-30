"""توقع الثاني عشر من الاختبارات الرسمية 2023-2025 وحدها (قرار المالك 2026-11-30): السؤال 13 بخمس خانات.

أرقام فقط. الدرس 2.5 درجة واحدة و3.3 أربع، ومستوى السؤالين 2 و7 يبقى متوسطًا: سهل 3، متوسط 28، مهارات عليا 9 من 40.
قابلة للإعادة وللعكس، بكاتب الهجرة 0019 نفسه.
"""

from importlib import import_module

from django.db import migrations

previous = import_module("apps.curriculum.migrations.0019_g12_forecast_q13_six_slots")

# السؤال 13 بالترتيب: (الدرس، الدرجة، المستوى، رسم)
OFFICIAL_Q13 = [
    ("2.1", 1, "A", True),
    ("3.1", 2, "A", False),
    ("3.2", 2, "R", True),
    ("3.3", 3, "A", False),
    ("3.5", 2, "R", False),
]
LEVELS = previous.NEW_LEVELS


def forward(apps, schema_editor):
    previous.write(apps, OFFICIAL_Q13, LEVELS)


def backward(apps, schema_editor):
    previous.write(apps, previous.NEW_Q13, LEVELS)


class Migration(migrations.Migration):
    dependencies = [("curriculum", "0020_arabic_names")]
    operations = [migrations.RunPython(forward, backward)]
