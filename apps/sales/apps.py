"""App configuration for sales."""

from django.apps import AppConfig


class SalesConfig(AppConfig):
    """Register the sales application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.sales"
    label = "sales"
    verbose_name = "Sales"
