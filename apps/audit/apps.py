"""App configuration for audit."""

from django.apps import AppConfig


class AuditConfig(AppConfig):
    """Register the audit application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.audit"
    label = "audit"
    verbose_name = "Audit"
