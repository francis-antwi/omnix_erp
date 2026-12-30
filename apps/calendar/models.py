"""Calendar event model."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import TenantModel


class Event(TenantModel):
    """Company event: meeting, company event, deadline or reminder."""

    TYPE_CHOICES = [
        ("meeting", "Meeting"), ("company_event", "Company event"), ("deadline", "Deadline"),
        ("leave", "Leave"), ("holiday", "Holiday"), ("other", "Other"),
    ]

    title = models.CharField(max_length=180)
    event_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="meeting")
    start = models.DateTimeField()
    end = models.DateTimeField(null=True, blank=True)
    all_day = models.BooleanField(default=False)
    location = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    attendees = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="calendar_events")
    reference = models.CharField(max_length=100, blank=True, help_text="Optional related record reference.")

    class Meta(TenantModel.Meta):
        ordering = ["start"]

    def __str__(self):
        return self.title

    def clean(self):
        if self.start and self.end and self.end < self.start:
            raise ValidationError({"end": "Event end cannot be before its start."})

    @property
    def end_or_start(self):
        return self.end or self.start
