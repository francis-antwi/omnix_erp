"""Web URLs and module registry for helpdesk."""

from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from . import services
from .models import SlaPolicy, Ticket, TicketCategory
from .views import TicketDetailView, ticket_reopen, ticket_reply, ticket_resolve

app_name = "helpdesk"


def create_ticket_from_form(form, request):
    """Create a ticket through the SLA-aware service from the generic module."""
    data = form.cleaned_data
    ticket = services.create_ticket(
        request.company,
        subject=data.get("subject", ""),
        description=data.get("description", ""),
        priority=data.get("priority", "medium"),
        category=data.get("category"),
        requester=request.user,
        requester_name=data.get("requester_name", ""),
        requester_email=data.get("requester_email", ""),
        user=request.user,
        attachment=data.get("attachment"),
    )
    ticket.assigned_to = data.get("assigned_to")
    ticket.save(update_fields=["assigned_to"])
    return ticket


MODULES = register_modules(
    [
        Module(app_label="helpdesk", slug="tickets", model=Ticket, label="Ticket", icon="bi-life-preserver", detail_view=TicketDetailView, create_service=create_ticket_from_form, columns=[("number", "Number"), ("subject", "Subject"), ("requester_name", "Requester"), ("priority", "Priority"), ("status", "Status"), ("due_at", "Due")], search_fields=["number", "subject", "requester_name", "requester_email"]),
        Module(app_label="helpdesk", slug="categories", model=TicketCategory, label="Ticket Category", icon="bi-tags", search_fields=["name"]),
        Module(app_label="helpdesk", slug="sla-policies", model=SlaPolicy, label="SLA Policy", icon="bi-stopwatch", search_fields=["name"]),
    ]
)

urlpatterns = crud_urlpatterns(MODULES) + [
    path("tickets/<int:pk>/reply/", ticket_reply, name="ticket_reply"),
    path("tickets/<int:pk>/resolve/", ticket_resolve, name="ticket_resolve"),
    path("tickets/<int:pk>/reopen/", ticket_reopen, name="ticket_reopen"),
]
