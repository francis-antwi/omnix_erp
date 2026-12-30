"""App configuration for siteconfig."""

from django.apps import AppConfig


class SiteconfigConfig(AppConfig):
    """Register the site configuration app."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.siteconfig"
    label = "siteconfig"
    verbose_name = "Site Configuration"
