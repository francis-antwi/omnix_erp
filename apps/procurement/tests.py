"""Procurement tests: PO approval, GRN receiving, AP postings, payments and ratings."""

from decimal import Decimal

from django.test import TestCase

from apps.accounting import services as accounting
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError
from apps.inventory import services as inventory
from apps.inventory.models import Product
from apps.procurement import services
from apps.procurement.models import PurchaseOrder, PurchaseOrderItem, SupplierRating, VendorPayment
from apps.suppliers.models import Supplier
from apps.warehouse.models import Warehouse


class ProcurementTests(TestCase):
    """Procurement workflow behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Procure Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.supplier = Supplier.all_objects.create(company=self.company, name="Parts Inc")
        self.product = Product.all_objects.create(company=self.company, sku="PUMP", name="Pump", cost_price=Decimal("0"), sale_price=Decimal("150.00"))

    def _po(self, quantity=10, unit_cost="80"):
        order = PurchaseOrder.all_objects.create(company=self.company, supplier=self.supplier, warehouse=self.warehouse)
        PurchaseOrderItem.all_objects.create(company=self.company, purchase_order=order, product=self.product, description="Pump", quantity=quantity, unit_cost=Decimal(unit_cost), tax_rate=Decimal("10.00"))
        services.recalc_purchase_order(order)
        return order

    def test_recalc_purchase_order(self):
        order = self._po()
        self.assertEqual(order.subtotal, Decimal("800.00"))
        self.assertEqual(order.tax_amount, Decimal("80.00"))
        self.assertEqual(order.total, Decimal("880.00"))

    def test_approve_and_receive_updates_stock_and_ledger(self):
        order = self._po()
        services.approve_purchase_order(order)
        grn = services.create_grn_from_po(order)
        order.refresh_from_db()
        self.assertEqual(order.status, "received")
        self.assertEqual(order.items.first().received_quantity, Decimal("10.00"))
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("10.00"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.cost_price, Decimal("80.00"))
        self.assertTrue(grn.journal_entry.is_balanced)
        self.assertTrue(accounting.trial_balance(self.company)["balanced"])
        with self.assertRaises(BusinessRuleError):
            services.create_grn_from_po(order)

    def test_draft_po_cannot_be_received(self):
        order = self._po()
        with self.assertRaises(BusinessRuleError):
            services.create_grn_from_po(order)

    def test_vendor_payment_posts_and_validates_balance(self):
        order = self._po()
        services.approve_purchase_order(order)
        services.create_grn_from_po(order)
        payment = VendorPayment.all_objects.create(company=self.company, supplier=self.supplier, purchase_order=order, amount=Decimal("500.00"))
        services.record_vendor_payment(payment)
        self.assertEqual(order.paid_amount, Decimal("500.00"))
        self.assertEqual(order.balance_due, Decimal("380.00"))
        self.assertTrue(payment.journal_entry.is_balanced)
        too_much = VendorPayment.all_objects.create(company=self.company, supplier=self.supplier, purchase_order=order, amount=Decimal("400.00"))
        with self.assertRaises(BusinessRuleError):
            services.record_vendor_payment(too_much)

    def test_supplier_rating_updates_supplier(self):
        rating = SupplierRating.all_objects.create(company=self.company, supplier=self.supplier, quality=5, delivery=5, price=4)
        services.rate_supplier(rating)
        self.supplier.refresh_from_db()
        self.assertEqual(self.supplier.rating, Decimal("4.67"))
