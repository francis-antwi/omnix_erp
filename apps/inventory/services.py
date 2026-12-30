"""Inventory services facade over the shared inventory engine.

Stock levels live in StockItem rows (one per product/warehouse/batch). Every
change writes an immutable StockMove history row through apps.core.inventory_engine.
"""

import io
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from apps.core.exceptions import BusinessRuleError

from apps.core.inventory_engine import (  # noqa: F401 - re-exported service API
    ZERO,
    _dec,
    adjust_stock,
    available_stock,
    complete_stock_transfer,
    dispatch_stock_transfer,
    expire_reservations,
    fulfill_reservation,
    issue_stock,
    receive_stock_transfer,
    q,
    receive_stock,
    release_reservation,
    reserve_stock,
    reserved_stock,
    reserved_stock_map,
    set_stock_level,
    stock_on_hand,
    stock_valuation,
    transfer_stock,
    warehouse_balances,
)
from .models import Product, StockItem, StockTransfer


@transaction.atomic
def save_product(form, request):
    """Create or update a product. A new product can receive opening stock."""
    product = form.save(commit=False)
    is_new = product.pk is None
    if is_new:
        if getattr(request, "company", None) is None:
            raise BusinessRuleError("No active company. Select a company before creating records.")
        product.company = request.company
        product.created_by = request.user if request.user.is_authenticated else None
    product.save()
    form.save_m2m()
    if is_new:
        quantity = form.cleaned_data.get("opening_quantity") or ZERO
        warehouse = form.cleaned_data.get("opening_warehouse")
        if quantity > 0:
            receive_stock(
                product,
                warehouse,
                quantity,
                unit_cost=product.cost_price,
                reference="OPENING",
                user=request.user if request.user.is_authenticated else None,
                move_type="in",
                reason="Opening stock",
            )
    return product


def _check_entry(product, warehouse) -> None:
    """Validate the product and warehouse pair shared by all stock entries."""
    if product is None:
        raise BusinessRuleError("Choose a product.")
    if getattr(product, "product_type", "goods") == "service":
        raise BusinessRuleError("Service products do not hold physical stock.")
    if warehouse is None:
        raise BusinessRuleError("Choose a warehouse.")
    if warehouse.company_id != product.company_id:
        raise BusinessRuleError("Warehouse belongs to a different company.")
    if not getattr(warehouse, "is_active", True):
        raise BusinessRuleError("Warehouse is not active.")


def _entry_batch(product, batch_number) -> str:
    batch = (batch_number or "").strip()
    if getattr(product, "track_batches", False) and not batch:
        raise BusinessRuleError("Batch number is required because this product tracks batches.")
    return batch[:60]


def stock_position(product, warehouse, batch_number: str = "") -> dict:
    """Return on-hand, reserved and available quantities for a product/warehouse/batch."""
    batch = (batch_number or "").strip()
    qs = StockItem.all_objects.filter(company_id=product.company_id, product=product, warehouse=warehouse)
    if batch:
        qs = qs.filter(batch_number=batch)
    on_hand = _dec(qs.aggregate(total=Sum("quantity"))["total"] or 0)
    reserved = _dec(reserved_stock(product, warehouse))
    return {"on_hand": q(on_hand), "reserved": q(reserved), "available": q(on_hand - reserved)}


def add_stock_entry(
    product,
    warehouse,
    quantity,
    *,
    unit_cost=None,
    batch_number: str = "",
    expiry_date=None,
    reference: str = "",
    notes: str = "",
    user=None,
    reason: str = "",
):
    """Add stock for one product in one warehouse and record a receipt movement."""
    _check_entry(product, warehouse)
    quantity = _dec(quantity)
    if quantity <= 0:
        raise BusinessRuleError("Quantity must be greater than zero.")
    batch = _entry_batch(product, batch_number)
    return receive_stock(
        product,
        warehouse,
        quantity,
        unit_cost=unit_cost,
        reference=reference,
        batch_number=batch,
        expiry_date=expiry_date,
        user=user,
        move_type="in",
        reason=reason or "Stock receipt",
        notes=notes,
    )


def set_stock_level_entry(
    product,
    warehouse,
    target_quantity,
    *,
    unit_cost=None,
    batch_number: str = "",
    expiry_date=None,
    reference: str = "",
    notes: str = "",
    user=None,
    reason: str = "",
):
    """Set the exact stock level for one product, warehouse and batch."""
    _check_entry(product, warehouse)
    target = _dec(target_quantity)
    if target < 0:
        raise BusinessRuleError("Stock level cannot be negative.")
    batch = _entry_batch(product, batch_number)
    return set_stock_level(
        product,
        warehouse,
        target,
        batch_number=batch,
        expiry_date=expiry_date,
        unit_cost=unit_cost,
        user=user,
        reference=reference,
        reason=reason,
        notes=notes,
    )


def adjust_stock_entry(
    product,
    warehouse,
    adjustment_type: str,
    quantity,
    *,
    batch_number: str = "",
    expiry_date=None,
    reference: str = "",
    reason: str = "",
    notes: str = "",
    user=None,
):
    """Increase or decrease stock by a quantity and record an adjustment movement."""
    _check_entry(product, warehouse)
    kind = (adjustment_type or "").strip().lower()
    if kind not in {"increase", "decrease"}:
        raise BusinessRuleError("Adjustment type must be increase or decrease.")
    quantity = _dec(quantity)
    if quantity <= 0:
        raise BusinessRuleError("Quantity must be greater than zero.")
    batch = _entry_batch(product, batch_number)
    delta = quantity if kind == "increase" else -quantity
    detail = (reason or "").strip() or ("Stock adjustment increase" if delta > 0 else "Stock adjustment decrease")
    allow_negative = bool(getattr(product.company, "allow_negative_stock", False)) if delta < 0 else False
    return adjust_stock(
        product,
        warehouse,
        delta,
        reference=reference,
        batch_number=batch,
        expiry_date=expiry_date,
        reason=detail,
        notes=notes,
        allow_negative=allow_negative,
        user=user,
    )


@transaction.atomic
def transfer_stock_entry(
    product,
    from_warehouse,
    to_warehouse,
    quantity,
    *,
    batch_number: str = "",
    reference: str = "",
    notes: str = "",
    user=None,
):
    """Transfer stock between two warehouses in one atomic transaction.

    Creates the transfer record, dispatches it (transfer out) and receives it
    (transfer in). Batch and expiry are preserved at the destination.
    """
    _check_entry(product, from_warehouse)
    if to_warehouse is None:
        raise BusinessRuleError("Choose a destination warehouse.")
    if to_warehouse.company_id != product.company_id:
        raise BusinessRuleError("Warehouse belongs to a different company.")
    if not getattr(to_warehouse, "is_active", True):
        raise BusinessRuleError("Destination warehouse is not active.")
    if from_warehouse.pk == to_warehouse.pk:
        raise BusinessRuleError("Source and destination warehouses must differ.")
    quantity = _dec(quantity)
    if quantity <= 0:
        raise BusinessRuleError("Quantity must be greater than zero.")
    batch = _entry_batch(product, batch_number)
    actor = user if (user is not None and getattr(user, "is_authenticated", False)) else None
    transfer = StockTransfer.all_objects.create(
        company=product.company,
        product=product,
        from_warehouse=from_warehouse,
        to_warehouse=to_warehouse,
        quantity=quantity,
        batch_number=batch,
        reference=(reference or "")[:80],
        notes=(notes or "")[:250],
        status="draft",
        created_by=actor,
    )
    return complete_stock_transfer(transfer, user=user)


def low_stock_items(company) -> list[dict]:
    """Return goods products whose total stock is at or below the reorder level."""
    results = []
    products = Product.all_objects.filter(
        company=company, is_active=True, product_type="goods", reorder_level__gt=0
    ).annotate(on_hand=Sum("stock_items__quantity"))
    for product in products:
        on_hand = _dec(product.on_hand or 0)
        if on_hand <= _dec(product.reorder_level):
            results.append(
                {
                    "product_id": product.pk,
                    "product": product.name,
                    "sku": product.sku,
                    "on_hand": on_hand,
                    "reorder_level": product.reorder_level,
                    "shortage": _dec(product.reorder_level) - on_hand,
                }
            )
    return results


def product_label_pdf(product: Product, copies: int = 1) -> bytes:
    """Generate a PDF sheet of product labels with a Code128 barcode and a QR code."""
    import qrcode
    from reportlab.graphics.barcode import code128
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    copies = max(1, min(int(copies or 1), 50))
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    page_width, page_height = A4
    label_width, label_height = 90 * mm, 50 * mm
    columns = 2
    x0, y0 = 10 * mm, page_height - 15 * mm
    for index in range(copies):
        col = index % columns
        row = (index // columns) % 5
        x = x0 + col * (label_width + 5 * mm)
        y = y0 - row * (label_height + 4 * mm)
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(x, y, product.name[:38])
        pdf.setFont("Helvetica", 8)
        pdf.drawString(x, y - 4 * mm, f"SKU: {product.sku}  Price: {product.sale_price}")
        barcode = code128.Code128(product.barcode or product.sku, barHeight=11 * mm, barWidth=0.28 * mm)
        barcode.drawOn(pdf, x, y - 16 * mm)
        pdf.setFont("Helvetica", 7)
        pdf.drawString(x, y - 19 * mm, product.barcode or product.sku)
        qr_img = qrcode.make(product.barcode or product.sku)
        qr_buffer = io.BytesIO()
        qr_img.save(qr_buffer, format="PNG")
        qr_buffer.seek(0)
        pdf.drawImage(ImageReader(qr_buffer), x + label_width - 26 * mm, y - 24 * mm, width=24 * mm, height=24 * mm)
        if (index + 1) % (columns * 5) == 0 and index + 1 < copies:
            pdf.showPage()
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
