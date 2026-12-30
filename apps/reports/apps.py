"""App configuration for reports."""

from django.apps import AppConfig


class ReportsConfig(AppConfig):
    """Register the reports application."""

    default_auto_field = "django.db.models.BigAutoField"
    label = "reports"
    name = "apps.reports"
    verbose_name = "Reports"
