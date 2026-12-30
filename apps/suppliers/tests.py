"""Supplier tests."""

from decimal import Decimal

from django.test import TestCase

from apps.company.models import Company
from apps.suppliers.models import Supplier


class SupplierTests(TestCase):
    """Supplier model behaviour."""

    def test_supplier_rating_recalculated(self):
        from apps.procurement.models import SupplierRating

        company = Company.objects.create(name="Supplier Co")
        supplier = Supplier.all_objects.create(company=company, name="Parts Inc")
        SupplierRating.all_objects.create(company=company, supplier=supplier, quality=5, delivery=4, price=4)
        rating = supplier.recalculate_rating()
        self.assertEqual(rating, Decimal("4.33"))

    def test_supplier_str(self):
        company = Company.objects.create(name="Supplier Co 2")
        self.assertEqual(str(Supplier.all_objects.create(company=company, name="Vendor One")), "Vendor One")
