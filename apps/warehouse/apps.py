"""App configuration for warehouse."""

from django.apps import AppConfig


class WarehouseConfig(AppConfig):
    """Register the warehouse application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.warehouse"
    label = "warehouse"
    verbose_name = "Warehouses"
