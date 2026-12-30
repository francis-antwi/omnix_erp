"""Customer master data."""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import TenantModel


class Customer(TenantModel):
    """A person or company that buys from the tenant."""

    TYPE_CHOICES = [("company", "Company"), ("individual", "Individual")]

    name = models.CharField(max_length=180)
    customer_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="company")
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    contact_person = models.CharField(max_length=150, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=100, blank=True)
    tax_id = models.CharField(max_length=50, blank=True)
    credit_limit = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(Decimal("0"))])
    payment_terms_days = models.PositiveIntegerField(default=30)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def outstanding_balance(self):
        """Sum of unpaid balances on posted sales invoices."""
        from django.db.models import F, Sum

        from apps.sales.models import SalesInvoice

        result = SalesInvoice.all_objects.filter(
            company=self.company, customer=self, status__in=["posted", "partial", "overdue"]
        ).aggregate(total=Sum(F("total") - F("amount_paid")))
        return result["total"] or Decimal("0.00")
