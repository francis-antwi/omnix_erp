"""Audit logging helpers."""

import logging
import uuid
from typing import Any

from django.contrib.contenttypes.models import ContentType

from .models import ActivityLog

logger = logging.getLogger(__name__)


def client_ip(request) -> str | None:
    """Return the client IP from a request."""
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")) or None


def _as_json(value: Any) -> dict:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    try:
        return {"value": value}
    except Exception:
        return {}


def record_audit(
    user=None,
    company=None,
    action: str = "other",
    request=None,
    object_repr: str = "",
    metadata: dict | None = None,
    path: str = "",
    method: str = "",
    branch=None,
    obj=None,
    old_values: dict | None = None,
    new_values: dict | None = None,
    reason: str = "",
    document_ref: str = "",
    idempotency_key: str = "",
    transaction_id=None,
    status_code: int | None = None,
) -> ActivityLog | None:
    """Create a detailed activity log row, never raising into the caller."""
    try:
        content_type = None
        object_id = ""
        if obj is not None:
            try:
                content_type = ContentType.objects.get_for_model(obj.__class__)
                object_id = str(getattr(obj, "pk", "") or "")
            except Exception:
                content_type = None
                object_id = str(getattr(obj, "pk", "") or "")
            if not object_repr:
                object_repr = str(obj)[:200]
        if branch is None and request is not None:
            branch = getattr(request, "branch", None)
        if company is None and request is not None:
            company = getattr(request, "company", None)
        if transaction_id is None:
            transaction_id = uuid.uuid4()
        return ActivityLog.all_objects.create(
            company=company,
            branch=branch,
            user=user if (user is not None and getattr(user, "is_authenticated", False)) else (user if user is not None and not hasattr(user, "is_authenticated") else None),
            action=action,
            method=method or (request.method if request is not None else ""),
            path=path or (request.path if request is not None else "")[:300],
            object_repr=(object_repr or "")[:200],
            content_type=content_type,
            object_id=object_id,
            old_values=_as_json(old_values),
            new_values=_as_json(new_values),
            reason=reason or "",
            document_ref=(document_ref or "")[:120],
            idempotency_key=(idempotency_key or "")[:120],
            transaction_id=transaction_id,
            ip_address=client_ip(request),
            user_agent=((request.META.get("HTTP_USER_AGENT", "") if request is not None else "") or "")[:300],
            metadata=metadata or {},
            status_code=status_code,
        )
    except Exception:  # pragma: no cover - auditing must never break a request
        logger.exception("Failed to write activity log")
        return None


def log_activity(user, company, action: str, request=None, object_repr: str = "", metadata: dict | None = None, path: str = "", method: str = "", **kwargs) -> ActivityLog | None:
    """Backward-compatible wrapper around record_audit."""
    return record_audit(
        user=user,
        company=company,
        action=action,
        request=request,
        object_repr=object_repr,
        metadata=metadata,
        path=path,
        method=method,
        **kwargs,
    )


def log_change(user, company, action, obj=None, old_values=None, new_values=None, reason="", document_ref="", branch=None, request=None, metadata=None, idempotency_key=""):
    """Convenience helper for detailed change audit records."""
    return record_audit(
        user=user,
        company=company,
        action=action,
        request=request,
        obj=obj,
        old_values=old_values,
        new_values=new_values,
        reason=reason,
        document_ref=document_ref,
        branch=branch,
        metadata=metadata,
        idempotency_key=idempotency_key,
    )


def recent_activity(company, limit: int = 10):
    """Return recent activity rows for a company."""
    return ActivityLog.all_objects.filter(company=company).select_related("user").order_by("-created_at")[:limit]