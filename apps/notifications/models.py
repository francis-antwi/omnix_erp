"""Notification models: in-app notifications, channel preferences and delivery logs."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel


class Notification(TenantModel):
    """A notification addressed to one user."""

    LEVEL_CHOICES = [("info", "Info"), ("success", "Success"), ("warning", "Warning"), ("error", "Error")]

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=180)
    message = models.TextField()
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES, default="info")
    category = models.CharField(max_length=60, default="general", db_index=True)
    action_url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "is_read"])]

    def __str__(self):
        return f"{self.title} -> {self.recipient}"

    def mark_read(self):
        """Mark the notification as read."""
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=["is_read", "read_at", "updated_at"])


class NotificationPreference(models.Model):
    """Per-user channel preferences. Missing row means defaults (email + push + in-app on)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preference")
    in_app_enabled = models.BooleanField(default=True)
    email_enabled = models.BooleanField(default=True)
    sms_enabled = models.BooleanField(default=False)
    whatsapp_enabled = models.BooleanField(default=False)
    push_enabled = models.BooleanField(default=True)

    def __str__(self):
        return f"Preferences for {self.user}"

    def allows(self, channel: str) -> bool:
        """Return True when the channel is enabled for this user."""
        return bool(getattr(self, f"{channel}_enabled", False))


class NotificationLog(TenantModel):
    """Delivery record for one channel of a notification."""

    CHANNEL_CHOICES = [("in_app", "In app"), ("email", "Email"), ("sms", "SMS"), ("whatsapp", "WhatsApp"), ("push", "Push")]
    STATUS_CHOICES = [("queued", "Queued"), ("sent", "Sent"), ("failed", "Failed")]

    notification = models.ForeignKey(Notification, null=True, blank=True, on_delete=models.SET_NULL, related_name="logs")
    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES)
    recipient = models.CharField(max_length=254, help_text="Email address, phone number or user id.")
    subject = models.CharField(max_length=200, blank=True)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="queued", db_index=True)
    provider = models.CharField(max_length=60, blank=True)
    error = models.CharField(max_length=300, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "channel"])]

    def __str__(self):
        return f"{self.channel} -> {self.recipient} ({self.status})"
