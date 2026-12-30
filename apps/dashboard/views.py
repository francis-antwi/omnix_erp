"""Dashboard home view."""

from datetime import timedelta
from datetime import date

from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from apps.analytics import services as analytics
from apps.audit.services import recent_activity
from apps.calendar.services import calendar_feed

from .admin import register_nothing  # noqa: F401  (keeps admin module importable)


def _upcoming_when(item: dict) -> str:
    """Format a calendar feed item's start for display on the dashboard."""
    start = item.get("start") or item.get("date") or ""
    moment = parse_datetime(start) if "T" in str(start) else None
    if moment is not None:
        if timezone.is_aware(moment):
            moment = timezone.localtime(moment)
        if item.get("all_day"):
            return moment.strftime("%d %b %Y")
        return moment.strftime("%d %b %Y, %H:%M")
    day = parse_date(str(start))
    if day is not None:
        return day.strftime("%d %b %Y")
    return str(start)


@login_required
def home(request):
    """Render the dashboard. Users without a company see a guidance page."""
    company = request.company
    if company is None:
        return render(request, "dashboard/home.html", {"no_company": True})
    metrics = analytics.dashboard_metrics(company)
    today = timezone.localdate()
    upcoming = calendar_feed(company, today, today + timedelta(days=7))
    for item in upcoming:
        item["when"] = _upcoming_when(item)
    from apps.notifications.models import Notification

    notifications = Notification.all_objects.filter(recipient=request.user).order_by("-created_at")[:5]
    forecast = analytics.sales_forecast(company, 3)
    revenue_year = analytics.monthly_revenue(company, 12)
    expenses_year = analytics.monthly_expenses(company, 12)

    from apps.sales.models import SalesInvoice, SalesInvoiceItem

    orders_qs = SalesInvoice.all_objects.filter(company=company).exclude(status="cancelled")
    order_count = orders_qs.count()
    monthly_orders: dict[str, int] = {}
    for row in orders_qs.values("invoice_date"):
        key = row["invoice_date"].strftime("%Y-%m")
        monthly_orders[key] = monthly_orders.get(key, 0) + 1

    chart_months = []
    for rev_row, exp_row in zip(revenue_year, expenses_year):
        day = date.fromisoformat(rev_row["month"] + "-01")
        month_orders = monthly_orders.get(rev_row["month"], 0)
        chart_months.append(
            {
                "label": day.strftime("%b"),
                "month": rev_row["month"],
                "revenue": round(rev_row["value"], 2),
                "expense": round(exp_row["value"], 2),
                "profit": round(rev_row["value"] - exp_row["value"], 2),
                "orders": month_orders,
                "avg_order": round(rev_row["value"] / month_orders, 2) if month_orders else 0.0,
            }
        )

    def pct_change(key):
        if len(chart_months) < 2:
            return None
        current = chart_months[-1][key]
        previous = chart_months[-2][key]
        if not previous:
            return None
        return round((current - previous) / previous * 100, 1)

    avg_order_value = round(metrics["revenue"] / order_count, 2) if order_count else 0.0
    kpis = [
        {"label": "Total Revenue", "value": metrics["revenue"], "money": True, "delta": pct_change("revenue"), "spark": "revenue"},
        {"label": "Total Orders", "value": order_count, "money": False, "delta": pct_change("orders"), "spark": "orders"},
        {"label": "Gross Profit", "value": metrics["profit"], "money": True, "delta": pct_change("profit"), "spark": "profit"},
        {"label": "Avg. Order Value", "value": avg_order_value, "money": True, "delta": pct_change("avg_order"), "spark": "avg_order"},
    ]

    top_products_qs = (
        SalesInvoiceItem.all_objects.filter(invoice__company=company)
        .exclude(invoice__status="cancelled")
        .values("description")
        .annotate(total=Sum("line_total"))
        .order_by("-total")[:5]
    )
    top_products = []
    top_max = float(top_products_qs[0]["total"] or 0) if top_products_qs else 0
    for row in top_products_qs:
        total = float(row["total"] or 0)
        top_products.append(
            {
                "name": row["description"],
                "total": total,
                "pct": round(total / top_max * 100, 1) if top_max else 0,
            }
        )

    recent_orders = list(orders_qs.select_related("customer").order_by("-invoice_date", "-id")[:6])

    context = {
        "no_company": False,
        "metrics": metrics,
        "kpis": kpis,
        "top_products": top_products,
        "recent_orders": recent_orders,
        "period_today": today,
        "chart_months": chart_months,
        "period_label": f"{date.fromisoformat(revenue_year[0]['month'] + '-01'):%b %Y} – {date.fromisoformat(revenue_year[-1]['month'] + '-01'):%b %Y}" if revenue_year else "",
        "max_revenue": max((row["revenue"] for row in chart_months), default=0),
        "has_sales_data": any(row["revenue"] or row["profit"] for row in chart_months),
        "forecast": forecast,
        "insights": analytics.company_insights(company),
        "recent_activity": recent_activity(company, 8),
        "notifications": notifications,
        "upcoming": upcoming[:8],
        "sales_forecast_labels": [item["month"] for item in forecast["forecast"]],
    }
    return render(request, "dashboard/home.html", context)
