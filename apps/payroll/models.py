"""Payroll models: salary structures, payslips, tax brackets and overtime."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel

MONEY = {"max_digits": 14, "decimal_places": 2, "default": Decimal("0.00")}


class SalaryStructure(TenantModel):
    """Salary template. Set employee for a personal structure; leave empty for the company default."""

    name = models.CharField(max_length=120)
    employee = models.ForeignKey("hr.Employee", null=True, blank=True, on_delete=models.CASCADE, related_name="salary_structures")
    basic_salary = models.DecimalField(**MONEY)
    house_allowance = models.DecimalField(**MONEY)
    transport_allowance = models.DecimalField(**MONEY)
    medical_allowance = models.DecimalField(**MONEY)
    other_allowances = models.DecimalField(**MONEY)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"), help_text="Flat tax percentage used when no tax brackets exist.")
    pension_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    other_deductions = models.DecimalField(**MONEY)
    is_active = models.BooleanField(default=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def total_allowances(self):
        return (self.house_allowance or 0) + (self.transport_allowance or 0) + (self.medical_allowance or 0) + (self.other_allowances or 0)


class TaxBracket(TenantModel):
    """Progressive monthly income tax bracket."""

    name = models.CharField(max_length=80)
    min_income = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    max_income = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, help_text="Leave empty for no upper limit.")
    rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"), help_text="Percentage rate.")

    class Meta(TenantModel.Meta):
        ordering = ["min_income"]

    def __str__(self):
        return f"{self.name} ({self.rate}%)"

    def clean(self):
        if self.max_income is not None and self.max_income <= self.min_income:
            raise ValidationError({"max_income": "Maximum income must be greater than minimum income."})


class Payslip(TenantModel):
    """Employee payslip for a pay period."""

    STATUS_CHOICES = [("draft", "Draft"), ("approved", "Approved"), ("paid", "Paid"), ("cancelled", "Cancelled")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    employee = models.ForeignKey("hr.Employee", on_delete=models.PROTECT, related_name="payslips")
    structure = models.ForeignKey(SalaryStructure, null=True, blank=True, on_delete=models.SET_NULL, related_name="payslips")
    period_start = models.DateField()
    period_end = models.DateField()
    pay_date = models.DateField(null=True, blank=True)
    basic_salary = models.DecimalField(**MONEY)
    allowances = models.DecimalField(**MONEY)
    overtime = models.DecimalField(**MONEY)
    bonus = models.DecimalField(**MONEY)
    gross_salary = models.DecimalField(**MONEY)
    tax = models.DecimalField(**MONEY)
    pension = models.DecimalField(**MONEY)
    loan_deduction = models.DecimalField(**MONEY)
    other_deductions = models.DecimalField(**MONEY)
    total_deductions = models.DecimalField(**MONEY)
    net_salary = models.DecimalField(**MONEY)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft", db_index=True)
    journal_entry = models.ForeignKey("accounting.JournalEntry", null=True, blank=True, on_delete=models.SET_NULL, related_name="payslips", editable=False)
    notes = models.TextField(blank=True)
    paid_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-period_end", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_payslip_number_per_company")]

    def __str__(self):
        return f"{self.number} {self.employee.full_name}"

    def clean(self):
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValidationError({"period_end": "Period end cannot be before period start."})


class PayslipLine(TenantModel):
    """Earning/deduction line on a payslip."""

    CATEGORY_CHOICES = [("earning", "Earning"), ("deduction", "Deduction")]

    payslip = models.ForeignKey(Payslip, on_delete=models.CASCADE, related_name="lines")
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.name} {self.amount}"


class Bonus(TenantModel):
    """Bonus awarded to an employee."""

    employee = models.ForeignKey("hr.Employee", on_delete=models.CASCADE, related_name="bonuses")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.CharField(max_length=200, blank=True)
    date = models.DateField(default=timezone.localdate)
    is_paid = models.BooleanField(default=False)

    class Meta(TenantModel.Meta):
        ordering = ["-date"]

    def __str__(self):
        return f"Bonus {self.employee.full_name} {self.amount}"


class OvertimeRecord(TenantModel):
    """Overtime hours recorded for an employee."""

    employee = models.ForeignKey("hr.Employee", on_delete=models.CASCADE, related_name="overtime_records")
    date = models.DateField(default=timezone.localdate)
    hours = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    rate_multiplier = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("1.50"))
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"), editable=False)
    approved = models.BooleanField(default=False)
    notes = models.CharField(max_length=200, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-date"]

    def __str__(self):
        return f"{self.employee.full_name} {self.hours}h on {self.date}"

    def save(self, *args, **kwargs):
        self.amount = (Decimal(self.hours or 0) * Decimal(self.hourly_rate or 0) * Decimal(self.rate_multiplier or 0)).quantize(Decimal("0.01"))
        super().save(*args, **kwargs)
