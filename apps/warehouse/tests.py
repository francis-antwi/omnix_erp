"""Warehouse tests: single default warehouse."""

from django.test import TestCase

from apps.company.models import Company
from apps.warehouse.models import Warehouse


class WarehouseTests(TestCase):
    """Warehouse behaviour."""

    def test_only_one_default_warehouse(self):
        company = Company.objects.create(name="WH Co")
        first = Warehouse.all_objects.create(company=company, name="Main", code="WH-1", is_default=True)
        second = Warehouse.all_objects.create(company=company, name="Annex", code="WH-2", is_default=True)
        first.refresh_from_db()
        self.assertFalse(first.is_default)
        self.assertTrue(second.is_default)
