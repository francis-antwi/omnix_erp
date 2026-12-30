"""App configuration for customers."""

from django.apps import AppConfig


class CustomersConfig(AppConfig):
    """Register the customers application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.customers"
    label = "customers"
    verbose_name = "Customers"
