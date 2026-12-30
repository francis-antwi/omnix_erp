"""Forms for inventory."""

from decimal import Decimal

from django import forms

from apps.warehouse.models import Warehouse

from . import services
from .models import Product

PRODUCT_SEARCH_WIDGET = {
    "list": "erp-product-options",
    "autocomplete": "off",
    "placeholder": "Type SKU, name or barcode",
    "data-product-search": "1",
}
ADJUST_REASONS = ["Stock count", "Damaged", "Lost", "Expired", "Theft", "Correction", "Return to supplier"]


def product_options(company):
    """Goods products of one company, for the product search datalist."""
    if company is None:
        return Product.all_objects.none()
    return (
        Product.all_objects.filter(company=company, product_type="goods", is_active=True)
        .only("sku", "name", "barcode", "track_batches")
        .order_by("name")
    )


class ProductForm(forms.ModelForm):
    """Create or edit a product. Opening stock is captured only on create."""

    accepts_request = True
    opening_quantity = forms.DecimalField(
        required=False,
        min_value=Decimal("0"),
        max_digits=16,
        decimal_places=2,
        label="Opening quantity",
        help_text="Stock added to inventory when you create this product. Leave empty or 0 for no opening stock.",
    )
    opening_warehouse = forms.ModelChoiceField(
        queryset=Warehouse.objects.none(),
        required=False,
        label="Opening warehouse",
        help_text="Warehouse that receives the opening stock.",
    )

    class Meta:
        model = Product
        fields = [
            "sku",
            "name",
            "category",
            "description",
            "unit",
            "product_type",
            "barcode",
            "cost_price",
            "sale_price",
            "tax_rate",
            "reorder_level",
            "track_batches",
            "is_active",
            "image",
        ]

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        company = getattr(request, "company", None)
        if company is None:
            company = getattr(self.instance, "company", None)
        if self.instance.pk:
            self.fields.pop("opening_quantity", None)
            self.fields.pop("opening_warehouse", None)
            return
        warehouses = Warehouse.all_objects.none()
        if company is not None:
            warehouses = Warehouse.all_objects.filter(company=company, is_active=True).order_by("-is_default", "name")
        self.fields["opening_warehouse"].queryset = warehouses
        default = warehouses.first()
        if default is not None:
            self.fields["opening_warehouse"].initial = default.pk

    def clean(self):
        cleaned = super().clean()
        if self.instance.pk:
            return cleaned
        quantity = cleaned.get("opening_quantity") or Decimal("0")
        warehouse = cleaned.get("opening_warehouse")
        if quantity > 0:
            if cleaned.get("product_type") == "service":
                self.add_error("opening_quantity", "Opening stock is only for goods products.")
            if cleaned.get("track_batches"):
                self.add_error(
                    "opening_quantity",
                    "Batch tracking is on. Create the product without opening stock, then add stock with a batch number.",
                )
            if warehouse is None:
                self.add_error("opening_warehouse", "Choose an active warehouse for the opening stock.")
        return cleaned


class StockEntryForm(forms.Form):
    """Shared product lookup and validation for the individual stock forms."""

    accepts_request = True

    product = forms.CharField(
        label="Product",
        max_length=180,
        widget=forms.TextInput(attrs=dict(PRODUCT_SEARCH_WIDGET, autofocus="autofocus")),
        help_text="Search by SKU, name or barcode, or pick from the list.",
    )

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        self.company = getattr(request, "company", None)
        super().__init__(*args, **kwargs)

    def warehouses(self):
        if self.company is None:
            return Warehouse.all_objects.none()
        return Warehouse.all_objects.filter(company=self.company, is_active=True).order_by("-is_default", "name")

    def default_warehouse(self):
        return self.warehouses().first()

    def clean_product(self):
        raw = (self.cleaned_data.get("product") or "").strip()
        if not raw:
            raise forms.ValidationError("Enter a product SKU, name or barcode.")
        company = self.company
        if company is None:
            raise forms.ValidationError("No active company. Select a company before changing stock.")
        products = Product.all_objects.filter(company=company)
        match = (
            products.filter(sku__iexact=raw).first()
            or products.filter(barcode__iexact=raw).first()
            or products.filter(name__iexact=raw).first()
        )
        if match is None:
            raise forms.ValidationError(f"No product in this company matches \u201c{raw}\u201d. Check the SKU, name or barcode.")
        if match.product_type == "service":
            raise forms.ValidationError(f"{match.sku} is a service product. Service products do not hold stock.")
        if not match.is_active:
            raise forms.ValidationError(f"{match.sku} is inactive. Activate the product before changing its stock.")
        return match

    def check_batch(self, cleaned) -> str:
        """Return the stripped batch number and flag a missing required batch."""
        product = cleaned.get("product")
        batch = (cleaned.get("batch_number") or "").strip()
        if product is not None and product.track_batches and not batch:
            self.add_error("batch_number", "Batch number is required because this product tracks batches.")
        return batch

def batch_field(label="Batch number"):
    return forms.CharField(
        label=label,
        max_length=60,
        required=False,
        help_text="Required when the product tracks batches. Keep the same batch to update its balance.",
        widget=forms.TextInput(attrs={"placeholder": "Batch or lot number", "autocomplete": "off"}),
    )


def expiry_field():
    return forms.DateField(
        label="Expiry date",
        required=False,
        help_text="Optional. Use the date picker or YYYY-MM-DD.",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )


def reference_field():
    return forms.CharField(
        label="Reference",
        max_length=80,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "PO, GRN or note number", "autocomplete": "off"}),
    )


def notes_field():
    return forms.CharField(
        label="Notes",
        max_length=250,
        required=False,
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Optional details for the audit trail"}),
    )


class AddStockForm(StockEntryForm):
    """Add stock for one product in one warehouse."""

    warehouse = forms.ModelChoiceField(queryset=Warehouse.objects.none(), label="Warehouse", empty_label="Choose a warehouse")
    batch_number = batch_field()
    expiry_date = expiry_field()
    quantity = forms.DecimalField(
        label="Quantity",
        min_value=Decimal("0.01"),
        max_digits=16,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "placeholder": "Quantity received"}),
    )
    unit_cost = forms.DecimalField(
        label="Unit cost",
        required=False,
        min_value=Decimal("0"),
        max_digits=14,
        decimal_places=2,
        help_text="Optional. Leave empty to use the current stock cost or the product cost price.",
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
    )
    reference = reference_field()
    notes = notes_field()

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, request=request, **kwargs)
        self.fields["warehouse"].queryset = self.warehouses()
        if not self.is_bound and not self.initial.get("warehouse"):
            default = self.default_warehouse()
            if default is not None:
                self.fields["warehouse"].initial = default.pk

    def clean(self):
        cleaned = super().clean()
        self.check_batch(cleaned)
        return cleaned


class SetStockLevelForm(StockEntryForm):
    """Set the exact stock level; the difference becomes an adjustment."""

    warehouse = forms.ModelChoiceField(queryset=Warehouse.objects.none(), label="Warehouse", empty_label="Choose a warehouse")
    batch_number = batch_field()
    expiry_date = expiry_field()
    quantity = forms.DecimalField(
        label="Target stock level",
        min_value=Decimal("0"),
        max_digits=16,
        decimal_places=2,
        help_text="The final quantity on hand. The system records the signed difference as a stock adjustment.",
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0", "placeholder": "Target quantity"}),
    )
    unit_cost = forms.DecimalField(
        label="Unit cost",
        required=False,
        min_value=Decimal("0"),
        max_digits=14,
        decimal_places=2,
        help_text="Optional. Leave empty to keep the current cost (or the product cost price).",
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
    )
    reference = reference_field()
    notes = notes_field()

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, request=request, **kwargs)
        self.fields["warehouse"].queryset = self.warehouses()
        if not self.is_bound and not self.initial.get("warehouse"):
            default = self.default_warehouse()
            if default is not None:
                self.fields["warehouse"].initial = default.pk

    def clean(self):
        cleaned = super().clean()
        self.check_batch(cleaned)
        return cleaned

    def current_position(self):
        """Existing position for a valid bound form, used to show the difference."""
        if not self.is_valid():
            return None
        return services.stock_position(
            self.cleaned_data["product"],
            self.cleaned_data["warehouse"],
            self.cleaned_data.get("batch_number", ""),
        )


class AdjustStockForm(StockEntryForm):
    """Increase or decrease stock with a reason."""

    ADJUSTMENT_TYPES = [("increase", "Increase stock"), ("decrease", "Decrease stock")]

    warehouse = forms.ModelChoiceField(queryset=Warehouse.objects.none(), label="Warehouse", empty_label="Choose a warehouse")
    batch_number = batch_field()
    adjustment_type = forms.ChoiceField(
        label="Adjustment type",
        choices=ADJUSTMENT_TYPES,
        initial="increase",
        widget=forms.Select(attrs={"data-adjust-type": "1"}),
    )
    quantity = forms.DecimalField(
        label="Quantity",
        min_value=Decimal("0.01"),
        max_digits=16,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        help_text="Quantity to add or remove. The resulting quantity is calculated for you.",
    )
    reason = forms.CharField(
        label="Reason",
        max_length=200,
        widget=forms.TextInput(attrs={"list": "stock-adjust-reasons", "placeholder": "Why the stock changes"}),
    )
    reference = reference_field()
    notes = notes_field()

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, request=request, **kwargs)
        self.fields["warehouse"].queryset = self.warehouses()
        if not self.is_bound and not self.initial.get("warehouse"):
            default = self.default_warehouse()
            if default is not None:
                self.fields["warehouse"].initial = default.pk

    def clean(self):
        cleaned = super().clean()
        product = cleaned.get("product")
        warehouse = cleaned.get("warehouse")
        kind = cleaned.get("adjustment_type")
        quantity = cleaned.get("quantity")
        batch = self.check_batch(cleaned)
        if product is None or warehouse is None or quantity is None:
            return cleaned
        if product.track_batches and not batch:
            return cleaned
        if kind == "decrease" and not getattr(product.company, "allow_negative_stock", False):
            available = services.stock_position(product, warehouse, batch)["available"]
            if quantity > available:
                self.add_error(
                    "quantity",
                    f"Cannot decrease by {quantity:.2f}. Available stock is {available:.2f}. "
                    "Enable negative stock in company settings to allow this.",
                )
        return cleaned


class TransferStockForm(StockEntryForm):
    """Move stock from one warehouse to another in one step."""

    from_warehouse = forms.ModelChoiceField(
        queryset=Warehouse.objects.none(), label="Source warehouse", empty_label="Choose the source warehouse"
    )
    to_warehouse = forms.ModelChoiceField(
        queryset=Warehouse.objects.none(), label="Destination warehouse", empty_label="Choose the destination warehouse"
    )
    batch_number = batch_field()
    quantity = forms.DecimalField(
        label="Quantity",
        min_value=Decimal("0.01"),
        max_digits=16,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
    )
    reference = reference_field()
    notes = notes_field()

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, request=request, **kwargs)
        warehouses = self.warehouses()
        self.fields["from_warehouse"].queryset = warehouses
        self.fields["to_warehouse"].queryset = warehouses
        if not self.is_bound and not self.initial.get("from_warehouse"):
            default = self.default_warehouse()
            if default is not None:
                self.fields["from_warehouse"].initial = default.pk

    def clean(self):
        cleaned = super().clean()
        product = cleaned.get("product")
        source = cleaned.get("from_warehouse")
        destination = cleaned.get("to_warehouse")
        quantity = cleaned.get("quantity")
        batch = self.check_batch(cleaned)
        if source is not None and destination is not None and source.pk == destination.pk:
            self.add_error("to_warehouse", "Destination warehouse must be different from the source warehouse.")
            return cleaned
        if product is None or source is None or quantity is None:
            return cleaned
        if product.track_batches and not batch:
            return cleaned
        available = services.stock_position(product, source, batch)["available"]
        if quantity > available:
            self.add_error(
                "quantity",
                f"Insufficient stock at {source.code}. Available {available:.2f}, requested {quantity:.2f}.",
            )
        return cleaned
