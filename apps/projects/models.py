"""Project management models: projects, milestones, tasks, time entries and expenses."""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel
from apps.core.utils import next_number


class Project(TenantModel):
    """Project with timeline, budget and progress."""

    STATUS_CHOICES = [("planning", "Planning"), ("active", "Active"), ("on_hold", "On hold"), ("completed", "Completed"), ("cancelled", "Cancelled")]

    name = models.CharField(max_length=180)
    code = models.CharField(max_length=30, blank=True, db_index=True)
    customer = models.ForeignKey("customers.Customer", null=True, blank=True, on_delete=models.SET_NULL, related_name="projects")
    description = models.TextField(blank=True)
    manager_name = models.CharField(max_length=150, blank=True)
    start_date = models.DateField(default=timezone.localdate)
    end_date = models.DateField(null=True, blank=True)
    budget = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="planning", db_index=True)
    progress = models.PositiveSmallIntegerField(default=0, help_text="Percent complete (0-100).")

    class Meta(TenantModel.Meta):
        ordering = ["-start_date", "-id"]

    def __str__(self):
        return f"{self.code} {self.name}".strip()

    def save(self, *args, **kwargs):
        if not self.code and self.company_id:
            self.code = next_number(Project, "code", "PRJ-", self.company, padding=4)
        super().save(*args, **kwargs)

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be before start date."})


class Milestone(TenantModel):
    """Project milestone."""

    STATUS_CHOICES = [("pending", "Pending"), ("reached", "Reached"), ("missed", "Missed")]

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="milestones")
    name = models.CharField(max_length=180)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    description = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["due_date"]

    def __str__(self):
        return f"{self.name} ({self.project.code})"


class ProjectTask(TenantModel):
    """Task on a project board."""

    STATUS_CHOICES = [("todo", "To do"), ("in_progress", "In progress"), ("review", "Review"), ("done", "Done")]
    PRIORITY_CHOICES = [("low", "Low"), ("medium", "Medium"), ("high", "High"), ("urgent", "Urgent")]

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tasks")
    milestone = models.ForeignKey(Milestone, null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="project_tasks")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="todo", db_index=True)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default="medium")
    start_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    estimated_hours = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    progress = models.PositiveSmallIntegerField(default=0)

    class Meta(TenantModel.Meta):
        ordering = ["due_date", "id"]

    def __str__(self):
        return self.title


class TimeEntry(TenantModel):
    """Hours logged on a project or task."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="time_entries")
    task = models.ForeignKey(ProjectTask, null=True, blank=True, on_delete=models.SET_NULL, related_name="time_entries")
    employee = models.ForeignKey("hr.Employee", null=True, blank=True, on_delete=models.SET_NULL, related_name="time_entries")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="time_entries")
    date = models.DateField(default=timezone.localdate)
    hours = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.00"))
    description = models.CharField(max_length=250, blank=True)
    billable = models.BooleanField(default=True)

    class Meta(TenantModel.Meta):
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.hours}h on {self.project.code} ({self.date})"

    def clean(self):
        if self.hours is not None and self.hours <= 0:
            raise ValidationError({"hours": "Hours must be greater than zero."})


class ProjectExpense(TenantModel):
    """Expense charged to a project."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="expenses")
    title = models.CharField(max_length=180)
    category = models.CharField(max_length=60, blank=True)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    date = models.DateField(default=timezone.localdate)
    notes = models.TextField(blank=True)
    receipt = models.FileField(upload_to="project_expenses/", blank=True, null=True)

    class Meta(TenantModel.Meta):
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.title} {self.amount}"


class ProjectComment(TenantModel):
    """Collaboration comment on a project."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="project_comments")
    body = models.TextField()

    class Meta(TenantModel.Meta):
        ordering = ["created_at"]

    def __str__(self):
        return f"Comment by {self.author or 'unknown'} on {self.project.code}"
