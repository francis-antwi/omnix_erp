"""Transactional outbox events and idempotency helpers."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError
from apps.core.models import DomainEvent, IdempotencyKey
from apps.core.tenancy import get_current_branch, get_current_company


DEFAULT_HANDLERS = {}


def emit_event(event_type, payload=None, *, company=None, branch=None, idempotency_key="", user=None, status="pending"):
    """Create an outbox event row transactionally."""
    company = company or get_current_company()
    branch = branch if branch is not None else get_current_branch()
    if idempotency_key:
        existing = DomainEvent.all_objects.filter(company=company, idempotency_key=idempotency_key).first()
        if existing is not None:
            return existing
    event = DomainEvent.all_objects.create(
        company=company,
        branch=branch,
        event_type=event_type,
        payload=payload or {},
        status=status,
        idempotency_key=idempotency_key or "",
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    return event


def process_pending_events(handlers=None, limit=100):
    """Process pending outbox events with registered handlers."""
    handlers = handlers or DEFAULT_HANDLERS
    processed = []
    events = list(DomainEvent.all_objects.filter(status="pending").order_by("created_at")[:limit])
    for event in events:
        handler = handlers.get(event.event_type)
        try:
            if handler is not None:
                handler(event)
            event.status = "processed"
            event.processed_at = timezone.now()
            event.last_error = ""
        except Exception as exc:  # pragma: no cover - defensive
            event.status = "failed"
            event.last_error = str(exc)
            event.attempts = (event.attempts or 0) + 1
        event.save(update_fields=["status", "processed_at", "last_error", "attempts", "updated_at"])
        processed.append(event)
    return processed


def register_handler(event_type, handler):
    DEFAULT_HANDLERS[event_type] = handler


@transaction.atomic
def acquire_idempotency_key(company, scope, key, *, branch=None, user=None):
    """Get or create an idempotency key record. Returns (record, created)."""
    branch = branch if branch is not None else get_current_branch()
    try:
        with transaction.atomic():
            record = IdempotencyKey.all_objects.create(
                company=company,
                branch=branch,
                key=key,
                scope=scope or "",
                status="pending",
                created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
            )
        return record, True
    except IntegrityError:
        existing = IdempotencyKey.all_objects.filter(company=company, scope=scope or "", key=key).first()
        if existing is None:
            raise
        return existing, False


def complete_idempotency(record, response=None, status="completed", error=""):
    record.status = status
    record.response = response
    record.error = error or ""
    if status == "completed":
        record.completed_at = timezone.now()
    record.save(update_fields=["status", "response", "error", "completed_at", "updated_at"])
    return record


def idempotent(company, scope, key, operation, *args, **kwargs):
    """Run an operation once per idempotency key; replay stored response on retry."""
    record, created = acquire_idempotency_key(company, scope, key)
    if not created and record.status == "completed":
        return record.response
    if not created and record.status == "pending":
        raise BusinessRuleError("This operation is already in progress.")
    try:
        result = operation(*args, **kwargs)
        complete_idempotency(record, response={"result": result} if not isinstance(result, dict) else result, status="completed")
        return result
    except Exception as exc:
        complete_idempotency(record, status="failed", error=str(exc))
        raise
