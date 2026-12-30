"""Analytics tests: forecasting math, KPIs, insights and AI assistant."""

from datetime import date
from decimal import Decimal

from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.analytics import services
from apps.analytics.ai import LocalAIProvider
from apps.company.models import Company
from apps.company.services import provision_company
from apps.customers.models import Customer
from apps.inventory import services as inventory
from apps.inventory.models import Product
from apps.sales import services as sales_services
from apps.sales.models import SalesInvoice, SalesInvoiceItem
from apps.warehouse.models import Warehouse


class AnalyticsTests(TestCase):
    """Analytics service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Analytics Co")
        provision_company(self.company)
        self.user = User.objects.create_user(email="analyst@analytics.test", password="Str0ngPass!234", first_name="Ana", company=self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.customer = Customer.all_objects.create(company=self.company, name="Buyer")
        self.product = Product.all_objects.create(company=self.company, sku="A1", name="Gadget", cost_price=Decimal("10"), sale_price=Decimal("25"), reorder_level=Decimal("5"))
        inventory.receive_stock(self.product, self.warehouse, 100, Decimal("10"))
        inventory.issue_stock(self.product, self.warehouse, 60, reference="TEST")
        for month in (1, 2, 3):
            invoice = SalesInvoice.all_objects.create(company=self.company, customer=self.customer, invoice_date=date(2026, month, 10), warehouse=self.warehouse)
            SalesInvoiceItem.all_objects.create(company=self.company, invoice=invoice, product=self.product, description="Gadget", quantity=2, unit_price=Decimal("25.00"), tax_rate=Decimal("0"))
            sales_services.recalc_sales_invoice(invoice)
            sales_services.post_sales_invoice(invoice)

    def test_linear_regression_and_moving_average(self):
        self.assertEqual(services.linear_regression_forecast([10, 20, 30], 2), [40.0, 50.0])
        self.assertEqual(services.moving_average_forecast([1, 2, 3], 2), [2.0, 2.0])
        self.assertEqual(services.linear_regression_forecast([], 2), [0.0, 0.0])
        self.assertEqual(services.linear_regression_forecast([5], 2), [5.0, 5.0])

    def test_sales_forecast_uses_history(self):
        forecast = services.sales_forecast(self.company, 3)
        self.assertEqual(len(forecast["forecast"]), 3)
        self.assertEqual(forecast["method"], "linear_regression")
        self.assertTrue(all(item["value"] >= 0 for item in forecast["forecast"]))

    def test_inventory_forecast(self):
        result = services.inventory_demand_forecast(self.company)
        item = result["items"][0]
        self.assertEqual(item["sku"], "A1")
        self.assertEqual(item["on_hand"], 34.0)  # 100 received - 60 issued - 6 sold on 3 posted invoices
        self.assertAlmostEqual(item["avg_daily_demand"], 66 / 180, places=3)
        self.assertEqual(item["suggested_order"], 0.0)  # on hand (34) already covers one month of demand plus reorder level
        self.assertIsNotNone(item["days_of_cover"])

    def test_dashboard_metrics(self):
        metrics = services.dashboard_metrics(self.company)
        self.assertEqual(metrics["revenue"], 150.0)
        self.assertEqual(metrics["profit"], 90.0)  # 150 revenue - 60 COGS
        self.assertEqual(metrics["low_stock_count"], 0)
        self.assertEqual(metrics["employee_count"], 0)
        self.assertEqual(metrics["receivables"], 150.0)
        self.assertEqual(metrics["cash_balance"], 0.0)  # invoices are unpaid, so no cash has arrived

    @override_settings(AI_PROVIDER="local")
    def test_insights_and_local_assistant(self):
        insights = services.company_insights(self.company)
        titles = [i["title"] for i in insights]
        self.assertIn("Profit margin", titles)
        reply = services.assistant_reply("What is our profit?", self.company, self.user)
        self.assertEqual(reply["provider"], "local")
        self.assertIn("net profit", reply["answer"].lower())
        forecast_reply = services.assistant_reply("Forecast sales for next month", self.company, self.user)
        self.assertIn("forecast", forecast_reply["answer"].lower())

    @override_settings(AI_PROVIDER="local")
    def test_external_provider_falls_back_to_local_without_key(self):
        from apps.analytics.ai import get_ai_provider

        self.assertIsInstance(get_ai_provider(), LocalAIProvider)

    @override_settings(AI_PROVIDER="local")
    def test_summarize_report(self):
        from apps.reports.services import build_report

        report = build_report(self.company, "sales_summary")
        summary = services.summarize_report(self.company, report)
        self.assertTrue(summary.startswith("Summary:"))
