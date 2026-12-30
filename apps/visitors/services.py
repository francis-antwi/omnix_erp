"""Visitor services: registration with host notification, check-in/out and QR passes."""

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError
from apps.core.utils import qr_code_data_uri

from .models import Visit


def visit_qr_data_uri(visit: Visit) -> str:
    """Return a QR code PNG data URI that encodes the visit pass payload."""
    payload = f"ERP-VISIT:{visit.pass_code}:{visit.company_id}"
    return qr_code_data_uri(payload)


@transaction.atomic
def register_visit(company, visitor, purpose: str, host=None, scheduled_start=None, scheduled_end=None, user=None, notes: str = "") -> Visit:
    """Register a visit, generate the pass code and notify the host."""
    if not (purpose or "").strip():
        raise BusinessRuleError("A visit purpose is required.")
    if visitor.company_id != company.pk:
        raise BusinessRuleError("Visitor belongs to a different company.")
    visit = Visit.all_objects.create(
        company=company,
        visitor=visitor,
        host=host,
        purpose=purpose.strip()[:250],
        scheduled_start=scheduled_start or timezone.now(),
        scheduled_end=scheduled_end,
        notes=notes,
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    if host is not None:
        try:
            from apps.notifications.services import notify

            notify(
                host,
                title="Visitor scheduled",
                message=f"{visitor.full_name} is visiting: {visit.purpose} at {visit.scheduled_start:%Y-%m-%d %H:%M}.",
                level="info",
                category="visitors",
                action_url=reverse("visitors_visits_detail", args=[visit.pk]),
            )
            visit.host_notified = True
            visit.save(update_fields=["host_notified"])
        except Exception:  # pragma: no cover - notification failures must not block registration
            pass
    return visit


@transaction.atomic
def check_in_visit(visit: Visit, user=None) -> Visit:
    """Check a registered visitor in."""
    if visit.status != "registered":
        raise BusinessRuleError(f"Only registered visits can be checked in (current status: {visit.status}).")
    visit.status = "checked_in"
    visit.check_in = timezone.now()
    visit.save(update_fields=["status", "check_in", "updated_at"])
    return visit


@transaction.atomic
def check_out_visit(visit: Visit, user=None) -> Visit:
    """Check a visitor out."""
    if visit.status != "checked_in":
        raise BusinessRuleError("Only checked-in visitors can be checked out.")
    visit.status = "checked_out"
    visit.check_out = timezone.now()
    visit.save(update_fields=["status", "check_out", "updated_at"])
    return visit
