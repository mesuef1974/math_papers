"""حارس تعريب لوحة الإدارة: لا عنوان تطبيق ولا اسم جدول ولا حقل ولا عمود بلا حرف عربي.

اسم النموذج والحقل من `verbose_name` في النموذج نفسه (مصدر واحد للقائمة والنموذج والمرشح وسجل الإجراءات)،
فالنموذج الجديد أو الحقل الجديد بلا اسم عربي يفشل هنا قبل أن يظهر بالإنجليزية في اللوحة.
"""

import re

import pytest
from django.apps import apps
from django.contrib import admin
from django.utils import translation

ARABIC = re.compile(r"[\u0600-\u06FF]")


def is_arabic(text) -> bool:
    return bool(ARABIC.search(str(text)))


def local_models():
    return [m for cfg in apps.get_app_configs() if cfg.name.startswith("apps.") for m in cfg.get_models()]


def named_fields(model):
    return [
        f
        for f in model._meta.get_fields()
        if (getattr(f, "concrete", False) or (f.many_to_many and not f.auto_created)) and not f.primary_key
    ]


@pytest.fixture(autouse=True)
def arabic_locale():
    with translation.override("ar"):
        yield


def test_every_local_model_has_arabic_names():
    bad = [
        m._meta.label
        for m in local_models()
        if not (is_arabic(m._meta.verbose_name) and is_arabic(m._meta.verbose_name_plural))
    ]
    assert bad == []


def test_every_local_field_has_an_arabic_name():
    bad = [
        f"{m._meta.label}.{f.name}"
        for m in local_models()
        for f in named_fields(m)
        if not is_arabic(f.verbose_name)
    ]
    assert bad == []


def test_every_admin_table_and_app_title_is_arabic():
    bad = []
    for model in admin.site._registry:
        if not is_arabic(model._meta.verbose_name_plural):
            bad.append(model._meta.label)
        if not is_arabic(model._meta.app_config.verbose_name):
            bad.append(model._meta.app_label)
    assert sorted(set(bad)) == []


def test_every_admin_column_has_an_arabic_header():
    bad = []
    for model, model_admin in admin.site._registry.items():
        if not model.__module__.startswith("apps."):
            continue
        for name in model_admin.list_display:
            if name == "__str__":
                continue
            header = admin.utils.label_for_field(name, model, model_admin)
            if not is_arabic(header):
                bad.append(f"{model._meta.label}:{name}")
    assert bad == []


def test_inline_tables_are_local_models_with_arabic_names():
    inlines = {
        inline.model for model_admin in admin.site._registry.values() for inline in model_admin.inlines
    }
    assert inlines, "لا جداول مضمَّنة: تغيّرت بنية اللوحة فراجع الحارس"
    assert [m._meta.label for m in inlines if m not in local_models()] == []


@pytest.mark.django_db
def test_admin_index_lists_only_arabic_titles(admin_client):
    response = admin_client.get("/admin/")
    assert response.status_code == 200
    app_list = response.context["app_list"]
    assert app_list
    bad = [app["name"] for app in app_list if not is_arabic(app["name"])]
    bad += [m["name"] for app in app_list for m in app["models"] if not is_arabic(m["name"])]
    assert bad == []
