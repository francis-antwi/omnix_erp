"""Tests for the stock entry workflows: add, set level, adjust and transfer."""

from datetime import date
from decimal import Decimal
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError, InsufficientStockError
from apps.inventory import services
from apps.inventory.models import Product, ProductCategory, StockItem, StockMove, StockTransfer
from apps.warehouse.models import Warehouse


class StockWorkflowTests(TestCase):
    """Stock entry points: add, set level, adjust, transfer and audit trail."""

    def setUp(self):
        Role.ensure_defaults()
        self.company = Company.objects.create(name="Flow Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.other = Warehouse.all_objects.create(company=self.company, name="Annex", code="WH-002")
        self.product = Product.all_objects.create(company=self.company, sku="FLW-1", name="Flow Bolt", cost_price=Decimal("2.50"), sale_price=Decimal("5.00"))
        self.batched = Product.all_objects.create(company=self.company, sku="FLB-1", name="Flow Medicine", track_batches=True)
        self.service = Product.all_objects.create(company=self.company, sku="FLS-1", name="Flow Service", product_type="service")
        self.user = User.objects.create_user(email="flow@stock.test", password="Str0ngPass!234", company=self.company, role=Role.get_default("administrator"))

    def test_add_stock_creates_balance_and_receipt_movement(self):
        move = services.add_stock_entry(self.product, self.warehouse, 5, unit_cost=Decimal("2.75"), reference="GRN-1", notes="First delivery", user=self.user)
        self.assertEqual(move.move_type, "in")
        self.assertEqual(move.quantity_before, Decimal("0.00"))
        self.assertEqual(move.quantity_after, Decimal("5.00"))
        self.assertEqual(move.quantity_change, Decimal("5.00"))
        self.assertEqual(move.reference, "GRN-1")
        self.assertEqual(move.notes, "First delivery")
        self.assertEqual(services.stock_position(self.product, self.warehouse), {"on_hand": Decimal("5.00"), "reserved": Decimal("0.00"), "available": Decimal("5.00")})
        item = StockItem.all_objects.get(company=self.company, product=self.product, warehouse=self.warehouse)
        self.assertEqual(item.unit_cost, Decimal("2.75"))
        second = services.add_stock_entry(self.product, self.warehouse, 7, user=self.user)
        self.assertEqual(second.quantity_before, Decimal("5.00"))
        self.assertEqual(second.quantity_after, Decimal("12.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("12.00"))
        self.assertEqual(StockMove.all_objects.filter(product=self.product).count(), 2)
        with self.assertRaises(BusinessRuleError):
            services.add_stock_entry(self.product, self.warehouse, 0)
        with self.assertRaises(BusinessRuleError):
            services.add_stock_entry(self.product, self.warehouse, -3)

    def test_service_product_cannot_hold_stock(self):
        for call in (
            lambda: services.add_stock_entry(self.service, self.warehouse, 1),
            lambda: services.set_stock_level_entry(self.service, self.warehouse, 1),
            lambda: services.adjust_stock_entry(self.service, self.warehouse, "increase", 1, reason="Count"),
            lambda: services.transfer_stock_entry(self.service, self.warehouse, self.other, 1),
        ):
            with self.assertRaisesMessage(BusinessRuleError, "Service products do not hold physical stock."):
                call()
        self.assertEqual(StockItem.all_objects.filter(company=self.company, product=self.service).count(), 0)

    def test_set_stock_level_records_signed_difference_and_never_overwrites(self):
        up = services.set_stock_level_entry(self.product, self.warehouse, 10, reference="COUNT-1", notes="Count", user=self.user)
        self.assertEqual(up.move_type, "adjustment")
        self.assertEqual(up.quantity_change, Decimal("10.00"))
        down = services.set_stock_level_entry(self.product, self.warehouse, 4, reference="COUNT-2", user=self.user)
        self.assertEqual(down.quantity_change, Decimal("-6.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("4.00"))
        self.assertIsNone(services.set_stock_level_entry(self.product, self.warehouse, 4))
        services.set_stock_level_entry(self.product, self.warehouse, 0, user=self.user)
        self.assertEqual(StockItem.all_objects.filter(company=self.company, product=self.product).count(), 0)
        self.assertEqual(StockMove.all_objects.filter(product=self.product).count(), 3)
        with self.assertRaises(BusinessRuleError):
            services.set_stock_level_entry(self.product, self.warehouse, -1)

    def test_adjust_increase_and_decrease_with_reason(self):
        services.add_stock_entry(self.product, self.warehouse, 10, user=self.user)
        inc = services.adjust_stock_entry(self.product, self.warehouse, "increase", 3, reason="Found stock", reference="ADJ-1", user=self.user)
        self.assertEqual(inc.move_type, "adjustment")
        self.assertEqual((inc.quantity_before, inc.quantity_after), (Decimal("10.00"), Decimal("13.00")))
        self.assertEqual(inc.reason, "Found stock")
        dec = services.adjust_stock_entry(self.product, self.warehouse, "decrease", 2, reason="Damaged", user=self.user)
        self.assertEqual((dec.quantity_before, dec.quantity_after), (Decimal("13.00"), Decimal("11.00")))
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("11.00"))
        with self.assertRaises(InsufficientStockError):
            services.adjust_stock_entry(self.product, self.warehouse, "decrease", 50, reason="Too much", user=self.user)
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("11.00"))
        with self.assertRaises(BusinessRuleError):
            services.adjust_stock_entry(self.product, self.warehouse, "bogus", 1, reason="Bad")
        with self.assertRaises(BusinessRuleError):
            services.adjust_stock_entry(self.product, self.warehouse, "increase", 0, reason="Zero")

    def test_negative_adjustment_needs_company_setting(self):
        services.add_stock_entry(self.product, self.warehouse, 5, user=self.user)
        with self.assertRaises(InsufficientStockError):
            services.adjust_stock_entry(self.product, self.warehouse, "decrease", 8, reason="Shrinkage", user=self.user)
        self.company.allow_negative_stock = True
        self.company.save(update_fields=["allow_negative_stock"])
        move = services.adjust_stock_entry(self.product, self.warehouse, "decrease", 8, reason="Shrinkage", user=self.user)
        self.assertEqual(move.quantity_after, Decimal("-3.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("-3.00"))

    def test_batch_tracking_rules(self):
        with self.assertRaisesMessage(BusinessRuleError, "Batch number is required"):
            services.add_stock_entry(self.batched, self.warehouse, 5, user=self.user)
        with self.assertRaisesMessage(BusinessRuleError, "Batch number is required"):
            services.set_stock_level_entry(self.batched, self.warehouse, 5, user=self.user)
        with self.assertRaisesMessage(BusinessRuleError, "Batch number is required"):
            services.adjust_stock_entry(self.batched, self.warehouse, "increase", 5, reason="Count", user=self.user)
        services.add_stock_entry(self.batched, self.warehouse, 5, batch_number="B-1", expiry_date=date(2027, 1, 31), user=self.user)
        services.add_stock_entry(self.batched, self.warehouse, 4, batch_number="B-2", user=self.user)
        self.assertEqual(StockItem.all_objects.filter(company=self.company, product=self.batched).count(), 2)
        with self.assertRaisesMessage(BusinessRuleError, "Batch number is required"):
            services.transfer_stock_entry(self.batched, self.warehouse, self.other, 1)

    def test_transfer_moves_stock_and_keeps_batch_and_expiry(self):
        services.add_stock_entry(self.batched, self.warehouse, 6, batch_number="B-1", expiry_date=date(2027, 1, 31), unit_cost=Decimal("3.00"), user=self.user)
        transfer = services.transfer_stock_entry(self.batched, self.warehouse, self.other, 2, batch_number="B-1", reference="TR-1", notes="Move to annex", user=self.user)
        self.assertEqual(transfer.status, "completed")
        self.assertEqual(transfer.batch_number, "B-1")
        self.assertEqual(transfer.reference, "TR-1")
        self.assertEqual(services.stock_on_hand(self.batched, self.warehouse), Decimal("4.00"))
        self.assertEqual(services.stock_on_hand(self.batched, self.other), Decimal("2.00"))
        dest = StockItem.all_objects.get(company=self.company, product=self.batched, warehouse=self.other, batch_number="B-1")
        self.assertEqual(dest.quantity, Decimal("2.00"))
        self.assertEqual(dest.expiry_date, date(2027, 1, 31))
        moves = StockMove.all_objects.filter(company=self.company, product=self.batched, move_type__in=["transfer_out", "transfer_in"])
        self.assertEqual(moves.count(), 2)
        self.assertEqual(set(moves.values_list("move_type", flat=True)), {"transfer_out", "transfer_in"})
        out = moves.get(move_type="transfer_out")
        self.assertEqual((out.quantity_before, out.quantity_after), (Decimal("6.00"), Decimal("4.00")))
        inc = moves.get(move_type="transfer_in")
        self.assertEqual((inc.quantity_before, inc.quantity_after), (Decimal("0.00"), Decimal("2.00")))
        self.assertEqual(inc.batch_number, "B-1")

    def test_transfer_rejects_same_warehouse_and_insufficient_stock(self):
        services.add_stock_entry(self.product, self.warehouse, 3, user=self.user)
        with self.assertRaisesMessage(BusinessRuleError, "Source and destination warehouses must differ."):
            services.transfer_stock_entry(self.product, self.warehouse, self.warehouse, 1)
        with self.assertRaises(InsufficientStockError):
            services.transfer_stock_entry(self.product, self.warehouse, self.other, 5)
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("3.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.other), Decimal("0.00"))
        self.assertEqual(StockTransfer.all_objects.filter(company=self.company).count(), 0)
        with self.assertRaises(BusinessRuleError):
            services.transfer_stock_entry(self.product, self.warehouse, self.other, 0)

    def test_transfer_is_atomic_on_failure(self):
        services.add_stock_entry(self.product, self.warehouse, 5, user=self.user)
        with mock.patch("apps.core.inventory_engine.receive_stock_transfer", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                services.transfer_stock_entry(self.product, self.warehouse, self.other, 2, user=self.user)
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("5.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.other), Decimal("0.00"))
        self.assertEqual(StockTransfer.all_objects.filter(company=self.company).count(), 0)

    def test_movements_are_immutable(self):
        move = services.add_stock_entry(self.product, self.warehouse, 2, user=self.user)
        original = move.reason
        move.reason = "Edited"
        with self.assertRaisesMessage(BusinessRuleError, "cannot be changed"):
            move.save()
        with self.assertRaisesMessage(BusinessRuleError, "cannot be deleted"):
            move.delete()
        with self.assertRaisesMessage(BusinessRuleError, "cannot be changed"):
            StockMove.all_objects.filter(pk=move.pk).update(reason="Bulk edit")
        self.assertEqual(StockMove.all_objects.get(pk=move.pk).reason, original)

    def test_tenant_isolation_of_stock_entries(self):
        other_company = Company.objects.create(name="Other Flow Co")
        provision_company(other_company)
        foreign_warehouse = Warehouse.all_objects.get(company=other_company, code="WH-001")
        with self.assertRaisesMessage(BusinessRuleError, "Warehouse belongs to a different company."):
            services.add_stock_entry(self.product, foreign_warehouse, 1)
        services.add_stock_entry(self.product, self.warehouse, 2, user=self.user)
        self.assertEqual(StockItem.all_objects.filter(company=other_company).count(), 0)
        self.assertEqual(StockMove.all_objects.filter(company=other_company).count(), 0)
        foreign_transfer = Warehouse.all_objects.create(company=other_company, name="Foreign Annex", code="WH-009")
        with self.assertRaisesMessage(BusinessRuleError, "Warehouse belongs to a different company."):
            services.transfer_stock_entry(self.product, self.warehouse, foreign_transfer, 1)


class StockWebViewTests(TestCase):
    """Stock pages: list, filters, form pages and messages."""

    def setUp(self):
        Role.ensure_defaults()
        self.company = Company.objects.create(name="Web Stock Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.other = Warehouse.all_objects.create(company=self.company, name="Annex", code="WH-002")
        self.category = ProductCategory.all_objects.create(company=self.company, name="Fasteners")
        self.product = Product.all_objects.create(company=self.company, sku="WEB-1", name="Web Bolt", barcode="BC-WEB-1", category=self.category, reorder_level=Decimal("5"))
        self.batched = Product.all_objects.create(company=self.company, sku="WEB-B", name="Web Medicine", track_batches=True)
        self.small = Product.all_objects.create(company=self.company, sku="WEB-S", name="Web Small", reorder_level=Decimal("20"))
        self.user = User.objects.create_user(email="web@stock.test", password="Str0ngPass!234", company=self.company, role=Role.get_default("administrator"))
        self.client.force_login(self.user)

    def test_stock_list_filters_and_columns(self):
        services.add_stock_entry(self.product, self.warehouse, 10, unit_cost=Decimal("2.00"))
        services.add_stock_entry(self.small, self.warehouse, 3, unit_cost=Decimal("2.00"))
        services.add_stock_entry(self.batched, self.other, 4, batch_number="B-1")
        response = self.client.get(reverse("inventory_stock_list"))
        self.assertEqual(response.status_code, 200)
        for text in ("WEB-1", "WEB-B", "Add Stock", "Set Stock Level", "Adjust Stock", "Transfer Stock", "Import Stock Levels", "View Stock Movements"):
            self.assertContains(response, text)
        by_search = self.client.get(reverse("inventory_stock_list"), {"q": "BC-WEB-1"})
        self.assertContains(by_search, "WEB-1")
        self.assertNotContains(by_search, "WEB-B")
        by_warehouse = self.client.get(reverse("inventory_stock_list"), {"warehouse": self.other.pk})
        self.assertContains(by_warehouse, "WEB-B")
        self.assertNotContains(by_warehouse, "WEB-1")
        by_category = self.client.get(reverse("inventory_stock_list"), {"category": self.category.pk})
        self.assertContains(by_category, "WEB-1")
        self.assertNotContains(by_category, "WEB-S")
        low_only = self.client.get(reverse("inventory_stock_list"), {"low": "1"})
        self.assertContains(low_only, "WEB-S")
        self.assertNotContains(low_only, "WEB-1")
        by_batch = self.client.get(reverse("inventory_stock_list"), {"batch": "B-1"})
        self.assertContains(by_batch, "WEB-B")
        self.assertNotContains(by_batch, "WEB-S")

    def test_stock_form_pages_load_and_show_success_messages(self):
        services.add_stock_entry(self.product, self.warehouse, 8)
        for name in ("inventory_stock_add", "inventory_stock_set_level", "inventory_stock_adjust", "inventory_stock_transfer"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200, name)
        response = self.client.post(reverse("inventory_stock_add"), {"product": "Web Bolt", "warehouse": self.warehouse.pk, "quantity": "2"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("inventory_stock_list"))
        page = self.client.get(response["Location"])
        self.assertContains(page, "Added 2.00")
        self.assertContains(page, "Quantity on hand is now 10.00")

    def test_stock_post_errors_are_shown_as_form_errors(self):
        page = self.client.get(reverse("inventory_stock_set_level"))
        self.assertEqual(page.status_code, 200)
        response = self.client.post(reverse("inventory_stock_set_level"), {"product": "WEB-1", "warehouse": self.warehouse.pk, "quantity": "5"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("5.00"))
        bad = self.client.post(reverse("inventory_stock_add"), {"product": "NOPE", "warehouse": self.warehouse.pk, "quantity": "1"})
        self.assertEqual(bad.status_code, 200)
        self.assertContains(bad, "No product in this company matches")
        missing_batch = self.client.post(reverse("inventory_stock_add"), {"product": "WEB-B", "warehouse": self.warehouse.pk, "quantity": "1"})
        self.assertEqual(missing_batch.status_code, 200)
        self.assertContains(missing_batch, "Batch number is required")
        same = self.client.post(reverse("inventory_stock_transfer"), {"product": "WEB-1", "from_warehouse": self.warehouse.pk, "to_warehouse": self.warehouse.pk, "quantity": "1"})
        self.assertEqual(same.status_code, 200)
        self.assertContains(same, "Destination warehouse must be different from the source warehouse")

    def test_adjust_and_transfer_posts(self):
        services.add_stock_entry(self.product, self.warehouse, 10, user=self.user)
        response = self.client.post(reverse("inventory_stock_adjust"), {"product": "WEB-1", "warehouse": self.warehouse.pk, "adjustment_type": "decrease", "quantity": "4", "reason": "Damaged", "reference": "ADJ-9"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("6.00"))
        move = StockMove.all_objects.filter(company=self.company, move_type="adjustment").get()
        self.assertEqual((move.quantity_before, move.quantity_after), (Decimal("10.00"), Decimal("6.00")))
        self.assertEqual(move.reason, "Damaged")
        response = self.client.post(reverse("inventory_stock_transfer"), {"product": "WEB-1", "from_warehouse": self.warehouse.pk, "to_warehouse": self.other.pk, "quantity": "2", "reference": "TR-9"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("4.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.other), Decimal("2.00"))
        response = self.client.post(reverse("inventory_stock_transfer"), {"product": "WEB-1", "from_warehouse": self.warehouse.pk, "to_warehouse": self.other.pk, "quantity": "99"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Insufficient stock")

    def test_movements_page_lists_movements_and_filters(self):
        services.add_stock_entry(self.product, self.warehouse, 5, reference="REF-A", user=self.user)
        services.adjust_stock_entry(self.product, self.warehouse, "decrease", 2, reason="Damaged", reference="REF-B", user=self.user)
        page = self.client.get(reverse("inventory_stock_movements"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "REF-A")
        self.assertContains(page, "REF-B")
        self.assertContains(page, "Damaged")
        by_type = self.client.get(reverse("inventory_stock_movements"), {"move_type": "adjustment"})
        self.assertContains(by_type, "REF-B")
        self.assertNotContains(by_type, "REF-A")
        by_product = self.client.get(reverse("inventory_stock_movements"), {"product": "WEB-1"})
        self.assertEqual(by_product.status_code, 200)
        self.assertContains(by_product, "REF-A")

    def test_stock_actions_require_permission(self):
        reader = User.objects.create_user(email="reader@stock.test", password="Str0ngPass!234", company=self.company, role=Role.get_default("read-only-user"))
        self.client.force_login(reader)
        for name in ("inventory_stock_add", "inventory_stock_set_level", "inventory_stock_adjust", "inventory_stock_transfer"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 403, name)
        self.assertEqual(self.client.get(reverse("inventory_stock_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("inventory_stock_movements")).status_code, 200)


class StockApiActionTests(TestCase):
    """Stock entry API actions: lookup, before/after and filters."""

    def setUp(self):
        Role.ensure_defaults()
        self.company = Company.objects.create(name="API Stock Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.other = Warehouse.all_objects.create(company=self.company, name="Annex", code="WH-002")
        self.product = Product.all_objects.create(company=self.company, sku="API-1", name="API Bolt", barcode="BC-API-1")
        self.user = User.objects.create_user(email="api@stock.test", password="Str0ngPass!234", company=self.company, role=Role.get_default("administrator"))
        self.reader = User.objects.create_user(email="readapi@stock.test", password="Str0ngPass!234", company=self.company, role=Role.get_default("read-only-user"))
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_add_stock_by_sku_or_barcode(self):
        response = self.client.post("/api/v1/inventory/stock/add/", {"product": "API-1", "warehouse": "WH-001", "quantity": "5", "unit_cost": "2.50", "reference": "API-REF", "notes": "From API"}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["move_type"], "in")
        self.assertEqual(Decimal(body["quantity_before"]), Decimal("0.00"))
        self.assertEqual(Decimal(body["quantity_after"]), Decimal("5.00"))
        self.assertEqual(Decimal(body["quantity_change"]), Decimal("5.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("5.00"))
        second = self.client.post("/api/v1/inventory/stock/add/", {"product": "BC-API-1", "warehouse": "Annex", "quantity": "2"}, format="json")
        self.assertEqual(second.status_code, 201, second.content)
        self.assertEqual(services.stock_on_hand(self.product, self.other), Decimal("2.00"))
        bad = self.client.post("/api/v1/inventory/stock/add/", {"product": "NOPE", "warehouse": "WH-001", "quantity": "1"}, format="json")
        self.assertEqual(bad.status_code, 400)
        zero = self.client.post("/api/v1/inventory/stock/add/", {"product": "API-1", "warehouse": "WH-001", "quantity": "0"}, format="json")
        self.assertEqual(zero.status_code, 400)

    def test_set_level_adjust_transfer_and_permission(self):
        self.client.post("/api/v1/inventory/stock/add/", {"product": "API-1", "warehouse": "WH-001", "quantity": "10"}, format="json")
        target = self.client.post("/api/v1/inventory/stock/set-level/", {"product": "API-1", "warehouse": "WH-001", "quantity": "6"}, format="json")
        self.assertEqual(target.status_code, 200, target.content)
        self.assertTrue(target.json()["changed"])
        self.assertEqual(Decimal(target.json()["move"]["quantity_change"]), Decimal("-4.00"))
        same = self.client.post("/api/v1/inventory/stock/set-level/", {"product": "API-1", "warehouse": "WH-001", "quantity": "6"}, format="json")
        self.assertEqual(same.status_code, 200)
        self.assertFalse(same.json()["changed"])
        adjusted = self.client.post("/api/v1/inventory/stock/adjust/", {"product": "API-1", "warehouse": "WH-001", "adjustment_type": "increase", "quantity": "4", "reason": "Found stock"}, format="json")
        self.assertEqual(adjusted.status_code, 201, adjusted.content)
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("10.00"))
        no_reason = self.client.post("/api/v1/inventory/stock/adjust/", {"product": "API-1", "warehouse": "WH-001", "adjustment_type": "decrease", "quantity": "1"}, format="json")
        self.assertEqual(no_reason.status_code, 400)
        transfer = self.client.post("/api/v1/inventory/stock/transfer/", {"product": "API-1", "from_warehouse": "WH-001", "to_warehouse": "WH-002", "quantity": "3", "reference": "API-TR"}, format="json")
        self.assertEqual(transfer.status_code, 201, transfer.content)
        self.assertEqual(transfer.json()["status"], "completed")
        self.assertEqual(services.stock_on_hand(self.product, self.warehouse), Decimal("7.00"))
        self.assertEqual(services.stock_on_hand(self.product, self.other), Decimal("3.00"))
        insufficient = self.client.post("/api/v1/inventory/stock/transfer/", {"product": "API-1", "from_warehouse": "WH-001", "to_warehouse": "WH-002", "quantity": "99"}, format="json")
        self.assertEqual(insufficient.status_code, 400)
        self.client.force_authenticate(user=self.reader)
        denied = self.client.post("/api/v1/inventory/stock/add/", {"product": "API-1", "warehouse": "WH-001", "quantity": "1"}, format="json")
        self.assertEqual(denied.status_code, 403)
        listing = self.client.get("/api/v1/inventory/stock/", {"q": "API-1"})
        self.assertEqual(listing.status_code, 200)
        row = listing.json()["results"][0]
        self.assertEqual(row["product_sku"], "API-1")
        self.assertEqual(Decimal(row["available_quantity"]), Decimal("7.00"))
        self.assertIn("reserved_quantity", row)
        self.assertIn("value", row)

    def test_stock_list_filters_on_api(self):
        self.product.reorder_level = Decimal("20")
        self.product.save(update_fields=["reorder_level"])
        self.client.post("/api/v1/inventory/stock/add/", {"product": "API-1", "warehouse": "WH-001", "quantity": "5"}, format="json")
        low = self.client.get("/api/v1/inventory/stock/", {"low": "1"})
        self.assertEqual(low.status_code, 200)
        self.assertEqual(low.json()["count"], 1)
        expiry = self.client.get("/api/v1/inventory/stock/", {"expiry": "soon"})
        self.assertEqual(expiry.status_code, 200)

    def test_moves_list_is_read_only_and_has_before_after(self):
        self.client.post("/api/v1/inventory/stock/add/", {"product": "API-1", "warehouse": "WH-001", "quantity": "5"}, format="json")
        moves = self.client.get("/api/v1/inventory/moves/")
        self.assertEqual(moves.status_code, 200)
        row = moves.json()["results"][0]
        self.assertEqual(Decimal(row["quantity_before"]), Decimal("0.00"))
        self.assertEqual(Decimal(row["quantity_after"]), Decimal("5.00"))
        self.assertEqual(Decimal(row["quantity_change"]), Decimal("5.00"))
        delete = self.client.delete(f"/api/v1/inventory/moves/{row['id']}/")
        self.assertIn(delete.status_code, (403, 405))
        create = self.client.post("/api/v1/inventory/moves/", {"product": self.product.pk, "warehouse": self.warehouse.pk, "move_type": "in", "quantity": "1"}, format="json")
        self.assertIn(create.status_code, (403, 405))
