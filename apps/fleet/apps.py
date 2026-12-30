"""App configuration for fleet."""

from django.apps import AppConfig


class FleetConfig(AppConfig):
    """Register the fleet application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.fleet"
    label = "fleet"
    verbose_name = "Fleet"
