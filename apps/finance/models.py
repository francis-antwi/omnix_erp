"""Finance models: bank accounts, reconciliations and expense claims."""

from decimal import Decimal

from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel
from apps.core.utils import next_number


class BankAccount(TenantModel):
    """Company bank or cash account linked to a general ledger account."""

    name = models.CharField(max_length=120)
    account_number = models.CharField(max_length=60, blank=True)
    bank_name = models.CharField(max_length=120, blank=True)
    branch_name = models.CharField(max_length=120, blank=True)
    currency = models.CharField(max_length=3, default="USD")
    opening_balance = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    gl_account = models.ForeignKey("accounting.Account", null=True, blank=True, on_delete=models.SET_NULL, related_name="bank_accounts", help_text="General ledger account; defaults to 1010 Bank.")
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return self.name


class BankReconciliation(TenantModel):
    """Statement balance compared with the ledger book balance of a bank account."""

    STATUS_CHOICES = [("open", "Open"), ("reconciled", "Reconciled")]

    bank_account = models.ForeignKey(BankAccount, on_delete=models.CASCADE, related_name="reconciliations")
    statement_date = models.DateField(default=timezone.localdate)
    closing_balance = models.DecimalField(max_digits=16, decimal_places=2)
    book_balance = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"), editable=False)
    difference = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"), editable=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="open")
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-statement_date", "-id"]

    def __str__(self):
        return f"{self.bank_account.name} @ {self.statement_date}"


class ExpenseClaim(TenantModel):
    """Employee expense reimbursement claim."""

    CATEGORY_CHOICES = [
        ("travel", "Travel"), ("meals", "Meals"), ("supplies", "Office supplies"),
        ("utilities", "Utilities"), ("rent", "Rent"), ("other", "Other"),
    ]
    STATUS_CHOICES = [("draft", "Draft"), ("submitted", "Submitted"), ("approved", "Approved"), ("rejected", "Rejected"), ("paid", "Paid")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    employee = models.ForeignKey("hr.Employee", null=True, blank=True, on_delete=models.SET_NULL, related_name="expense_claims")
    title = models.CharField(max_length=180)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="other")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    expense_date = models.DateField(default=timezone.localdate)
    description = models.TextField(blank=True)
    receipt = models.FileField(upload_to="expense_receipts/", blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft", db_index=True)
    approved_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+", editable=False)
    approved_at = models.DateTimeField(null=True, blank=True, editable=False)
    paid_at = models.DateTimeField(null=True, blank=True, editable=False)
    journal_entry = models.ForeignKey("accounting.JournalEntry", null=True, blank=True, on_delete=models.SET_NULL, related_name="expense_claims", editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-expense_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_expense_claim_number_per_company")]

    def __str__(self):
        return f"{self.number} {self.title}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(ExpenseClaim, "number", "EXP-", self.company)
        super().save(*args, **kwargs)
