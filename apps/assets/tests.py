"""Asset tests: depreciation, assignment lifecycle and maintenance posting."""

from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.accounting import services as accounting
from apps.assets import services
from apps.assets.models import Asset, AssetCategory, AssetMaintenance
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError
from apps.hr.models import Employee


class AssetTests(TestCase):
    """Asset service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Assets Co")
        provision_company(self.company)
        self.category = AssetCategory.all_objects.create(company=self.company, name="IT Equipment", depreciation_rate=Decimal("25.00"), useful_life_years=4)
        self.asset = Asset.all_objects.create(company=self.company, name="Laptop", category=self.category, purchase_date=date(2026, 1, 1), purchase_cost=Decimal("2000.00"), salvage_value=Decimal("200.00"))
        self.employee = Employee.all_objects.create(company=self.company, first_name="Linus", last_name="T", basic_salary=Decimal("3000"))

    def test_asset_defaults_and_depreciation(self):
        self.assertEqual(self.asset.code, "AST-0001")
        self.assertEqual(self.asset.current_value, Decimal("2000.00"))
        amount = services.run_depreciation(self.asset)
        self.assertEqual(amount, Decimal("450.00"))
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.current_value, Decimal("1550.00"))
        self.assertEqual(self.asset.history.count(), 1)
        self.assertTrue(accounting.trial_balance(self.company)["balanced"])

    def test_fully_depreciated_asset_raises(self):
        self.asset.current_value = Decimal("200.00")
        self.asset.save()
        with self.assertRaises(BusinessRuleError):
            services.run_depreciation(self.asset)

    def test_assign_and_return(self):
        assignment = services.assign_asset(self.asset, self.employee)
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, "in_use")
        self.assertEqual(self.asset.assigned_to, self.employee)
        with self.assertRaises(BusinessRuleError):
            services.assign_asset(self.asset, self.employee)
        services.return_asset(assignment, "Good condition")
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, "available")
        self.assertIsNone(self.asset.assigned_to)
        self.assertEqual(self.asset.history.count(), 2)

    def test_complete_maintenance_posts_cost(self):
        maintenance = AssetMaintenance.all_objects.create(company=self.company, asset=self.asset, maintenance_date=date(2026, 2, 1), description="Screen replacement", cost=Decimal("120.00"), vendor="FixIt")
        services.complete_maintenance(maintenance)
        maintenance.refresh_from_db()
        self.assertEqual(maintenance.status, "completed")
        self.assertTrue(maintenance.journal_entry.is_balanced)
        self.assertEqual(accounting.profit_and_loss(self.company)["total_expense"], Decimal("120.00"))
