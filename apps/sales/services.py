"""Sales services: totals, posting, stock issue, payments, credit notes and conversions."""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.accounting import services as accounting
from apps.core import payment_engine
from apps.core.exceptions import BusinessRuleError
from apps.inventory.services import issue_stock, receive_stock

from .models import (
    CreditNote,
    CustomerPayment,
    Quotation,
    SalesInvoice,
    SalesInvoiceItem,
    SalesOrder,
    SalesOrderItem,
)

TWO = Decimal("0.01")
ZERO = Decimal("0.00")


def q(value) -> Decimal:
    """Round a money value to two decimal places."""
    return Decimal(value or 0).quantize(TWO, rounding=ROUND_HALF_UP)


def compute_line(quantity, unit_price, discount_percent=0, tax_rate=0) -> dict:
    """Compute discount, net, tax and total for a single document line."""
    gross = q(Decimal(quantity or 0) * Decimal(unit_price or 0))
    discount = q(gross * Decimal(discount_percent or 0) / Decimal("100"))
    net = q(gross - discount)
    tax = q(net * Decimal(tax_rate or 0) / Decimal("100"))
    return {"gross": gross, "discount": discount, "net": net, "tax": tax, "total": q(net + tax)}


def recalc_items(items, doc_fields=None):
    """Recalculate line totals and document totals for a document with ``items``.

    Returns (subtotal, tax_amount) where subtotal is net of line discounts.
    """
    subtotal = ZERO
    tax_total = ZERO
    for item in items:
        tax_rate = getattr(item, "tax_rate", Decimal("0"))
        discount = getattr(item, "discount_percent", Decimal("0"))
        computed = compute_line(item.quantity, item.unit_price, discount, tax_rate)
        item.line_total = computed["total"]
        item.save(update_fields=["line_total", "updated_at"])
        subtotal += computed["net"]
        tax_total += computed["tax"]
    return q(subtotal), q(tax_total)


def recalc_quotation(quotation: Quotation) -> Quotation:
    """Recalculate a quotation's totals from its items."""
    subtotal, tax = recalc_items(quotation.items.all())
    quotation.subtotal, quotation.tax_amount, quotation.total = subtotal, tax, q(subtotal + tax)
    quotation.save(update_fields=["subtotal", "tax_amount", "total", "updated_at"])
    return quotation


def recalc_sales_order(order: SalesOrder) -> SalesOrder:
    """Recalculate a sales order's totals from its items."""
    subtotal, tax = recalc_items(order.items.all())
    order.subtotal, order.tax_amount, order.total = subtotal, tax, q(subtotal + tax)
    order.save(update_fields=["subtotal", "tax_amount", "total", "updated_at"])
    return order


def recalc_sales_invoice(invoice: SalesInvoice) -> SalesInvoice:
    """Recalculate a sales invoice's totals from its items, line discounts and document discount."""
    subtotal, tax = recalc_items(invoice.items.all())
    subtotal = max(subtotal, ZERO)
    discount = min(q(invoice.discount_amount), subtotal)
    invoice.subtotal = subtotal
    invoice.tax_amount = tax
    invoice.total = q(subtotal - discount + tax)
    invoice.save(update_fields=["subtotal", "tax_amount", "total", "updated_at"])
    return invoice


def recalc_credit_note(note: CreditNote) -> CreditNote:
    """Recalculate a credit note's totals from its items."""
    subtotal, tax = recalc_items(note.items.all())
    note.subtotal, note.tax_amount, note.total = subtotal, tax, q(subtotal + tax)
    note.save(update_fields=["subtotal", "tax_amount", "total", "updated_at"])
    return note


def _check_draft(doc, label: str):
    if doc.status != "draft":
        raise BusinessRuleError(f"Only draft {label} can be changed (current status: {doc.status}).")


@transaction.atomic
def post_sales_invoice(invoice: SalesInvoice, user=None) -> SalesInvoice:
    """Post a draft invoice: create the revenue journal and issue stock for goods."""
    _check_draft(invoice, "invoices")
    recalc_sales_invoice(invoice)
    invoice.refresh_from_db()
    items = list(invoice.items.select_related("product"))
    if not items:
        raise BusinessRuleError("Add at least one item before posting the invoice.")
    if invoice.total <= 0:
        raise BusinessRuleError("Invoice total must be greater than zero.")
    company = invoice.company
    revenue_amount = q(invoice.subtotal - invoice.discount_amount)
    lines = [
        {"account": accounting.get_account(company, "1100"), "debit": invoice.total, "credit": ZERO, "description": f"Receivable from {invoice.customer_name}"},
        {"account": accounting.get_account(company, "4000"), "debit": ZERO, "credit": revenue_amount, "description": "Sales revenue"},
    ]
    if invoice.tax_amount > 0:
        lines.append({"account": accounting.get_account(company, "2100"), "debit": ZERO, "credit": invoice.tax_amount, "description": "Sales tax payable"})
    cogs_total = ZERO
    if invoice.warehouse_id:
        for item in items:
            if item.product_id and item.product.product_type == "goods":
                move = issue_stock(
                    item.product,
                    invoice.warehouse,
                    item.quantity,
                    reference=invoice.number,
                    user=user,
                    move_type="sale",
                    reason=f"Sale invoice {invoice.number}",
                )
                cogs_total += q(Decimal(item.quantity) * Decimal(move.unit_cost))
    if cogs_total > 0:
        lines.append({"account": accounting.get_account(company, "5000"), "debit": cogs_total, "credit": ZERO, "description": "Cost of goods sold"})
        lines.append({"account": accounting.get_account(company, "1200"), "debit": ZERO, "credit": cogs_total, "description": "Inventory relief"})
    entry = accounting.create_journal(
        company=company,
        date_=invoice.invoice_date,
        description=f"Sales invoice {invoice.number} - {invoice.customer_name}",
        lines=lines,
        reference=invoice.number,
        source="sales",
        user=user,
        post=True,
    )
    invoice.journal_entry = entry
    invoice.status = "posted"
    invoice.save(update_fields=["journal_entry", "status", "updated_at"])
    return invoice


@transaction.atomic
def record_customer_payment(payment: CustomerPayment, user=None, kind: str = "customer_receipt") -> CustomerPayment:
    """Record a customer payment through the shared payment engine.

    The engine posts the accounting entry, guards against duplicate processing
    and applies the payment to the invoice (full, partial or split).
    """
    amount = q(payment.amount)
    if amount <= 0:
        raise BusinessRuleError("Payment amount must be greater than zero.")
    company = payment.company
    invoice = payment.invoice
    if invoice is not None:
        if invoice.company_id != company.pk:
            raise BusinessRuleError("Invoice belongs to a different company.")
        if invoice.status not in {"posted", "partial", "overdue"}:
            raise BusinessRuleError("Payments can only be applied to posted, unpaid invoices.")
        if amount > invoice.balance_due:
            raise BusinessRuleError(f"Payment {amount} exceeds the invoice balance due {invoice.balance_due}.")
        if payment.customer_id is None:
            payment.customer = invoice.customer
    payment.amount = amount
    payment.save()
    engine_payment = payment_engine.record_payment(
        company=company,
        amount=amount,
        method=payment.method if payment.method in dict(payment_engine.Payment.METHOD_CHOICES) else "other",
        direction="inbound",
        kind=kind if kind in {"customer_receipt", "pos_receipt"} else "customer_receipt",
        payment_date=payment.payment_date,
        reference=payment.reference,
        source_reference=payment.number,
        customer=payment.customer,
        invoice=invoice,
        source_type="sales.CustomerPayment",
        source_id=str(payment.pk),
        notes=payment.notes,
        user=user,
    )
    payment.journal_entry = engine_payment.journal_entry
    payment.save(update_fields=["journal_entry", "customer"])
    if invoice is not None:
        invoice.refresh_from_db()
    return payment


@transaction.atomic
def post_credit_note(note: CreditNote, user=None) -> CreditNote:
    """Post a credit note: reverse revenue/tax and optionally restock returned goods."""
    _check_draft(note, "credit notes")
    recalc_credit_note(note)
    note.refresh_from_db()
    items = list(note.items.select_related("product"))
    if not items:
        raise BusinessRuleError("Add at least one item before posting the credit note.")
    if note.total <= 0:
        raise BusinessRuleError("Credit note total must be greater than zero.")
    company = note.company
    lines = [
        {"account": accounting.get_account(company, "4000"), "debit": note.subtotal, "credit": ZERO, "description": "Sales return"},
        {"account": accounting.get_account(company, "1100"), "debit": ZERO, "credit": note.total, "description": "Reduce customer receivable"},
    ]
    if note.tax_amount > 0:
        lines.append({"account": accounting.get_account(company, "2100"), "debit": note.tax_amount, "credit": ZERO, "description": "Reverse sales tax"})
    restock_cost = ZERO
    warehouse = note.invoice.warehouse
    if note.restock and warehouse is not None:
        for item in items:
            if item.product_id and item.product.product_type == "goods":
                receive_stock(
                    item.product,
                    warehouse,
                    item.quantity,
                    unit_cost=item.product.cost_price,
                    reference=note.number,
                    user=user,
                    move_type="customer_return",
                    reason=f"Customer return on credit note {note.number}",
                    notes=f"Credit note {note.number}",
                )
                restock_cost += q(Decimal(item.quantity) * Decimal(item.product.cost_price))
    if restock_cost > 0:
        lines.append({"account": accounting.get_account(company, "1200"), "debit": restock_cost, "credit": ZERO, "description": "Inventory restocked"})
        lines.append({"account": accounting.get_account(company, "5000"), "debit": ZERO, "credit": restock_cost, "description": "Reverse cost of goods sold"})
    entry = accounting.create_journal(
        company=company,
        date_=note.date,
        description=f"Credit note {note.number} for invoice {note.invoice.number}",
        lines=lines,
        reference=note.number,
        source="sales",
        user=user,
        post=True,
    )
    note.journal_entry = entry
    note.status = "posted"
    note.save(update_fields=["journal_entry", "status", "updated_at"])
    return note


@transaction.atomic
def convert_quotation(quotation: Quotation, user=None) -> SalesOrder:
    """Create a draft sales order from a quotation and mark the quotation accepted."""
    if quotation.status in {"accepted", "rejected"}:
        raise BusinessRuleError("This quotation has already been accepted or rejected.")
    items = list(quotation.items.select_related("product"))
    if not items:
        raise BusinessRuleError("The quotation has no items.")
    order = SalesOrder.all_objects.create(
        company=quotation.company,
        customer=quotation.customer,
        quotation=quotation,
        order_date=timezone.localdate(),
        notes=quotation.notes,
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    for item in items:
        SalesOrderItem.all_objects.create(
            company=quotation.company,
            order=order,
            product=item.product,
            description=item.description,
            quantity=item.quantity,
            unit_price=item.unit_price,
            discount_percent=item.discount_percent,
            tax_rate=item.tax_rate,
        )
    recalc_sales_order(order)
    quotation.status = "accepted"
    quotation.save(update_fields=["status", "updated_at"])
    return order


@transaction.atomic
def confirm_sales_order(order: SalesOrder, user=None) -> SalesOrder:
    """Confirm a draft sales order (stock is issued when the invoice is posted)."""
    _check_draft(order, "sales orders")
    recalc_sales_order(order)
    if not order.items.exists():
        raise BusinessRuleError("Add at least one item before confirming the order.")
    order.status = "confirmed"
    order.save(update_fields=["status", "updated_at"])
    return order


@transaction.atomic
def create_invoice_from_order(order: SalesOrder, user=None) -> SalesInvoice:
    """Create a draft invoice from a confirmed sales order."""
    if order.status not in {"confirmed", "delivered"}:
        raise BusinessRuleError("Only confirmed or delivered orders can be invoiced.")
    items = list(order.items.select_related("product"))
    if not items:
        raise BusinessRuleError("The order has no items.")
    warehouse = order.warehouse
    if warehouse is None:
        from apps.warehouse.models import Warehouse

        warehouse = Warehouse.all_objects.filter(company=order.company).order_by("id").first()
    invoice = SalesInvoice.all_objects.create(
        company=order.company,
        customer=order.customer,
        sales_order=order,
        invoice_date=timezone.localdate(),
        due_date=timezone.localdate() + timedelta(days=order.customer.payment_terms_days or 30),
        warehouse=warehouse,
        notes=order.notes,
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    for item in items:
        SalesInvoiceItem.all_objects.create(
            company=order.company,
            invoice=invoice,
            product=item.product,
            description=item.description,
            quantity=item.quantity,
            unit_price=item.unit_price,
            discount_percent=item.discount_percent,
            tax_rate=item.tax_rate,
        )
    recalc_sales_invoice(invoice)
    order.status = "invoiced"
    order.save(update_fields=["status", "updated_at"])
    return invoice


def add_invoice_item(invoice: SalesInvoice, *, product=None, description="", quantity=1, unit_price=0, discount_percent=0, tax_rate=None, user=None) -> SalesInvoiceItem:
    """Add one line item to a draft invoice and recalculate totals."""
    _check_draft(invoice, "invoices")
    if tax_rate is None:
        tax_rate = product.tax_rate if product is not None else Decimal("0.00")
    if not description and product is not None:
        description = product.name
    item = SalesInvoiceItem.all_objects.create(
        company=invoice.company,
        invoice=invoice,
        product=product,
        description=description,
        quantity=quantity,
        unit_price=unit_price,
        discount_percent=discount_percent,
        tax_rate=tax_rate or 0,
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    recalc_sales_invoice(invoice)
    return item
