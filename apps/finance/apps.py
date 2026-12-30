"""App configuration for finance."""

from django.apps import AppConfig


class FinanceConfig(AppConfig):
    """Register the finance application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.finance"
    label = "finance"
    verbose_name = "Finance"
