"""App configuration for projects."""

from django.apps import AppConfig


class ProjectsConfig(AppConfig):
    """Register the projects application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.projects"
    label = "projects"
    verbose_name = "Projects"
