"""Calendar web views: month grid with aggregated events."""

from datetime import date

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.core.permissions import require_perm

from . import services


@login_required
@require_perm("calendar.view")
def calendar_view(request):
    """Render a month grid with events, holidays, leave and project deadlines."""
    today = date.today()
    try:
        year = int(request.GET.get("year", today.year))
        month = int(request.GET.get("month", today.month))
        if not 1 <= month <= 12:
            raise ValueError
    except (TypeError, ValueError):
        year, month = today.year, today.month
    weeks = services.month_grid(year, month)
    first_day = weeks[0][0]
    last_day = weeks[-1][-1]
    items = services.calendar_feed(request.company, first_day, last_day) if request.company else []
    by_day = services.items_by_day(items)
    rows = []
    for week in weeks:
        days = []
        for day in week:
            days.append({"date": day, "in_month": day.month == month, "is_today": day == today, "items": by_day.get(day.isoformat(), [])})
        rows.append(days)
    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    return render(
        request,
        "calendar/month.html",
        {
            "year": year,
            "month": month,
            "month_label": date(year, month, 1).strftime("%B %Y"),
            "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            "weeks": rows,
            "prev_year": prev_year,
            "prev_month": prev_month,
            "next_year": next_year,
            "next_month": next_month,
            "upcoming": items[:12],
        },
    )
