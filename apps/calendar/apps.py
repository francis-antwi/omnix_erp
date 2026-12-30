"""App configuration for calendar."""

from django.apps import AppConfig


class CalendarConfig(AppConfig):
    """Register the calendar application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.calendar"
    label = "calendar"
    verbose_name = "Calendar"
