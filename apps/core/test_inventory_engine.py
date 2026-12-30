"""Inventory engine tests: costing, batches, reservations, transfers, audits and sales integration."""

from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.accounting import services as accounting
from apps.accounts.models import Role, User
from apps.audit.models import ActivityLog
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError, InsufficientStockError
from apps.core.models import DomainEvent
from apps.customers.models import Customer
from apps.inventory import services as inventory
from apps.inventory.models import Product, StockItem, StockMove, StockReservation, StockTransfer
from apps.sales import services as sales_services
from apps.sales.models import SalesInvoice, SalesInvoiceItem
from apps.warehouse.models import Warehouse


class InventoryEngineTests(TestCase):
    def setUp(self):
        Role.ensure_defaults()
        self.company = Company.objects.create(name="Stock Engine Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.other = Warehouse.all_objects.create(company=self.company, name="Annex", code="WH-002")
        self.admin = User.objects.create_user(
            email="stockadmin@inventory.test",
            password="Str0ngPass!234",
            first_name="Stock",
            company=self.company,
            role=Role.get_default("administrator"),
        )
        self.product = Product.all_objects.create(
            company=self.company,
            sku="BOLT",
            name="Bolt",
            cost_price=Decimal("2.50"),
            sale_price=Decimal("5.00"),
            reorder_level=Decimal("1"),
        )

    def test_weighted_average_receiving_and_issue_cost_with_audit_trail(self):
        first = inventory.receive_stock(
            self.product, self.warehouse, 10, Decimal("10.00"), reference="RCV-1", user=self.admin
        )
        self.assertEqual(first.move_type, "in")
        self.assertEqual(first.unit_cost, Decimal("10.00"))
        second = inventory.receive_stock(
            self.product, self.warehouse, 10, Decimal("20.00"), reference="RCV-2", user=self.admin
        )
        item = StockItem.all_objects.get(company=self.company, product=self.product, warehouse=self.warehouse)
        self.assertEqual(item.quantity, Decimal("20.00"))
        self.assertEqual(item.unit_cost, Decimal("15.00"))
        self.assertEqual(inventory.stock_valuation(self.company)["total_value"], Decimal("300.00"))

        issue = inventory.issue_stock(self.product, self.warehouse, 5, reference="ISS-1", user=self.admin)
        self.assertEqual(issue.move_type, "out")
        self.assertEqual(issue.unit_cost, Decimal("15.00"))
        self.assertEqual(issue.created_by_id, self.admin.pk)
        self.assertEqual(issue.reference, "ISS-1")
        self.assertIsNotNone(issue.moved_at)
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("15.00"))
        self.assertEqual(inventory.stock_valuation(self.company)["total_value"], Decimal("225.00"))
        self.assertTrue(
            ActivityLog.all_objects.filter(
                company=self.company, document_ref="ISS-1", action="post"
            ).exists()
        )
        self.assertTrue(
            DomainEvent.all_objects.filter(
                company=self.company,
                event_type="inventory.stock_moved",
                idempotency_key=f"stockmove:{issue.pk}:created",
            ).exists()
        )
        event = DomainEvent.all_objects.get(idempotency_key=f"stockmove:{issue.pk}:created")
        self.assertEqual(event.payload["product_id"], self.product.pk)
        self.assertEqual(event.payload["warehouse_id"], self.warehouse.pk)
        self.assertEqual(event.payload["move_type"], "out")
        self.assertEqual(event.payload["quantity"], "5.00")
        self.assertEqual(event.payload["unit_cost"], "15.00")
        self.assertEqual(event.payload["user_id"], self.admin.pk)
        self.assertTrue(second.pk)

    def test_fefo_and_fifo_costing(self):
        soon = timezone.localdate() + timedelta(days=10)
        late = timezone.localdate() + timedelta(days=60)
        inventory.receive_stock(self.product, self.warehouse, 5, Decimal("20.00"), batch_number="B-SOON", expiry_date=soon)
        inventory.receive_stock(self.product, self.warehouse, 5, Decimal("40.00"), batch_number="B-LATE", expiry_date=late)
        fefo_move = inventory.issue_stock(self.product, self.warehouse, 6, reference="FEFO-1")
        self.assertEqual(fefo_move.unit_cost, Decimal("23.33"))
        remaining = dict(
            StockItem.all_objects.filter(product=self.product, warehouse=self.warehouse).values_list("batch_number", "quantity")
        )
        self.assertEqual(remaining, {"B-LATE": Decimal("4.00")})

        product = Product.all_objects.create(
            company=self.company, sku="NUT", name="Nut", cost_price=Decimal("0.00"), sale_price=Decimal("3.00")
        )
        inventory.receive_stock(product, self.warehouse, 5, Decimal("10.00"), batch_number="L1")
        inventory.receive_stock(product, self.warehouse, 5, Decimal("30.00"), batch_number="L2")
        fifo_move = inventory.issue_stock(product, self.warehouse, 6, reference="FIFO-1", costing_method="fifo")
        self.assertEqual(fifo_move.unit_cost, Decimal("13.33"))
        remaining_fifo = dict(
            StockItem.all_objects.filter(product=product, warehouse=self.warehouse).values_list("batch_number", "quantity")
        )
        self.assertEqual(remaining_fifo, {"L2": Decimal("4.00")})

    def test_reservations_reduce_available_and_are_fulfilled_or_released(self):
        inventory.receive_stock(self.product, self.warehouse, 10, Decimal("4.00"), reference="OPEN")
        reservation = inventory.reserve_stock(
            self.product,
            self.warehouse,
            4,
            reference="SO-1",
            source_type="sales.SalesOrder",
            source_id="7",
            expires_at=timezone.now() + timedelta(hours=1),
            user=self.admin,
        )
        self.assertEqual(reservation.status, "active")
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("10.00"))
        self.assertEqual(inventory.reserved_stock(self.product, self.warehouse), Decimal("4.00"))
        self.assertEqual(inventory.available_stock(self.product, self.warehouse), Decimal("6.00"))

        with self.assertRaises(InsufficientStockError):
            inventory.issue_stock(self.product, self.warehouse, 7, reference="SALE-TOO-BIG")
        sale_move = inventory.issue_stock(self.product, self.warehouse, 6, reference="SALE-1")
        self.assertEqual(sale_move.quantity, Decimal("6.00"))
        self.assertEqual(inventory.available_stock(self.product, self.warehouse), Decimal("0.00"))
        with self.assertRaises(InsufficientStockError):
            inventory.issue_stock(self.product, self.warehouse, 1, reference="SALE-2")

        fulfilled_move = inventory.fulfill_reservation(reservation, reference="SO-1", user=self.admin)
        reservation.refresh_from_db()
        self.assertEqual(fulfilled_move.quantity, Decimal("4.00"))
        self.assertEqual(fulfilled_move.reference, "SO-1")
        self.assertEqual(reservation.status, "fulfilled")
        self.assertIsNotNone(reservation.fulfilled_at)
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("0.00"))
        self.assertEqual(inventory.reserved_stock(self.product, self.warehouse), Decimal("0.00"))
        with self.assertRaises(BusinessRuleError):
            inventory.fulfill_reservation(reservation)

        inventory.receive_stock(self.product, self.warehouse, 5, Decimal("4.00"), reference="RESTOCK")
        second = inventory.reserve_stock(self.product, self.warehouse, 3, reference="SO-2", user=self.admin)
        with self.assertRaises(InsufficientStockError):
            inventory.reserve_stock(self.product, self.warehouse, 3, reference="SO-3")
        released = inventory.release_reservation(second, user=self.admin, notes="Customer cancelled")
        self.assertEqual(released.status, "released")
        self.assertIsNotNone(released.released_at)
        self.assertEqual(inventory.reserved_stock(self.product, self.warehouse), Decimal("0.00"))
        self.assertEqual(inventory.available_stock(self.product, self.warehouse), Decimal("5.00"))
        with self.assertRaises(BusinessRuleError):
            inventory.release_reservation(second)

    def test_expired_reservations_do_not_block_stock(self):
        inventory.receive_stock(self.product, self.warehouse, 10, Decimal("1.00"), reference="OPEN")
        past = timezone.now() - timedelta(minutes=5)
        reservation = inventory.reserve_stock(self.product, self.warehouse, 3, reference="EXP-1", expires_at=past)
        self.assertEqual(inventory.reserved_stock(self.product, self.warehouse), Decimal("0.00"))
        self.assertEqual(inventory.available_stock(self.product, self.warehouse), Decimal("10.00"))
        self.assertEqual(inventory.expire_reservations(company=self.company), 1)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, "expired")
        self.assertIsNotNone(reservation.released_at)

        still_expired = inventory.reserve_stock(self.product, self.warehouse, 2, reference="EXP-2", expires_at=past)
        with self.assertRaisesMessage(BusinessRuleError, "expired"):
            inventory.fulfill_reservation(still_expired)
        still_expired.refresh_from_db()
        self.assertEqual(still_expired.status, "expired")
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("10.00"))

    def test_adjust_stock_positive_negative_and_rejections(self):
        inventory.receive_stock(self.product, self.warehouse, 5, Decimal("10.00"), batch_number="B1")
        added = inventory.adjust_stock(
            self.product,
            self.warehouse,
            3,
            unit_cost=Decimal("12.00"),
            batch_number="B1",
            reference="ADJ-1",
            reason="Stock count found",
            user=self.admin,
        )
        self.assertEqual(added.move_type, "adjustment")
        self.assertEqual(added.quantity, Decimal("3.00"))
        item = StockItem.all_objects.get(product=self.product, warehouse=self.warehouse, batch_number="B1")
        self.assertEqual(item.quantity, Decimal("8.00"))
        self.assertEqual(item.unit_cost, Decimal("10.75"))

        removed = inventory.adjust_stock(
            self.product, self.warehouse, -2, batch_number="B1", reference="ADJ-2", reason="Damaged", user=self.admin
        )
        self.assertEqual(removed.move_type, "adjustment")
        self.assertEqual(removed.quantity, Decimal("2.00"))
        self.assertEqual(removed.unit_cost, Decimal("10.75"))
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("6.00"))
        self.assertEqual(inventory.stock_valuation(self.company)["total_value"], Decimal("64.50"))

        with self.assertRaises(InsufficientStockError):
            inventory.adjust_stock(self.product, self.warehouse, -100, batch_number="B1")
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("6.00"))
        with self.assertRaises(BusinessRuleError):
            inventory.adjust_stock(self.product, self.warehouse, 0)

    def test_transfer_is_one_movement_at_actual_cost_and_draft_completion(self):
        inventory.receive_stock(self.product, self.warehouse, 5, Decimal("10.00"), reference="OPEN")
        move = inventory.transfer_stock(
            self.product, self.warehouse, self.other, 3, reference="TR-1", user=self.admin
        )
        self.assertEqual(move.move_type, "transfer")
        self.assertEqual(move.warehouse_id, self.warehouse.pk)
        self.assertEqual(move.destination_warehouse_id, self.other.pk)
        self.assertEqual(move.quantity, Decimal("3.00"))
        self.assertEqual(move.unit_cost, Decimal("10.00"))
        self.assertEqual(move.reference, "TR-1")
        self.assertEqual(move.created_by_id, self.admin.pk)
        self.assertIsNotNone(move.moved_at)
        self.assertEqual(StockMove.all_objects.filter(product=self.product, move_type="transfer").count(), 1)
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("2.00"))
        self.assertEqual(inventory.stock_on_hand(self.product, self.other), Decimal("3.00"))
        destination_item = StockItem.all_objects.get(product=self.product, warehouse=self.other)
        self.assertEqual(destination_item.unit_cost, Decimal("10.00"))
        self.assertEqual(inventory.stock_valuation(self.company)["total_value"], Decimal("50.00"))

        with self.assertRaises(InsufficientStockError):
            inventory.transfer_stock(self.product, self.warehouse, self.other, 9, reference="TR-BIG")
        with self.assertRaises(BusinessRuleError):
            inventory.transfer_stock(self.product, self.warehouse, self.warehouse, 1, reference="TR-SAME")

        draft = StockTransfer.all_objects.create(
            company=self.company,
            product=self.product,
            from_warehouse=self.other,
            to_warehouse=self.warehouse,
            quantity=Decimal("1.00"),
        )
        completed = inventory.complete_stock_transfer(draft, user=self.admin)
        self.assertEqual(completed.status, "completed")
        self.assertIsNotNone(completed.completed_at)
        draft.refresh_from_db()
        self.assertEqual(draft.status, "completed")
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("3.00"))
        self.assertEqual(inventory.stock_on_hand(self.product, self.other), Decimal("2.00"))
        self.assertEqual(StockMove.all_objects.filter(product=self.product, move_type="transfer_out").count(), 1)
        self.assertEqual(StockMove.all_objects.filter(product=self.product, move_type="transfer_in").count(), 1)
        with self.assertRaises(BusinessRuleError):
            inventory.complete_stock_transfer(draft, user=self.admin)

    def test_transfer_in_transit_until_received(self):
        inventory.receive_stock(self.product, self.warehouse, 5, Decimal("10.00"), reference="OPEN")
        transfer = StockTransfer.all_objects.create(
            company=self.company,
            product=self.product,
            from_warehouse=self.warehouse,
            to_warehouse=self.other,
            quantity=Decimal("3.00"),
        )
        dispatched = inventory.dispatch_stock_transfer(transfer, user=self.admin)
        self.assertEqual(dispatched.status, "in_transit")
        self.assertIsNotNone(dispatched.dispatched_at)
        self.assertEqual(dispatched.unit_cost, Decimal("10.00"))
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("2.00"))
        self.assertEqual(inventory.stock_on_hand(self.product, self.other), Decimal("0.00"))
        out_move = StockMove.all_objects.get(product=self.product, move_type="transfer_out")
        self.assertEqual(out_move.destination_warehouse_id, self.other.pk)
        self.assertEqual(out_move.reason, f"Transfer {transfer.number} dispatched from {self.warehouse.code} to {self.other.code}")
        with self.assertRaises(BusinessRuleError):
            inventory.dispatch_stock_transfer(transfer, user=self.admin)
        completed = inventory.receive_stock_transfer(transfer, user=self.admin)
        self.assertEqual(completed.status, "completed")
        self.assertIsNotNone(completed.completed_at)
        self.assertEqual(inventory.stock_on_hand(self.product, self.other), Decimal("3.00"))
        self.assertEqual(StockItem.all_objects.get(product=self.product, warehouse=self.other).unit_cost, Decimal("10.00"))
        self.assertEqual(StockMove.all_objects.get(product=self.product, move_type="transfer_in").reason, f"Transfer {transfer.number} received at {self.other.code}")
        with self.assertRaises(BusinessRuleError):
            inventory.receive_stock_transfer(transfer, user=self.admin)

    def test_every_movement_has_a_reason_and_new_types(self):
        stock_in = inventory.receive_stock(self.product, self.warehouse, 10, Decimal("4.00"), reference="GRN-1")
        self.assertEqual(stock_in.reason, "Goods received")
        damaged = inventory.issue_stock(
            self.product, self.warehouse, 2, reference="DMG-1", user=self.admin, move_type="damaged", reason="Crushed in storage"
        )
        self.assertEqual(damaged.move_type, "damaged")
        self.assertEqual(damaged.reason, "Crushed in storage")
        self.assertEqual(inventory.stock_on_hand(self.product, self.warehouse), Decimal("8.00"))
        with self.assertRaises(BusinessRuleError):
            inventory.receive_stock(self.product, self.warehouse, 1, move_type="not_a_type")

    def test_movement_history_cannot_be_changed_or_deleted(self):
        move = inventory.receive_stock(self.product, self.warehouse, 5, Decimal("10.00"), reference="OPEN")
        move.quantity = Decimal("99.00")
        with self.assertRaises(BusinessRuleError):
            move.save()
        with self.assertRaises(BusinessRuleError):
            move.delete()
        with self.assertRaises(BusinessRuleError):
            StockMove.all_objects.filter(pk=move.pk).update(quantity=Decimal("99.00"))
        with self.assertRaises(BusinessRuleError):
            StockMove.all_objects.filter(pk=move.pk).delete()
        self.assertEqual(StockMove.all_objects.get(pk=move.pk).quantity, Decimal("5.00"))

    def test_warehouse_balances_and_valuation(self):
        inventory.receive_stock(self.product, self.warehouse, 10, Decimal("5.00"), reference="OPEN-MAIN")
        inventory.receive_stock(self.product, self.other, 4, Decimal("7.00"), reference="OPEN-ANNEX")
        inventory.reserve_stock(self.product, self.warehouse, 3, reference="SO-1", user=self.admin)
        rows = {row["warehouse_code"]: row for row in inventory.warehouse_balances(self.company)}
        self.assertEqual(set(rows), {"WH-001", "WH-002"})
        main = rows["WH-001"]
        self.assertEqual(main["product"], "Bolt")
        self.assertEqual(main["sku"], "BOLT")
        self.assertEqual(main["on_hand"], Decimal("10.00"))
        self.assertEqual(main["reserved"], Decimal("3.00"))
        self.assertEqual(main["available"], Decimal("7.00"))
        self.assertEqual(main["unit_cost"], Decimal("5.00"))
        self.assertEqual(main["value"], Decimal("50.00"))
        other = rows["WH-002"]
        self.assertEqual(other["on_hand"], Decimal("4.00"))
        self.assertEqual(other["reserved"], Decimal("0.00"))
        self.assertEqual(other["available"], Decimal("4.00"))
        self.assertEqual(other["unit_cost"], Decimal("7.00"))
        self.assertEqual(other["value"], Decimal("28.00"))
        valuation = inventory.stock_valuation(self.company)
        self.assertEqual(valuation["total_value"], Decimal("78.00"))
        self.assertEqual(len(valuation["rows"]), 2)
        main_only = inventory.warehouse_balances(self.company, self.other)
        self.assertEqual(len(main_only), 1)
        self.assertEqual(main_only[0]["warehouse_code"], "WH-002")

    def test_weighted_average_cost_flows_into_sales_cogs(self):
        customer = Customer.all_objects.create(company=self.company, name="Buyer Ltd")
        product = Product.all_objects.create(
            company=self.company,
            sku="WIDGET",
            name="Widget",
            cost_price=Decimal("60.00"),
            sale_price=Decimal("100.00"),
            tax_rate=Decimal("10.00"),
        )
        inventory.receive_stock(product, self.warehouse, 10, Decimal("60.00"), reference="PO-1", user=self.admin)
        inventory.receive_stock(product, self.warehouse, 10, Decimal("80.00"), reference="PO-2", user=self.admin)
        item = StockItem.all_objects.get(product=product, warehouse=self.warehouse)
        self.assertEqual(item.unit_cost, Decimal("70.00"))
        invoice = SalesInvoice.all_objects.create(
            company=self.company,
            customer=customer,
            invoice_date=date(2026, 2, 1),
            due_date=date(2026, 3, 1),
            warehouse=self.warehouse,
        )
        SalesInvoiceItem.all_objects.create(
            company=self.company,
            invoice=invoice,
            product=product,
            description="Widget",
            quantity=2,
            unit_price=Decimal("100.00"),
            tax_rate=Decimal("10.00"),
        )
        sales_services.recalc_sales_invoice(invoice)
        sales_services.post_sales_invoice(invoice, self.admin)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, "posted")
        self.assertTrue(invoice.journal_entry.is_balanced)
        cogs = Decimal("0.00")
        stock_credit = Decimal("0.00")
        for line in invoice.journal_entry.lines.select_related("account"):
            if line.account.code == "5000":
                cogs += line.debit
            if line.account.code == "1200":
                stock_credit += line.credit
        self.assertEqual(cogs, Decimal("140.00"))
        self.assertEqual(stock_credit, Decimal("140.00"))
        self.assertEqual(accounting.profit_and_loss(self.company)["total_expense"], Decimal("140.00"))
        self.assertTrue(accounting.trial_balance(self.company)["balanced"])
        self.assertEqual(inventory.stock_on_hand(product, self.warehouse), Decimal("18.00"))
        self.assertEqual(inventory.stock_valuation(self.company)["total_value"], Decimal("1260.00"))
        out_move = StockMove.all_objects.get(product=product, move_type="sale")
        self.assertEqual(out_move.unit_cost, Decimal("70.00"))
        self.assertEqual(out_move.reason, f"Sale invoice {invoice.number}")
