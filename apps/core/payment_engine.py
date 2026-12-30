"""Shared payment engine.

All money movement goes through ``Payment`` rows. A payment starts pending and
only posts accounting, settles invoices or activates subscriptions when it is
verified. Every mutation is transactional, audited and emits an outbox event.
Provider verification is pluggable with ``register_payment_provider``.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.audit_service import record_audit
from apps.core.event_service import emit_event
from apps.core.exceptions import BusinessRuleError
from apps.core.models import Payment, PaymentAllocation, PaymentRefund

TWO = Decimal("0.01")
ZERO = Decimal("0.00")
INVOICE_PAYABLE_STATUSES = {"posted", "partial", "overdue"}
VERIFIED_STATUSES = {"verified", "partially_refunded", "refunded"}
SUCCESS_PROVIDER_STATUSES = {"verified", "succeeded", "success", "paid", "completed", "captured"}
PAYMENT_PROVIDERS = {}


def q(value) -> Decimal:
    return Decimal(value or 0).quantize(TWO, rounding=ROUND_HALF_UP)


def _actor(user):
    return user if (user is not None and getattr(user, "is_authenticated", False)) else None


def register_payment_provider(name: str, handler):
    """Register a callable that verifies a pending payment and returns a result dict."""
    if not name:
        raise BusinessRuleError("A provider name is required.")
    PAYMENT_PROVIDERS[str(name).strip().lower()] = handler


def payment_methods() -> list[tuple[str, str]]:
    """Return the supported payment method choices."""
    return list(Payment.METHOD_CHOICES)


def _check_company(obj, company, label: str):
    if obj is not None and getattr(obj, "company_id", None) != company.pk:
        raise BusinessRuleError(f"{label} belongs to a different company.")


def _journal_source(payment: Payment) -> str:
    if payment.kind == "customer_receipt":
        return "sales"
    if payment.kind == "pos_receipt":
        return "pos"
    if payment.kind == "vendor_payment":
        return "procurement"
    return "finance"


def _journal_accounts(payment: Payment):
    """Return (cash_code, other_code, label) for a payment or its refund."""
    cash_code = "1000" if payment.method == "cash" else "1010"
    if payment.direction == "inbound":
        other_code = "4200" if payment.kind in {"subscription", "other"} else "1100"
    else:
        other_code = "2000" if payment.kind == "vendor_payment" else "5900"
    return cash_code, other_code


def _payment_label(payment: Payment) -> str:
    labels = {
        "customer_receipt": "Customer payment",
        "pos_receipt": "POS payment",
        "vendor_payment": "Vendor payment",
        "subscription": "Subscription payment",
        "other": "Payment",
    }
    return labels.get(payment.kind, "Payment")


def _payment_reference(payment: Payment) -> str:
    return payment.source_reference or payment.reference or payment.number


def _post_payment_journal(payment: Payment, actor) -> object:
    from apps.accounting import services as accounting

    company = payment.company
    amount = q(payment.amount)
    cash_code, other_code = _journal_accounts(payment)
    cash_account = accounting.get_account(company, cash_code)
    other_account = accounting.get_account(company, other_code)
    method_label = payment.get_method_display()
    if payment.direction == "inbound":
        lines = [
            {"account": cash_account, "debit": amount, "credit": ZERO, "description": f"Payment received ({method_label})"},
            {
                "account": other_account,
                "debit": ZERO,
                "credit": amount,
                "description": "Accounts receivable settled" if other_code == "1100" else "Payment income",
            },
        ]
    else:
        lines = [
            {
                "account": other_account,
                "debit": amount,
                "credit": ZERO,
                "description": "Accounts payable settled" if other_code == "2000" else "Payment expense",
            },
            {"account": cash_account, "debit": ZERO, "credit": amount, "description": f"Payment made ({method_label})"},
        ]
    return accounting.create_journal(
        company=company,
        date_=payment.payment_date,
        description=f"{_payment_label(payment)} {_payment_reference(payment)}".strip(),
        lines=lines,
        reference=_payment_reference(payment),
        source=_journal_source(payment),
        user=actor,
        post=True,
    )


def _audit(payment: Payment, actor, action: str, *, reason: str = "", new_values: dict | None = None):
    record_audit(
        user=actor,
        company=payment.company,
        action=action,
        obj=payment,
        object_repr=str(payment)[:200],
        reason=reason,
        document_ref=payment.number,
        new_values=new_values or {"status": payment.status, "amount": str(payment.amount)},
    )


def _emit(payment: Payment, event_type: str, actor, *, key_suffix: str, extra: dict | None = None):
    payload = {
        "payment_id": payment.pk,
        "number": payment.number,
        "kind": payment.kind,
        "direction": payment.direction,
        "status": payment.status,
        "amount": str(payment.amount),
        "method": payment.method,
    }
    if extra:
        payload.update(extra)
    emit_event(
        event_type,
        payload=payload,
        company=payment.company,
        branch=payment.branch,
        idempotency_key=f"payment:{payment.pk}:{key_suffix}",
        user=actor,
    )


def _mark_failed(payment: Payment, reason: str, actor):
    payment.status = "failed"
    metadata = dict(payment.metadata or {})
    metadata["failure_reason"] = reason
    payment.metadata = metadata
    payment.save(update_fields=["status", "metadata", "updated_at"])
    _audit(payment, actor, "update", reason=reason, new_values={"status": "failed"})
    _emit(payment, "payment.failed", actor, key_suffix="failed", extra={"reason": reason})


def _prepare_allocations(payment: Payment, allocations):
    """Return validated (invoice, amount) pairs for a pending payment."""
    if allocations is not None and payment.direction != "inbound":
        raise BusinessRuleError("Only inbound payments can be allocated to invoices.")
    if allocations is None:
        if payment.invoice_id:
            allocations = [{"invoice": payment.invoice, "amount": payment.amount}]
        else:
            return []
    from apps.sales.models import SalesInvoice

    if isinstance(allocations, dict):
        allocations = [allocations]
    prepared = {}
    total = ZERO
    for raw in allocations or []:
        if isinstance(raw, dict):
            invoice = raw.get("invoice") or raw.get("invoice_id")
            amount = raw.get("amount")
        elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
            invoice, amount = raw[0], raw[1]
        else:
            raise BusinessRuleError("Each allocation needs an invoice and an amount.")
        if not hasattr(invoice, "pk") or getattr(invoice, "pk", None) is None:
            try:
                invoice = SalesInvoice.all_objects.filter(company=payment.company, pk=invoice).first()
            except (ValueError, TypeError):
                invoice = None
        if invoice is None or getattr(invoice, "pk", None) is None:
            raise BusinessRuleError("Every allocation must reference an invoice.")
        if invoice.company_id != payment.company_id:
            raise BusinessRuleError("Invoice belongs to a different company.")
        amount = q(amount)
        if amount <= 0:
            raise BusinessRuleError("Allocation amount must be greater than zero.")
        if invoice.status not in INVOICE_PAYABLE_STATUSES:
            raise BusinessRuleError("Payments can only be applied to posted, unpaid invoices.")
        if payment.customer_id and invoice.customer_id and payment.customer_id != invoice.customer_id:
            raise BusinessRuleError("Invoice belongs to a different customer.")
        prepared[invoice.pk] = prepared.get(invoice.pk, [invoice, ZERO])
        prepared[invoice.pk][1] = q(prepared[invoice.pk][1] + amount)
        total = q(total + amount)
    if total > q(payment.amount):
        raise BusinessRuleError(f"Allocations ({total}) exceed the payment amount ({q(payment.amount)}).")
    result = []
    for invoice, amount in prepared.values():
        if amount > q(invoice.balance_due):
            raise BusinessRuleError(f"Payment {amount} exceeds the invoice balance due {invoice.balance_due}.")
        result.append((invoice, amount))
    return result


def _validate_purchase_order(payment: Payment):
    if not payment.purchase_order_id:
        return
    order = payment.purchase_order
    _check_company(order, payment.company, "Purchase order")
    if payment.direction != "outbound":
        raise BusinessRuleError("A purchase order link is only valid for outbound payments.")
    previous = Payment.all_objects.filter(
        company=payment.company,
        purchase_order=order,
        status__in=VERIFIED_STATUSES,
    ).exclude(pk=payment.pk)
    already_paid = sum((q(p.amount) - q(p.amount_refunded) for p in previous), ZERO)
    balance = q(q(order.total) - already_paid)
    if payment.amount > balance:
        raise BusinessRuleError(f"Payment {payment.amount} exceeds the purchase order balance {balance}.")


def _validate_subscription_invoice(payment: Payment):
    if not payment.subscription_invoice_id:
        return
    invoice = payment.subscription_invoice
    _check_company(invoice, payment.company, "Subscription invoice")
    if payment.direction != "inbound":
        raise BusinessRuleError("A subscription invoice link is only valid for inbound payments.")
    if invoice.status == "paid":
        raise BusinessRuleError("Subscription invoice is already paid.")
    if invoice.status != "unpaid":
        raise BusinessRuleError("Only unpaid subscription invoices can be paid.")
    if payment.amount < q(invoice.amount):
        raise BusinessRuleError(
            f"Payment {payment.amount} is less than the subscription invoice amount {q(invoice.amount)}."
        )


def _apply_allocations(payment: Payment, prepared, actor):
    from apps.sales.models import SalesInvoice

    if not prepared:
        return
    for invoice, amount in prepared:
        locked_invoice = SalesInvoice.all_objects.select_for_update().filter(pk=invoice.pk).first()
        if locked_invoice is None:
            raise BusinessRuleError("Invoice no longer exists.")
        if locked_invoice.company_id != payment.company_id:
            raise BusinessRuleError("Invoice belongs to a different company.")
        if locked_invoice.status not in INVOICE_PAYABLE_STATUSES:
            raise BusinessRuleError("Payments can only be applied to posted, unpaid invoices.")
        if amount > q(locked_invoice.balance_due):
            raise BusinessRuleError(f"Payment {amount} exceeds the invoice balance due {locked_invoice.balance_due}.")
        PaymentAllocation.all_objects.create(
            company=payment.company,
            payment=payment,
            invoice=locked_invoice,
            amount=amount,
            created_by=actor,
        )
        locked_invoice.amount_paid = q(q(locked_invoice.amount_paid) + amount)
        locked_invoice.status = "paid" if locked_invoice.amount_paid >= locked_invoice.total else "partial"
        locked_invoice.save(update_fields=["amount_paid", "status", "updated_at"])
        payment.amount_allocated = q(q(payment.amount_allocated) + amount)
    payment.save(update_fields=["amount_allocated", "updated_at"])


def _complete_subscription(payment: Payment, actor):
    if not payment.subscription_invoice_id:
        return
    from apps.billing import services as billing_services

    invoice = payment.subscription_invoice
    billing_services.mark_invoice_paid(
        invoice,
        method=payment.get_method_display(),
        reference=payment.external_reference or payment.reference or payment.source_reference or payment.number,
        actor=actor,
    )


@transaction.atomic
def initiate_payment(
    *,
    company,
    amount,
    method="bank",
    direction="inbound",
    kind="customer_receipt",
    payment_date=None,
    reference="",
    source_reference="",
    provider="",
    external_reference="",
    customer=None,
    supplier=None,
    invoice=None,
    purchase_order=None,
    subscription_invoice=None,
    source_type="",
    source_id="",
    idempotency_key="",
    notes="",
    metadata=None,
    branch=None,
    user=None,
    auto_verify=False,
    allocations=None,
    provider_reference="",
) -> Payment:
    """Create a pending payment, or replay the existing one for the same idempotency key."""
    if company is None:
        raise BusinessRuleError("A company is required to record a payment.")
    actor = _actor(user)
    amount = q(amount)
    if amount <= 0:
        raise BusinessRuleError("Payment amount must be greater than zero.")
    if method not in dict(Payment.METHOD_CHOICES):
        raise BusinessRuleError(f"Unsupported payment method: {method}.")
    if direction not in dict(Payment.DIRECTION_CHOICES):
        raise BusinessRuleError(f"Unsupported payment direction: {direction}.")
    if kind not in dict(Payment.KIND_CHOICES):
        raise BusinessRuleError(f"Unsupported payment kind: {kind}.")
    _check_company(customer, company, "Customer")
    _check_company(supplier, company, "Supplier")
    _check_company(invoice, company, "Invoice")
    _check_company(purchase_order, company, "Purchase order")
    _check_company(subscription_invoice, company, "Subscription invoice")
    if invoice is not None:
        if customer is None:
            customer = invoice.customer
        elif invoice.customer_id and customer.pk != invoice.customer_id:
            raise BusinessRuleError("Invoice belongs to a different customer.")
    if idempotency_key:
        idempotency_key = str(idempotency_key)[:120]
        existing = Payment.all_objects.filter(company=company, idempotency_key=idempotency_key).first()
        if existing is not None:
            if auto_verify and existing.status == "pending":
                return verify_payment(existing, user=user, verified_by=user, allocations=allocations, provider_reference=provider_reference)
            return existing
    if source_type and source_id:
        existing_source = Payment.all_objects.filter(company=company, source_type=source_type, source_id=str(source_id)).first()
        if existing_source is not None:
            raise BusinessRuleError("This source payment has already been recorded.")
    data = {
        "company": company,
        "branch": branch,
        "direction": direction,
        "kind": kind,
        "method": method,
        "amount": amount,
        "currency": (getattr(company, "currency", "") or "USD").upper(),
        "payment_date": payment_date or timezone.localdate(),
        "reference": (reference or "")[:80],
        "source_reference": (source_reference or "")[:80],
        "provider": (provider or "").strip().lower()[:40],
        "external_reference": (external_reference or provider_reference or "")[:120],
        "customer": customer,
        "supplier": supplier,
        "invoice": invoice,
        "purchase_order": purchase_order,
        "subscription_invoice": subscription_invoice,
        "source_type": (source_type or "")[:60],
        "source_id": str(source_id or "")[:64],
        "idempotency_key": idempotency_key,
        "notes": notes or "",
        "metadata": metadata or {},
        "created_by": actor,
        "status": "pending",
    }
    try:
        with transaction.atomic():
            payment = Payment.all_objects.create(**data)
    except IntegrityError:
        if idempotency_key:
            existing = Payment.all_objects.filter(company=company, idempotency_key=idempotency_key).first()
            if existing is not None:
                if auto_verify and existing.status == "pending":
                    return verify_payment(existing, user=user, verified_by=user, allocations=allocations, provider_reference=provider_reference)
                return existing
        raise BusinessRuleError("This payment has already been recorded.")
    if auto_verify:
        return verify_payment(payment, user=user, verified_by=user, allocations=allocations, provider_reference=provider_reference)
    return payment


def record_payment(**kwargs) -> Payment:
    """Initiate and verify a payment in one step (sales/POS/vendor integration entry point)."""
    kwargs["auto_verify"] = True
    return initiate_payment(**kwargs)


def verify_payment(payment: Payment, *, user=None, verified_by=None, allocations=None, provider_reference="") -> Payment:
    """Verify a pending payment: call the provider, post journals and apply allocations.

    Raises ``BusinessRuleError`` when the payment was already processed, the
    provider declines, or the payment cannot be allocated to its invoices.
    """
    actor = _actor(verified_by or user)
    failure = None
    with transaction.atomic():
        locked = Payment.all_objects.select_for_update().filter(pk=payment.pk).first()
        if locked is None:
            raise BusinessRuleError("Payment does not exist.")
        if locked.status != "pending":
            raise BusinessRuleError(f"Payment {locked.number} has already been processed (status: {locked.status}).")
        if locked.provider:
            handler = PAYMENT_PROVIDERS.get(locked.provider)
            if handler is not None:
                try:
                    result = handler(locked) or {}
                except Exception as exc:  # provider errors become a failed payment
                    result = {"verified": False, "error": str(exc)}
                if not isinstance(result, dict):
                    result = {"verified": bool(result)}
                success = result.get("verified") is True or str(result.get("status", "")).lower() in SUCCESS_PROVIDER_STATUSES
                reference = result.get("reference") or result.get("external_reference") or result.get("transaction_id")
                if reference:
                    locked.external_reference = str(reference)[:120]
                payload = result.get("payload") if isinstance(result.get("payload"), dict) else result
                locked.provider_payload = payload if isinstance(payload, dict) else {}
                if not success:
                    reason = str(result.get("error") or result.get("message") or "Payment provider did not verify the payment.")
                    _mark_failed(locked, reason, actor)
                    failure = BusinessRuleError(reason)
            else:
                if provider_reference:
                    locked.external_reference = str(provider_reference)[:120]
                elif not locked.external_reference:
                    raise BusinessRuleError(
                        f"Payment provider '{locked.provider}' is not configured and no provider reference was supplied."
                    )
        elif provider_reference:
            locked.external_reference = str(provider_reference)[:120]

        prepared = []
        if failure is None:
            try:
                prepared = _prepare_allocations(locked, allocations)
                _validate_purchase_order(locked)
                _validate_subscription_invoice(locked)
            except BusinessRuleError as exc:
                _mark_failed(locked, str(exc), actor)
                failure = exc
        if failure is None:
            entry = _post_payment_journal(locked, actor)
            locked.journal_entry = entry
            locked.status = "verified"
            locked.verified_at = timezone.now()
            locked.verified_by = actor
            locked.save(update_fields=["journal_entry", "status", "verified_at", "verified_by", "external_reference", "provider_payload", "updated_at"])
            _apply_allocations(locked, prepared, actor)
            _complete_subscription(locked, actor)
            locked.refresh_from_db()
            _audit(locked, actor, "post", new_values={"status": "verified", "amount": str(locked.amount), "journal": entry.number})
            _emit(
                locked,
                "payment.verified",
                actor,
                key_suffix="verified",
                extra={
                    "journal_entry_id": entry.pk,
                    "invoice_ids": [invoice.pk for invoice, _ in prepared],
                    "subscription_invoice_id": locked.subscription_invoice_id,
                },
            )
    if failure is not None:
        raise failure
    return locked


def fail_payment(payment: Payment, reason: str = "", user=None) -> Payment:
    """Mark a pending payment as failed without posting anything."""
    actor = _actor(user)
    with transaction.atomic():
        locked = Payment.all_objects.select_for_update().filter(pk=payment.pk).first()
        if locked is None:
            raise BusinessRuleError("Payment does not exist.")
        if locked.status != "pending":
            raise BusinessRuleError(f"Only pending payments can fail (current status: {locked.status}).")
        _mark_failed(locked, reason or "Payment failed.", actor)
    return locked


def cancel_payment(payment: Payment, reason: str = "", user=None) -> Payment:
    """Cancel a pending payment."""
    actor = _actor(user)
    with transaction.atomic():
        locked = Payment.all_objects.select_for_update().filter(pk=payment.pk).first()
        if locked is None:
            raise BusinessRuleError("Payment does not exist.")
        if locked.status != "pending":
            raise BusinessRuleError(f"Only pending payments can be cancelled (current status: {locked.status}).")
        locked.status = "cancelled"
        metadata = dict(locked.metadata or {})
        metadata["cancel_reason"] = reason or ""
        locked.metadata = metadata
        locked.save(update_fields=["status", "metadata", "updated_at"])
        _audit(locked, actor, "update", reason=reason, new_values={"status": "cancelled"})
        _emit(locked, "payment.cancelled", actor, key_suffix="cancelled", extra={"reason": reason})
    return locked


@transaction.atomic
def allocate_payment(payment: Payment, invoice, amount, *, user=None, notes: str = "") -> PaymentAllocation:
    """Apply part or all of a verified inbound payment to another invoice."""
    from apps.sales.models import SalesInvoice

    actor = _actor(user)
    amount = q(amount)
    if amount <= 0:
        raise BusinessRuleError("Allocation amount must be greater than zero.")
    locked = Payment.all_objects.select_for_update().filter(pk=payment.pk).first()
    if locked is None:
        raise BusinessRuleError("Payment does not exist.")
    if locked.direction != "inbound":
        raise BusinessRuleError("Only inbound payments can be allocated to invoices.")
    if locked.status not in {"verified", "partially_refunded"}:
        raise BusinessRuleError("Only verified payments can be allocated.")
    if locked.customer_id and invoice.customer_id and locked.customer_id != invoice.customer_id:
        raise BusinessRuleError("Invoice belongs to a different customer.")
    locked_invoice = SalesInvoice.all_objects.select_for_update().filter(pk=invoice.pk).first()
    if locked_invoice is None or locked_invoice.company_id != locked.company_id:
        raise BusinessRuleError("Invoice belongs to a different company.")
    if locked_invoice.status not in INVOICE_PAYABLE_STATUSES:
        raise BusinessRuleError("Payments can only be applied to posted, unpaid invoices.")
    if amount > q(locked_invoice.balance_due):
        raise BusinessRuleError(f"Allocation {amount} exceeds the invoice balance due {q(locked_invoice.balance_due)}.")
    available = q(locked.amount - locked.amount_allocated - locked.amount_refunded)
    if amount > available:
        raise BusinessRuleError(f"Allocation {amount} exceeds the unallocated payment amount {available}.")
    allocation = PaymentAllocation.all_objects.create(
        company=locked.company,
        payment=locked,
        invoice=locked_invoice,
        amount=amount,
        notes=notes or "",
        created_by=actor,
    )
    locked_invoice.amount_paid = q(q(locked_invoice.amount_paid) + amount)
    locked_invoice.status = "paid" if locked_invoice.amount_paid >= locked_invoice.total else "partial"
    locked_invoice.save(update_fields=["amount_paid", "status", "updated_at"])
    locked.amount_allocated = q(q(locked.amount_allocated) + amount)
    locked.save(update_fields=["amount_allocated", "updated_at"])
    record_audit(
        user=actor,
        company=locked.company,
        action="update",
        obj=locked,
        object_repr=str(locked)[:200],
        document_ref=locked.number,
        new_values={"allocated": str(amount), "invoice": locked_invoice.number},
    )
    _emit(locked, "payment.allocated", actor, key_suffix=f"allocated:{allocation.pk}", extra={"allocation_id": allocation.pk, "invoice_id": locked_invoice.pk, "allocated": str(amount)})
    return allocation


@transaction.atomic
def refund_payment(
    payment: Payment,
    amount,
    *,
    reason: str = "",
    refund_date=None,
    reference: str = "",
    user=None,
    idempotency_key: str = "",
    provider_reference: str = "",
) -> PaymentRefund:
    """Refund part or all of a verified payment and reverse its accounting entry."""
    from apps.accounting import services as accounting
    from apps.sales.models import SalesInvoice

    actor = _actor(user)
    amount = q(amount)
    if amount <= 0:
        raise BusinessRuleError("Refund amount must be greater than zero.")
    if idempotency_key:
        idempotency_key = str(idempotency_key)[:120]
        existing = PaymentRefund.all_objects.filter(company=payment.company, idempotency_key=idempotency_key).first()
        if existing is not None:
            return existing
    locked = Payment.all_objects.select_for_update().filter(pk=payment.pk).first()
    if locked is None:
        raise BusinessRuleError("Payment does not exist.")
    if locked.status not in {"verified", "partially_refunded"}:
        raise BusinessRuleError(f"Only verified payments can be refunded (current status: {locked.status}).")
    refundable = q(locked.amount - locked.amount_refunded)
    if refundable <= 0 or amount > refundable:
        raise BusinessRuleError(f"Refund {amount} exceeds the refundable amount {refundable}.")

    # Refund any unapplied balance first, then unwind invoice allocations oldest first.
    unallocated = max(ZERO, q(locked.amount - locked.amount_allocated - locked.amount_refunded))
    remaining = q(amount - min(unallocated, amount))
    if remaining > 0:
        allocations = PaymentAllocation.all_objects.select_for_update().filter(payment=locked).order_by("id")
        for allocation in allocations:
            if remaining <= 0:
                break
            open_amount = q(allocation.amount - allocation.refunded_amount)
            if open_amount <= 0:
                continue
            take = min(open_amount, remaining)
            allocation.refunded_amount = q(q(allocation.refunded_amount) + take)
            allocation.save(update_fields=["refunded_amount", "updated_at"])
            invoice = SalesInvoice.all_objects.select_for_update().filter(pk=allocation.invoice_id).first()
            if invoice is not None:
                invoice.amount_paid = max(ZERO, q(q(invoice.amount_paid) - take))
                if invoice.amount_paid >= invoice.total and invoice.total > 0:
                    invoice.status = "paid"
                elif invoice.amount_paid > 0:
                    invoice.status = "partial"
                else:
                    invoice.status = "posted"
                invoice.save(update_fields=["amount_paid", "status", "updated_at"])
            locked.amount_allocated = max(ZERO, q(locked.amount_allocated - take))
            remaining = q(remaining - take)
    if remaining > 0:
        raise BusinessRuleError("Refund could not be matched to the payment balance.")

    cash_code, other_code = _journal_accounts(locked)
    cash_account = accounting.get_account(locked.company, cash_code)
    other_account = accounting.get_account(locked.company, other_code)
    if locked.direction == "inbound":
        lines = [
            {
                "account": other_account,
                "debit": amount,
                "credit": ZERO,
                "description": "Reverse customer receipt" if other_code == "1100" else "Reverse payment income",
            },
            {"account": cash_account, "debit": ZERO, "credit": amount, "description": f"Refund paid ({locked.get_method_display()})"},
        ]
    else:
        lines = [
            {"account": cash_account, "debit": amount, "credit": ZERO, "description": f"Refund received ({locked.get_method_display()})"},
            {
                "account": other_account,
                "debit": ZERO,
                "credit": amount,
                "description": "Reverse accounts payable" if other_code == "2000" else "Reverse payment expense",
            },
        ]
    entry = accounting.create_journal(
        company=locked.company,
        date_=refund_date or timezone.localdate(),
        description=f"Refund for payment {locked.number}",
        lines=lines,
        reference=(reference or locked.number)[:80],
        source=_journal_source(locked),
        user=actor,
        post=True,
    )
    refund = PaymentRefund.all_objects.create(
        company=locked.company,
        payment=locked,
        amount=amount,
        refund_date=refund_date or timezone.localdate(),
        reason=(reason or "")[:255],
        reference=(reference or "")[:80],
        provider_reference=(provider_reference or "")[:120],
        idempotency_key=idempotency_key,
        journal_entry=entry,
        status="completed",
        created_by=actor,
    )
    locked.amount_refunded = q(q(locked.amount_refunded) + amount)
    locked.status = "refunded" if locked.amount_refunded >= locked.amount else "partially_refunded"
    locked.save(update_fields=["amount_refunded", "amount_allocated", "status", "updated_at"])
    _audit(locked, actor, "update", reason=reason, new_values={"status": locked.status, "refund": str(amount), "refund_id": refund.pk, "journal": entry.number})
    _emit(
        locked,
        "payment.refunded",
        actor,
        key_suffix=f"refund:{refund.pk}",
        extra={"refund_id": refund.pk, "refund_amount": str(amount), "journal_entry_id": entry.pk},
    )
    return refund


@transaction.atomic
def reconcile_payment(payment: Payment, statement_reference: str = "", user=None) -> Payment:
    """Mark a verified payment as matched to an external statement line."""
    actor = _actor(user)
    locked = Payment.all_objects.select_for_update().filter(pk=payment.pk).first()
    if locked is None:
        raise BusinessRuleError("Payment does not exist.")
    if locked.status not in VERIFIED_STATUSES:
        raise BusinessRuleError(f"Only verified payments can be reconciled (current status: {locked.status}).")
    if locked.reconciled_at is not None:
        raise BusinessRuleError("Payment is already reconciled.")
    locked.reconciled_at = timezone.now()
    locked.reconciled_by = actor
    locked.reconciliation_reference = (statement_reference or "")[:120]
    locked.save(update_fields=["reconciled_at", "reconciled_by", "reconciliation_reference", "updated_at"])
    _audit(locked, actor, "update", reason="Reconciled", new_values={"reconciled_reference": locked.reconciliation_reference})
    _emit(locked, "payment.reconciled", actor, key_suffix="reconciled", extra={"reference": locked.reconciliation_reference})
    return locked


def reconcile_statement(company, lines, user=None) -> dict:
    """Match statement lines to unique verified payments and reconcile them."""
    matched, unmatched = [], []
    for line in lines or []:
        reference = str(line.get("reference") or line.get("external_reference") or "").strip()
        try:
            amount = abs(q(line.get("amount")))
        except Exception:
            amount = ZERO
        if not reference or amount <= 0:
            unmatched.append({"line": line, "reason": "A reference and a positive amount are required."})
            continue
        qs = Payment.all_objects.filter(
            company=company,
            status__in=VERIFIED_STATUSES,
            reconciled_at__isnull=True,
            amount=amount,
        ).filter(Q(number=reference) | Q(reference=reference) | Q(external_reference=reference))
        method = line.get("method")
        if method:
            qs = qs.filter(method=method)
        matches = list(qs[:2])
        if len(matches) == 1:
            reconciled = reconcile_payment(matches[0], f"statement:{reference}", user=user)
            matched.append({"payment_id": reconciled.pk, "number": reconciled.number, "reference": reference})
        elif not matches:
            unmatched.append({"line": line, "reason": "No matching unreconciled payment."})
        else:
            unmatched.append({"line": line, "reason": "More than one payment matches this line."})
    return {"matched": matched, "unmatched": unmatched}
