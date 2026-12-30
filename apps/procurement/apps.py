"""App configuration for procurement."""

from django.apps import AppConfig


class ProcurementConfig(AppConfig):
    """Register the procurement application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.procurement"
    label = "procurement"
    verbose_name = "Procurement"
