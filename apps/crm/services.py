"""CRM services: lead conversion, opportunity closing, pipeline summary and email tracking."""

import base64
from decimal import Decimal

from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError
from apps.customers.models import Customer

from .models import EmailTracking, Lead, Opportunity

# 1x1 transparent GIF returned by the open-tracking pixel.
TRACKING_PIXEL = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")


@transaction.atomic
def convert_lead(lead: Lead, user=None) -> Opportunity:
    """Convert a lead into a customer (if needed) and an open opportunity."""
    if lead.status in {"won", "lost"}:
        raise BusinessRuleError("Closed leads cannot be converted.")
    customer = lead.customer
    if customer is None:
        customer = Customer.all_objects.filter(company=lead.company, name__iexact=lead.company_name or lead.name).first()
        if customer is None:
            customer = Customer.all_objects.create(
                company=lead.company,
                name=(lead.company_name or lead.name)[:180],
                email=lead.email,
                phone=lead.phone,
                contact_person=lead.name[:150],
                customer_type="company" if lead.company_name else "individual",
                created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
            )
        lead.customer = customer
    lead.status = "qualified"
    lead.save(update_fields=["customer", "status", "updated_at"])
    opportunity = Opportunity.all_objects.create(
        company=lead.company,
        name=f"{lead.company_name or lead.name} opportunity",
        customer=customer,
        lead=lead,
        campaign=lead.campaign,
        stage="qualification",
        amount=lead.estimated_value,
        probability=20,
        owner=lead.assigned_to or (user if (user is not None and getattr(user, "is_authenticated", False)) else None),
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    return opportunity


@transaction.atomic
def win_opportunity(opportunity: Opportunity, user=None) -> Opportunity:
    """Mark an opportunity as won."""
    if opportunity.stage in {"closed_won", "closed_lost"}:
        raise BusinessRuleError("This opportunity is already closed.")
    opportunity.stage = "closed_won"
    opportunity.probability = 100
    opportunity.save(update_fields=["stage", "probability", "updated_at"])
    if opportunity.lead_id:
        Lead.all_objects.filter(pk=opportunity.lead_id).update(status="won")
    return opportunity


@transaction.atomic
def lose_opportunity(opportunity: Opportunity, user=None) -> Opportunity:
    """Mark an opportunity as lost."""
    if opportunity.stage in {"closed_won", "closed_lost"}:
        raise BusinessRuleError("This opportunity is already closed.")
    opportunity.stage = "closed_lost"
    opportunity.probability = 0
    opportunity.save(update_fields=["stage", "probability", "updated_at"])
    if opportunity.lead_id:
        Lead.all_objects.filter(pk=opportunity.lead_id).update(status="lost")
    return opportunity


def pipeline_summary(company) -> dict:
    """Group open and closed opportunities by stage with totals."""
    rows = (
        Opportunity.all_objects.filter(company=company)
        .values("stage")
        .annotate(count=Count("id"), total=Sum("amount"))
        .order_by("stage")
    )
    stages = []
    open_value = Decimal("0.00")
    for row in rows:
        stages.append({"stage": row["stage"], "count": row["count"], "total": row["total"] or Decimal("0.00")})
        if row["stage"] not in {"closed_won", "closed_lost"}:
            open_value += row["total"] or Decimal("0.00")
    won = next((s["total"] for s in stages if s["stage"] == "closed_won"), Decimal("0.00"))
    return {"stages": stages, "open_pipeline_value": open_value, "won_value": won}


def send_tracked_email(tracking: EmailTracking, body: str | None = None) -> EmailTracking:
    """Send an email containing the open-tracking pixel and store it on the tracking row."""
    from django.conf import settings

    pixel_url = f"{settings.SITE_URL}/crm/track/{tracking.token}.gif"
    body = body if body is not None else tracking.body
    html = f"{body}<img src='{pixel_url}' width='1' height='1' alt='' />"
    send_mail(tracking.subject, body or tracking.subject, settings.DEFAULT_FROM_EMAIL, [tracking.recipient_email], html_message=html, fail_silently=True)
    tracking.body = body or ""
    tracking.sent_at = timezone.now()
    tracking.save(update_fields=["body", "sent_at"])
    return tracking


def track_email_open(token) -> None:
    """Record an email open (increments count, sets first-opened timestamp)."""
    tracking = EmailTracking.all_objects.filter(token=token).first()
    if tracking is None:
        return
    now = timezone.now()
    updates = {"opens_count": tracking.opens_count + 1}
    if tracking.opened_at is None:
        updates["opened_at"] = now
    EmailTracking.all_objects.filter(pk=tracking.pk).update(**updates)
