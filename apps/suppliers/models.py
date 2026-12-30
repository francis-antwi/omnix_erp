"""Supplier master data and ratings."""

from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import TenantModel


class Supplier(TenantModel):
    """Vendor that supplies goods or services."""

    name = models.CharField(max_length=180)
    contact_person = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=100, blank=True)
    tax_id = models.CharField(max_length=50, blank=True)
    bank_name = models.CharField(max_length=120, blank=True)
    bank_account = models.CharField(max_length=60, blank=True)
    payment_terms_days = models.PositiveIntegerField(default=30)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("5"))])
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]

    def __str__(self):
        return self.name

    def recalculate_rating(self):
        """Update the cached supplier rating from SupplierRating rows."""
        from django.db.models import Avg

        from apps.procurement.models import SupplierRating

        agg = SupplierRating.all_objects.filter(company=self.company, supplier=self).aggregate(quality=Avg("quality"), delivery=Avg("delivery"), price=Avg("price"))
        values = [v for v in agg.values() if v is not None]
        avg = sum(values) / len(values) if values else None
        self.rating = Decimal(str(round(avg, 2))) if avg is not None else Decimal("0.00")
        self.save(update_fields=["rating", "updated_at"])
        return self.rating
