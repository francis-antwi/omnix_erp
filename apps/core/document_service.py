"""Shared document engine: configurable numbering and status transitions."""

from datetime import date
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError
from apps.core.models import DocumentNumberingRule
from apps.core.tenancy import get_current_branch, get_current_company
from apps.core.utils import next_number


DEFAULT_PREFIXES = {
    "quotation": "QUO-",
    "sales_order": "SO-",
    "sales_invoice": "INV-",
    "credit_note": "CN-",
    "customer_payment": "PAY-",
    "purchase_order": "PO-",
    "rfq": "RFQ-",
    "grn": "GRN-",
    "vendor_payment": "VPAY-",
    "journal_entry": "JE-",
    "payslip": "PS-",
    "ticket": "TKT-",
    "expense_claim": "EXP-",
    "asset": "AST-",
}


DEFAULT_TRANSITIONS = {
    "draft": {"submitted", "cancelled", "approved", "posted"},
    "submitted": {"approved", "rejected", "cancelled", "posted"},
    "pending": {"approved", "rejected", "cancelled"},
    "approved": {"posted", "cancelled", "reversed"},
    "partial": {"posted", "cancelled"},
    "posted": {"reversed", "cancelled"},
    "rejected": {"draft", "submitted"},
    "cancelled": set(),
    "reversed": set(),
    "paid": set(),
}


def _reset_key(rule, today=None):
    today = today or timezone.localdate()
    if rule.reset_period == "yearly":
        return str(today.year)
    if rule.reset_period == "monthly":
        return f"{today.year:04d}-{today.month:02d}"
    return ""


def _branch_for(branch=None):
    if branch is not None:
        return branch
    return get_current_branch()


def get_numbering_rule(company, document_type, branch=None, create=True):
    """Return the best active numbering rule for a company/branch/document type."""
    if company is None:
        return None
    branch = _branch_for(branch)
    qs = DocumentNumberingRule.all_objects.filter(company=company, document_type=document_type, is_active=True)
    if branch is not None:
        branch_rule = qs.filter(branch=branch).order_by("-id").first()
        if branch_rule is not None:
            return branch_rule
    company_rule = qs.filter(branch__isnull=True).order_by("-id").first()
    if company_rule is not None:
        return company_rule
    if create:
        prefix = DEFAULT_PREFIXES.get(document_type, "")
        return DocumentNumberingRule.all_objects.create(
            company=company,
            branch=branch,
            document_type=document_type,
            name=f"{document_type} numbering",
            prefix=prefix,
            padding=5,
            next_number=1,
            reset_period="none",
            is_active=True,
            created_by=None,
        )
    return None


@transaction.atomic
def generate_document_number(company, document_type, branch=None, model=None, field="number", padding=None):
    """Generate the next document number using a configurable rule."""
    branch = _branch_for(branch)
    rule = get_numbering_rule(company, document_type, branch=branch, create=True)
    if rule is None:
        # Fallback to the legacy helper for callers that pass a model.
        if model is not None:
            prefix = DEFAULT_PREFIXES.get(document_type, "")
            return next_number(model, field, prefix, company, padding or 5)
        raise BusinessRuleError("A company is required to generate a document number.")
    rule = DocumentNumberingRule.all_objects.select_for_update().get(pk=rule.pk)
    key = _reset_key(rule)
    if rule.reset_period != "none" and rule.last_reset_key and rule.last_reset_key != key:
        rule.next_number = 1
    rule.last_reset_key = key
    number = f"{rule.prefix}{rule.next_number:0{padding or rule.padding}d}{rule.suffix}"
    rule.next_number += 1
    rule.save(update_fields=["next_number", "last_reset_key", "updated_at"])
    return number


def transition_status(obj, new_status, *, allowed_transitions=None, user=None, reason="", document_ref="", company=None, branch=None, audit=True):
    """Validate and apply a status transition, optionally recording an audit entry."""
    old_status = getattr(obj, "status", None)
    transitions = allowed_transitions
    if transitions is None:
        transitions = getattr(obj, "STATUS_TRANSITIONS", None) or DEFAULT_TRANSITIONS
    allowed = set(transitions.get(str(old_status), set())) if isinstance(transitions, dict) else set(transitions)
    if str(new_status) not in {str(x) for x in allowed}:
        raise BusinessRuleError(
            f"Invalid status transition from {old_status!r} to {new_status!r}."
        )
    obj.status = new_status
    if hasattr(obj, "save"):
        try:
            obj.save(update_fields=["status", "updated_at"])
        except Exception:
            obj.save()
    if audit:
        try:
            from apps.audit.services import record_audit

            record_audit(
                user=user,
                company=company or getattr(obj, "company", None),
                branch=branch or getattr(obj, "branch", None) or get_current_branch(),
                action="update",
                obj=obj,
                old_values={"status": old_status},
                new_values={"status": new_status},
                reason=reason,
                document_ref=document_ref or getattr(obj, "number", "") or "",
                metadata={"transition": f"{old_status} -> {new_status}"},
            )
        except Exception:
            pass
    return obj


def configure_numbering(company, document_type, prefix, *, branch=None, padding=5, reset_period="none", suffix="", is_active=True, user=None):
    """Create or update a numbering rule for a document type."""
    branch = _branch_for(branch)
    rule = DocumentNumberingRule.all_objects.filter(
        company=company, branch=branch, document_type=document_type
    ).first()
    if rule is None:
        rule = DocumentNumberingRule.all_objects.create(
            company=company,
            branch=branch,
            document_type=document_type,
            prefix=prefix,
            suffix=suffix,
            padding=padding,
            reset_period=reset_period,
            is_active=is_active,
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
    else:
        rule.prefix = prefix
        rule.suffix = suffix
        rule.padding = padding
        rule.reset_period = reset_period
        rule.is_active = is_active
        rule.save(update_fields=["prefix", "suffix", "padding", "reset_period", "is_active", "updated_at"])
    return rule
