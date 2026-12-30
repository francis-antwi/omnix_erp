"""Helpdesk models: categories, SLA policies, tickets and replies."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel
from apps.core.utils import next_number
from apps.core.validators import validate_file_size


class TicketCategory(TenantModel):
    """Support ticket category."""

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    default_priority = models.CharField(
        max_length=10,
        choices=[("low", "Low"), ("medium", "Medium"), ("high", "High"), ("urgent", "Urgent")],
        default="medium",
    )

    class Meta(TenantModel.Meta):
        ordering = ["name"]
        verbose_name_plural = "ticket categories"

    def __str__(self):
        return self.name


class SlaPolicy(TenantModel):
    """Service level agreement: response and resolution targets per priority."""

    PRIORITY_CHOICES = [("low", "Low"), ("medium", "Medium"), ("high", "High"), ("urgent", "Urgent")]

    name = models.CharField(max_length=120)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default="medium")
    response_hours = models.PositiveIntegerField(default=8)
    resolution_hours = models.PositiveIntegerField(default=48)

    class Meta(TenantModel.Meta):
        ordering = ["priority", "name"]
        verbose_name_plural = "SLA policies"

    def __str__(self):
        return f"{self.name} ({self.priority})"


class Ticket(TenantModel):
    """Support ticket with SLA due date and status workflow."""

    PRIORITY_CHOICES = [("low", "Low"), ("medium", "Medium"), ("high", "High"), ("urgent", "Urgent")]
    STATUS_CHOICES = [("open", "Open"), ("in_progress", "In progress"), ("pending", "Pending"), ("resolved", "Resolved"), ("closed", "Closed")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    subject = models.CharField(max_length=200)
    description = models.TextField()
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="tickets")
    requester_name = models.CharField(max_length=150, blank=True)
    requester_email = models.EmailField(blank=True)
    category = models.ForeignKey(TicketCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name="tickets")
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default="medium")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="open", db_index=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_tickets")
    sla = models.ForeignKey(SlaPolicy, null=True, blank=True, on_delete=models.SET_NULL, related_name="tickets")
    due_at = models.DateTimeField(null=True, blank=True, help_text="Resolution deadline from the SLA.")
    resolved_at = models.DateTimeField(null=True, blank=True, editable=False)
    attachment = models.FileField(upload_to="tickets/", blank=True, null=True, validators=[validate_file_size])

    class Meta(TenantModel.Meta):
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_ticket_number_per_company")]

    def __str__(self):
        return f"{self.number} {self.subject}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(Ticket, "number", "TKT-", self.company)
        super().save(*args, **kwargs)

    @property
    def is_overdue(self) -> bool:
        """Return True when the SLA deadline passed and the ticket is not resolved/closed."""
        return bool(self.due_at and self.status not in {"resolved", "closed"} and self.due_at < timezone.now())


class TicketReply(TenantModel):
    """Public reply or internal note on a ticket."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="replies")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="ticket_replies")
    body = models.TextField()
    is_internal = models.BooleanField(default=False)
    attachment = models.FileField(upload_to="ticket_replies/", blank=True, null=True, validators=[validate_file_size])

    class Meta(TenantModel.Meta):
        ordering = ["created_at"]

    def __str__(self):
        return f"Reply on {self.ticket.number} by {self.author or 'system'}"
