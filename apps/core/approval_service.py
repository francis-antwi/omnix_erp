"""Configurable approval engine."""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError
from apps.core.models import ApprovalAction, ApprovalRequest, ApprovalRule
from apps.core.permissions import user_has_perm
from apps.core.tenancy import get_current_branch, get_current_company


def matching_rules(company, document_type, branch=None, amount=None):
    """Return active approval rules matching a document and amount."""
    if company is None:
        return []
    branch = branch or get_current_branch()
    qs = ApprovalRule.all_objects.filter(company=company, document_type=document_type, is_active=True)
    if branch is not None:
        qs = qs.filter(branch__in=[branch, None])
    results = []
    for rule in qs.order_by("-id"):
        if amount is not None:
            value = Decimal(str(amount))
            if rule.min_amount is not None and value < rule.min_amount:
                continue
            if rule.max_amount is not None and value > rule.max_amount:
                continue
        results.append(rule)
    return results


def requires_approval(company, document_type, branch=None, amount=None):
    """Return True when any matching rule requires approval."""
    rules = matching_rules(company, document_type, branch=branch, amount=amount)
    return any(rule.requires_approval for rule in rules)


@transaction.atomic
def submit_for_approval(
    company,
    document_type,
    document_id="",
    *,
    requested_by=None,
    amount=0,
    branch=None,
    metadata=None,
    idempotency_key="",
    content_type=None,
    object_id="",
    reason="",
):
    """Create a pending approval request, honouring idempotency keys."""
    branch = branch or get_current_branch()
    if idempotency_key:
        existing = ApprovalRequest.all_objects.filter(company=company, idempotency_key=idempotency_key).first()
        if existing is not None:
            return existing
    actor = requested_by if getattr(requested_by, "is_authenticated", False) else None
    request = ApprovalRequest.all_objects.create(
        company=company,
        branch=branch,
        document_type=document_type,
        document_id=document_id or object_id or "",
        content_type=content_type,
        object_id=object_id or document_id or "",
        amount=amount or 0,
        status="pending",
        requested_by=requested_by,
        reason=reason,
        metadata=metadata or {},
        idempotency_key=idempotency_key or "",
        created_by=actor,
    )
    ApprovalAction.all_objects.create(
        company=company,
        request=request,
        action="submit",
        actor=requested_by,
        comment=reason or "Submitted for approval",
        created_by=actor,
    )
    from apps.core.event_service import emit_event

    emit_event(
        "approval.requested",
        {"request_id": request.pk, "document_type": document_type, "document_id": request.document_id},
        company=company,
        branch=branch,
        idempotency_key=f"approval.requested:{request.pk}",
        user=actor,
    )
    return request


def _check_decider(request, actor):
    rules = matching_rules(request.company, request.document_type, branch=request.branch, amount=request.amount)
    rule = rules[0] if rules else None
    self_allowed = bool(rule.self_approval_allowed) if rule is not None else False
    if (
        not self_allowed
        and request.requested_by_id is not None
        and actor is not None
        and request.requested_by_id == getattr(actor, "pk", None)
    ):
        raise BusinessRuleError("Users cannot approve their own transactions.")
    is_privileged = bool(getattr(actor, "is_superuser", False) or getattr(actor, "is_staff", False))
    if rule is not None and rule.approver_permission and not user_has_perm(actor, rule.approver_permission):
        raise BusinessRuleError("You do not have permission to approve this request.")
    if rule is not None and rule.approver_role_id and not is_privileged:
        if getattr(actor, "role_id", None) != rule.approver_role_id:
            raise BusinessRuleError("You are not the configured approver for this request.")
    return rule


@transaction.atomic
def approve_request(request, actor, *, comment="", branch=None):
    """Approve a pending request and record the decision."""
    if request.status != "pending":
        raise BusinessRuleError(f"Only pending requests can be approved (current: {request.status}).")
    _check_decider(request, actor)
    request.status = "approved"
    request.decided_by = actor
    request.decided_at = timezone.now()
    request.save(update_fields=["status", "decided_by", "decided_at", "updated_at"])
    actor_auth = actor if getattr(actor, "is_authenticated", False) else None
    ApprovalAction.all_objects.create(
        company=request.company,
        request=request,
        action="approve",
        actor=actor,
        comment=comment or "Approved",
        created_by=actor_auth,
    )
    from apps.core.event_service import emit_event

    emit_event(
        "approval.approved",
        {"request_id": request.pk, "document_type": request.document_type, "document_id": request.document_id},
        company=request.company,
        branch=request.branch,
        user=actor_auth,
    )
    return request


@transaction.atomic
def reject_request(request, actor, *, comment=""):
    """Reject a pending request and record the decision."""
    if request.status != "pending":
        raise BusinessRuleError(f"Only pending requests can be rejected (current: {request.status}).")
    request.status = "rejected"
    request.decided_by = actor
    request.decided_at = timezone.now()
    if comment:
        request.reason = comment
    request.save(update_fields=["status", "decided_by", "decided_at", "reason", "updated_at"])
    actor_auth = actor if getattr(actor, "is_authenticated", False) else None
    ApprovalAction.all_objects.create(
        company=request.company,
        request=request,
        action="reject",
        actor=actor,
        comment=comment or "Rejected",
        created_by=actor_auth,
    )
    from apps.core.event_service import emit_event

    emit_event(
        "approval.rejected",
        {"request_id": request.pk, "document_type": request.document_type, "document_id": request.document_id},
        company=request.company,
        branch=request.branch,
        user=actor_auth,
    )
    return request


@transaction.atomic
def cancel_request(request, actor, *, comment=""):
    """Cancel an approval request."""
    if request.status in {"approved", "rejected"}:
        raise BusinessRuleError(f"Cannot cancel a request that is already {request.status}.")
    request.status = "cancelled"
    request.decided_by = actor
    request.decided_at = timezone.now()
    request.save(update_fields=["status", "decided_by", "decided_at", "updated_at"])
    actor_auth = actor if getattr(actor, "is_authenticated", False) else None
    ApprovalAction.all_objects.create(
        company=request.company,
        request=request,
        action="cancel",
        actor=actor,
        comment=comment or "Cancelled",
        created_by=actor_auth,
    )
    return request


def pending_for_user(user, company=None, document_type=None):
    """Return pending approval requests for a company."""
    company = company or getattr(user, "company", None) or get_current_company()
    qs = ApprovalRequest.all_objects.filter(company=company, status="pending")
    if document_type:
        qs = qs.filter(document_type=document_type)
    return qs.order_by("-requested_at")


def is_approved(company, document_type, document_id):
    """Return True when an approved request exists for the document."""
    return ApprovalRequest.all_objects.filter(
        company=company, document_type=document_type, document_id=str(document_id), status="approved"
    ).exists()


@transaction.atomic
def configure_rule(
    company,
    document_type,
    *,
    name="",
    branch=None,
    min_amount=None,
    max_amount=None,
    requires_approval=True,
    approver_role=None,
    approver_permission="",
    self_approval_allowed=False,
    is_active=True,
    user=None,
):
    """Create an approval rule."""
    actor = user if getattr(user, "is_authenticated", False) else None
    return ApprovalRule.all_objects.create(
        company=company,
        branch=branch or get_current_branch(),
        document_type=document_type,
        name=name or f"{document_type} approval",
        min_amount=min_amount,
        max_amount=max_amount,
        requires_approval=requires_approval,
        approver_role=approver_role,
        approver_permission=approver_permission,
        self_approval_allowed=self_approval_allowed,
        is_active=is_active,
        created_by=actor,
    )
