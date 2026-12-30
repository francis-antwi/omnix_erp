"""App configuration for documents."""

from django.apps import AppConfig


class DocumentsConfig(AppConfig):
    """Register the documents application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.documents"
    label = "documents"
    verbose_name = "Documents"
