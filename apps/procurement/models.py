"""Procurement models: RFQs, purchase orders, GRNs, vendor payments and supplier ratings."""

from decimal import Decimal

from django.db import models
from django.db.models import Sum
from django.utils import timezone

from apps.core.models import TenantModel
from apps.core.utils import next_number


class RFQ(TenantModel):
    """Request for quotation sent to one or more suppliers."""

    STATUS_CHOICES = [("draft", "Draft"), ("sent", "Sent"), ("closed", "Closed")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    title = models.CharField(max_length=180)
    supplier = models.ForeignKey("suppliers.Supplier", null=True, blank=True, on_delete=models.SET_NULL, related_name="rfqs")
    description = models.TextField(blank=True)
    issue_date = models.DateField(default=timezone.localdate)
    deadline = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")

    class Meta(TenantModel.Meta):
        ordering = ["-issue_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_rfq_number_per_company")]

    def __str__(self):
        return f"{self.number} {self.title}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(RFQ, "number", "RFQ-", self.company)
        super().save(*args, **kwargs)


class RFQItem(TenantModel):
    """Requested item on an RFQ."""

    rfq = models.ForeignKey(RFQ, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("inventory.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="rfq_items")
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("1.00"))
    target_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.description} x {self.quantity}"


class PurchaseOrder(TenantModel):
    """Purchase order to a supplier."""

    STATUS_CHOICES = [("draft", "Draft"), ("approved", "Approved"), ("partial", "Partially received"), ("received", "Received"), ("cancelled", "Cancelled")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    supplier = models.ForeignKey("suppliers.Supplier", on_delete=models.PROTECT, related_name="purchase_orders")
    warehouse = models.ForeignKey("warehouse.Warehouse", on_delete=models.PROTECT, related_name="purchase_orders")
    order_date = models.DateField(default=timezone.localdate)
    expected_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft", db_index=True)
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-order_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_purchase_order_number_per_company")]

    def __str__(self):
        return f"{self.number} - {self.supplier}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(PurchaseOrder, "number", "PO-", self.company)
        super().save(*args, **kwargs)

    @property
    def paid_amount(self):
        return self.vendor_payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    @property
    def balance_due(self):
        return (self.total or Decimal("0.00")) - self.paid_amount


class PurchaseOrderItem(TenantModel):
    """Line item of a purchase order."""

    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("inventory.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="purchase_order_items")
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("1.00"))
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    received_quantity = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    line_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.description} x {self.quantity}"

    @property
    def pending_quantity(self):
        return max(Decimal("0.00"), (self.quantity or Decimal("0.00")) - (self.received_quantity or Decimal("0.00")))


class GoodsReceivedNote(TenantModel):
    """Record of stock received against a purchase order."""

    number = models.CharField(max_length=30, blank=True, db_index=True)
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="grns")
    warehouse = models.ForeignKey("warehouse.Warehouse", on_delete=models.PROTECT, related_name="grns")
    received_date = models.DateField(default=timezone.localdate)
    received_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="grns", editable=False)
    notes = models.TextField(blank=True)
    journal_entry = models.ForeignKey("accounting.JournalEntry", null=True, blank=True, on_delete=models.SET_NULL, related_name="grns", editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-received_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_grn_number_per_company")]

    def __str__(self):
        return self.number

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(GoodsReceivedNote, "number", "GRN-", self.company)
        super().save(*args, **kwargs)


class GRNItem(TenantModel):
    """Received line on a GRN."""

    grn = models.ForeignKey(GoodsReceivedNote, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("inventory.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="grn_items")
    description = models.CharField(max_length=200, default="")
    quantity = models.DecimalField(max_digits=14, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.description} x {self.quantity}"


class VendorPayment(TenantModel):
    """Payment made to a supplier."""

    METHOD_CHOICES = [("cash", "Cash"), ("bank", "Bank transfer"), ("cheque", "Cheque"), ("card", "Card"), ("other", "Other")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    supplier = models.ForeignKey("suppliers.Supplier", on_delete=models.PROTECT, related_name="payments")
    purchase_order = models.ForeignKey(PurchaseOrder, null=True, blank=True, on_delete=models.SET_NULL, related_name="vendor_payments")
    payment_date = models.DateField(default=timezone.localdate)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default="bank")
    reference = models.CharField(max_length=80, blank=True)
    notes = models.TextField(blank=True)
    journal_entry = models.ForeignKey("accounting.JournalEntry", null=True, blank=True, on_delete=models.SET_NULL, related_name="vendor_payments", editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-payment_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_vendor_payment_number_per_company")]

    def __str__(self):
        return f"{self.number} {self.amount}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(VendorPayment, "number", "VPAY-", self.company)
        super().save(*args, **kwargs)


class SupplierRating(TenantModel):
    """Supplier performance rating, usually attached to a purchase order."""

    supplier = models.ForeignKey("suppliers.Supplier", on_delete=models.CASCADE, related_name="ratings")
    purchase_order = models.ForeignKey(PurchaseOrder, null=True, blank=True, on_delete=models.SET_NULL, related_name="ratings")
    quality = models.PositiveSmallIntegerField(default=3, help_text="1-5")
    delivery = models.PositiveSmallIntegerField(default=3, help_text="1-5")
    price = models.PositiveSmallIntegerField(default=3, help_text="1-5")
    comments = models.TextField(blank=True)
    rated_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="supplier_ratings")

    class Meta(TenantModel.Meta):
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.supplier} rating {self.score}"

    @property
    def score(self) -> Decimal:
        """Average of quality, delivery and price (1-5 scale)."""
        return (Decimal(self.quality) + Decimal(self.delivery) + Decimal(self.price)) / Decimal("3")
