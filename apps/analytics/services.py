"""Analytics services: KPIs, statistical forecasting, expense/HR analysis, insights and assistant."""

import logging
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, F, Sum
from django.utils import timezone

from apps.analytics.ai import AIProviderError, get_ai_provider
from apps.analytics.tools import TOOL_DEFINITIONS, execute_tool

logger = logging.getLogger(__name__)

ZERO = Decimal("0.00")


def _f(value) -> float:
    return float(value or 0)


# ------------------------------------------------------------ forecasting ----
def moving_average_forecast(values: list[float], periods: int = 3, window: int = 3) -> list[float]:
    """Forecast future values with a simple moving average of the last ``window`` points."""
    if not values:
        return [0.0] * periods
    tail = values[-window:]
    average = sum(tail) / len(tail)
    return [round(average, 2) for _ in range(periods)]


def linear_regression_forecast(values: list[float], periods: int = 3) -> list[float]:
    """Forecast future values by fitting a least-squares line to the history."""
    n = len(values)
    if n == 0:
        return [0.0] * periods
    if n == 1:
        return [round(max(0.0, values[0]), 2) for _ in range(periods)]
    mean_x = (n - 1) / 2
    mean_y = sum(values) / n
    denominator = sum((x - mean_x) ** 2 for x in range(n))
    if denominator == 0:
        return [round(max(0.0, mean_y), 2) for _ in range(periods)]
    slope = sum((x - mean_x) * (y - mean_y) for x, y in enumerate(values)) / denominator
    intercept = mean_y - slope * mean_x
    return [round(max(0.0, intercept + slope * x), 2) for x in range(n, n + periods)]


def _month_keys(start: date, count: int) -> list[tuple[date, str]]:
    keys = []
    year, month = start.year, start.month
    for _ in range(count):
        keys.append((date(year, month, 1), f"{year:04d}-{month:02d}"))
        month += 1
        if month > 12:
            month = 1
            year += 1
    return keys


# ---------------------------------------------------------------- metrics ----
def monthly_revenue(company, months: int = 12) -> list[dict]:
    """Return posted invoice revenue per month for the trailing ``months`` months."""
    from apps.sales.models import SalesInvoice

    today = timezone.localdate()
    first_month = date(today.year, today.month, 1)
    # Step back (months-1) months.
    year, month = first_month.year, first_month.month - (months - 1)
    while month <= 0:
        month += 12
        year -= 1
    keys = _month_keys(date(year, month, 1), months)
    sales = (
        SalesInvoice.all_objects.filter(company=company, status__in=["posted", "partial", "paid", "overdue"], invoice_date__gte=keys[0][0])
        .values("invoice_date", "total")
    )
    buckets = {label: ZERO for _, label in keys}
    for row in sales:
        label = row["invoice_date"].strftime("%Y-%m")
        if label in buckets:
            buckets[label] += row["total"] or ZERO
    return [{"month": label, "value": _f(buckets[label])} for _, label in keys]


def sales_forecast(company, periods: int = 3) -> dict:
    """Forecast monthly revenue from the trailing 12 months of posted invoices."""
    history = monthly_revenue(company, 12)
    values = [row["value"] for row in history]
    if len([v for v in values if v]) < 3:
        forecast_values = moving_average_forecast([v for v in values if v] or [0.0], periods=periods)
        method = "moving_average"
    else:
        forecast_values = linear_regression_forecast(values, periods=periods)
        method = "linear_regression"
    last_month = date.fromisoformat(history[-1]["month"] + "-01") if history else timezone.localdate()
    future_keys = _month_keys(date(last_month.year + (1 if last_month.month == 12 else 0), 1 if last_month.month == 12 else last_month.month + 1, 1), periods)
    forecast = [{"month": label, "value": value} for (_, label), value in zip(future_keys, forecast_values)]
    return {"history": history, "forecast": forecast, "method": method, "periods": periods}


def inventory_demand_forecast(company, top: int = 10) -> dict:
    """Estimate consumption rates, days of cover and suggested reorder quantities per product."""
    from apps.inventory.models import Product, StockMove

    today = timezone.localdate()
    since = today - timedelta(days=180)
    outgoing = (
        StockMove.all_objects.filter(company=company, move_type__in=["out", "sale"], moved_at__date__gte=since)
        .values("product_id")
        .annotate(total=Sum("quantity"))
    )
    consumed = {row["product_id"]: _f(row["total"]) for row in outgoing}
    products = Product.all_objects.filter(company=company, is_active=True, product_type="goods").annotate(on_hand=Sum("stock_items__quantity"))
    rows = []
    for product in products:
        on_hand = _f(product.on_hand)
        total_out = consumed.get(product.pk, 0.0)
        avg_daily = total_out / 180.0
        days_cover = (on_hand / avg_daily) if avg_daily > 0 else None
        monthly_demand = avg_daily * 30
        suggested = max(0.0, monthly_demand + _f(product.reorder_level) - on_hand) if avg_daily > 0 else max(0.0, _f(product.reorder_level) - on_hand)
        urgency = 1.0 if (days_cover is not None and days_cover < 15) else (0.5 if on_hand <= _f(product.reorder_level) else 0.0)
        rows.append(
            {
                "product_id": product.pk,
                "sku": product.sku,
                "product": product.name,
                "on_hand": round(on_hand, 2),
                "avg_daily_demand": round(avg_daily, 3),
                "monthly_demand": round(monthly_demand, 2),
                "days_of_cover": round(days_cover, 1) if days_cover is not None else None,
                "reorder_level": _f(product.reorder_level),
                "suggested_order": round(suggested, 2),
                "urgency": urgency,
            }
        )
    rows.sort(key=lambda r: (-r["urgency"], r["days_of_cover"] if r["days_of_cover"] is not None else 9999))
    return {"items": rows[:top], "method": "historical_consumption_180d"}


def monthly_expenses(company, months: int = 12) -> list[dict]:
    """Return posted expense amount per month for the trailing ``months`` months."""
    from apps.accounting.models import Account, JournalLine

    today = timezone.localdate()
    year, month = today.year, today.month - (months - 1)
    while month <= 0:
        month += 12
        year -= 1
    keys = _month_keys(date(year, month, 1), months)
    expense_ids = list(Account.all_objects.filter(company=company, account_type="expense").values_list("id", flat=True))
    lines = (
        JournalLine.all_objects.filter(company=company, journal__status="posted", journal__date__gte=keys[0][0], account_id__in=expense_ids)
        .values("journal__date", "debit", "credit")
    )
    buckets = {label: 0.0 for _, label in keys}
    for row in lines:
        label = row["journal__date"].strftime("%Y-%m")
        if label in buckets:
            buckets[label] += _f(row["debit"]) - _f(row["credit"])
    return [{"month": label, "value": round(buckets[label], 2)} for _, label in keys]


def expense_analysis(company) -> dict:
    """Expense breakdown by account plus a six-month monthly trend."""
    from apps.accounting.services import profit_and_loss

    pnl = profit_and_loss(company)
    by_category = [{"code": row["code"], "name": row["name"], "amount": _f(row["amount"])} for row in pnl["expenses"]]
    monthly = monthly_expenses(company, 6)
    total = sum(row["amount"] for row in by_category)
    return {
        "by_category": sorted(by_category, key=lambda r: r["amount"], reverse=True),
        "total": total,
        "largest": max(by_category, key=lambda r: r["amount"]) if by_category else None,
        "monthly": monthly,
    }


def hr_analytics(company) -> dict:
    """Headcount, attendance, leave and recruitment metrics."""
    from apps.hr.models import Applicant, Attendance, Employee, JobOpening, LeaveRequest
    from apps.hr.services import headcount_by_department

    employees = Employee.all_objects.filter(company=company)
    active = employees.filter(status="active")
    since = timezone.localdate() - timedelta(days=30)
    attendance = Attendance.all_objects.filter(company=company, date__gte=since)
    attendance_total = attendance.count()
    attended = attendance.filter(status__in=["present", "late"]).count()
    return {
        "headcount": active.count(),
        "total_employees": employees.count(),
        "by_department": headcount_by_department(company),
        "by_employment_type": list(active.values("employment_type").annotate(count=Count("id"))),
        "attendance_rate": round(attended / attendance_total * 100, 1) if attendance_total else None,
        "leave_pending": LeaveRequest.all_objects.filter(company=company, status="pending").count(),
        "leave_approved_upcoming": LeaveRequest.all_objects.filter(company=company, status="approved", end_date__gte=timezone.localdate()).count(),
        "open_openings": JobOpening.all_objects.filter(company=company, status="open").count(),
        "applicants": Applicant.all_objects.filter(company=company).count(),
    }


def dashboard_metrics(company) -> dict:
    """Core KPI numbers and chart series for the dashboard and analytics screens."""
    from apps.accounting.services import account_balance, cash_accounts, profit_and_loss
    from apps.crm.services import pipeline_summary
    from apps.customers.models import Customer
    from apps.crm.models import Lead
    from apps.helpdesk.models import Ticket
    from apps.hr.models import Employee
    from apps.inventory.models import Product
    from apps.inventory.services import low_stock_items, stock_valuation
    from apps.procurement.models import PurchaseOrder
    from apps.sales.models import SalesInvoice
    from apps.suppliers.models import Supplier

    pnl = profit_and_loss(company)
    cash_balance = sum((account_balance(acc) for acc in cash_accounts(company)), ZERO)
    open_invoices = SalesInvoice.all_objects.filter(company=company, status__in=["posted", "partial", "overdue"])
    receivables = open_invoices.aggregate(total=Sum(F("total") - F("amount_paid")))["total"] or ZERO
    overdue = open_invoices.filter(status="overdue").count()
    purchase_orders = list(PurchaseOrder.all_objects.filter(company=company, status__in=["approved", "partial", "received"]))
    payables = sum((po.balance_due for po in purchase_orders), ZERO)
    valuation = stock_valuation(company)
    low_stock = low_stock_items(company)
    expenses = expense_analysis(company)
    return {
        "revenue": _f(pnl["total_income"]),
        "expenses": _f(pnl["total_expense"]),
        "profit": _f(pnl["net_profit"]),
        "cash_balance": _f(cash_balance),
        "receivables": _f(receivables),
        "payables": _f(payables),
        "overdue_invoices": overdue,
        "sales_invoice_count": SalesInvoice.all_objects.filter(company=company).exclude(status="cancelled").count(),
        "inventory_value": _f(valuation["total_value"]),
        "product_count": Product.all_objects.filter(company=company, is_active=True).count(),
        "lead_count": Lead.all_objects.filter(company=company).count(),
        "low_stock_count": len(low_stock),
        "low_stock_items": low_stock[:5],
        "employee_count": Employee.all_objects.filter(company=company, status="active").count(),
        "open_tickets": Ticket.all_objects.filter(company=company).exclude(status__in=["resolved", "closed"]).count(),
        "customers": Customer.all_objects.filter(company=company, is_active=True).count(),
        "suppliers": Supplier.all_objects.filter(company=company, is_active=True).count(),
        "pipeline": pipeline_summary(company),
        "monthly_revenue": monthly_revenue(company, 6),
        "expense_breakdown": expenses["by_category"][:6],
        "expense_monthly": expenses["monthly"],
    }


def company_insights(company) -> list[dict]:
    """Rule-based insight cards computed from live company data."""
    metrics = dashboard_metrics(company)
    insights = []
    if metrics["profit"] < 0:
        insights.append({"title": "Loss warning", "body": f"Expenses exceed income by {abs(metrics['profit']):,.2f}. Review the largest expense categories.", "level": "danger"})
    elif metrics["revenue"] > 0:
        margin = metrics["profit"] / metrics["revenue"] * 100
        insights.append({"title": "Profit margin", "body": f"Net profit margin is {margin:.1f}% on revenue of {metrics['revenue']:,.2f}.", "level": "success" if margin >= 10 else "warning"})
    if metrics["low_stock_count"]:
        names = ", ".join(item["product"] for item in metrics["low_stock_items"][:3])
        insights.append({"title": "Low stock", "body": f"{metrics['low_stock_count']} product(s) are at or below reorder level: {names}.", "level": "warning"})
    if metrics["overdue_invoices"]:
        insights.append({"title": "Overdue invoices", "body": f"{metrics['overdue_invoices']} invoice(s) are overdue. Receivables total {metrics['receivables']:,.2f}.", "level": "danger"})
    if metrics["cash_balance"] < 0:
        insights.append({"title": "Cash position", "body": "Cash and bank balances are negative. Review collections and payment timing.", "level": "danger"})
    else:
        insights.append({"title": "Cash position", "body": f"Cash and bank balances total {metrics['cash_balance']:,.2f}.", "level": "info"})
    if metrics["open_tickets"] > 10:
        insights.append({"title": "Helpdesk load", "body": f"{metrics['open_tickets']} tickets are still open. Check SLA deadlines.", "level": "warning"})
    if metrics["payables"] > 0:
        insights.append({"title": "Supplier payables", "body": f"Outstanding purchase order balances total {metrics['payables']:,.2f}.", "level": "info"})
    return insights


# -------------------------------------------------------------- AI assistant ----
def _compact_context(company) -> dict:
    metrics = dashboard_metrics(company)
    forecast = sales_forecast(company, 3)
    inventory = inventory_demand_forecast(company, 5)
    hr = hr_analytics(company)
    return {
        "company": company.name,
        "currency": company.currency,
        "revenue": metrics["revenue"],
        "expenses": metrics["expenses"],
        "profit": metrics["profit"],
        "cash_balance": metrics["cash_balance"],
        "receivables": metrics["receivables"],
        "payables": metrics["payables"],
        "low_stock_count": metrics["low_stock_count"],
        "low_stock_items": [i["product"] for i in metrics["low_stock_items"]],
        "employee_count": metrics["employee_count"],
        "open_tickets": metrics["open_tickets"],
        "sales_forecast": forecast["forecast"],
        "hr": {"headcount": hr["headcount"], "leave_pending": hr["leave_pending"], "attendance_rate": hr["attendance_rate"]},
        "inventory_forecast": [{"product": i["product"], "days_of_cover": i["days_of_cover"], "suggested_order": i["suggested_order"]} for i in inventory["items"]],
    }


def local_answer(question: str, ctx: dict) -> str:
    """Compute a data-grounded answer to a business question without an LLM."""
    q = (question or "").lower()

    def money(value):
        return f"{ctx['currency']} {value:,.2f}"

    if any(word in q for word in ["forecast", "predict", "next month", "projection"]):
        forecast = ctx["sales_forecast"]
        lines = ", ".join(f"{item['month']}: {money(item['value'])}" for item in forecast)
        return f"Sales forecast for the next {len(forecast)} months (linear trend on trailing revenue): {lines}."
    if any(word in q for word in ["inventory", "stock", "reorder", "product"]):
        items = ctx["inventory_forecast"]
        if not items:
            return "There is no stock movement history yet, so no demand forecast is available."
        lines = "; ".join(
            f"{i['product']}: cover {i['days_of_cover']} days, suggested order {i['suggested_order']}" if i["days_of_cover"] is not None else f"{i['product']}: suggested order {i['suggested_order']}"
            for i in items
        )
        return f"Low stock products: {ctx['low_stock_count']}. Demand forecast: {lines}."
    if any(word in q for word in ["profit", "margin", "loss"]):
        margin = (ctx["profit"] / ctx["revenue"] * 100) if ctx["revenue"] else 0.0
        return f"Revenue is {money(ctx['revenue'])}, expenses are {money(ctx['expenses'])}, net profit is {money(ctx['profit'])} (margin {margin:.1f}%)."
    if any(word in q for word in ["expense", "cost", "spend"]):
        breakdown = ctx.get("expense_breakdown") or []
        if not breakdown:
            return f"Total expenses are {money(ctx['expenses'])}. No expense postings exist yet."
        top = "; ".join(f"{row['name']}: {money(row['amount'])}" for row in breakdown[:3])
        return f"Total expenses are {money(ctx['expenses'])}. Largest categories: {top}."
    if any(word in q for word in ["receiv", "overdue", "unpaid", "outstanding", "collect"]):
        return f"Outstanding receivables are {money(ctx['receivables'])} from posted unpaid invoices. Outstanding payables are {money(ctx['payables'])}."
    if any(word in q for word in ["cash", "bank", "liquidity"]):
        return f"Cash and bank balances total {money(ctx['cash_balance'])}. Receivables are {money(ctx['receivables'])} and payables are {money(ctx['payables'])}."
    if any(word in q for word in ["employee", "staff", "hr", "leave", "attendance", "headcount"]):
        hr = ctx["hr"]
        attendance = f"{hr['attendance_rate']}%" if hr["attendance_rate"] is not None else "not available"
        return f"You have {hr['headcount']} active employees, {hr['leave_pending']} pending leave requests and a 30-day attendance rate of {attendance}."
    if any(word in q for word in ["ticket", "helpdesk", "support"]):
        return f"There are {ctx['open_tickets']} open helpdesk tickets."
    if any(word in q for word in ["sales", "revenue", "income", "turnover"]):
        forecast = ctx["sales_forecast"]
        next_month = forecast[0] if forecast else {"value": 0}
        return f"Revenue to date is {money(ctx['revenue'])}. Next month sales forecast is {money(next_month['value'])}."
    return (
        f"Overview for {ctx['company']}: revenue {money(ctx['revenue'])}, profit {money(ctx['profit'])}, "
        f"cash {money(ctx['cash_balance'])}, receivables {money(ctx['receivables'])}, {ctx['employee_count']} employees, "
        f"{ctx['low_stock_count']} low-stock products. Ask about sales, forecast, expenses, inventory, receivables, cash or HR."
    )


def assistant_reply(question: str, company, user=None) -> dict:
    """Answer a business question with the configured AI provider (local engine fallback)."""
    question = (question or "").strip()
    if not question:
        return {"answer": "Ask a question about your sales, profit, expenses, cash, inventory, customers or employees.", "provider": "local", "suggestions": default_suggestions()}
    ctx = _compact_context(company)
    local = local_answer(question, ctx)
    provider = get_ai_provider()
    answer = local
    provider_name = provider.name
    if provider.name != "local":
        try:
            system = (
                "You are the Omnix ERP assistant. You can read and act on system data using the provided tools. "
                "Always confirm destructive actions before executing them. Answer concisely with key numbers. "
                "Use only the company context provided; if data is missing, say so."
            )

            def executor(name, params):
                return execute_tool(name, company, user, params)

            answer = provider.complete_with_tools(
                question,
                system=system,
                context={**ctx, "local_answer": local},
                tools=TOOL_DEFINITIONS,
                tool_executor=executor,
            )
        except AIProviderError as exc:
            logger.warning("AI provider failed, using local answer: %s", exc)
            answer = local
            provider_name = "local"
    return {"answer": answer, "provider": provider_name, "suggestions": default_suggestions()}


def default_suggestions() -> list[str]:
    """Suggested questions shown in the assistant UI."""
    return [
        "What is our revenue and profit?",
        "Forecast sales for the next 3 months",
        "Which products should we reorder?",
        "How much do customers owe us?",
        "What are our largest expenses?",
        "Summarise HR and attendance",
    ]


def summarize_report(company, report: dict) -> str:
    """Summarise a report with the AI provider (local heuristic when no API key)."""
    rows = report.get("rows") or []
    headers = report.get("headers") or []
    provider = get_ai_provider()
    sample_lines = [f"{report.get('title', 'Report')} - {len(rows)} rows"]
    for row in rows[:10]:
        sample_lines.append(" | ".join(f"{headers[i] if i < len(headers) else i}: {value}" for i, value in enumerate(row)))
    text = "\n".join(sample_lines)
    if provider.name != "local":
        try:
            return provider.summarize(text, instruction="Summarise this ERP report in 3-4 short sentences with key numbers.")
        except AIProviderError:
            pass
    return provider.summarize(text)


def smart_search(company, query: str, user=None) -> dict:
    """Natural-language search: detect the intended module and run global search."""
    from apps.core.search import global_search

    query = (query or "").strip()
    if not query:
        return {"query": query, "interpretation": "Enter a search phrase.", "groups": []}
    mapping = [
        ("invoice", "sales"), ("sale", "sales"), ("customer", "customers"), ("supplier", "suppliers"),
        ("vendor", "suppliers"), ("employee", "hr"), ("product", "inventory"), ("stock", "inventory"),
        ("project", "projects"), ("ticket", "helpdesk"), ("asset", "assets"), ("vehicle", "fleet"),
        ("document", "documents"), ("expense", "finance"),
    ]
    lowered = query.lower()
    intended = next((app for word, app in mapping if word in lowered), None)
    groups = global_search(query, company, limit_per_model=8, user=user)
    if intended:
        preferred = [g for g in groups if g["label"].lower().startswith(intended[:4])]
        others = [g for g in groups if g not in preferred]
        groups = preferred + others
    interpretation = f"Showing results for {intended} related to '{query}'." if intended else f"Showing results for '{query}'."
    return {"query": query, "interpretation": interpretation, "groups": groups}
