"""Activity log model. Company is nullable so platform-level events can be stored."""

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

from apps.core.managers import TenantManager


class ActivityLog(models.Model):
    """One audited action (web request, API mutation, business operation)."""

    ACTIONS = [
        ("create", "Create"),
        ("update", "Update"),
        ("delete", "Delete"),
        ("login", "Login"),
        ("logout", "Logout"),
        ("export", "Export"),
        ("post", "Post"),
        ("other", "Other"),
    ]

    company = models.ForeignKey("company.Company", null=True, blank=True, on_delete=models.SET_NULL, related_name="activity_logs", editable=False)
    branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="activity_logs", editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity_logs")
    content_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity_logs")
    object_id = models.CharField(max_length=64, blank=True, db_index=True)
    content_object = GenericForeignKey("content_type", "object_id")
    action = models.CharField(max_length=20, choices=ACTIONS, default="other")
    method = models.CharField(max_length=10, blank=True)
    path = models.CharField(max_length=300, blank=True)
    object_repr = models.CharField(max_length=200, blank=True)
    old_values = models.JSONField(default=dict, blank=True)
    new_values = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)
    document_ref = models.CharField(max_length=120, blank=True, db_index=True)
    idempotency_key = models.CharField(max_length=120, blank=True, db_index=True)
    transaction_id = models.UUIDField(null=True, blank=True, db_index=True)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = TenantManager()
    all_objects = models.Manager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.action} {self.object_repr or self.path} by {self.user or 'system'}"

    ACTION_LABELS = {
        "create": "created",
        "update": "updated",
        "delete": "deleted",
        "login": "signed in",
        "logout": "signed out",
        "export": "exported",
        "post": "posted",
        "other": "made a change",
    }
    ACTION_ICONS = {
        "create": "bi-plus-lg",
        "update": "bi-pencil",
        "delete": "bi-trash",
        "login": "bi-box-arrow-in-right",
        "logout": "bi-box-arrow-right",
        "export": "bi-download",
        "post": "bi-check2-circle",
        "other": "bi-clock-history",
    }

    @property
    def action_type(self):
        return self.action

    @property
    def action_label(self):
        """Readable past-tense verb for activity feeds (for example 'created')."""
        return self.ACTION_LABELS.get(self.action, self.action or "made a change")

    @property
    def action_icon(self):
        """Bootstrap icon name for the action."""
        return self.ACTION_ICONS.get(self.action, "bi-clock-history")
