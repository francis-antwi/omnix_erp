"""Abstract base models shared by every app."""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from .managers import TenantManager
from .tenancy import get_current_branch, get_current_company


class TimeStampedModel(models.Model):
    """Abstract model with created/updated timestamps."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantModel(TimeStampedModel):
    """Abstract tenant-scoped model.

    Every row belongs to exactly one company. The default manager filters to the
    active company bound by TenantMiddleware. Use ``all_objects`` for explicit
    cross-tenant operations and ``objects.for_company(company)`` for explicit
    scoping outside a request.
    """

    company = models.ForeignKey(
        "company.Company",
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)s_set",
        editable=False,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        editable=False,
    )

    objects = TenantManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True
        ordering = ["-id"]

    def save(self, *args, **kwargs):
        if self.company_id is None:
            company = get_current_company()
            if company is not None:
                self.company = company
        super().save(*args, **kwargs)


class DocumentNumberingRule(TenantModel):
    """Configurable document numbering rule by company, branch and document type."""

    RESET_PERIODS = [("none", "Never"), ("yearly", "Yearly"), ("monthly", "Monthly")]

    branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="document_numbering_rules")
    document_type = models.CharField(max_length=60, db_index=True)
    name = models.CharField(max_length=120, blank=True)
    prefix = models.CharField(max_length=30, blank=True)
    suffix = models.CharField(max_length=30, blank=True)
    padding = models.PositiveSmallIntegerField(default=5)
    next_number = models.PositiveIntegerField(default=1)
    reset_period = models.CharField(max_length=10, choices=RESET_PERIODS, default="none")
    last_reset_key = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta(TenantModel.Meta):
        ordering = ["document_type", "branch_id", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "branch", "document_type"],
                name="uniq_document_numbering_rule",
            )
        ]

    def __str__(self):
        return f"{self.document_type} {self.prefix}...{self.suffix}"


class ApprovalRule(TenantModel):
    """Configurable approval rule for a document type."""

    branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="approval_rules")
    document_type = models.CharField(max_length=60, db_index=True)
    name = models.CharField(max_length=120, blank=True)
    min_amount = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    max_amount = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    requires_approval = models.BooleanField(default=True)
    approver_role = models.ForeignKey("accounts.Role", null=True, blank=True, on_delete=models.SET_NULL, related_name="approval_rules")
    approver_permission = models.CharField(max_length=80, blank=True)
    self_approval_allowed = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta(TenantModel.Meta):
        ordering = ["document_type", "branch_id", "-id"]

    def __str__(self):
        return f"{self.document_type} approval rule"


class ApprovalRequest(TenantModel):
    """Approval request for a business document."""

    STATUS_CHOICES = [("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected"), ("cancelled", "Cancelled")]

    branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="approval_requests")
    document_type = models.CharField(max_length=60, db_index=True)
    document_id = models.CharField(max_length=64, blank=True, db_index=True)
    content_type = models.ForeignKey("contenttypes.ContentType", null=True, blank=True, on_delete=models.SET_NULL, related_name="approval_requests")
    object_id = models.CharField(max_length=64, blank=True, db_index=True)
    amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approval_requests_made")
    requested_at = models.DateTimeField(auto_now_add=True, db_index=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approval_requests_decided")
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    idempotency_key = models.CharField(max_length=120, blank=True, db_index=True)

    class Meta(TenantModel.Meta):
        ordering = ["-requested_at", "-id"]

    def __str__(self):
        return f"{self.document_type} {self.document_id} ({self.status})"


class ApprovalAction(TenantModel):
    """One action in an approval request history."""

    ACTIONS = [("submit", "Submit"), ("approve", "Approve"), ("reject", "Reject"), ("cancel", "Cancel"), ("resubmit", "Resubmit"), ("delegate", "Delegate")]

    request = models.ForeignKey(ApprovalRequest, on_delete=models.CASCADE, related_name="actions")
    action = models.CharField(max_length=20, choices=ACTIONS)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approval_actions")
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta(TenantModel.Meta):
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.action} by {self.actor}"


class DomainEvent(TenantModel):
    """Transactional outbox event."""

    STATUS_CHOICES = [("pending", "Pending"), ("processed", "Processed"), ("failed", "Failed")]

    branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="domain_events")
    event_type = models.CharField(max_length=80, db_index=True)
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    idempotency_key = models.CharField(max_length=120, blank=True, db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "idempotency_key"],
                condition=models.Q(idempotency_key__gt=""),
                name="uniq_domain_event_idempotency",
            )
        ]

    def __str__(self):
        return f"{self.event_type} ({self.status})"


class IdempotencyKey(TenantModel):
    """Idempotency record for retried operations."""

    STATUS_CHOICES = [("pending", "Pending"), ("completed", "Completed"), ("failed", "Failed")]

    branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="idempotency_keys")
    key = models.CharField(max_length=120, db_index=True)
    scope = models.CharField(max_length=80, blank=True, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    response = models.JSONField(default=dict, blank=True, null=True)
    error = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["company", "scope", "key"], name="uniq_idempotency_key")
        ]

    def __str__(self):
        return f"{self.scope}:{self.key} ({self.status})"


class Payment(TenantModel):
    """Shared payment record used by sales, POS, procurement and billing.

    A payment is created as ``pending`` and only touches the ledger, invoice
    balances or subscriptions when it is verified. Providers are called during
    verification. Refunds are stored separately and reverse the original journal.
    """

    DIRECTION_CHOICES = [("inbound", "Inbound"), ("outbound", "Outbound")]
    KIND_CHOICES = [
        ("customer_receipt", "Customer receipt"),
        ("pos_receipt", "POS receipt"),
        ("vendor_payment", "Vendor payment"),
        ("subscription", "Subscription payment"),
        ("other", "Other"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("verified", "Verified"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
        ("partially_refunded", "Partially refunded"),
        ("refunded", "Refunded"),
    ]
    METHOD_CHOICES = [
        ("cash", "Cash"),
        ("bank", "Bank transfer"),
        ("card", "Card"),
        ("mobile", "Mobile money"),
        ("cheque", "Cheque"),
        ("other", "Other"),
    ]

    branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments")
    number = models.CharField(max_length=30, blank=True, db_index=True)
    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES, default="inbound", db_index=True)
    kind = models.CharField(max_length=24, choices=KIND_CHOICES, default="customer_receipt", db_index=True)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default="pending", db_index=True)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default="bank")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    amount_allocated = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    amount_refunded = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, blank=True)
    payment_date = models.DateField(default=timezone.localdate, db_index=True)
    reference = models.CharField(max_length=80, blank=True)
    external_reference = models.CharField(max_length=120, blank=True, db_index=True)
    provider = models.CharField(max_length=40, blank=True)
    provider_payload = models.JSONField(default=dict, blank=True)
    customer = models.ForeignKey("customers.Customer", null=True, blank=True, on_delete=models.SET_NULL, related_name="engine_payments")
    supplier = models.ForeignKey("suppliers.Supplier", null=True, blank=True, on_delete=models.SET_NULL, related_name="engine_payments")
    invoice = models.ForeignKey("sales.SalesInvoice", null=True, blank=True, on_delete=models.SET_NULL, related_name="engine_payments")
    purchase_order = models.ForeignKey("procurement.PurchaseOrder", null=True, blank=True, on_delete=models.SET_NULL, related_name="engine_payments")
    subscription_invoice = models.ForeignKey("billing.SubscriptionInvoice", null=True, blank=True, on_delete=models.SET_NULL, related_name="engine_payments")
    source_type = models.CharField(max_length=60, blank=True, db_index=True)
    source_id = models.CharField(max_length=64, blank=True, db_index=True)
    source_reference = models.CharField(max_length=80, blank=True)
    idempotency_key = models.CharField(max_length=120, blank=True, db_index=True)
    journal_entry = models.ForeignKey("accounting.JournalEntry", null=True, blank=True, on_delete=models.SET_NULL, related_name="engine_payments", editable=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reconciled_at = models.DateTimeField(null=True, blank=True)
    reconciled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reconciliation_reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-payment_date", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["company", "number"], name="uniq_payment_number_per_company"),
            models.UniqueConstraint(
                fields=["company", "idempotency_key"],
                condition=models.Q(idempotency_key__gt=""),
                name="uniq_payment_idempotency",
            ),
            models.UniqueConstraint(
                fields=["company", "source_type", "source_id"],
                condition=models.Q(source_type__gt="", source_id__gt=""),
                name="uniq_payment_source",
            ),
        ]

    def __str__(self):
        return f"{self.number} {self.kind} {self.amount} ({self.status})"

    def save(self, *args, **kwargs):
        if not self.currency and self.company_id:
            self.currency = (getattr(self.company, "currency", "") or "USD").upper()
        if not self.number and self.company_id:
            from apps.core.utils import next_number

            self.number = next_number(Payment, "number", "PMT-", self.company)
        super().save(*args, **kwargs)

    @property
    def unallocated_amount(self):
        return (self.amount or 0) - (self.amount_allocated or 0) - (self.amount_refunded or 0)

    @property
    def refundable_amount(self):
        return (self.amount or 0) - (self.amount_refunded or 0)


class PaymentAllocation(TenantModel):
    """Amount of a verified payment applied to a sales invoice."""

    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="allocations")
    invoice = models.ForeignKey("sales.SalesInvoice", on_delete=models.PROTECT, related_name="payment_allocations")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    refunded_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    notes = models.CharField(max_length=250, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["id"]

    def __str__(self):
        return f"{self.payment.number} -> {self.invoice.number}: {self.amount}"

    @property
    def net_amount(self):
        return (self.amount or 0) - (self.refunded_amount or 0)


class PaymentRefund(TenantModel):
    """Refund against a verified payment, with its reversing journal entry."""

    STATUS_CHOICES = [("completed", "Completed"), ("failed", "Failed")]

    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="completed")
    refund_date = models.DateField(default=timezone.localdate)
    reason = models.CharField(max_length=255, blank=True)
    reference = models.CharField(max_length=80, blank=True)
    provider_reference = models.CharField(max_length=120, blank=True)
    idempotency_key = models.CharField(max_length=120, blank=True, db_index=True)
    journal_entry = models.ForeignKey("accounting.JournalEntry", null=True, blank=True, on_delete=models.SET_NULL, related_name="payment_refunds", editable=False)

    class Meta(TenantModel.Meta):
        ordering = ["-refund_date", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "idempotency_key"],
                condition=models.Q(idempotency_key__gt=""),
                name="uniq_payment_refund_idempotency",
            )
        ]

    def __str__(self):
        return f"Refund {self.amount} for {self.payment.number}"


# Backward/alternative names for compatibility with callers and tests.
DocumentNumberRule = DocumentNumberingRule
NumberingRule = DocumentNumberingRule
DocumentSequence = DocumentNumberingRule
DocumentNumberRule = DocumentNumberingRule

Approval = ApprovalRequest
ApprovalWorkflow = ApprovalRule
ApprovalStep = ApprovalAction
ApprovalHistory = ApprovalAction

OutboxEvent = DomainEvent
OutboxMessage = DomainEvent
BusinessEvent = DomainEvent
Event = DomainEvent

IdempotencyRecord = IdempotencyKey
IdempotentOperation = IdempotencyKey
