"""POS tests: checkout, stock, journal postings and session closing."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounting import services as accounting
from apps.accounts.models import User
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError, InsufficientStockError
from apps.inventory import services as inventory
from apps.inventory.models import Product
from apps.pos import services
from apps.sales.models import SalesInvoice
from apps.warehouse.models import Warehouse


class PosTests(TestCase):
    """POS service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="POS Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.product = Product.all_objects.create(company=self.company, sku="COFFEE", name="Coffee", cost_price=Decimal("2.00"), sale_price=Decimal("5.00"), tax_rate=Decimal("10.00"))
        inventory.receive_stock(self.product, self.warehouse, 50, Decimal("2.00"))
        self.session = services.open_session(self.company, self.warehouse, opening_float=Decimal("100.00"))

    def test_checkout_creates_invoice_payment_and_stock_move(self):
        order = services.checkout(self.session, [{"product": self.product, "quantity": 3}], payment_method="cash", amount_tendered=Decimal("20.00"))
        self.assertEqual(order.total, Decimal("16.50"))
        self.assertEqual(order.change_amount, Decimal("3.50"))
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("47.00"))
        invoice = SalesInvoice.all_objects.get(pk=order.invoice_id)
        self.assertEqual(invoice.status, "paid")
        self.assertTrue(accounting.trial_balance(self.company)["balanced"])

    def test_checkout_requires_open_session(self):
        services.close_session(self.session, Decimal("100.00"))
        with self.assertRaises(BusinessRuleError):
            services.checkout(self.session, [{"product": self.product, "quantity": 1}])

    def test_checkout_insufficient_cash(self):
        with self.assertRaises(BusinessRuleError):
            services.checkout(self.session, [{"product": self.product, "quantity": 1}], payment_method="cash", amount_tendered=Decimal("1.00"))

    def test_checkout_insufficient_stock_rolls_back(self):
        with self.assertRaises(InsufficientStockError):
            services.checkout(self.session, [{"product": self.product, "quantity": 999}])
        self.assertEqual(SalesInvoice.all_objects.filter(company=self.company).count(), 0)

    def test_close_session_expected_cash(self):
        services.checkout(self.session, [{"product": self.product, "quantity": 2}], payment_method="cash", amount_tendered=Decimal("11.00"))
        services.close_session(self.session, Decimal("111.00"))
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, "closed")
        self.assertEqual(self.session.expected_cash, Decimal("111.00"))
        self.assertEqual(self.session.closing_cash, Decimal("111.00"))


class PosReceiptTests(TestCase):
    """Thermal receipt page for POS orders."""

    def setUp(self):
        self.company = Company.objects.create(name="POS Print Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.product = Product.all_objects.create(company=self.company, sku="TEA", name="Green Tea", cost_price=Decimal("2.00"), sale_price=Decimal("5.00"), tax_rate=Decimal("10.00"))
        inventory.receive_stock(self.product, self.warehouse, 20, Decimal("2.00"))
        self.session = services.open_session(self.company, self.warehouse, opening_float=Decimal("100.00"))
        self.user = User.objects.create_user(email="cashier@pos.test", password="Str0ngPass!234", company=self.company, is_staff=True)
        self.order = services.checkout(self.session, [{"product": self.product, "quantity": 3}], payment_method="cash", amount_tendered=Decimal("20.00"))

    def test_receipt_requires_login(self):
        response = self.client.get(reverse("pos:order_receipt", args=[self.order.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_receipt_renders_80mm_by_default(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("pos:order_receipt", args=[self.order.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.order.number)
        self.assertContains(response, "Green Tea")
        self.assertContains(response, "USD16.50")
        self.assertContains(response, "80mm auto")
        self.assertContains(response, "Print receipt")
        self.assertNotContains(response, 'addEventListener("load"')

    def test_receipt_supports_58mm_and_autoprint(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("pos:order_receipt", args=[self.order.pk]) + "?width=58&autoprint=1")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "58mm auto")
        self.assertContains(response, 'addEventListener("load"')

    def test_checkout_api_returns_receipt_url(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("pos:checkout_api"),
            data={"session_id": self.session.pk, "items": [{"product_id": self.product.pk, "quantity": 1}], "payment_method": "card"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["receipt_url"], reverse("pos:order_receipt", args=[payload["order_id"]]))
