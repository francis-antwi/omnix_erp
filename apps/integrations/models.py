"""Integration models: providers, webhook endpoints and sync logs."""

from django.db import models

from apps.core.fields import EncryptedTextField
from apps.core.models import TenantModel


class Integration(TenantModel):
    """Configured third-party integration. Credentials are encrypted at rest."""

    CATEGORY_CHOICES = [
        ("cloud_storage", "Cloud storage"), ("communication", "Communication"), ("ai", "AI"),
        ("payments", "Payments"), ("accounting", "Accounting"), ("other", "Other"),
    ]
    STATUS_CHOICES = [("active", "Active"), ("inactive", "Inactive"), ("error", "Error")]

    name = models.CharField(max_length=120)
    provider = models.CharField(max_length=80, help_text="cloudinary, sms, whatsapp, email, openai, ...")
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default="other")
    credentials = EncryptedTextField(blank=True, default="", help_text="JSON credentials; encrypted at rest.")
    is_active = models.BooleanField(default=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="inactive")
    last_sync_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.provider})"


class WebhookEndpoint(TenantModel):
    """Outbound webhook destination that receives signed event payloads."""

    name = models.CharField(max_length=120)
    url = models.URLField()
    secret = EncryptedTextField(blank=True, default="")
    events = models.CharField(max_length=300, blank=True, help_text="Comma separated event names; empty receives all events.")
    is_active = models.BooleanField(default=True)
    last_triggered_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} -> {self.url}"

    def event_list(self) -> list[str]:
        """Return subscribed event names."""
        return [event.strip() for event in (self.events or "").split(",") if event.strip()]

    def accepts(self, event: str) -> bool:
        """Return True when this endpoint subscribes to the event."""
        events = self.event_list()
        return not events or event in events or "*" in events


class IntegrationLog(TenantModel):
    """Log row for an integration action or webhook delivery."""

    integration = models.ForeignKey(Integration, null=True, blank=True, on_delete=models.SET_NULL, related_name="logs")
    webhook = models.ForeignKey(WebhookEndpoint, null=True, blank=True, on_delete=models.SET_NULL, related_name="logs")
    action = models.CharField(max_length=120)
    status = models.CharField(max_length=20, choices=[("success", "Success"), ("failed", "Failed")], default="success")
    message = models.CharField(max_length=300, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.action} ({self.status})"
