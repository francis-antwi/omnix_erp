"""Web URLs and module registry for CRM, including the email open-tracking pixel."""

from django.http import HttpResponse
from django.urls import path
from django.views.decorators.csrf import csrf_exempt

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules
from apps.core.search import register_search

from . import services
from .models import Campaign, Contact, CrmNote, CrmTask, EmailTracking, FollowUp, Lead, Opportunity

app_name = "crm"


def _m(slug, model, label, icon):
    return Module(app_label="crm", slug=slug, model=model, label=label, icon=icon, description=f"Manage {label.lower()} records.")


MODULES = register_modules(
    [
        _m("leads", Lead, "Lead", "bi-person-plus"),
        _m("opportunities", Opportunity, "Opportunity", "bi-bullseye"),
        _m("contacts", Contact, "Contact", "bi-person-rolodex"),
        _m("follow-ups", FollowUp, "Follow-up", "bi-telephone-forward"),
        _m("tasks", CrmTask, "CRM Task", "bi-check2-square"),
        _m("notes", CrmNote, "CRM Note", "bi-journal"),
        _m("campaigns", Campaign, "Campaign", "bi-megaphone"),
        _m("emails", EmailTracking, "Tracked Email", "bi-envelope-open"),
    ]
)

register_search(Lead, ["name", "company_name", "email", "phone"], "Leads", "crm_leads_detail", "crm")
register_search(Opportunity, ["name"], "Opportunities", "crm_opportunities_detail", "crm")


@csrf_exempt
def track_email_open(request, token):
    """Return a 1x1 tracking pixel and record the open. No auth required (email clients)."""
    services.track_email_open(token)
    response = HttpResponse(services.TRACKING_PIXEL, content_type="image/gif")
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


urlpatterns = crud_urlpatterns(MODULES) + [
    path("track/<uuid:token>.gif", track_email_open, name="track_email_open"),
]
