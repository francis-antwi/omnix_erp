"""POS models: cashier sessions and POS orders."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel
from apps.core.utils import next_number


class PosSession(TenantModel):
    """Cashier shift: opens with a cash float and closes with counted cash."""

    STATUS_CHOICES = [("open", "Open"), ("closed", "Closed")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    cashier = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="pos_sessions")
    warehouse = models.ForeignKey("warehouse.Warehouse", on_delete=models.PROTECT, related_name="pos_sessions")
    opening_float = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    expected_cash = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"), editable=False)
    closing_cash = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="open", db_index=True)
    opened_at = models.DateTimeField(default=timezone.now)
    closed_at = models.DateTimeField(null=True, blank=True, editable=False)
    notes = models.CharField(max_length=250, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-opened_at"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_pos_session_number_per_company")]

    def __str__(self):
        return f"{self.number} ({self.status})"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(PosSession, "number", "POS-", self.company)
        super().save(*args, **kwargs)


class PosOrder(TenantModel):
    """Completed POS sale linked to the generated sales invoice."""

    PAYMENT_CHOICES = [("cash", "Cash"), ("card", "Card"), ("mobile", "Mobile money")]
    STATUS_CHOICES = [("completed", "Completed"), ("void", "Void")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    session = models.ForeignKey(PosSession, on_delete=models.PROTECT, related_name="orders")
    customer = models.ForeignKey("customers.Customer", null=True, blank=True, on_delete=models.SET_NULL, related_name="pos_orders")
    invoice = models.ForeignKey("sales.SalesInvoice", null=True, blank=True, on_delete=models.SET_NULL, related_name="pos_orders", editable=False)
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    payment_method = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default="cash")
    amount_tendered = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    change_amount = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="completed")

    class Meta(TenantModel.Meta):
        ordering = ["-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_pos_order_number_per_company")]

    def __str__(self):
        return f"{self.number} {self.total}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(PosOrder, "number", "POSO-", self.company)
        super().save(*args, **kwargs)


class PosOrderItem(TenantModel):
    """Line item of a POS order."""

    order = models.ForeignKey(PosOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("inventory.Product", on_delete=models.PROTECT, related_name="pos_items")
    quantity = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("1.00"))
    unit_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    line_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.product.name} x {self.quantity}"
