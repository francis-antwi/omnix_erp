"""App configuration for POS."""

from django.apps import AppConfig


class PosConfig(AppConfig):
    """Register the POS application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.pos"
    label = "pos"
    verbose_name = "Point of Sale"
