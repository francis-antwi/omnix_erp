"""Visitor and visit models."""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel
from apps.core.validators import validate_file_size, validate_image_extension


class Visitor(TenantModel):
    """Person visiting the premises."""

    full_name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    company_name = models.CharField(max_length=150, blank=True)
    id_number = models.CharField(max_length=60, blank=True)
    photo = models.ImageField(upload_to="visitors/", blank=True, null=True, validators=[validate_file_size, validate_image_extension])
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class Visit(TenantModel):
    """Scheduled or completed visit with a unique QR pass code."""

    STATUS_CHOICES = [("registered", "Registered"), ("checked_in", "Checked in"), ("checked_out", "Checked out"), ("cancelled", "Cancelled")]

    visitor = models.ForeignKey(Visitor, on_delete=models.CASCADE, related_name="visits")
    host = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="hosted_visits")
    purpose = models.CharField(max_length=250)
    scheduled_start = models.DateTimeField(default=timezone.now)
    scheduled_end = models.DateTimeField(null=True, blank=True)
    check_in = models.DateTimeField(null=True, blank=True)
    check_out = models.DateTimeField(null=True, blank=True)
    pass_code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="registered", db_index=True)
    host_notified = models.BooleanField(default=False)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-scheduled_start", "-id"]

    def __str__(self):
        return f"{self.visitor.full_name} - {self.scheduled_start:%Y-%m-%d %H:%M}"

    @property
    def pass_url(self) -> str:
        return f"/visitors/pass/{self.pass_code}/"
