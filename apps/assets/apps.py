"""App configuration for assets."""

from django.apps import AppConfig


class AssetsConfig(AppConfig):
    """Register the assets application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.assets"
    label = "assets"
    verbose_name = "Assets"
