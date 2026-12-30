"""Forms for sales document line entry."""

from decimal import Decimal

from django import forms

from apps.inventory.models import Product


class LineItemForm(forms.Form):
    """Add one line to a quotation, order, invoice or credit note."""

    product = forms.ModelChoiceField(queryset=Product.objects.none(), required=False, label="Product")
    description = forms.CharField(max_length=200, required=False)
    quantity = forms.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"), initial=1)
    unit_price = forms.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"), initial=0)
    discount_percent = forms.DecimalField(max_digits=5, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("100"), initial=0, required=False)
    tax_rate = forms.DecimalField(max_digits=5, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("100"), initial=0, required=False)

    def __init__(self, *args, company=None, **kwargs):
        super().__init__(*args, **kwargs)
        if company is not None:
            self.fields["product"].queryset = Product.all_objects.filter(company=company, is_active=True).order_by("name")

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("product") and not (cleaned.get("description") or "").strip():
            self.add_error("description", "Choose a product or enter a description.")
        if cleaned.get("product") and not cleaned.get("description"):
            cleaned["description"] = cleaned["product"].name
        return cleaned
