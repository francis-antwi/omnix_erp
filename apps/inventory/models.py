"""Inventory models: products, per-warehouse stock, moves and transfers."""

from decimal import Decimal

from django.db import models
from django.db.models import Sum
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError
from apps.core.managers import TenantManager
from apps.core.models import TenantModel
from apps.core.utils import next_number
from apps.core.validators import validate_file_size, validate_image_extension


class ProductCategory(TenantModel):
    """Product grouping."""

    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]
        verbose_name_plural = "product categories"

    def __str__(self):
        return self.name


class Product(TenantModel):
    """Stock item or service offered by the company."""

    TYPE_CHOICES = [("goods", "Goods"), ("service", "Service")]

    sku = models.CharField(max_length=60)
    name = models.CharField(max_length=180)
    category = models.ForeignKey(ProductCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name="products")
    description = models.TextField(blank=True)
    unit = models.CharField(max_length=20, default="pcs")
    product_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default="goods")
    barcode = models.CharField(max_length=80, blank=True, db_index=True)
    cost_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    sale_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"), help_text="Default sales tax percentage.")
    reorder_level = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    track_batches = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    image = models.ImageField(upload_to="products/", blank=True, null=True, validators=[validate_file_size, validate_image_extension])

    class Meta(TenantModel.Meta):
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["company", "sku"], name="uniq_product_sku_per_company")]
        indexes = [models.Index(fields=["company", "name"], name="idx_product_company_name")]

    def __str__(self):
        return f"{self.name} ({self.sku})"

    def save(self, *args, **kwargs):
        if not self.barcode:
            self.barcode = f"BC-{self.sku}".replace(" ", "-")[:80]
        super().save(*args, **kwargs)

    @property
    def in_stock(self):
        """Total quantity across all warehouses for the product's company."""
        annotated = self.__dict__.get("_in_stock")
        if annotated is not None:
            return annotated
        return StockItem.all_objects.filter(company_id=self.company_id, product=self).aggregate(total=Sum("quantity"))["total"] or Decimal("0")


class StockItem(TenantModel):
    """Stock level of one product in one warehouse (per batch when batches are tracked)."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="stock_items")
    warehouse = models.ForeignKey("warehouse.Warehouse", on_delete=models.CASCADE, related_name="stock_items")
    batch_number = models.CharField(max_length=60, blank=True, default="")
    expiry_date = models.DateField(null=True, blank=True)
    quantity = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0.00"))
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    class Meta(TenantModel.Meta):
        ordering = ["product__name"]
        constraints = [models.UniqueConstraint(fields=["company", "product", "warehouse", "batch_number"], name="uniq_stock_item_batch")]
        indexes = [
            models.Index(fields=["company", "warehouse"], name="idx_stockitem_company_wh"),
            models.Index(fields=["company", "expiry_date"], name="idx_stockitem_company_expiry"),
        ]

    def __str__(self):
        return f"{self.product.name} @ {self.warehouse.code}: {self.quantity}"

    @property
    def value(self):
        """Stock value for this row (oldest batch first is handled in services)."""
        return (self.quantity or 0) * (self.unit_cost or 0)

    @property
    def reserved_quantity(self):
        """Quantity promised to active reservations for this product and warehouse."""
        from apps.core.inventory_engine import reserved_stock

        return reserved_stock(self.product, self.warehouse)

    @property
    def available_quantity(self):
        """Quantity on hand minus reserved quantity."""
        return (self.quantity or Decimal("0.00")) - self.reserved_quantity


class StockMoveQuerySet(models.QuerySet):
    """Blocks bulk edits and deletes of stock movement history."""

    def update(self, **kwargs):
        raise BusinessRuleError("Stock movement history cannot be changed.")

    def delete(self):
        raise BusinessRuleError("Stock movement history cannot be deleted.")


class StockMoveManager(TenantManager.from_queryset(StockMoveQuerySet)):
    """Tenant-scoped manager that blocks history edits."""


class StockMoveAllManager(models.Manager.from_queryset(StockMoveQuerySet)):
    """Unfiltered manager that blocks history edits."""


class StockMove(TenantModel):
    """Immutable stock movement history row.

    A movement is created once and never changed or deleted. A correction is a
    new movement of type ``adjustment``.
    """

    MOVE_TYPES = [
        ("opening", "Opening stock"),
        ("in", "Stock receipt"),
        ("out", "Stock issue"),
        ("purchase", "Purchase"),
        ("sale", "Sale"),
        ("customer_return", "Sales return"),
        ("purchase_return", "Purchase return"),
        ("transfer", "Transfer"),
        ("transfer_out", "Warehouse transfer out"),
        ("transfer_in", "Warehouse transfer in"),
        ("adjustment", "Stock adjustment"),
        ("damaged", "Damaged goods"),
        ("loss", "Damage or loss"),
        ("manufacturing_consumption", "Manufacturing consumption"),
        ("manufacturing_output", "Manufacturing output"),
    ]

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="moves")
    warehouse = models.ForeignKey("warehouse.Warehouse", on_delete=models.PROTECT, related_name="moves")
    destination_warehouse = models.ForeignKey("warehouse.Warehouse", null=True, blank=True, on_delete=models.PROTECT, related_name="incoming_moves")
    move_type = models.CharField(max_length=30, choices=MOVE_TYPES)
    quantity = models.DecimalField(max_digits=16, decimal_places=2)
    quantity_before = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True, editable=False)
    quantity_after = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True, editable=False)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    reference = models.CharField(max_length=80, blank=True)
    reason = models.CharField(max_length=200, blank=True)
    batch_number = models.CharField(max_length=60, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    notes = models.CharField(max_length=250, blank=True)
    moved_at = models.DateTimeField(default=timezone.now, db_index=True)

    objects = StockMoveManager()
    all_objects = StockMoveAllManager()

    INBOUND_TYPES = frozenset({"opening", "in", "purchase", "customer_return", "transfer_in", "manufacturing_output"})
    OUTBOUND_TYPES = frozenset({"out", "sale", "purchase_return", "transfer_out", "damaged", "loss", "manufacturing_consumption"})

    class Meta(TenantModel.Meta):
        ordering = ["-moved_at", "-id"]
        indexes = [
            models.Index(fields=["company", "moved_at"], name="idx_stockmove_company_moved"),
            models.Index(fields=["company", "product"], name="idx_stockmove_company_product"),
            models.Index(fields=["company", "move_type"], name="idx_stockmove_company_type"),
        ]

    def __str__(self):
        return f"{self.get_move_type_display()} {self.quantity} {self.product.sku}"

    @property
    def direction(self):
        """Return 'in', 'out' or 'neutral' for movement type styling."""
        if self.move_type in self.INBOUND_TYPES:
            return "in"
        if self.move_type in self.OUTBOUND_TYPES:
            return "out"
        return "neutral"

    @property
    def quantity_change(self):
        """Signed change of the balance, or None for rows without before/after data."""
        if self.quantity_before is None or self.quantity_after is None:
            return None
        return self.quantity_after - self.quantity_before

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise BusinessRuleError("Stock movement history cannot be changed. Record an adjustment instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise BusinessRuleError("Stock movement history cannot be deleted. Record an adjustment instead.")


class StockTransfer(TenantModel):
    """Inter-warehouse stock transfer with a draft -> completed workflow."""

    STATUS_CHOICES = [("draft", "Draft"), ("in_transit", "In transit"), ("completed", "Completed"), ("cancelled", "Cancelled")]

    number = models.CharField(max_length=30, blank=True, db_index=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="transfers")
    from_warehouse = models.ForeignKey("warehouse.Warehouse", on_delete=models.PROTECT, related_name="outgoing_transfers")
    to_warehouse = models.ForeignKey("warehouse.Warehouse", on_delete=models.PROTECT, related_name="incoming_transfers")
    quantity = models.DecimalField(max_digits=16, decimal_places=2)
    batch_number = models.CharField(max_length=60, blank=True, default="")
    expiry_date = models.DateField(null=True, blank=True)
    reference = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    notes = models.CharField(max_length=250, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True, editable=False)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"), editable=False)
    completed_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-id"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="uniq_transfer_number_per_company")]

    def __str__(self):
        return f"{self.number} {self.product.sku}: {self.from_warehouse.code} to {self.to_warehouse.code}"

    def save(self, *args, **kwargs):
        if not self.number and self.company_id:
            self.number = next_number(StockTransfer, "number", "TRF-", self.company)
        super().save(*args, **kwargs)

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.from_warehouse_id and self.to_warehouse_id and self.from_warehouse_id == self.to_warehouse_id:
            raise ValidationError({"to_warehouse": "Source and destination warehouses must differ."})
        if self.quantity is not None and self.quantity <= 0:
            raise ValidationError({"quantity": "Quantity must be greater than zero."})
        if self.product_id and getattr(self.product, "track_batches", False) and not (self.batch_number or "").strip():
            raise ValidationError({"batch_number": "Batch number is required because this product tracks batches."})


class StockReservation(TenantModel):
    """Quantity of stock promised to a document without changing on-hand stock."""

    STATUS_CHOICES = [("active", "Active"), ("fulfilled", "Fulfilled"), ("released", "Released"), ("expired", "Expired")]

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="reservations")
    warehouse = models.ForeignKey("warehouse.Warehouse", on_delete=models.PROTECT, related_name="reservations")
    quantity = models.DecimalField(max_digits=16, decimal_places=2)
    reference = models.CharField(max_length=80, blank=True)
    source_type = models.CharField(max_length=60, blank=True)
    source_id = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="active", db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    fulfilled_at = models.DateTimeField(null=True, blank=True, editable=False)
    released_at = models.DateTimeField(null=True, blank=True, editable=False)
    notes = models.CharField(max_length=250, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["company", "status"], name="idx_reservation_company_status")]

    def __str__(self):
        return f"{self.product.sku} @ {self.warehouse.code}: {self.quantity} ({self.status})"
