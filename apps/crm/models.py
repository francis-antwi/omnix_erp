"""CRM models: campaigns, leads, contacts, opportunities, follow-ups, tasks and email tracking."""

import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel


class Campaign(TenantModel):
    """Marketing campaign."""

    STATUS_CHOICES = [("planned", "Planned"), ("active", "Active"), ("completed", "Completed"), ("cancelled", "Cancelled")]

    name = models.CharField(max_length=150)
    channel = models.CharField(max_length=80, blank=True, help_text="Email, social, event, ...")
    budget = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="planned")
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-start_date"]

    def __str__(self):
        return self.name


class Lead(TenantModel):
    """Potential customer before qualification."""

    STATUS_CHOICES = [
        ("new", "New"), ("contacted", "Contacted"), ("qualified", "Qualified"),
        ("proposal", "Proposal"), ("won", "Won"), ("lost", "Lost"),
    ]

    name = models.CharField(max_length=150)
    company_name = models.CharField(max_length=180, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    source = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="new", db_index=True)
    campaign = models.ForeignKey(Campaign, null=True, blank=True, on_delete=models.SET_NULL, related_name="leads")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_leads")
    estimated_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    customer = models.ForeignKey("customers.Customer", null=True, blank=True, on_delete=models.SET_NULL, related_name="origin_leads", editable=False)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} {f'({self.company_name})' if self.company_name else ''}".strip()


class Contact(TenantModel):
    """Person linked to a customer or lead."""

    customer = models.ForeignKey("customers.Customer", null=True, blank=True, on_delete=models.CASCADE, related_name="contacts")
    lead = models.ForeignKey(Lead, null=True, blank=True, on_delete=models.SET_NULL, related_name="contacts")
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    position = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return f"{self.first_name} {self.last_name}".strip()


class Opportunity(TenantModel):
    """Sales opportunity in the pipeline."""

    STAGE_CHOICES = [
        ("qualification", "Qualification"), ("proposal", "Proposal"), ("negotiation", "Negotiation"),
        ("closed_won", "Closed won"), ("closed_lost", "Closed lost"),
    ]

    name = models.CharField(max_length=180)
    customer = models.ForeignKey("customers.Customer", null=True, blank=True, on_delete=models.SET_NULL, related_name="opportunities")
    lead = models.ForeignKey(Lead, null=True, blank=True, on_delete=models.SET_NULL, related_name="opportunities")
    campaign = models.ForeignKey(Campaign, null=True, blank=True, on_delete=models.SET_NULL, related_name="opportunities")
    stage = models.CharField(max_length=20, choices=STAGE_CHOICES, default="qualification", db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    probability = models.PositiveSmallIntegerField(default=20, help_text="Win probability in percent (0-100).")
    expected_close_date = models.DateField(null=True, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_opportunities")
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    @property
    def weighted_amount(self):
        return (self.amount or 0) * Decimal(self.probability or 0) / Decimal("100")


class FollowUp(TenantModel):
    """Scheduled follow-up with a lead, opportunity or customer."""

    CHANNEL_CHOICES = [("call", "Call"), ("email", "Email"), ("meeting", "Meeting"), ("other", "Other")]

    lead = models.ForeignKey(Lead, null=True, blank=True, on_delete=models.CASCADE, related_name="follow_ups")
    opportunity = models.ForeignKey(Opportunity, null=True, blank=True, on_delete=models.CASCADE, related_name="follow_ups")
    customer = models.ForeignKey("customers.Customer", null=True, blank=True, on_delete=models.CASCADE, related_name="follow_ups")
    due_date = models.DateField(default=timezone.localdate)
    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES, default="call")
    subject = models.CharField(max_length=180)
    notes = models.TextField(blank=True)
    completed = models.BooleanField(default=False)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_follow_ups")

    class Meta(TenantModel.Meta):
        ordering = ["due_date"]

    def __str__(self):
        return f"{self.subject} ({self.due_date})"


class CrmTask(TenantModel):
    """CRM to-do task."""

    STATUS_CHOICES = [("open", "Open"), ("in_progress", "In progress"), ("done", "Done"), ("cancelled", "Cancelled")]
    PRIORITY_CHOICES = [("low", "Low"), ("medium", "Medium"), ("high", "High")]

    title = models.CharField(max_length=180)
    lead = models.ForeignKey(Lead, null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    opportunity = models.ForeignKey(Opportunity, null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    due_date = models.DateField(null=True, blank=True)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default="medium")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="open")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_tasks")
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["due_date"]

    def __str__(self):
        return self.title


class CrmNote(TenantModel):
    """Note attached to a lead, opportunity or customer."""

    lead = models.ForeignKey(Lead, null=True, blank=True, on_delete=models.CASCADE, related_name="notes_set")
    opportunity = models.ForeignKey(Opportunity, null=True, blank=True, on_delete=models.CASCADE, related_name="notes_set")
    customer = models.ForeignKey("customers.Customer", null=True, blank=True, on_delete=models.CASCADE, related_name="crm_notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_notes")
    note = models.TextField()

    class Meta(TenantModel.Meta):
        ordering = ["-created_at"]

    def __str__(self):
        return self.note[:60]


class EmailTracking(TenantModel):
    """Tracked outbound email with an open-tracking token."""

    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    recipient_email = models.EmailField()
    subject = models.CharField(max_length=200)
    lead = models.ForeignKey(Lead, null=True, blank=True, on_delete=models.SET_NULL, related_name="tracked_emails")
    opportunity = models.ForeignKey(Opportunity, null=True, blank=True, on_delete=models.SET_NULL, related_name="tracked_emails")
    sent_at = models.DateTimeField(default=timezone.now)
    opened_at = models.DateTimeField(null=True, blank=True)
    opens_count = models.PositiveIntegerField(default=0)
    body = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-sent_at"]

    def __str__(self):
        return f"{self.subject} -> {self.recipient_email}"
