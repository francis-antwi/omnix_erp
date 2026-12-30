"""Helpdesk services: ticket creation with SLA deadlines, replies and resolution."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError

from .models import SlaPolicy, Ticket, TicketReply


def match_sla(company, priority: str) -> SlaPolicy | None:
    """Return the SLA policy for a priority (falls back to a medium policy)."""
    qs = SlaPolicy.all_objects.filter(company=company)
    return qs.filter(priority=priority).order_by("resolution_hours").first() or qs.filter(priority="medium").order_by("resolution_hours").first()


@transaction.atomic
def create_ticket(company, subject: str, description: str, priority: str = "medium", category=None, requester=None, requester_name: str = "", requester_email: str = "", user=None, attachment=None) -> Ticket:
    """Create a ticket and compute its SLA resolution deadline."""
    if not (subject or "").strip():
        raise BusinessRuleError("A ticket subject is required.")
    sla = match_sla(company, priority)
    due_at = timezone.now() + timedelta(hours=sla.resolution_hours) if sla else None
    if requester is not None and not requester_name:
        requester_name = requester.get_full_name() or requester.email
    if requester is not None and not requester_email:
        requester_email = requester.email
    return Ticket.all_objects.create(
        company=company,
        subject=subject.strip()[:200],
        description=description,
        priority=priority,
        category=category,
        sla=sla,
        due_at=due_at,
        requester=requester,
        requester_name=requester_name,
        requester_email=requester_email,
        attachment=attachment,
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )


@transaction.atomic
def add_reply(ticket: Ticket, author, body: str, is_internal: bool = False, attachment=None) -> TicketReply:
    """Add a public reply or internal note and move open tickets to in progress."""
    if not (body or "").strip():
        raise BusinessRuleError("Reply text is required.")
    reply = TicketReply.all_objects.create(
        company=ticket.company,
        ticket=ticket,
        author=author if (author is not None and getattr(author, "is_authenticated", False)) else None,
        body=body.strip(),
        is_internal=is_internal,
        attachment=attachment,
    )
    if not is_internal and ticket.status == "open":
        ticket.status = "in_progress"
        ticket.save(update_fields=["status", "updated_at"])
    return reply


@transaction.atomic
def resolve_ticket(ticket: Ticket, user=None) -> Ticket:
    """Mark a ticket resolved and record the resolution time."""
    if ticket.status in {"resolved", "closed"}:
        raise BusinessRuleError("This ticket is already resolved or closed.")
    ticket.status = "resolved"
    ticket.resolved_at = timezone.now()
    ticket.save(update_fields=["status", "resolved_at", "updated_at"])
    return ticket


@transaction.atomic
def reopen_ticket(ticket: Ticket, user=None) -> Ticket:
    """Reopen a resolved or closed ticket."""
    if ticket.status not in {"resolved", "closed", "pending"}:
        raise BusinessRuleError("Only resolved, closed or pending tickets can be reopened.")
    ticket.status = "open"
    ticket.resolved_at = None
    ticket.save(update_fields=["status", "resolved_at", "updated_at"])
    return ticket
