"""POS services: open/close sessions and checkout that posts to sales, stock and accounting."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError
from apps.inventory.models import Product
from apps.sales import services as sales_services
from apps.sales.models import CustomerPayment, SalesInvoice, SalesInvoiceItem

from .models import PosOrder, PosOrderItem, PosSession

TWO = Decimal("0.01")
ZERO = Decimal("0.00")


def q(value) -> Decimal:
    return Decimal(value or 0).quantize(TWO, rounding=ROUND_HALF_UP)


@transaction.atomic
def open_session(company, warehouse, cashier=None, opening_float=ZERO, notes="") -> PosSession:
    """Open a new POS session for a warehouse."""
    if warehouse.company_id != company.pk:
        raise BusinessRuleError("Warehouse belongs to a different company.")
    return PosSession.all_objects.create(
        company=company,
        warehouse=warehouse,
        cashier=cashier if (cashier is not None and getattr(cashier, "is_authenticated", False)) else None,
        opening_float=q(opening_float),
        notes=notes,
        status="open",
    )


@transaction.atomic
def close_session(session: PosSession, closing_cash, user=None) -> PosSession:
    """Close a session and record expected versus counted cash."""
    if session.status != "open":
        raise BusinessRuleError("This POS session is already closed.")
    cash_sales = PosOrder.all_objects.filter(company=session.company, session=session, payment_method="cash", status="completed").aggregate(total=Sum("total"))["total"] or ZERO
    session.expected_cash = q(Decimal(session.opening_float) + Decimal(cash_sales))
    session.closing_cash = q(closing_cash)
    session.status = "closed"
    session.closed_at = timezone.now()
    session.save(update_fields=["expected_cash", "closing_cash", "status", "closed_at", "updated_at"])
    return session


@transaction.atomic
def checkout(session: PosSession, items, payment_method="cash", amount_tendered=None, customer=None, user=None) -> PosOrder:
    """Complete a POS sale.

    ``items`` is a list of dicts: {"product": Product or id, "quantity": Decimal, "unit_price": optional}.
    Creates and posts a sales invoice (revenue journal + stock issue), records the payment,
    stores the POS order and returns it. Change is computed for cash payments.
    """
    if session.status != "open":
        raise BusinessRuleError("Open a POS session before selling.")
    if not items:
        raise BusinessRuleError("Add at least one product to the sale.")
    company = session.company
    invoice = SalesInvoice.all_objects.create(
        company=company,
        customer=customer,
        invoice_date=timezone.localdate(),
        warehouse=session.warehouse,
        notes=f"POS sale {session.number}",
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
        status="draft",
    )
    for raw in items:
        product = raw.get("product")
        if product is None:
            product = raw.get("product_id")
        if isinstance(product, int):
            product = Product.all_objects.filter(pk=product, company=company).first()
        if product is None or product.company_id != company.pk:
            raise BusinessRuleError("Every POS item must reference a product of the same company.")
        quantity = Decimal(str(raw.get("quantity", 1)))
        if quantity <= 0:
            raise BusinessRuleError("Quantity must be greater than zero.")
        unit_price = raw.get("unit_price")
        if unit_price is None:
            unit_price = product.sale_price
        SalesInvoiceItem.all_objects.create(
            company=company,
            invoice=invoice,
            product=product,
            description=product.name,
            quantity=quantity,
            unit_price=unit_price,
            tax_rate=product.tax_rate,
        )
    sales_services.recalc_sales_invoice(invoice)
    sales_services.post_sales_invoice(invoice, user)
    invoice.refresh_from_db()

    if payment_method == "cash":
        tendered = q(amount_tendered if amount_tendered is not None else invoice.total)
        if tendered < invoice.total:
            raise BusinessRuleError(f"Cash tendered ({tendered}) is less than the total ({invoice.total}).")
    else:
        tendered = invoice.total
    change = q(tendered - invoice.total) if payment_method == "cash" else ZERO

    payment = CustomerPayment.all_objects.create(
        company=company,
        customer=customer,
        invoice=invoice,
        payment_date=timezone.localdate(),
        amount=invoice.total,
        method=payment_method,
        reference=f"POS {session.number}",
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    sales_services.record_customer_payment(payment, user, kind="pos_receipt")

    order = PosOrder.all_objects.create(
        company=company,
        session=session,
        customer=customer,
        invoice=invoice,
        subtotal=invoice.subtotal,
        tax_amount=invoice.tax_amount,
        total=invoice.total,
        payment_method=payment_method,
        amount_tendered=tendered,
        change_amount=change,
        status="completed",
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    for line in invoice.items.all():
        PosOrderItem.all_objects.create(company=company, order=order, product=line.product, quantity=line.quantity, unit_price=line.unit_price, line_total=line.line_total)
    return order
