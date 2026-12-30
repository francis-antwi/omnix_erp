"""Helpdesk web views: ticket detail with reply form and status actions."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from apps.core.crud import ModuleDetailView
from apps.core.exceptions import ERPError
from apps.core.permissions import require_perm

from . import services
from .models import Ticket


class TicketDetailView(ModuleDetailView):
    """Ticket conversation view."""

    template_name = "helpdesk/ticket_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        replies = self.object.replies.select_related("author")
        if not self.request.user.has_perm_code("helpdesk.update"):
            replies = replies.filter(is_internal=False)
        context["replies"] = replies
        return context


@login_required
@require_POST
@require_perm("helpdesk.update")
def ticket_reply(request, pk):
    """Add a reply or internal note to a ticket."""
    ticket = get_object_or_404(Ticket, pk=pk)
    try:
        services.add_reply(ticket, request.user, request.POST.get("body", ""), is_internal=bool(request.POST.get("is_internal")))
        messages.success(request, "Reply added.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("helpdesk_tickets_detail", pk=ticket.pk)


@login_required
@require_POST
@require_perm("helpdesk.update")
def ticket_resolve(request, pk):
    """Resolve a ticket."""
    ticket = get_object_or_404(Ticket, pk=pk)
    try:
        services.resolve_ticket(ticket, request.user)
        messages.success(request, f"Ticket {ticket.number} resolved.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("helpdesk_tickets_detail", pk=ticket.pk)


@login_required
@require_POST
@require_perm("helpdesk.update")
def ticket_reopen(request, pk):
    """Reopen a ticket."""
    ticket = get_object_or_404(Ticket, pk=pk)
    try:
        services.reopen_ticket(ticket, request.user)
        messages.success(request, f"Ticket {ticket.number} reopened.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("helpdesk_tickets_detail", pk=ticket.pk)
