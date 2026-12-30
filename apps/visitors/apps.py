"""App configuration for visitors."""

from django.apps import AppConfig


class VisitorsConfig(AppConfig):
    """Register the visitors application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.visitors"
    label = "visitors"
    verbose_name = "Visitors"
