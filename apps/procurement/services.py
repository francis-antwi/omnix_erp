"""Procurement services: PO totals, approval, receiving (GRN) and vendor payments."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from apps.accounting import services as accounting
from apps.core import payment_engine
from apps.core.exceptions import BusinessRuleError
from apps.inventory.services import receive_stock

from .models import GoodsReceivedNote, GRNItem, PurchaseOrder, SupplierRating, VendorPayment

TWO = Decimal("0.01")
ZERO = Decimal("0.00")


def q(value) -> Decimal:
    return Decimal(value or 0).quantize(TWO, rounding=ROUND_HALF_UP)


def recalc_purchase_order(order: PurchaseOrder) -> PurchaseOrder:
    """Recalculate PO totals and line amounts from its items."""
    subtotal = ZERO
    tax_total = ZERO
    for item in order.items.all():
        gross = q(Decimal(item.quantity or 0) * Decimal(item.unit_cost or 0))
        tax = q(gross * Decimal(item.tax_rate or 0) / Decimal("100"))
        item.line_total = q(gross + tax)
        item.save(update_fields=["line_total", "updated_at"])
        subtotal += gross
        tax_total += tax
    order.subtotal, order.tax_amount, order.total = q(subtotal), q(tax_total), q(subtotal + tax_total)
    order.save(update_fields=["subtotal", "tax_amount", "total", "updated_at"])
    return order


@transaction.atomic
def approve_purchase_order(order: PurchaseOrder, user=None) -> PurchaseOrder:
    """Approve a draft purchase order."""
    if order.status != "draft":
        raise BusinessRuleError(f"Only draft purchase orders can be approved (current status: {order.status}).")
    recalc_purchase_order(order)
    if not order.items.exists():
        raise BusinessRuleError("Add at least one item before approving the purchase order.")
    order.status = "approved"
    order.save(update_fields=["status", "updated_at"])
    return order


@transaction.atomic
def create_grn_from_po(order: PurchaseOrder, user=None, notes: str = "", received_date=None) -> GoodsReceivedNote:
    """Receive all pending quantities of an approved PO: update stock, PO status and the AP journal."""
    if order.status not in {"approved", "partial"}:
        raise BusinessRuleError(f"Only approved or partially received purchase orders can be received (current status: {order.status}).")
    pending = [(item, item.pending_quantity) for item in order.items.select_related("product") if item.pending_quantity > 0]
    if not pending:
        raise BusinessRuleError("Nothing left to receive on this purchase order.")
    company = order.company
    grn = GoodsReceivedNote.all_objects.create(
        company=company,
        purchase_order=order,
        warehouse=order.warehouse,
        received_date=received_date or timezone.localdate(),
        received_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
        notes=notes,
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    total_received = ZERO
    for item, quantity in pending:
        unit_cost = q(item.unit_cost)
        GRNItem.all_objects.create(company=company, grn=grn, product=item.product, description=item.description, quantity=quantity, unit_cost=unit_cost)
        if item.product is None:
            raise BusinessRuleError(f"Item '{item.description}' has no product linked, so stock cannot be received.")
        if item.product.product_type == "goods":
            receive_stock(
                item.product,
                grn.warehouse,
                quantity,
                unit_cost=unit_cost,
                reference=grn.number,
                user=user,
                reason=f"Goods received on GRN {grn.number} for purchase order {order.number}",
                notes=f"GRN {grn.number} for {order.number}",
            )
        item.received_quantity = q(Decimal(item.received_quantity) + quantity)
        item.save(update_fields=["received_quantity", "updated_at"])
        total_received += q(quantity * unit_cost)
    total_received = q(total_received)
    if total_received > 0:
        entry = accounting.create_journal(
            company=company,
            date_=grn.received_date,
            description=f"Goods received {grn.number} for {order.number}",
            lines=[
                {"account": accounting.get_account(company, "1200"), "debit": total_received, "credit": ZERO, "description": "Inventory received"},
                {"account": accounting.get_account(company, "2000"), "debit": ZERO, "credit": total_received, "description": f"Payable to {order.supplier.name}"},
            ],
            reference=grn.number,
            source="procurement",
            user=user,
            post=True,
        )
        grn.journal_entry = entry
        grn.save(update_fields=["journal_entry"])
    remaining = sum((item.pending_quantity for item in order.items.all()), ZERO)
    order.status = "received" if remaining <= 0 else "partial"
    order.save(update_fields=["status", "updated_at"])
    return grn


@transaction.atomic
def record_vendor_payment(payment: VendorPayment, user=None) -> VendorPayment:
    """Record a vendor payment through the shared payment engine.

    The PO balance is checked here for the legacy record and again by the
    engine against verified engine payments before the journal is posted.
    """
    amount = q(payment.amount)
    if amount <= 0:
        raise BusinessRuleError("Payment amount must be greater than zero.")
    company = payment.company
    order = payment.purchase_order
    if order is not None:
        if order.company_id != company.pk:
            raise BusinessRuleError("Purchase order belongs to a different company.")
        already_paid = VendorPayment.all_objects.filter(purchase_order=order).exclude(pk=payment.pk).aggregate(total=Sum("amount"))["total"] or ZERO
        balance = q(order.total) - q(already_paid)
        if amount > balance:
            raise BusinessRuleError(f"Payment {amount} exceeds the purchase order balance {balance}.")
        if payment.supplier_id is None:
            payment.supplier = order.supplier
    payment.amount = amount
    payment.save()
    engine_payment = payment_engine.record_payment(
        company=company,
        amount=amount,
        method=payment.method if payment.method in dict(payment_engine.Payment.METHOD_CHOICES) else "other",
        direction="outbound",
        kind="vendor_payment",
        payment_date=payment.payment_date,
        reference=payment.reference,
        source_reference=payment.number,
        supplier=payment.supplier,
        purchase_order=order,
        source_type="procurement.VendorPayment",
        source_id=str(payment.pk),
        notes=payment.notes,
        user=user,
    )
    payment.journal_entry = engine_payment.journal_entry
    payment.save(update_fields=["journal_entry", "supplier"])
    return payment


@transaction.atomic
def rate_supplier(rating: SupplierRating) -> SupplierRating:
    """Save a supplier rating and refresh the supplier's average rating."""
    rating.company = rating.supplier.company
    rating.save()
    rating.supplier.recalculate_rating()
    return rating


def purchase_summary(company) -> dict:
    """Purchase order counts and totals grouped by status."""
    rows = list(
        PurchaseOrder.all_objects.filter(company=company)
        .values("status")
        .annotate(count=Count("id"), total=Sum("total"))
        .order_by("status")
    )
    return {"orders": rows}
