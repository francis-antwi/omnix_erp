"""Billing web views for company users."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .models import Subscription, SubscriptionInvoice
from .services import active_seat_count, user_limit_for_company


@login_required
def overview(request):
    """Show the active company subscription, its period and invoices."""
    company = getattr(request, "company", None)
    subscription = None
    invoices = []
    if company is not None:
        subscription = Subscription.objects.filter(company=company).select_related("plan").first()
        invoices = list(SubscriptionInvoice.objects.filter(company=company).select_related("plan").order_by("-issued_at", "-id")[:50])
    context = {
        "subscription": subscription,
        "invoices": invoices,
        "unpaid_invoices": [invoice for invoice in invoices if invoice.status == "unpaid"],
        "seat_count": active_seat_count(company),
        "user_limit": user_limit_for_company(company),
    }
    return render(request, "billing/overview.html", context)
