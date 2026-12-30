"""App configuration for payroll."""

from django.apps import AppConfig


class PayrollConfig(AppConfig):
    """Register the payroll application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.payroll"
    label = "payroll"
    verbose_name = "Payroll"
