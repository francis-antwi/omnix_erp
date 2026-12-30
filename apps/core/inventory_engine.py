"""Shared inventory engine.

Every stock change is an immutable ``StockMove`` written inside a transaction.
Quantities live in ``StockItem`` rows per product/warehouse/batch. Receiving
maintains a weighted-average unit cost per batch; issuing consumes batches in
FEFO order (or FIFO when requested) and records the actual cost consumed.
Reservations promise stock without changing on-hand quantities.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from apps.audit.services import record_audit
from apps.core.event_service import emit_event
from apps.core.exceptions import BusinessRuleError, InsufficientStockError
from apps.inventory.models import Product, StockItem, StockMove, StockReservation, StockTransfer

TWO = Decimal("0.01")
ZERO = Decimal("0.00")

# Default reason for each movement type. Callers can pass a more precise reason.
DEFAULT_REASONS = {
    "opening": "Opening stock",
    "in": "Goods received",
    "purchase": "Purchase",
    "out": "Stock issue",
    "sale": "Sale",
    "loss": "Damage or loss",
    "customer_return": "Customer return",
    "purchase_return": "Purchase return to supplier",
    "transfer": "Warehouse transfer",
    "transfer_out": "Transfer dispatched",
    "transfer_in": "Transfer received",
    "adjustment": "Stock adjustment",
    "damaged": "Damaged goods",
    "manufacturing_consumption": "Used in manufacturing",
    "manufacturing_output": "Manufacturing output",
}


def _check_move_type(move_type: str) -> str:
    if move_type not in DEFAULT_REASONS:
        raise BusinessRuleError(f"Unknown stock movement type: {move_type}.")
    return move_type


def _reason(move_type: str, reason: str = "") -> str:
    """Return the movement reason. A default is used when none is given."""
    return ((reason or "").strip() or DEFAULT_REASONS.get(move_type, "Stock movement"))[:200]


def _dec(value) -> Decimal:
    return Decimal(str(value if value is not None else 0))


def q(value) -> Decimal:
    return Decimal(value or 0).quantize(TWO, rounding=ROUND_HALF_UP)


def _actor(user):
    return user if (user is not None and getattr(user, "is_authenticated", False)) else None


def _ensure_goods_product(product: Product) -> None:
    """Service products never hold physical stock."""
    if getattr(product, "product_type", "goods") == "service":
        raise BusinessRuleError("Service products do not hold physical stock.")


def _lock_product(product: Product) -> None:
    """Lock the product row so stock changes for one product run one at a time."""
    Product.all_objects.select_for_update().filter(pk=product.pk).first()


def _active_reservation_filter(product, warehouse, now=None, exclude_id=None):
    now = now or timezone.now()
    qs = StockReservation.all_objects.filter(
        company_id=product.company_id,
        product=product,
        warehouse=warehouse,
        status="active",
    ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
    if exclude_id is not None:
        qs = qs.exclude(pk=exclude_id)
    return qs


def _reserved_quantity(product, warehouse, *, now=None, exclude_id=None) -> Decimal:
    return (
        _active_reservation_filter(product, warehouse, now=now, exclude_id=exclude_id).aggregate(
            total=Sum("quantity")
        )["total"]
        or ZERO
    )


def _audit_and_event(move: StockMove, actor):
    payload = {
        "stock_move_id": move.pk,
        "product_id": move.product_id,
        "warehouse_id": move.warehouse_id,
        "destination_warehouse_id": move.destination_warehouse_id,
        "move_type": move.move_type,
        "quantity": str(q(move.quantity)),
        "quantity_before": str(q(move.quantity_before)) if move.quantity_before is not None else None,
        "quantity_after": str(q(move.quantity_after)) if move.quantity_after is not None else None,
        "unit_cost": str(q(move.unit_cost)),
        "reference": move.reference,
        "reason": move.reason,
        "batch_number": move.batch_number,
        "moved_at": move.moved_at.isoformat() if move.moved_at else "",
        "user_id": actor.pk if actor is not None else None,
    }
    record_audit(
        user=actor,
        company=move.company,
        action="post",
        obj=move,
        object_repr=str(move)[:200],
        reason=move.reason or move.notes,
        document_ref=move.reference,
        new_values=payload,
    )
    emit_event(
        "inventory.stock_moved",
        payload=payload,
        company=move.company,
        idempotency_key=f"stockmove:{move.pk}:created",
        user=actor,
    )


def _audit_reservation(reservation: StockReservation, actor, action: str, reason: str = ""):
    payload = {
        "reservation_id": reservation.pk,
        "product_id": reservation.product_id,
        "warehouse_id": reservation.warehouse_id,
        "quantity": str(q(reservation.quantity)),
        "status": reservation.status,
        "reference": reservation.reference,
    }
    record_audit(
        user=actor,
        company=reservation.company,
        action=action,
        obj=reservation,
        object_repr=str(reservation)[:200],
        reason=reason,
        document_ref=reservation.reference,
        new_values=payload,
    )
    emit_event(
        f"inventory.reservation_{reservation.status}",
        payload=payload,
        company=reservation.company,
        idempotency_key=f"reservation:{reservation.pk}:{reservation.status}",
        user=actor,
    )


@transaction.atomic
def receive_stock(
    product: Product,
    warehouse,
    quantity,
    unit_cost=None,
    reference: str = "",
    batch_number: str = "",
    expiry_date=None,
    user=None,
    move_type: str = "in",
    reason: str = "",
    notes: str = "",
) -> StockMove:
    """Add stock to a warehouse and record the movement.

    When the same product/warehouse/batch already has stock, the new unit cost
    is the weighted average of the old value and the received value.
    """
    _check_move_type(move_type)
    _ensure_goods_product(product)
    company = product.company
    quantity = _dec(quantity)
    if quantity <= 0:
        raise BusinessRuleError("Received quantity must be greater than zero.")
    if warehouse.company_id != company.pk:
        raise BusinessRuleError("Warehouse belongs to a different company.")
    unit_cost = q(_dec(unit_cost if unit_cost is not None else product.cost_price))
    if unit_cost < 0:
        raise BusinessRuleError("Unit cost cannot be negative.")
    batch = (batch_number or "").strip()
    actor = _actor(user)
    _lock_product(product)
    item = (
        StockItem.all_objects.select_for_update()
        .filter(company=company, product=product, warehouse=warehouse, batch_number=batch)
        .first()
    )
    if item is None:
        before = ZERO
        after = quantity
        StockItem.all_objects.create(
            company=company,
            product=product,
            warehouse=warehouse,
            batch_number=batch,
            expiry_date=expiry_date,
            quantity=quantity,
            unit_cost=unit_cost,
            created_by=actor,
        )
    else:
        old_quantity = _dec(item.quantity)
        old_cost = _dec(item.unit_cost)
        new_quantity = old_quantity + quantity
        if old_quantity > 0 and new_quantity > 0:
            weighted_cost = q(((old_quantity * old_cost) + (quantity * unit_cost)) / new_quantity)
        else:
            weighted_cost = unit_cost
        before = old_quantity
        after = new_quantity
        item.quantity = new_quantity
        item.unit_cost = weighted_cost
        if expiry_date:
            item.expiry_date = expiry_date
        item.save(update_fields=["quantity", "unit_cost", "expiry_date", "updated_at"])
    if not _dec(product.cost_price) and unit_cost:
        Product.all_objects.filter(pk=product.pk).update(cost_price=unit_cost)
        product.cost_price = unit_cost
    move = StockMove.all_objects.create(
        company=company,
        product=product,
        warehouse=warehouse,
        move_type=move_type,
        quantity=quantity,
        quantity_before=before,
        quantity_after=after,
        unit_cost=unit_cost,
        reference=(reference or "")[:80],
        reason=_reason(move_type, reason),
        batch_number=batch,
        expiry_date=expiry_date,
        notes=(notes or "")[:250],
        created_by=actor,
    )
    _audit_and_event(move, actor)
    return move


def available_stock(product: Product, warehouse, batch_number: str = "") -> Decimal:
    """Return on-hand quantity that is not reserved in a warehouse."""
    qs = StockItem.all_objects.filter(company_id=product.company_id, product=product, warehouse=warehouse)
    if batch_number:
        qs = qs.filter(batch_number=batch_number)
    on_hand = qs.aggregate(total=Sum("quantity"))["total"] or ZERO
    reserved = _reserved_quantity(product, warehouse)
    return q(on_hand) - q(reserved)


def reserved_stock(product: Product, warehouse) -> Decimal:
    """Return the quantity currently reserved in a warehouse."""
    return q(_reserved_quantity(product, warehouse))


def reserved_stock_map(company) -> dict:
    """Return active reserved quantity per (product_id, warehouse_id) for one company."""
    if company is None:
        return {}
    rows = (
        StockReservation.all_objects.filter(company=company, status="active")
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
        .values("product_id", "warehouse_id")
        .annotate(total=Sum("quantity"))
    )
    return {(row["product_id"], row["warehouse_id"]): row["total"] or ZERO for row in rows}


@transaction.atomic
def issue_stock(
    product: Product,
    warehouse,
    quantity,
    reference: str = "",
    batch_number: str = "",
    user=None,
    notes: str = "",
    allow_negative: bool = False,
    move_type: str = "out",
    reason: str = "",
    reservation=None,
    costing_method: str = "fefo",
    destination_warehouse=None,
    expiry_date=None,
) -> StockMove:
    """Remove stock from a warehouse and record the actual cost consumed.

    Batches are consumed FEFO by default; pass ``costing_method="fifo"`` for
    creation-order FIFO. Active reservations reduce the available quantity
    unless the issue fulfills that reservation.
    """
    _check_move_type(move_type)
    _ensure_goods_product(product)
    company = product.company
    quantity = _dec(quantity)
    if quantity <= 0:
        raise BusinessRuleError("Issued quantity must be greater than zero.")
    if warehouse.company_id != company.pk:
        raise BusinessRuleError("Warehouse belongs to a different company.")
    if costing_method not in {"fefo", "fifo"}:
        raise BusinessRuleError("Costing method must be 'fefo' or 'fifo'.")
    actor = _actor(user)
    _lock_product(product)
    ignore_reservation_id = None
    if reservation is not None:
        if reservation.status != "active":
            raise BusinessRuleError("Only active reservations can be fulfilled.")
        if reservation.company_id != company.pk or reservation.product_id != product.pk or reservation.warehouse_id != warehouse.pk:
            raise BusinessRuleError("Reservation does not match the product and warehouse.")
        if quantity > _dec(reservation.quantity):
            raise BusinessRuleError("Issue quantity exceeds the reserved quantity.")
        ignore_reservation_id = reservation.pk
    items = StockItem.all_objects.select_for_update().filter(
        company=company, product=product, warehouse=warehouse
    )
    if batch_number:
        items = items.filter(batch_number=batch_number)
    if costing_method == "fifo":
        items = list(items.order_by("id"))
    else:
        items = list(items.order_by(F("expiry_date").asc(nulls_last=True), "id"))
    # Count every stock row, including negative ones, so before/after totals are
    # correct after an earlier issue with allow_negative.
    on_hand = sum((_dec(i.quantity) for i in items), ZERO)
    reserved = _reserved_quantity(product, warehouse, exclude_id=ignore_reservation_id)
    available = on_hand - reserved
    if available < quantity and not allow_negative:
        raise InsufficientStockError(
            f"Insufficient stock for {product.name} in {warehouse.name}: available {available}, requested {quantity}."
        )
    move_before = q(on_hand)
    move_after = q(on_hand - quantity)
    remaining = quantity
    total_cost = ZERO
    for item in items:
        if remaining <= 0:
            break
        if _dec(item.quantity) <= 0:
            continue
        take = min(_dec(item.quantity), remaining)
        total_cost += take * _dec(item.unit_cost)
        item.quantity = _dec(item.quantity) - take
        if item.quantity <= 0:
            item.delete()
        else:
            item.save(update_fields=["quantity", "updated_at"])
        remaining -= take
    if remaining > 0:
        # Only reachable with allow_negative=True.
        fallback_cost = _dec(product.cost_price)
        total_cost += remaining * fallback_cost
        negative_item = (
            StockItem.all_objects.select_for_update()
            .filter(company=company, product=product, warehouse=warehouse, batch_number=batch_number or "")
            .first()
        )
        if negative_item is not None:
            negative_item.quantity = _dec(negative_item.quantity) - remaining
            negative_item.save(update_fields=["quantity", "updated_at"])
        else:
            StockItem.all_objects.create(
                company=company,
                product=product,
                warehouse=warehouse,
                quantity=-remaining,
                unit_cost=fallback_cost,
                batch_number=batch_number or "",
                created_by=actor,
            )
    average_cost = q(total_cost / quantity) if quantity else ZERO
    move = StockMove.all_objects.create(
        company=company,
        product=product,
        warehouse=warehouse,
        destination_warehouse=destination_warehouse,
        move_type=move_type,
        quantity=quantity,
        quantity_before=move_before,
        quantity_after=move_after,
        unit_cost=average_cost,
        reference=(reference or "")[:80],
        reason=_reason(move_type, reason),
        batch_number=batch_number or "",
        expiry_date=expiry_date,
        notes=(notes or "")[:250],
        created_by=actor,
    )
    _audit_and_event(move, actor)
    return move


@transaction.atomic
def transfer_stock(
    product: Product,
    from_warehouse,
    to_warehouse,
    quantity,
    reference: str = "",
    user=None,
    notes: str = "",
    reason: str = "",
    batch_number: str = "",
) -> StockMove:
    """Move stock between two warehouses of the same company at actual cost.

    The transfer is one StockMove with both source and destination warehouse,
    for a direct transfer where stock arrives at once. Use ``dispatch_stock_transfer``
    and ``receive_stock_transfer`` when stock travels and is in transit first.
    Batch and expiry are preserved on the destination balance.
    """
    _ensure_goods_product(product)
    if from_warehouse.pk == to_warehouse.pk:
        raise BusinessRuleError("Source and destination warehouses must differ.")
    if from_warehouse.company_id != product.company_id or to_warehouse.company_id != product.company_id:
        raise BusinessRuleError("Warehouse belongs to a different company.")
    company = product.company
    quantity = _dec(quantity)
    if quantity <= 0:
        raise BusinessRuleError("Transfer quantity must be greater than zero.")
    batch = (batch_number or "").strip()
    if getattr(product, "track_batches", False) and not batch:
        raise BusinessRuleError("Batch number is required because this product tracks batches.")
    actor = _actor(user)
    _lock_product(product)
    item_qs = StockItem.all_objects.select_for_update().filter(
        company=company, product=product, warehouse=from_warehouse, quantity__gt=0
    )
    if batch:
        item_qs = item_qs.filter(batch_number=batch)
    items = list(item_qs.order_by(F("expiry_date").asc(nulls_last=True), "id"))
    on_hand = sum((_dec(item.quantity) for item in items), ZERO)
    reserved = _reserved_quantity(product, from_warehouse)
    available = on_hand - reserved
    if available < quantity:
        raise InsufficientStockError(
            f"Insufficient stock for {product.name} in {from_warehouse.name}: available {available}, requested {quantity}."
        )
    expiry = next((item.expiry_date for item in items if item.expiry_date), None)
    remaining = quantity
    total_cost = ZERO
    for item in items:
        if remaining <= 0:
            break
        take = min(_dec(item.quantity), remaining)
        total_cost += take * _dec(item.unit_cost)
        item.quantity = _dec(item.quantity) - take
        if item.quantity <= 0:
            item.delete()
        else:
            item.save(update_fields=["quantity", "updated_at"])
        remaining -= take
    if remaining > 0:
        raise InsufficientStockError(
            f"Insufficient stock for {product.name} in {from_warehouse.name}: available {available}, requested {quantity}."
        )
    average_cost = q(total_cost / quantity)
    destination = (
        StockItem.all_objects.select_for_update()
        .filter(company=company, product=product, warehouse=to_warehouse, batch_number=batch)
        .first()
    )
    if destination is None:
        StockItem.all_objects.create(
            company=company,
            product=product,
            warehouse=to_warehouse,
            batch_number=batch,
            expiry_date=expiry,
            quantity=quantity,
            unit_cost=average_cost,
            created_by=actor,
        )
    else:
        old_quantity = _dec(destination.quantity)
        new_quantity = old_quantity + quantity
        if old_quantity > 0 and new_quantity > 0:
            weighted_cost = q(((old_quantity * _dec(destination.unit_cost)) + (quantity * average_cost)) / new_quantity)
        else:
            weighted_cost = average_cost
        destination.quantity = new_quantity
        destination.unit_cost = weighted_cost
        if expiry and not destination.expiry_date:
            destination.expiry_date = expiry
        destination.save(update_fields=["quantity", "unit_cost", "expiry_date", "updated_at"])
    move = StockMove.all_objects.create(
        company=company,
        product=product,
        warehouse=from_warehouse,
        destination_warehouse=to_warehouse,
        move_type="transfer",
        quantity=quantity,
        quantity_before=q(on_hand),
        quantity_after=q(on_hand - quantity),
        unit_cost=average_cost,
        reference=(reference or "")[:80],
        reason=_reason("transfer", reason),
        batch_number=batch,
        expiry_date=expiry,
        notes=(notes or "")[:250],
        created_by=actor,
    )
    _audit_and_event(move, actor)
    return move


@transaction.atomic
def dispatch_stock_transfer(transfer: StockTransfer, user=None, reason: str = "") -> StockTransfer:
    """Dispatch a draft transfer: stock leaves the source and is in transit.

    The movement is recorded as ``transfer_out``. The destination stock is added
    only when ``receive_stock_transfer`` is called.
    """
    locked = StockTransfer.all_objects.select_for_update().filter(pk=transfer.pk).first()
    if locked is None:
        raise BusinessRuleError("Transfer does not exist.")
    if locked.status != "draft":
        raise BusinessRuleError(f"Only draft transfers can be dispatched (current status: {locked.status}).")
    if locked.from_warehouse_id == locked.to_warehouse_id:
        raise BusinessRuleError("Source and destination warehouses must differ.")
    product = locked.product
    if getattr(product, "product_type", "goods") == "service":
        raise BusinessRuleError("Service products do not hold physical stock.")
    if locked.from_warehouse.company_id != locked.company_id or locked.to_warehouse.company_id != locked.company_id:
        raise BusinessRuleError("Warehouse belongs to a different company.")
    batch = (getattr(locked, "batch_number", "") or "").strip()
    if getattr(product, "track_batches", False) and not batch:
        raise BusinessRuleError("Batch number is required because this product tracks batches.")
    expiry = getattr(locked, "expiry_date", None)
    if expiry is None:
        source_item = (
            StockItem.all_objects.filter(
                company_id=locked.company_id,
                product=locked.product,
                warehouse=locked.from_warehouse,
                batch_number=batch,
            )
            .exclude(expiry_date__isnull=True)
            .first()
        )
        if source_item is not None:
            expiry = source_item.expiry_date
            locked.expiry_date = expiry
            locked.save(update_fields=["expiry_date", "updated_at"])
            transfer.expiry_date = expiry
    move = issue_stock(
        locked.product,
        locked.from_warehouse,
        locked.quantity,
        reference=locked.number,
        user=user,
        move_type="transfer_out",
        reason=reason or f"Transfer {locked.number} dispatched from {locked.from_warehouse.code} to {locked.to_warehouse.code}",
        notes=locked.notes,
        batch_number=batch,
        expiry_date=expiry,
        destination_warehouse=locked.to_warehouse,
    )
    locked.unit_cost = move.unit_cost
    locked.dispatched_at = timezone.now()
    locked.status = "in_transit"
    locked.save(update_fields=["unit_cost", "dispatched_at", "status", "updated_at"])
    transfer.status = locked.status
    transfer.dispatched_at = locked.dispatched_at
    transfer.unit_cost = locked.unit_cost
    return locked


@transaction.atomic
def receive_stock_transfer(transfer: StockTransfer, user=None, reason: str = "") -> StockTransfer:
    """Receive an in-transit transfer: stock enters the destination warehouse.

    The movement is recorded as ``transfer_in`` at the actual cost from dispatch.
    """
    locked = StockTransfer.all_objects.select_for_update().filter(pk=transfer.pk).first()
    if locked is None:
        raise BusinessRuleError("Transfer does not exist.")
    if locked.status != "in_transit":
        raise BusinessRuleError(f"Only in-transit transfers can be received (current status: {locked.status}).")
    receive_stock(
        locked.product,
        locked.to_warehouse,
        locked.quantity,
        unit_cost=locked.unit_cost,
        reference=locked.number,
        user=user,
        move_type="transfer_in",
        reason=reason or f"Transfer {locked.number} received at {locked.to_warehouse.code}",
        batch_number=(getattr(locked, "batch_number", "") or "").strip(),
        expiry_date=getattr(locked, "expiry_date", None),
        notes=locked.notes,
    )
    locked.status = "completed"
    locked.completed_at = timezone.now()
    locked.save(update_fields=["status", "completed_at", "updated_at"])
    transfer.status = locked.status
    transfer.completed_at = locked.completed_at
    return locked


@transaction.atomic
def complete_stock_transfer(transfer: StockTransfer, user=None, reason: str = "") -> StockTransfer:
    """Execute a draft stock transfer in one step: dispatch, then receive."""
    locked = dispatch_stock_transfer(transfer, user=user, reason=reason)
    return receive_stock_transfer(locked, user=user, reason=reason)


@transaction.atomic
def reserve_stock(
    product: Product,
    warehouse,
    quantity,
    *,
    reference: str = "",
    source_type: str = "",
    source_id: str = "",
    expires_at=None,
    notes: str = "",
    user=None,
) -> StockReservation:
    """Reserve available stock for a future issue without changing on-hand stock."""
    _ensure_goods_product(product)
    company = product.company
    quantity = _dec(quantity)
    if quantity <= 0:
        raise BusinessRuleError("Reserved quantity must be greater than zero.")
    if warehouse.company_id != company.pk:
        raise BusinessRuleError("Warehouse belongs to a different company.")
    actor = _actor(user)
    Product.all_objects.select_for_update().filter(pk=product.pk).first()
    available = available_stock(product, warehouse)
    if available < quantity:
        raise InsufficientStockError(
            f"Insufficient available stock for {product.name} in {warehouse.name}: available {available}, requested {quantity}."
        )
    reservation = StockReservation.all_objects.create(
        company=company,
        product=product,
        warehouse=warehouse,
        quantity=quantity,
        reference=(reference or "")[:80],
        source_type=(source_type or "")[:60],
        source_id=str(source_id or "")[:64],
        expires_at=expires_at,
        notes=(notes or "")[:250],
        status="active",
        created_by=actor,
    )
    _audit_reservation(reservation, actor, "create", reason=notes or "Stock reserved")
    return reservation


@transaction.atomic
def release_reservation(reservation: StockReservation, user=None, notes: str = "") -> StockReservation:
    actor = _actor(user)
    locked = StockReservation.all_objects.select_for_update().filter(pk=reservation.pk).first()
    if locked is None:
        raise BusinessRuleError("Reservation does not exist.")
    if locked.status != "active":
        raise BusinessRuleError(f"Only active reservations can be released (current status: {locked.status}).")
    locked.status = "released"
    locked.released_at = timezone.now()
    if notes:
        locked.notes = notes[:250]
    locked.save(update_fields=["status", "released_at", "notes", "updated_at"])
    _audit_reservation(locked, actor, "update", reason=notes or "Reservation released")
    return locked


def fulfill_reservation(reservation: StockReservation, *, reference: str = "", user=None, notes: str = "") -> StockMove:
    actor = _actor(user)
    expired = False
    move = None
    with transaction.atomic():
        locked = StockReservation.all_objects.select_for_update().filter(pk=reservation.pk).first()
        if locked is None:
            raise BusinessRuleError("Reservation does not exist.")
        if locked.status != "active":
            raise BusinessRuleError(f"Only active reservations can be fulfilled (current status: {locked.status}).")
        if locked.expires_at and locked.expires_at <= timezone.now():
            locked.status = "expired"
            locked.released_at = timezone.now()
            locked.save(update_fields=["status", "released_at", "updated_at"])
            _audit_reservation(locked, actor, "update", reason="Reservation expired")
            expired = True
        else:
            move = issue_stock(
                locked.product,
                locked.warehouse,
                locked.quantity,
                reference=reference or locked.reference or "RESERVATION",
                user=user,
                notes=notes or locked.notes,
                reservation=locked,
            )
            locked.status = "fulfilled"
            locked.fulfilled_at = timezone.now()
            locked.save(update_fields=["status", "fulfilled_at", "updated_at"])
            _audit_reservation(locked, actor, "update", reason=notes or "Reservation fulfilled")
    if expired:
        raise BusinessRuleError("Reservation has expired.")
    return move


@transaction.atomic
def expire_reservations(company=None, now=None) -> int:
    now = now or timezone.now()
    qs = StockReservation.all_objects.filter(status="active", expires_at__isnull=False, expires_at__lte=now).select_for_update()
    if company is not None:
        qs = qs.filter(company=company)
    count = 0
    for reservation in qs:
        reservation.status = "expired"
        reservation.released_at = now
        reservation.save(update_fields=["status", "released_at", "updated_at"])
        _audit_reservation(reservation, None, "update", reason="Reservation expired")
        count += 1
    return count


@transaction.atomic
def adjust_stock(
    product: Product,
    warehouse,
    quantity_delta,
    *,
    unit_cost=None,
    reference: str = "",
    batch_number: str = "",
    expiry_date=None,
    reason: str = "",
    notes: str = "",
    allow_negative: bool = False,
    user=None,
) -> StockMove:
    """Apply a signed stock adjustment and record an adjustment movement."""
    delta = _dec(quantity_delta)
    if delta == 0:
        raise BusinessRuleError("Adjustment quantity cannot be zero.")
    detail = notes or reason or f"Stock adjustment {delta:+}."
    if delta > 0:
        return receive_stock(
            product,
            warehouse,
            delta,
            unit_cost=unit_cost,
            reference=reference,
            batch_number=batch_number,
            expiry_date=expiry_date,
            user=user,
            move_type="adjustment",
            reason=detail,
            notes=detail,
        )
    return issue_stock(
        product,
        warehouse,
        abs(delta),
        reference=reference,
        batch_number=batch_number,
        user=user,
        notes=detail,
        allow_negative=allow_negative,
        move_type="adjustment",
        reason=detail,
        expiry_date=expiry_date,
    )


@transaction.atomic
def set_stock_level(
    product: Product,
    warehouse,
    quantity,
    batch_number: str = "",
    expiry_date=None,
    unit_cost=None,
    user=None,
    reference: str = "",
    reason: str = "",
    notes: str = "",
) -> StockMove | None:
    """Set one stock level to an exact quantity and record the adjustment movement.

    Adds or removes the difference between the current and the new quantity for
    the product, warehouse and batch. Returns None when the quantity is unchanged.
    """
    company = product.company
    _ensure_goods_product(product)
    target = _dec(quantity)
    if target < 0:
        raise BusinessRuleError("Stock level cannot be negative.")
    if warehouse.company_id != company.pk:
        raise BusinessRuleError("Warehouse belongs to a different company.")
    batch = (batch_number or "").strip()
    if getattr(product, "track_batches", False) and not batch:
        raise BusinessRuleError("Batch number is required because this product tracks batches.")
    _lock_product(product)
    item = (
        StockItem.all_objects.select_for_update()
        .filter(company=company, product=product, warehouse=warehouse, batch_number=batch)
        .first()
    )
    current = _dec(item.quantity) if item is not None else ZERO
    old_expiry = item.expiry_date if item is not None else None
    cost = _dec(unit_cost) if unit_cost is not None else (_dec(item.unit_cost) if item is not None and item.unit_cost else _dec(product.cost_price))
    diff = target - current
    if diff < 0:
        reserved = _reserved_quantity(product, warehouse)
        if reserved > 0:
            other_quantity = (
                StockItem.all_objects.filter(company=company, product=product, warehouse=warehouse)
                .exclude(pk=item.pk)
                .aggregate(total=Sum("quantity"))["total"]
                or ZERO
            )
            after_total = q(_dec(other_quantity) + target)
            if after_total < q(reserved):
                raise BusinessRuleError(
                    f"Stock level cannot go below the reserved quantity ({q(reserved)}). "
                    "Release the reservation first."
                )
    if diff == 0:
        if item is not None:
            changed = []
            if unit_cost is not None and _dec(item.unit_cost) != _dec(unit_cost):
                item.unit_cost = _dec(unit_cost)
                changed.append("unit_cost")
            if expiry_date is not None and item.expiry_date != expiry_date:
                item.expiry_date = expiry_date
                changed.append("expiry_date")
            if changed:
                changed.append("updated_at")
                item.save(update_fields=changed)
        return None
    actor = _actor(user)
    if diff > 0:
        if item is None:
            StockItem.all_objects.create(
                company=company,
                product=product,
                warehouse=warehouse,
                batch_number=batch,
                expiry_date=expiry_date,
                quantity=target,
                unit_cost=cost,
                created_by=actor,
            )
        else:
            item.quantity = target
            item.unit_cost = cost
            if expiry_date is not None:
                item.expiry_date = expiry_date
            item.save(update_fields=["quantity", "unit_cost", "expiry_date", "updated_at"])
    elif target <= 0:
        item.delete()
    else:
        item.quantity = target
        fields = ["quantity", "updated_at"]
        if unit_cost is not None:
            item.unit_cost = _dec(unit_cost)
            fields.append("unit_cost")
        if expiry_date is not None and item.expiry_date != expiry_date:
            item.expiry_date = expiry_date
            fields.append("expiry_date")
        item.save(update_fields=fields)
    move = StockMove.all_objects.create(
        company=company,
        product=product,
        warehouse=warehouse,
        move_type="adjustment",
        quantity=abs(diff),
        quantity_before=current,
        quantity_after=target,
        unit_cost=cost,
        reference=(reference or "")[:80],
        reason=_reason("adjustment", reason or f"Stock level set from {current} to {target}"),
        batch_number=batch,
        expiry_date=expiry_date or old_expiry,
        notes=(notes or "")[:250] or f"Stock level set from {current} to {target}.",
        created_by=actor,
    )
    _audit_and_event(move, actor)
    return move


def stock_on_hand(product: Product, warehouse=None) -> Decimal:
    """Return total quantity on hand for a product, optionally in one warehouse."""
    qs = StockItem.all_objects.filter(company_id=product.company_id, product=product)
    if warehouse is not None:
        qs = qs.filter(warehouse=warehouse)
    return qs.aggregate(total=Sum("quantity"))["total"] or ZERO


def stock_valuation(company, warehouse=None) -> dict:
    """Return total stock value and a per-product breakdown."""
    qs = StockItem.all_objects.filter(company=company).select_related("product", "warehouse")
    if warehouse is not None:
        qs = qs.filter(warehouse=warehouse)
    rows = []
    total = ZERO
    for item in qs:
        value = q(_dec(item.quantity) * _dec(item.unit_cost))
        total += value
        rows.append(
            {
                "product": item.product.name,
                "sku": item.product.sku,
                "warehouse": item.warehouse.name,
                "quantity": item.quantity,
                "unit_cost": item.unit_cost,
                "value": value,
            }
        )
    return {"total_value": q(total), "rows": rows}


def warehouse_balances(company, warehouse=None) -> list[dict]:
    """Return on-hand, reserved and available quantities with valuation per warehouse/product."""
    qs = StockItem.all_objects.filter(company=company).select_related("product", "warehouse")
    if warehouse is not None:
        qs = qs.filter(warehouse=warehouse)
    grouped = {}
    for item in qs:
        key = (item.product_id, item.warehouse_id)
        group = grouped.setdefault(
            key,
            {
                "product": item.product,
                "warehouse": item.warehouse,
                "on_hand": ZERO,
                "value": ZERO,
            },
        )
        group["on_hand"] += _dec(item.quantity)
        group["value"] += _dec(item.quantity) * _dec(item.unit_cost)
    reserved_map = reserved_stock_map(company)
    rows = []
    for group in grouped.values():
        product = group["product"]
        wh = group["warehouse"]
        on_hand = q(group["on_hand"])
        reserved = q(reserved_map.get((product.pk, wh.pk), ZERO))
        value = q(group["value"])
        rows.append(
            {
                "product_id": product.pk,
                "product": product.name,
                "sku": product.sku,
                "warehouse_id": wh.pk,
                "warehouse": wh.name,
                "warehouse_code": wh.code,
                "on_hand": on_hand,
                "reserved": reserved,
                "available": q(on_hand - reserved),
                "unit_cost": q(value / on_hand) if on_hand else ZERO,
                "value": value,
            }
        )
    rows.sort(key=lambda row: (row["sku"], row["warehouse_code"]))
    return rows
