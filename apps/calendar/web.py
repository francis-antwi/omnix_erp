"""Web URLs and module registry for calendar."""

from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import Event
from .views import calendar_view

app_name = "calendar"

MODULES = register_modules(
    [
        Module(app_label="calendar", slug="events", model=Event, label="Calendar Event", icon="bi-calendar-event", columns=[("title", "Title"), ("event_type", "Type"), ("start", "Start"), ("end", "End"), ("location", "Location")], search_fields=["title", "description", "location"], description="Meetings, company events and deadlines."),
    ]
)

urlpatterns = crud_urlpatterns(MODULES) + [
    path("", calendar_view, name="month"),
]
