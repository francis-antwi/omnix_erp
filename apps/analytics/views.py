"""Analytics web views: overview page with charts and AI assistant chat UI."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.core.permissions import require_perm

from . import services


@login_required
@require_perm("analytics.view")
def overview(request):
    """Analytics overview: KPIs, sales forecast, expense breakdown, HR and insights."""
    if request.company is None:
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied("No active company.")
    company = request.company
    metrics = services.dashboard_metrics(company)
    return render(
        request,
        "analytics/overview.html",
        {
            "metrics": metrics,
            "forecast": services.sales_forecast(company, 3),
            "expense": services.expense_analysis(company),
            "hr": services.hr_analytics(company),
            "inventory": services.inventory_demand_forecast(company, 8),
            "insights": services.company_insights(company),
        },
    )


@login_required
@require_perm("analytics.view")
def assistant(request):
    """AI assistant chat page (calls /api/v1/analytics/ai/chat/)."""
    return render(request, "analytics/assistant.html", {"suggestions": services.default_suggestions()})
