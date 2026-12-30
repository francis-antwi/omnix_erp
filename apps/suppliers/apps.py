"""App configuration for suppliers."""

from django.apps import AppConfig


class SuppliersConfig(AppConfig):
    """Register the suppliers application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.suppliers"
    label = "suppliers"
    verbose_name = "Suppliers"
