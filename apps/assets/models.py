"""Fixed asset models: categories, assets, assignments, maintenance and history."""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel
from apps.core.utils import next_number
from apps.core.validators import validate_file_size, validate_image_extension


class AssetCategory(TenantModel):
    """Asset class with depreciation parameters."""

    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    depreciation_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("20.00"), help_text="Annual straight-line depreciation percentage.")
    useful_life_years = models.PositiveIntegerField(default=5)

    class Meta(TenantModel.Meta):
        ordering = ["name"]
        verbose_name_plural = "asset categories"

    def __str__(self):
        return self.name


class Asset(TenantModel):
    """Company fixed asset."""

    STATUS_CHOICES = [("available", "Available"), ("in_use", "In use"), ("under_maintenance", "Under maintenance"), ("retired", "Retired"), ("disposed", "Disposed")]

    code = models.CharField(max_length=30, blank=True, db_index=True)
    name = models.CharField(max_length=180)
    category = models.ForeignKey(AssetCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name="assets")
    serial_number = models.CharField(max_length=100, blank=True)
    purchase_date = models.DateField(null=True, blank=True)
    purchase_cost = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    salvage_value = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    current_value = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    location = models.CharField(max_length=150, blank=True)
    assigned_to = models.ForeignKey("hr.Employee", null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_assets")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="available", db_index=True)
    warranty_expiry = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    image = models.ImageField(upload_to="assets/", blank=True, null=True, validators=[validate_file_size, validate_image_extension])

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return f"{self.code} {self.name}".strip()

    def save(self, *args, **kwargs):
        if not self.code and self.company_id:
            self.code = next_number(Asset, "code", "AST-", self.company, padding=4)
        if self._state.adding and not self.current_value:
            self.current_value = self.purchase_cost
        super().save(*args, **kwargs)

    def clean(self):
        if self.salvage_value and self.purchase_cost and self.salvage_value > self.purchase_cost:
            raise ValidationError({"salvage_value": "Salvage value cannot exceed purchase cost."})

    @property
    def warranty_active(self) -> bool:
        return bool(self.warranty_expiry and self.warranty_expiry >= timezone.localdate())


class AssetAssignment(TenantModel):
    """Asset checked out to an employee."""

    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="assignments")
    employee = models.ForeignKey("hr.Employee", on_delete=models.PROTECT, related_name="asset_assignments")
    assigned_date = models.DateField(default=timezone.localdate)
    returned_date = models.DateField(null=True, blank=True)
    condition_on_return = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-assigned_date"]

    def __str__(self):
        return f"{self.asset.code} -> {self.employee.full_name}"

    @property
    def is_open(self) -> bool:
        return self.returned_date is None


class AssetMaintenance(TenantModel):
    """Maintenance or repair job for an asset."""

    STATUS_CHOICES = [("scheduled", "Scheduled"), ("in_progress", "In progress"), ("completed", "Completed"), ("cancelled", "Cancelled")]

    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="maintenance_records")
    maintenance_date = models.DateField(default=timezone.localdate)
    description = models.TextField()
    cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    vendor = models.CharField(max_length=150, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="scheduled")
    next_due_date = models.DateField(null=True, blank=True)
    journal_entry = models.ForeignKey("accounting.JournalEntry", null=True, blank=True, on_delete=models.SET_NULL, related_name="asset_maintenance", editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-maintenance_date"]

    def __str__(self):
        return f"{self.asset.code} maintenance {self.maintenance_date}"


class AssetHistory(TenantModel):
    """Audit trail of asset lifecycle events."""

    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="history")
    action = models.CharField(max_length=60)
    description = models.CharField(max_length=255, blank=True)
    performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    performed_at = models.DateTimeField(default=timezone.now)

    class Meta(TenantModel.Meta):
        ordering = ["-performed_at", "-id"]
        verbose_name_plural = "asset history"

    def __str__(self):
        return f"{self.asset.code}: {self.action}"
