"""App configuration for helpdesk."""

from django.apps import AppConfig


class HelpdeskConfig(AppConfig):
    """Register the helpdesk application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.helpdesk"
    label = "helpdesk"
    verbose_name = "Help Desk"
