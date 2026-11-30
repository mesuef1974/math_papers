"""إعدادات تطبيقات خارجية تُعرَّب عناوينها في لوحة الإدارة."""

from axes.apps import AppConfig as AxesAppConfig


class AxesConfig(AxesAppConfig):
    verbose_name = "محاولات الدخول"
