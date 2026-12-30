"""App configuration for accounting."""

from django.apps import AppConfig


class AccountingConfig(AppConfig):
    """Register the accounting application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounting"
    label = "accounting"
    verbose_name = "Accounting"
