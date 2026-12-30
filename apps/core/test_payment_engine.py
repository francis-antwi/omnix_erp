"""Payment engine tests: lifecycle, providers, allocations, refunds, reconciliation and integrations."""

from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.accounting import services as accounting
from apps.accounting.models import JournalEntry
from apps.accounts.models import Role, User
from apps.audit.models import ActivityLog
from apps.billing import services as billing_services
from apps.billing.models import Plan
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core import payment_engine
from apps.core.exceptions import BusinessRuleError
from apps.core.models import DomainEvent, Payment, PaymentAllocation, PaymentRefund
from apps.customers.models import Customer
from apps.inventory import services as inventory
from apps.inventory.models import Product
from apps.pos import services as pos_services
from apps.procurement import services as procurement_services
from apps.procurement.models import PurchaseOrder, PurchaseOrderItem, VendorPayment
from apps.sales import services as sales_services
from apps.sales.models import CustomerPayment, SalesInvoice, SalesInvoiceItem
from apps.suppliers.models import Supplier
from apps.warehouse.models import Warehouse


class PaymentEngineTestCase(TestCase):
    def setUp(self):
        Role.ensure_defaults()
        Plan.ensure_defaults()
        payment_engine.PAYMENT_PROVIDERS.clear()
        self.company = Company.objects.create(name="Payments Co")
        provision_company(self.company)
        self.warehouse = Warehouse.all_objects.get(company=self.company, code="WH-001")
        self.admin = User.objects.create_user(
            email="payadmin@payments.test",
            password="Str0ngPass!234",
            first_name="Pay",
            company=self.company,
            role=Role.get_default("administrator"),
        )
        self.customer = Customer.all_objects.create(company=self.company, name="Buyer Ltd")
        self.supplier = Supplier.all_objects.create(company=self.company, name="Parts Inc")
        self.product = Product.all_objects.create(
            company=self.company,
            sku="W-1",
            name="Widget",
            cost_price=Decimal("60.00"),
            sale_price=Decimal("100.00"),
            tax_rate=Decimal("10.00"),
        )
        inventory.receive_stock(self.product, self.warehouse, 50, Decimal("60.00"), reference="OPEN")

    def tearDown(self):
        payment_engine.PAYMENT_PROVIDERS.clear()

    def _invoice(self, quantity=2, price="100.00", post=True):
        invoice = SalesInvoice.all_objects.create(
            company=self.company,
            customer=self.customer,
            invoice_date=date(2026, 2, 1),
            due_date=date(2026, 3, 1),
            warehouse=self.warehouse,
        )
        SalesInvoiceItem.all_objects.create(
            company=self.company,
            invoice=invoice,
            product=self.product,
            description="Widget",
            quantity=quantity,
            unit_price=Decimal(price),
            tax_rate=Decimal("10.00"),
        )
        sales_services.recalc_sales_invoice(invoice)
        if post:
            sales_services.post_sales_invoice(invoice, self.admin)
        return invoice

    def _account_net(self, entry):
        totals = {}
        for line in entry.lines.select_related("account"):
            code = line.account.code
            totals[code] = totals.get(code, Decimal("0.00")) + (line.debit or Decimal("0.00")) - (line.credit or Decimal("0.00"))
        return totals

    def test_pending_payment_does_not_post_until_verified(self):
        invoice = self._invoice()
        pending = payment_engine.initiate_payment(
            company=self.company,
            amount=Decimal("220.00"),
            method="bank",
            kind="customer_receipt",
            customer=self.customer,
            invoice=invoice,
            source_reference="MANUAL-1",
            user=self.admin,
        )
        self.assertEqual(pending.status, "pending")
        self.assertIsNone(pending.journal_entry)
        invoice.refresh_from_db()
        self.assertEqual(invoice.balance_due, Decimal("220.00"))
        self.assertEqual(PaymentAllocation.all_objects.filter(payment=pending).count(), 0)
        self.assertFalse(JournalEntry.all_objects.filter(company=self.company, reference="MANUAL-1").exists())

        verified = payment_engine.verify_payment(pending, user=self.admin)
        self.assertEqual(verified.status, "verified")
        self.assertIsNotNone(verified.verified_at)
        self.assertEqual(verified.verified_by_id, self.admin.pk)
        self.assertTrue(verified.journal_entry.is_balanced)
        self.assertEqual(verified.journal_entry.source, "sales")
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(invoice.balance_due, Decimal("0.00"))
        allocation = PaymentAllocation.all_objects.get(payment=verified)
        self.assertEqual(allocation.amount, Decimal("220.00"))
        self.assertEqual(verified.amount_allocated, Decimal("220.00"))
        self.assertTrue(accounting.trial_balance(self.company)["balanced"])
        self.assertTrue(
            ActivityLog.all_objects.filter(company=self.company, document_ref=verified.number).exists()
        )
        self.assertTrue(
            DomainEvent.all_objects.filter(
                company=self.company, event_type="payment.verified", idempotency_key=f"payment:{verified.pk}:verified"
            ).exists()
        )

    def test_auto_verify_full_and_partial_payments_mark_invoice_status(self):
        invoice = self._invoice()
        first = payment_engine.record_payment(
            company=self.company,
            amount=Decimal("100.00"),
            method="cash",
            customer=self.customer,
            invoice=invoice,
            source_reference="PAY-A",
            user=self.admin,
        )
        invoice.refresh_from_db()
        self.assertEqual(first.status, "verified")
        self.assertEqual(invoice.status, "partial")
        self.assertEqual(invoice.amount_paid, Decimal("100.00"))
        self.assertEqual(invoice.balance_due, Decimal("120.00"))

        second = payment_engine.record_payment(
            company=self.company,
            amount=Decimal("120.00"),
            method="bank",
            customer=self.customer,
            invoice=invoice,
            source_reference="PAY-B",
            user=self.admin,
        )
        invoice.refresh_from_db()
        self.assertEqual(second.status, "verified")
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(invoice.balance_due, Decimal("0.00"))
        self.assertEqual(set(self._account_net(first.journal_entry).keys()), {"1000", "1100"})
        self.assertEqual(self._account_net(second.journal_entry)["1010"], Decimal("120.00"))
        self.assertTrue(accounting.trial_balance(self.company)["balanced"])

    def test_idempotency_key_replays_without_double_processing(self):
        invoice = self._invoice()
        kwargs = dict(
            company=self.company,
            amount=Decimal("220.00"),
            method="bank",
            customer=self.customer,
            invoice=invoice,
            idempotency_key="pay-once-220",
            user=self.admin,
        )
        first = payment_engine.record_payment(**kwargs)
        journal_count = JournalEntry.all_objects.filter(company=self.company).count()
        second = payment_engine.record_payment(**kwargs)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Payment.all_objects.filter(company=self.company, idempotency_key="pay-once-220").count(), 1)
        self.assertEqual(PaymentAllocation.all_objects.filter(payment=first).count(), 1)
        self.assertEqual(JournalEntry.all_objects.filter(company=self.company).count(), journal_count)
        invoice.refresh_from_db()
        self.assertEqual(invoice.amount_paid, Decimal("220.00"))
        self.assertEqual(invoice.status, "paid")

    def test_duplicate_source_and_reverification_are_blocked(self):
        first = payment_engine.record_payment(
            company=self.company,
            amount=Decimal("25.00"),
            method="bank",
            kind="other",
            source_type="external.Invoice",
            source_id="INV-99",
            user=self.admin,
        )
        journal_count = JournalEntry.all_objects.filter(company=self.company).count()
        with self.assertRaisesMessage(BusinessRuleError, "already been recorded"):
            payment_engine.record_payment(
                company=self.company,
                amount=Decimal("25.00"),
                method="bank",
                kind="other",
                source_type="external.Invoice",
                source_id="INV-99",
                user=self.admin,
            )
        with self.assertRaisesMessage(BusinessRuleError, "already been processed"):
            payment_engine.verify_payment(first, user=self.admin)
        self.assertEqual(Payment.all_objects.filter(company=self.company, source_id="INV-99").count(), 1)
        self.assertEqual(JournalEntry.all_objects.filter(company=self.company).count(), journal_count)

    def test_provider_verification_success_failure_and_unconfigured(self):
        payment_engine.register_payment_provider("mockpay", lambda payment: {"verified": False, "error": "Declined by provider"})
        declined = payment_engine.initiate_payment(
            company=self.company,
            amount=Decimal("40.00"),
            method="card",
            kind="other",
            provider="mockpay",
            user=self.admin,
        )
        with self.assertRaisesMessage(BusinessRuleError, "Declined by provider"):
            payment_engine.verify_payment(declined, user=self.admin)
        declined.refresh_from_db()
        self.assertEqual(declined.status, "failed")
        self.assertEqual(declined.metadata.get("failure_reason"), "Declined by provider")
        self.assertIsNone(declined.journal_entry)

        payment_engine.register_payment_provider(
            "goodpay",
            lambda payment: {"verified": True, "reference": "EXT-777", "payload": {"auth_code": "A1"}},
        )
        good = payment_engine.initiate_payment(
            company=self.company,
            amount=Decimal("55.00"),
            method="card",
            kind="other",
            provider="goodpay",
            user=self.admin,
        )
        verified = payment_engine.verify_payment(good, user=self.admin)
        self.assertEqual(verified.status, "verified")
        self.assertEqual(verified.external_reference, "EXT-777")
        self.assertEqual(verified.provider_payload.get("auth_code"), "A1")
        self.assertTrue(verified.journal_entry.is_balanced)

        unconfigured = payment_engine.initiate_payment(
            company=self.company,
            amount=Decimal("10.00"),
            method="bank",
            kind="other",
            provider="unknown-provider",
            user=self.admin,
        )
        with self.assertRaisesMessage(BusinessRuleError, "not configured"):
            payment_engine.verify_payment(unconfigured, user=self.admin)
        unconfigured.refresh_from_db()
        self.assertEqual(unconfigured.status, "pending")

    def test_fail_cancel_and_refuse_non_pending(self):
        pending = payment_engine.initiate_payment(
            company=self.company, amount=Decimal("10.00"), method="bank", kind="other", user=self.admin
        )
        failed = payment_engine.fail_payment(pending, reason="Insufficient funds", user=self.admin)
        self.assertEqual(failed.status, "failed")
        with self.assertRaises(BusinessRuleError):
            payment_engine.verify_payment(failed, user=self.admin)

        second = payment_engine.initiate_payment(
            company=self.company, amount=Decimal("12.00"), method="bank", kind="other", user=self.admin
        )
        cancelled = payment_engine.cancel_payment(second, reason="Duplicate", user=self.admin)
        self.assertEqual(cancelled.status, "cancelled")
        with self.assertRaises(BusinessRuleError):
            payment_engine.verify_payment(cancelled, user=self.admin)

        verified = payment_engine.record_payment(
            company=self.company, amount=Decimal("15.00"), method="bank", kind="other", user=self.admin
        )
        with self.assertRaises(BusinessRuleError):
            payment_engine.fail_payment(verified, user=self.admin)

    def test_split_payment_and_later_allocation(self):
        invoice_one = self._invoice(quantity=2)
        invoice_two = self._invoice(quantity=1)
        first = payment_engine.record_payment(
            company=self.company,
            amount=Decimal("100.00"),
            method="bank",
            customer=self.customer,
            invoice=invoice_one,
            user=self.admin,
        )
        invoice_one.refresh_from_db()
        self.assertEqual(invoice_one.status, "partial")

        split = payment_engine.record_payment(
            company=self.company,
            amount=Decimal("200.00"),
            method="bank",
            customer=self.customer,
            allocations=[{"invoice": invoice_one, "amount": "120.00"}, {"invoice": invoice_two, "amount": "80.00"}],
            user=self.admin,
        )
        invoice_one.refresh_from_db()
        invoice_two.refresh_from_db()
        self.assertEqual(invoice_one.status, "paid")
        self.assertEqual(invoice_two.status, "partial")
        self.assertEqual(invoice_two.balance_due, Decimal("30.00"))
        self.assertEqual(split.amount_allocated, Decimal("200.00"))
        self.assertEqual(PaymentAllocation.all_objects.filter(payment=split).count(), 2)
        self.assertEqual(first.amount_allocated, Decimal("100.00"))

        advance = payment_engine.record_payment(
            company=self.company,
            amount=Decimal("100.00"),
            method="bank",
            customer=self.customer,
            user=self.admin,
        )
        self.assertEqual(advance.amount_allocated, Decimal("0.00"))
        allocation = payment_engine.allocate_payment(advance, invoice_two, Decimal("30.00"), user=self.admin)
        invoice_two.refresh_from_db()
        self.assertEqual(allocation.amount, Decimal("30.00"))
        self.assertEqual(invoice_two.status, "paid")
        self.assertEqual(invoice_two.balance_due, Decimal("0.00"))
        advance.refresh_from_db()
        self.assertEqual(advance.amount_allocated, Decimal("30.00"))
        self.assertEqual(advance.unallocated_amount, Decimal("70.00"))

        with self.assertRaises(BusinessRuleError):
            payment_engine.allocate_payment(advance, invoice_two, Decimal("1.00"), user=self.admin)
        pending = payment_engine.initiate_payment(
            company=self.company, amount=Decimal("5.00"), method="bank", kind="other", customer=self.customer
        )
        with self.assertRaises(BusinessRuleError):
            payment_engine.allocate_payment(pending, invoice_one, Decimal("1.00"), user=self.admin)

        too_much = payment_engine.initiate_payment(
            company=self.company,
            amount=Decimal("999.00"),
            method="bank",
            kind="customer_receipt",
            customer=self.customer,
            invoice=invoice_one,
        )
        with self.assertRaises(BusinessRuleError):
            payment_engine.verify_payment(too_much, user=self.admin)
        too_much.refresh_from_db()
        self.assertEqual(too_much.status, "failed")
        self.assertTrue(accounting.trial_balance(self.company)["balanced"])

    def test_partial_and_full_refund_reverse_journal_and_invoice(self):
        invoice = self._invoice()
        payment = payment_engine.record_payment(
            company=self.company,
            amount=Decimal("220.00"),
            method="bank",
            customer=self.customer,
            invoice=invoice,
            user=self.admin,
        )
        refund = payment_engine.refund_payment(
            payment,
            Decimal("50.00"),
            reason="Returned item",
            reference="REF-1",
            idempotency_key="refund-50",
            user=self.admin,
        )
        self.assertEqual(refund.status, "completed")
        self.assertEqual(refund.amount, Decimal("50.00"))
        self.assertTrue(refund.journal_entry.is_balanced)
        self.assertEqual(refund.journal_entry.source, "sales")
        net = self._account_net(refund.journal_entry)
        self.assertEqual(net, {"1100": Decimal("50.00"), "1010": Decimal("-50.00")})
        payment.refresh_from_db()
        invoice.refresh_from_db()
        allocation = PaymentAllocation.all_objects.get(payment=payment)
        self.assertEqual(payment.status, "partially_refunded")
        self.assertEqual(payment.amount_refunded, Decimal("50.00"))
        self.assertEqual(payment.amount_allocated, Decimal("170.00"))
        self.assertEqual(allocation.refunded_amount, Decimal("50.00"))
        self.assertEqual(allocation.net_amount, Decimal("170.00"))
        self.assertEqual(invoice.status, "partial")
        self.assertEqual(invoice.amount_paid, Decimal("170.00"))
        self.assertEqual(invoice.balance_due, Decimal("50.00"))

        journal_count = JournalEntry.all_objects.filter(company=self.company).count()
        replay = payment_engine.refund_payment(
            payment, Decimal("50.00"), idempotency_key="refund-50", user=self.admin
        )
        self.assertEqual(replay.pk, refund.pk)
        self.assertEqual(PaymentRefund.all_objects.filter(company=self.company).count(), 1)
        self.assertEqual(JournalEntry.all_objects.filter(company=self.company).count(), journal_count)
        invoice.refresh_from_db()
        self.assertEqual(invoice.amount_paid, Decimal("170.00"))

        final = payment_engine.refund_payment(payment, Decimal("170.00"), reason="Cancelled", user=self.admin)
        self.assertEqual(final.status, "completed")
        payment.refresh_from_db()
        invoice.refresh_from_db()
        self.assertEqual(payment.status, "refunded")
        self.assertEqual(payment.amount_refunded, Decimal("220.00"))
        self.assertEqual(payment.amount_allocated, Decimal("0.00"))
        self.assertEqual(invoice.status, "posted")
        self.assertEqual(invoice.amount_paid, Decimal("0.00"))
        self.assertEqual(invoice.balance_due, Decimal("220.00"))
        with self.assertRaises(BusinessRuleError):
            payment_engine.refund_payment(payment, Decimal("1.00"), user=self.admin)
        self.assertTrue(accounting.trial_balance(self.company)["balanced"])

    def test_refund_of_unallocated_payment_does_not_change_invoices(self):
        invoice = self._invoice()
        advance = payment_engine.record_payment(
            company=self.company,
            amount=Decimal("100.00"),
            method="cash",
            customer=self.customer,
            user=self.admin,
        )
        refund = payment_engine.refund_payment(advance, Decimal("40.00"), reason="Overpaid", user=self.admin)
        advance.refresh_from_db()
        invoice.refresh_from_db()
        self.assertEqual(refund.amount, Decimal("40.00"))
        self.assertEqual(advance.status, "partially_refunded")
        self.assertEqual(advance.amount_allocated, Decimal("0.00"))
        self.assertEqual(advance.amount_refunded, Decimal("40.00"))
        self.assertEqual(advance.unallocated_amount, Decimal("60.00"))
        self.assertEqual(invoice.amount_paid, Decimal("0.00"))
        self.assertEqual(self._account_net(refund.journal_entry), {"1100": Decimal("40.00"), "1000": Decimal("-40.00")})

    def test_reconciliation_and_statement_matching(self):
        first = payment_engine.record_payment(
            company=self.company,
            amount=Decimal("50.00"),
            method="bank",
            kind="other",
            reference="ST-001",
            user=self.admin,
        )
        second = payment_engine.record_payment(
            company=self.company,
            amount=Decimal("70.00"),
            method="bank",
            kind="other",
            reference="ST-002",
            user=self.admin,
        )
        result = payment_engine.reconcile_statement(
            self.company,
            [
                {"reference": "ST-001", "amount": "-50.00", "method": "bank"},
                {"reference": "MISSING", "amount": "70.00"},
            ],
            user=self.admin,
        )
        self.assertEqual(len(result["matched"]), 1)
        self.assertEqual(result["matched"][0]["payment_id"], first.pk)
        self.assertEqual(len(result["unmatched"]), 1)
        self.assertEqual(result["unmatched"][0]["reason"], "No matching unreconciled payment.")
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertIsNotNone(first.reconciled_at)
        self.assertEqual(first.reconciled_by_id, self.admin.pk)
        self.assertEqual(first.reconciliation_reference, "statement:ST-001")
        self.assertIsNone(second.reconciled_at)
        with self.assertRaises(BusinessRuleError):
            payment_engine.reconcile_payment(first, "again", user=self.admin)
        reconciled = payment_engine.reconcile_payment(second, "manual", user=self.admin)
        self.assertEqual(reconciled.reconciliation_reference, "manual")

    def test_subscription_activates_only_after_payment_is_verified(self):
        subscription = billing_services.create_subscription(
            self.company, plan=Plan.default(), cycle="monthly", trial_days=0
        )
        invoice = subscription.invoices.get()
        self.assertEqual(subscription.status, "pending")
        pending = payment_engine.initiate_payment(
            company=self.company,
            amount=invoice.amount,
            method="bank",
            kind="subscription",
            subscription_invoice=invoice,
            provider_reference="SUB-TX-1",
            user=self.admin,
        )
        subscription.refresh_from_db()
        invoice.refresh_from_db()
        self.assertEqual(pending.status, "pending")
        self.assertEqual(subscription.status, "pending")
        self.assertFalse(subscription.is_usable)
        self.assertEqual(invoice.status, "unpaid")
        self.assertIsNone(pending.journal_entry)

        verified = payment_engine.verify_payment(pending, user=self.admin)
        subscription.refresh_from_db()
        invoice.refresh_from_db()
        self.assertEqual(verified.status, "verified")
        self.assertEqual(verified.external_reference, "SUB-TX-1")
        self.assertEqual(verified.journal_entry.source, "finance")
        self.assertTrue(verified.journal_entry.is_balanced)
        self.assertEqual(subscription.status, "active")
        self.assertTrue(subscription.is_usable)
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(invoice.reference, "SUB-TX-1")
        self.assertTrue(accounting.trial_balance(self.company)["balanced"])
        with self.assertRaises(BusinessRuleError):
            payment_engine.verify_payment(verified, user=self.admin)

    def test_failed_subscription_provider_payment_does_not_activate(self):
        other = Company.objects.create(name="Failed Sub Co")
        provision_company(other)
        subscription = billing_services.create_subscription(
            other, plan=Plan.default(), cycle="monthly", trial_days=0
        )
        invoice = subscription.invoices.get()
        payment_engine.register_payment_provider("decline", lambda payment: {"verified": False, "error": "Card declined"})
        pending = payment_engine.initiate_payment(
            company=other,
            amount=invoice.amount,
            method="card",
            kind="subscription",
            subscription_invoice=invoice,
            provider="decline",
            user=self.admin,
        )
        with self.assertRaisesMessage(BusinessRuleError, "Card declined"):
            payment_engine.verify_payment(pending, user=self.admin)
        pending.refresh_from_db()
        subscription.refresh_from_db()
        invoice.refresh_from_db()
        self.assertEqual(pending.status, "failed")
        self.assertEqual(subscription.status, "pending")
        self.assertFalse(subscription.is_usable)
        self.assertEqual(invoice.status, "unpaid")
        self.assertFalse(JournalEntry.all_objects.filter(company=other).exists())

    def test_sales_service_uses_engine_and_blocks_duplicate_record(self):
        invoice = self._invoice()
        payment = CustomerPayment.all_objects.create(
            company=self.company,
            customer=self.customer,
            invoice=invoice,
            amount=Decimal("220.00"),
            method="bank",
        )
        sales_services.record_customer_payment(payment, self.admin)
        engine_payment = Payment.all_objects.get(
            company=self.company, source_type="sales.CustomerPayment", source_id=str(payment.pk)
        )
        self.assertEqual(engine_payment.status, "verified")
        self.assertEqual(engine_payment.kind, "customer_receipt")
        self.assertEqual(engine_payment.journal_entry_id, payment.journal_entry_id)
        self.assertEqual(PaymentAllocation.all_objects.filter(payment=engine_payment).count(), 1)
        with self.assertRaises(BusinessRuleError):
            sales_services.record_customer_payment(payment, self.admin)
        self.assertEqual(Payment.all_objects.filter(company=self.company).count(), 1)
        invoice.refresh_from_db()
        self.assertEqual(invoice.amount_paid, Decimal("220.00"))

    def test_pos_checkout_records_pos_receipt_payment_through_engine(self):
        session = pos_services.open_session(self.company, self.warehouse, opening_float=Decimal("100.00"))
        order = pos_services.checkout(
            session,
            [{"product": self.product, "quantity": 2}],
            payment_method="cash",
            amount_tendered=Decimal("300.00"),
            user=self.admin,
        )
        engine_payment = Payment.all_objects.get(company=self.company, kind="pos_receipt")
        self.assertEqual(engine_payment.status, "verified")
        self.assertEqual(engine_payment.journal_entry.source, "pos")
        self.assertEqual(engine_payment.amount, order.total)
        self.assertEqual(engine_payment.journal_entry_id, order.invoice.payments.get().journal_entry_id)
        self.assertEqual(PaymentAllocation.all_objects.filter(payment=engine_payment).count(), 1)
        order.invoice.refresh_from_db()
        self.assertEqual(order.invoice.status, "paid")
        self.assertEqual(self._account_net(engine_payment.journal_entry), {"1000": order.total, "1100": -order.total})

    def test_procurement_vendor_payment_uses_engine(self):
        order = PurchaseOrder.all_objects.create(
            company=self.company, supplier=self.supplier, warehouse=self.warehouse
        )
        PurchaseOrderItem.all_objects.create(
            company=self.company,
            purchase_order=order,
            product=self.product,
            description="Widget",
            quantity=10,
            unit_cost=Decimal("80.00"),
            tax_rate=Decimal("10.00"),
        )
        procurement_services.recalc_purchase_order(order)
        procurement_services.approve_purchase_order(order)
        procurement_services.create_grn_from_po(order)
        payment = VendorPayment.all_objects.create(
            company=self.company,
            supplier=self.supplier,
            purchase_order=order,
            amount=Decimal("500.00"),
            method="bank",
        )
        procurement_services.record_vendor_payment(payment, self.admin)
        engine_payment = Payment.all_objects.get(
            company=self.company, source_type="procurement.VendorPayment", source_id=str(payment.pk)
        )
        self.assertEqual(engine_payment.status, "verified")
        self.assertEqual(engine_payment.direction, "outbound")
        self.assertEqual(engine_payment.kind, "vendor_payment")
        self.assertEqual(engine_payment.journal_entry.source, "procurement")
        self.assertEqual(engine_payment.journal_entry_id, payment.journal_entry_id)
        self.assertEqual(self._account_net(engine_payment.journal_entry), {"2000": Decimal("500.00"), "1010": Decimal("-500.00")})
        order.refresh_from_db()
        self.assertEqual(order.paid_amount, Decimal("500.00"))
        too_much = VendorPayment.all_objects.create(
            company=self.company,
            supplier=self.supplier,
            purchase_order=order,
            amount=Decimal("800.00"),
        )
        with self.assertRaises(BusinessRuleError):
            procurement_services.record_vendor_payment(too_much, self.admin)
        self.assertEqual(Payment.all_objects.filter(company=self.company, kind="vendor_payment").count(), 1)
