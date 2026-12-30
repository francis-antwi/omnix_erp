"""Sales tests: invoice posting with stock and journals, payments, credit notes, conversions."""

from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounting import services as accounting
from apps.accounts.models import Role, User
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError, InsufficientStockError
from apps.customers.models import Customer
from apps.inventory import services as inventory
from apps.inventory.models import Product
from apps.sales import services
from apps.sales.models import (
    CreditNote, CreditNoteItem, CustomerPayment, Quotation, QuotationItem,
    SalesInvoice, SalesInvoiceItem,
)
from apps.warehouse.models import Warehouse


class SalesTests(TestCase):
    """Sales workflow behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Sales Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.customer = Customer.all_objects.create(company=self.company, name="Buyer Ltd")
        self.product = Product.all_objects.create(company=self.company, sku="W-1", name="Widget", cost_price=Decimal("60.00"), sale_price=Decimal("100.00"), tax_rate=Decimal("10.00"))
        inventory.receive_stock(self.product, self.warehouse, 20, Decimal("60.00"))

    def _invoice(self, quantity=2, discount="0"):
        invoice = SalesInvoice.all_objects.create(company=self.company, customer=self.customer, invoice_date=date(2026, 2, 1), due_date=date(2026, 3, 1), warehouse=self.warehouse, discount_amount=Decimal(discount))
        SalesInvoiceItem.all_objects.create(company=self.company, invoice=invoice, product=self.product, description="Widget", quantity=quantity, unit_price=Decimal("100.00"), tax_rate=Decimal("10.00"))
        services.recalc_sales_invoice(invoice)
        return invoice

    def test_invoice_totals(self):
        invoice = self._invoice(quantity=2)
        self.assertEqual(invoice.subtotal, Decimal("200.00"))
        self.assertEqual(invoice.tax_amount, Decimal("20.00"))
        self.assertEqual(invoice.total, Decimal("220.00"))

    def test_post_invoice_posts_journal_and_issues_stock(self):
        invoice = self._invoice(quantity=2)
        services.post_sales_invoice(invoice)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, "posted")
        self.assertTrue(invoice.journal_entry.is_balanced)
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("18.00"))
        # AR 220 Dr, Revenue 200 Cr, Tax 20 Cr, COGS 120 Dr, Inventory 120 Cr
        tb = accounting.trial_balance(self.company)
        self.assertTrue(tb["balanced"])
        pnl = accounting.profit_and_loss(self.company)
        self.assertEqual(pnl["total_income"], Decimal("200.00"))
        self.assertEqual(pnl["total_expense"], Decimal("120.00"))
        self.assertEqual(pnl["net_profit"], Decimal("80.00"))

    def test_post_invoice_without_stock_fails_atomically(self):
        invoice = self._invoice(quantity=100)
        with self.assertRaises(InsufficientStockError):
            services.post_sales_invoice(invoice)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, "draft")
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("20.00"))
        self.assertEqual(accounting.trial_balance(self.company)["rows"], [])

    def test_invoice_document_discount(self):
        invoice = self._invoice(quantity=2, discount="20")
        self.assertEqual(invoice.total, Decimal("200.00"))
        services.post_sales_invoice(invoice)
        self.assertEqual(accounting.profit_and_loss(self.company)["total_income"], Decimal("180.00"))

    def test_full_payment_marks_invoice_paid(self):
        invoice = self._invoice(quantity=1)
        services.post_sales_invoice(invoice)
        payment = CustomerPayment.all_objects.create(company=self.company, customer=self.customer, invoice=invoice, amount=Decimal("110.00"), method="bank")
        services.record_customer_payment(payment)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(invoice.balance_due, Decimal("0.00"))
        self.assertTrue(payment.journal_entry.is_balanced)

    def test_partial_and_overpayment(self):
        invoice = self._invoice(quantity=1)
        services.post_sales_invoice(invoice)
        partial = CustomerPayment.all_objects.create(company=self.company, customer=self.customer, invoice=invoice, amount=Decimal("50.00"), method="cash")
        services.record_customer_payment(partial)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, "partial")
        too_much = CustomerPayment.all_objects.create(company=self.company, customer=self.customer, invoice=invoice, amount=Decimal("100.00"), method="cash")
        with self.assertRaises(BusinessRuleError):
            services.record_customer_payment(too_much)

    def test_payment_on_draft_invoice_rejected(self):
        invoice = self._invoice(quantity=1)
        payment = CustomerPayment.all_objects.create(company=self.company, customer=self.customer, invoice=invoice, amount=Decimal("10.00"))
        with self.assertRaises(BusinessRuleError):
            services.record_customer_payment(payment)

    def test_credit_note_reverses_and_restocks(self):
        invoice = self._invoice(quantity=2)
        services.post_sales_invoice(invoice)
        note = CreditNote.all_objects.create(company=self.company, invoice=invoice, date=date(2026, 2, 5), reason="Damaged", restock=True)
        CreditNoteItem.all_objects.create(company=self.company, credit_note=note, product=self.product, description="Widget", quantity=1, unit_price=Decimal("100.00"), tax_rate=Decimal("10.00"))
        services.post_credit_note(note)
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("19.00"))
        pnl = accounting.profit_and_loss(self.company)
        self.assertEqual(pnl["total_income"], Decimal("100.00"))
        self.assertTrue(accounting.trial_balance(self.company)["balanced"])

    def test_quotation_to_order_to_invoice(self):
        quotation = Quotation.all_objects.create(company=self.company, customer=self.customer, date=date(2026, 2, 1))
        QuotationItem.all_objects.create(company=self.company, quotation=quotation, product=self.product, description="Widget", quantity=3, unit_price=Decimal("100.00"), tax_rate=Decimal("10.00"))
        services.recalc_quotation(quotation)
        self.assertEqual(quotation.total, Decimal("330.00"))
        order = services.convert_quotation(quotation)
        order.refresh_from_db()
        self.assertEqual(order.status, "draft")
        self.assertEqual(order.total, Decimal("330.00"))
        quotation.refresh_from_db()
        self.assertEqual(quotation.status, "accepted")
        services.confirm_sales_order(order)
        invoice = services.create_invoice_from_order(order)
        self.assertEqual(invoice.total, Decimal("330.00"))
        self.assertEqual(invoice.items.count(), 1)
        order.refresh_from_db()
        self.assertEqual(order.status, "invoiced")
        services.post_sales_invoice(invoice)
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("17.00"))


class SalesReceiptTests(TestCase):
    """Thermal receipt page for sales invoices."""

    def setUp(self):
        self.company = Company.objects.create(name="Receipt Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.customer = Customer.all_objects.create(company=self.company, name="Buyer Ltd")
        self.product = Product.all_objects.create(company=self.company, sku="W-1", name="Widget", cost_price=Decimal("60.00"), sale_price=Decimal("100.00"), tax_rate=Decimal("10.00"))
        self.invoice = SalesInvoice.all_objects.create(company=self.company, customer=self.customer, invoice_date=date(2026, 2, 1), warehouse=self.warehouse)
        SalesInvoiceItem.all_objects.create(company=self.company, invoice=self.invoice, product=self.product, description="Widget", quantity=2, unit_price=Decimal("100.00"), tax_rate=Decimal("10.00"))
        services.recalc_sales_invoice(self.invoice)
        self.user = User.objects.create_user(email="billing@sales.test", password="Str0ngPass!234", company=self.company, is_staff=True)

    def test_invoice_receipt_requires_login(self):
        response = self.client.get(reverse("sales:invoice_receipt", args=[self.invoice.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_invoice_receipt_renders(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("sales:invoice_receipt", args=[self.invoice.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.invoice.number)
        self.assertContains(response, "Buyer Ltd")
        self.assertContains(response, "Widget")
        self.assertContains(response, "USD220.00")
        self.assertContains(response, "BALANCE DUE")
        self.assertContains(response, "80mm auto")

    def test_invoice_receipt_58mm(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("sales:invoice_receipt", args=[self.invoice.pk]) + "?width=58&autoprint=1")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "58mm auto")
        self.assertContains(response, 'addEventListener("load"')


class InvoiceNumberTests(TestCase):
    """Sales invoice numbers are generated automatically in the web form."""

    def setUp(self):
        Role.ensure_defaults()
        self.company = Company.objects.create(name="Number Co")
        provision_company(self.company)
        self.customer = Customer.all_objects.create(company=self.company, name="Number Buyer")
        self.user = User.objects.create_user(
            email="numbers@sales.test", password="Str0ngPass!234", first_name="Num",
            company=self.company, role=Role.get_default("administrator"),
        )
        self.client.force_login(self.user)

    def test_create_form_has_no_number_field(self):
        response = self.client.get(reverse("sales_invoices_create"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'name="number"')
        self.assertContains(response, 'name="customer"')

    def test_web_create_assigns_sequential_numbers(self):
        payload = {
            "customer": self.customer.pk,
            "sales_order": "",
            "invoice_date": "2026-12-28",
            "due_date": "",
            "warehouse": "",
            "status": "draft",
            "subtotal": "0",
            "discount_amount": "0",
            "tax_amount": "0",
            "total": "0",
            "amount_paid": "0",
            "notes": "First",
        }
        first = self.client.post(reverse("sales_invoices_create"), payload)
        self.assertEqual(first.status_code, 302)
        invoice = SalesInvoice.all_objects.filter(company=self.company).order_by("-id").first()
        self.assertEqual(invoice.number, "INV-00001")
        edited = self.client.post(reverse("sales_invoices_update", args=[invoice.pk]), {**payload, "notes": "Edited"})
        self.assertEqual(edited.status_code, 302)
        invoice.refresh_from_db()
        self.assertEqual(invoice.number, "INV-00001")
        self.assertEqual(invoice.notes, "Edited")
        self.client.post(reverse("sales_invoices_create"), payload)
        second = SalesInvoice.all_objects.filter(company=self.company).order_by("-id").first()
        self.assertEqual(second.number, "INV-00002")

    def test_import_columns_exclude_number(self):
        page = self.client.get(reverse("sales_invoices_import"))
        self.assertEqual(page.status_code, 200)
        header = self.client.get(reverse("sales_invoices_import"), {"template": 1}).content.decode()
        self.assertNotIn("number", header.splitlines()[0])
        self.assertIn("customer", header.splitlines()[0])
