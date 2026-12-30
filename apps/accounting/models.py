"""Accounting models: chart of accounts, double-entry journals and budgets."""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import TenantModel
from apps.core.utils import next_number


class Account(TenantModel):
    """General ledger account."""

    TYPE_CHOICES = [
        ("asset", "Asset"),
        ("liability", "Liability"),
        ("equity", "Equity"),
        ("income", "Income"),
        ("expense", "Expense"),
    ]

    code = models.CharField(max_length=20)
    name = models.CharField(max_length=150)
    account_type = models.CharField(max_length=15, choices=TYPE_CHOICES)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="children")
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta(TenantModel.Meta):
        ordering = ["code"]
        constraints = [models.UniqueConstraint(fields=["company", "code"], name="uniq_account_code_per_company")]

    def __str__(self):
        return f"{self.code} - {self.name}"

    @property
    def normal_balance(self) -> str:
        """Assets and expenses are debit-normal; other types are credit-normal."""
        return "debit" if self.account_type in {"asset", "expense"} else "credit"


class JournalEntry(TenantModel):
    """Double-entry journal entry header."""

    STATUS_CHOICES = [("draft", "Draft"), ("posted", "Posted"), ("void", "Void")]
    SOURCE_CHOICES = [
        ("manual", "Manual"),
        ("sales", "Sales"),
        ("pos", "POS"),
        ("procurement", "Procurement"),
        ("payroll", "Payroll"),
        ("finance", "Finance"),
        ("assets", "Fixed assets"),
    ]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    date = models.DateField()
    description = models.CharField(max_length=255)
    reference = models.CharField(max_length=80, blank=True)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default="manual")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="draft", db_index=True)
    posted_at = models.DateTimeField(null=True, blank=True, editable=False)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_journal_number_per_company")]
        verbose_name_plural = "journal entries"

    def __str__(self):
        return f"{self.number} {self.description}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(JournalEntry, "number", "JE-", self.company)
        super().save(*args, **kwargs)

    @property
    def is_balanced(self) -> bool:
        """Return True when total debits equal total credits."""
        totals = self.lines.aggregate(debit=models.Sum("debit"), credit=models.Sum("credit"))
        return (totals["debit"] or 0) == (totals["credit"] or 0)

    @property
    def total_debit(self):
        return sum((line.debit for line in self.lines.all()), Decimal("0.00"))


class JournalLine(TenantModel):
    """Debit or credit line of a journal entry."""

    journal = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="journal_lines")
    description = models.CharField(max_length=200, blank=True)
    debit = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(Decimal("0"))])
    credit = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(Decimal("0"))])

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.account.code} Dr {self.debit} Cr {self.credit}"

    def clean(self):
        if self.debit and self.credit:
            raise ValidationError("A line cannot have both a debit and a credit amount.")
        if not self.debit and not self.credit:
            raise ValidationError("A line must have a debit or a credit amount.")


class Budget(TenantModel):
    """Budget for an expense account over a period."""

    name = models.CharField(max_length=120)
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="budgets")
    fiscal_year = models.ForeignKey("company.FiscalYear", null=True, blank=True, on_delete=models.SET_NULL, related_name="budgets")
    start_date = models.DateField()
    end_date = models.DateField()
    amount = models.DecimalField(max_digits=16, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.name} ({self.account.code})"

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be before start date."})
