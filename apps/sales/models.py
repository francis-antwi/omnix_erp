"""Sales models: quotations, orders, invoices, credit notes and payments."""

from decimal import Decimal

from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel
from apps.core.utils import next_number


class Quotation(TenantModel):
    """Price quotation sent to a customer."""

    STATUS_CHOICES = [("draft", "Draft"), ("sent", "Sent"), ("accepted", "Accepted"), ("rejected", "Rejected"), ("expired", "Expired")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="quotations")
    date = models.DateField(default=timezone.localdate)
    valid_until = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    notes = models.TextField(blank=True)
    terms = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_quotation_number_per_company")]

    def __str__(self):
        return f"{self.number} - {self.customer}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(Quotation, "number", "QUO-", self.company)
        super().save(*args, **kwargs)


class QuotationItem(TenantModel):
    """Line item of a quotation."""

    quotation = models.ForeignKey(Quotation, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("inventory.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="quotation_items")
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("1.00"))
    unit_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    line_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.description} x {self.quantity}"


class SalesOrder(TenantModel):
    """Confirmed customer order."""

    STATUS_CHOICES = [("draft", "Draft"), ("confirmed", "Confirmed"), ("delivered", "Delivered"), ("invoiced", "Invoiced"), ("cancelled", "Cancelled")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="sales_orders")
    quotation = models.ForeignKey(Quotation, null=True, blank=True, on_delete=models.SET_NULL, related_name="sales_orders")
    order_date = models.DateField(default=timezone.localdate)
    delivery_date = models.DateField(null=True, blank=True)
    warehouse = models.ForeignKey("warehouse.Warehouse", null=True, blank=True, on_delete=models.SET_NULL, related_name="sales_orders")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-order_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_sales_order_number_per_company")]

    def __str__(self):
        return f"{self.number} - {self.customer}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(SalesOrder, "number", "SO-", self.company)
        super().save(*args, **kwargs)


class SalesOrderItem(TenantModel):
    """Line item of a sales order."""

    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("inventory.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="sales_order_items")
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("1.00"))
    unit_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    line_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.description} x {self.quantity}"


class SalesInvoice(TenantModel):
    """Customer invoice. Posting creates the revenue journal and issues stock."""

    STATUS_CHOICES = [
        ("draft", "Draft"), ("posted", "Posted"), ("partial", "Partially paid"), ("paid", "Paid"),
        ("overdue", "Overdue"), ("cancelled", "Cancelled"),
    ]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    customer = models.ForeignKey("customers.Customer", null=True, blank=True, on_delete=models.PROTECT, related_name="invoices")
    sales_order = models.ForeignKey(SalesOrder, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    invoice_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField(null=True, blank=True)
    warehouse = models.ForeignKey("warehouse.Warehouse", null=True, blank=True, on_delete=models.SET_NULL, related_name="sales_invoices")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft", db_index=True)
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    discount_amount = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    amount_paid = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    notes = models.TextField(blank=True)
    journal_entry = models.ForeignKey("accounting.JournalEntry", null=True, blank=True, on_delete=models.SET_NULL, related_name="sales_invoices", editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-invoice_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_sales_invoice_number_per_company")]

    def __str__(self):
        return f"{self.number or 'Draft'} - {self.customer or 'Walk-in customer'}"

    def save(self, *args, **kwargs):
        self.number = (self.number or "").strip()
        if not self.number and self.company_id:
            self.number = next_number(SalesInvoice, "number", "INV-", self.company)
        super().save(*args, **kwargs)

    @property
    def customer_name(self):
        return self.customer.name if self.customer else "Walk-in customer"

    @property
    def balance_due(self):
        return (self.total or Decimal("0.00")) - (self.amount_paid or Decimal("0.00"))


class SalesInvoiceItem(TenantModel):
    """Line item of a sales invoice."""

    invoice = models.ForeignKey(SalesInvoice, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("inventory.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="sales_invoice_items")
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("1.00"))
    unit_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    line_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.description} x {self.quantity}"


class CreditNote(TenantModel):
    """Credit note reversing part or all of an invoice, optionally restocking goods."""

    STATUS_CHOICES = [("draft", "Draft"), ("posted", "Posted")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    invoice = models.ForeignKey(SalesInvoice, on_delete=models.PROTECT, related_name="credit_notes")
    date = models.DateField(default=timezone.localdate)
    reason = models.CharField(max_length=255, blank=True)
    restock = models.BooleanField(default=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    journal_entry = models.ForeignKey("accounting.JournalEntry", null=True, blank=True, on_delete=models.SET_NULL, related_name="credit_notes", editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_credit_note_number_per_company")]

    def __str__(self):
        return f"{self.number} for {self.invoice.number}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(CreditNote, "number", "CN-", self.company)
        super().save(*args, **kwargs)


class CreditNoteItem(TenantModel):
    """Line item of a credit note."""

    credit_note = models.ForeignKey(CreditNote, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("inventory.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="credit_note_items")
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("1.00"))
    unit_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    line_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.description} x {self.quantity}"


class CustomerPayment(TenantModel):
    """Payment received from a customer, optionally applied to an invoice."""

    METHOD_CHOICES = [("cash", "Cash"), ("bank", "Bank transfer"), ("card", "Card"), ("mobile", "Mobile money"), ("cheque", "Cheque"), ("other", "Other")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    customer = models.ForeignKey("customers.Customer", null=True, blank=True, on_delete=models.PROTECT, related_name="payments")
    invoice = models.ForeignKey(SalesInvoice, null=True, blank=True, on_delete=models.SET_NULL, related_name="payments")
    payment_date = models.DateField(default=timezone.localdate)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default="bank")
    reference = models.CharField(max_length=80, blank=True)
    notes = models.TextField(blank=True)
    journal_entry = models.ForeignKey("accounting.JournalEntry", null=True, blank=True, on_delete=models.SET_NULL, related_name="customer_payments", editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-payment_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_customer_payment_number_per_company")]

    def __str__(self):
        return f"{self.number} {self.amount}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(CustomerPayment, "number", "PAY-", self.company)
        super().save(*args, **kwargs)
