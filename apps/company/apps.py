"""App configuration for the company app."""

from django.apps import AppConfig


class CompanyConfig(AppConfig):
    """Register the company application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.company"
    label = "company"
    verbose_name = "Companies"
