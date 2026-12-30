"""Web URLs and module registry for accounting."""

from datetime import date

from django.shortcuts import render
from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.permissions import require_perm
from apps.core.registry import Module, register_modules

from . import services
from .models import Account, Budget, JournalEntry

app_name = "accounting"

MODULES = register_modules(
    [
        Module(app_label="accounting", slug="accounts", model=Account, label="Account", icon="bi-journal-bookmark", columns=[("code", "Code"), ("name", "Name"), ("account_type", "Type"), ("is_active", "Active")], search_fields=["code", "name"], description="Chart of accounts."),
        Module(app_label="accounting", slug="journal-entries", model=JournalEntry, label="Journal Entry", icon="bi-journal-text", read_only=True, columns=[("number", "Number"), ("date", "Date"), ("description", "Description"), ("source", "Source"), ("status", "Status")], search_fields=["number", "description", "reference"], description="Double-entry journals (create through the API or source documents)."),
        Module(app_label="accounting", slug="budgets", model=Budget, label="Budget", icon="bi-pie-chart", search_fields=["name"], description="Account budgets."),
    ]
)


@require_perm("accounting.view")
def report_view(request, report_type):
    """Render a financial report: trial-balance, profit-loss, balance-sheet or cash-flow."""
    company = request.company
    start = date.fromisoformat(request.GET["start"]) if request.GET.get("start") else None
    end = date.fromisoformat(request.GET["end"]) if request.GET.get("end") else None
    as_of = date.fromisoformat(request.GET["as_of"]) if request.GET.get("as_of") else None
    context = {"report_type": report_type, "start": start, "end": end, "as_of": as_of}
    if report_type == "trial-balance":
        context["report"] = services.trial_balance(company, as_of)
        context["title"] = "Trial Balance"
    elif report_type == "profit-loss":
        context["report"] = services.profit_and_loss(company, start, end)
        context["title"] = "Profit and Loss"
    elif report_type == "balance-sheet":
        context["report"] = services.balance_sheet(company, as_of)
        context["title"] = "Balance Sheet"
    elif report_type == "cash-flow":
        context["report"] = services.cash_flow(company, start, end)
        context["title"] = "Cash Flow Statement"
    else:
        from django.http import Http404

        raise Http404("Unknown report")
    return render(request, "accounting/report.html", context)


urlpatterns = crud_urlpatterns(MODULES) + [
    path("reports/<str:report_type>/", report_view, name="report"),
]
