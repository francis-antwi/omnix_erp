"""App configuration for CRM."""

from django.apps import AppConfig


class CrmConfig(AppConfig):
    """Register the CRM application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.crm"
    label = "crm"
    verbose_name = "CRM"
