"""App configuration for the API app."""

from django.apps import AppConfig


class ApiConfig(AppConfig):
    """Register the API aggregation app."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.api"
    label = "api"
    verbose_name = "REST API"
