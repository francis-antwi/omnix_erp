"""App configuration for messaging."""

from django.apps import AppConfig


class MessagingConfig(AppConfig):
    """Register the messaging application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.messaging"
    label = "messaging"
    verbose_name = "Messaging"
