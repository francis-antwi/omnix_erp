"""Scheduled report model."""

from datetime import timedelta

from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel


class ReportSchedule(TenantModel):
    """Named report that is generated and emailed on a schedule."""

    REPORT_CHOICES = [
        ("sales_summary", "Sales summary"),
        ("inventory_valuation", "Inventory valuation"),
        ("trial_balance", "Trial balance"),
        ("payroll_summary", "Payroll summary"),
        ("hr_headcount", "HR headcount"),
        ("ticket_summary", "Helpdesk ticket summary"),
    ]
    FORMAT_CHOICES = [("pdf", "PDF"), ("excel", "Excel"), ("csv", "CSV")]
    FREQUENCY_CHOICES = [("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly")]

    name = models.CharField(max_length=150)
    report_type = models.CharField(max_length=40, choices=REPORT_CHOICES)
    fmt = models.CharField(max_length=10, choices=FORMAT_CHOICES, default="pdf")
    frequency = models.CharField(max_length=10, choices=FREQUENCY_CHOICES, default="weekly")
    recipients = models.TextField(help_text="Comma separated email addresses.")
    is_active = models.BooleanField(default=True)
    last_run = models.DateTimeField(null=True, blank=True)
    next_run = models.DateTimeField(null=True, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.get_report_type_display()})"

    def save(self, *args, **kwargs):
        if self.next_run is None:
            self.next_run = timezone.now()
        super().save(*args, **kwargs)

    def recipient_list(self) -> list[str]:
        """Parse the comma separated recipient list."""
        return [email.strip() for email in (self.recipients or "").split(",") if email.strip()]

    def advance_next_run(self) -> None:
        """Compute the next run time from the frequency."""
        days = {"daily": 1, "weekly": 7, "monthly": 30}.get(self.frequency, 7)
        self.next_run = timezone.now() + timedelta(days=days)
