"""Admin configuration for calendar."""

from django.contrib import admin

from .models import Event


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "event_type", "start", "end", "location", "company")
    list_filter = ("event_type", "company")
    search_fields = ("title", "location", "description")
    filter_horizontal = ("attendees",)
