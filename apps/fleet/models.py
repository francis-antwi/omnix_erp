"""Fleet models: vehicles, drivers, fuel logs, maintenance and trips."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel


class Vehicle(TenantModel):
    """Company vehicle."""

    STATUS_CHOICES = [("active", "Active"), ("maintenance", "In maintenance"), ("out_of_service", "Out of service")]

    name = models.CharField(max_length=120)
    plate_number = models.CharField(max_length=30)
    make = models.CharField(max_length=60, blank=True)
    model_name = models.CharField(max_length=60, blank=True, verbose_name="Model")
    year = models.PositiveIntegerField(null=True, blank=True)
    vehicle_type = models.CharField(max_length=60, blank=True, help_text="Car, van, truck, motorcycle, ...")
    ownership = models.CharField(max_length=20, choices=[("owned", "Owned"), ("leased", "Leased")], default="owned")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    purchase_date = models.DateField(null=True, blank=True)
    purchase_cost = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    odometer = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    insurance_expiry = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["company", "plate_number"], name="uniq_vehicle_plate_per_company")]

    def __str__(self):
        return f"{self.name} ({self.plate_number})"


class Driver(TenantModel):
    """Fleet driver."""

    name = models.CharField(max_length=150)
    license_number = models.CharField(max_length=60)
    license_expiry = models.DateField(null=True, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    employee = models.ForeignKey("hr.Employee", null=True, blank=True, on_delete=models.SET_NULL, related_name="driver_profiles")
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.license_number})"


class FuelLog(TenantModel):
    """Refuelling record."""

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="fuel_logs")
    driver = models.ForeignKey(Driver, null=True, blank=True, on_delete=models.SET_NULL, related_name="fuel_logs")
    date = models.DateField(default=timezone.localdate)
    liters = models.DecimalField(max_digits=8, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=10, decimal_places=3, default=Decimal("0.000"))
    total_cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"), editable=False)
    odometer = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    station = models.CharField(max_length=120, blank=True)
    receipt = models.FileField(upload_to="fuel_receipts/", blank=True, null=True)

    class Meta(TenantModel.Meta):
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.vehicle.plate_number} {self.liters}L on {self.date}"

    def save(self, *args, **kwargs):
        raw_total = Decimal(self.liters or 0) * Decimal(self.unit_cost or 0)
        self.total_cost = raw_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        super().save(*args, **kwargs)


class VehicleMaintenance(TenantModel):
    """Vehicle service or repair job."""

    STATUS_CHOICES = [("scheduled", "Scheduled"), ("in_progress", "In progress"), ("completed", "Completed"), ("cancelled", "Cancelled")]

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="maintenance_records")
    maintenance_type = models.CharField(max_length=80, default="Service")
    date = models.DateField(default=timezone.localdate)
    cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    description = models.TextField(blank=True)
    vendor = models.CharField(max_length=150, blank=True)
    next_due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="scheduled")

    class Meta(TenantModel.Meta):
        ordering = ["-date"]

    def __str__(self):
        return f"{self.vehicle.plate_number} {self.maintenance_type} {self.date}"


class Trip(TenantModel):
    """Vehicle trip record."""

    STATUS_CHOICES = [("planned", "Planned"), ("in_progress", "In progress"), ("completed", "Completed"), ("cancelled", "Cancelled")]

    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="trips")
    driver = models.ForeignKey(Driver, on_delete=models.PROTECT, related_name="trips")
    origin = models.CharField(max_length=150)
    destination = models.CharField(max_length=150)
    purpose = models.CharField(max_length=200, blank=True)
    start_time = models.DateTimeField(null=True, blank=True)
    end_time = models.DateTimeField(null=True, blank=True)
    start_odometer = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    end_odometer = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    distance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"), editable=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="planned")

    class Meta(TenantModel.Meta):
        ordering = ["-start_time", "-id"]

    def __str__(self):
        return f"{self.vehicle.plate_number}: {self.origin} -> {self.destination}"
