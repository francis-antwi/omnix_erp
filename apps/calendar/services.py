"""Calendar services: aggregated calendar feed and month grid helper."""

import calendar as pycalendar
from datetime import date, datetime, time, timedelta

from django.urls import reverse
from django.utils import timezone

from .models import Event


def calendar_feed(company, start, end) -> list[dict]:
    """Return a unified list of events, holidays, approved leave and project deadlines.

    ``start`` and ``end`` may be dates or datetimes. Results include events that overlap the range.
    """
    tz = timezone.get_current_timezone()

    def as_dt(value, end_of_day=False):
        if isinstance(value, datetime):
            if timezone.is_naive(value):
                return timezone.make_aware(value, tz)
            return value
        combined = datetime.combine(value, time(23, 59, 59) if end_of_day else time(0, 0, 0))
        return timezone.make_aware(combined, tz)

    start_dt = as_dt(start)
    end_dt = as_dt(end, end_of_day=True)
    start_date = start_dt.date()
    end_date = end_dt.date()
    items = []

    for event in Event.all_objects.filter(company=company, start__lte=end_dt, start__gte=start_dt - timedelta(days=1)).select_related():
        event_end = event.end or event.start
        if event_end < start_dt:
            continue
        items.append(
            {
                "title": event.title,
                "type": event.event_type,
                "start": event.start.isoformat(),
                "end": (event.end or event.start).isoformat(),
                "all_day": event.all_day,
                "location": event.location,
                "url": reverse("calendar_events_detail", args=[event.pk]),
                "source": "event",
            }
        )

    from apps.hr.models import Holiday, LeaveRequest

    for holiday in Holiday.all_objects.filter(company=company, date__gte=start_date, date__lte=end_date):
        items.append({"title": holiday.name, "type": "holiday", "start": holiday.date.isoformat(), "end": holiday.date.isoformat(), "all_day": True, "location": "", "url": reverse("hr_holidays_detail", args=[holiday.pk]), "source": "holiday"})

    for leave in LeaveRequest.all_objects.filter(company=company, status="approved", start_date__lte=end_date, end_date__gte=start_date).select_related("employee"):
        items.append({"title": f"Leave: {leave.employee.full_name}", "type": "leave", "start": leave.start_date.isoformat(), "end": leave.end_date.isoformat(), "all_day": True, "location": "", "url": reverse("hr_leave-requests_detail", args=[leave.pk]), "source": "leave"})

    from apps.projects.models import Milestone, ProjectTask

    for task in ProjectTask.all_objects.filter(company=company, due_date__gte=start_date, due_date__lte=end_date).select_related("project"):
        items.append({"title": f"Task due: {task.title} ({task.project.code})", "type": "deadline", "start": task.due_date.isoformat(), "end": task.due_date.isoformat(), "all_day": True, "location": "", "url": reverse("projects_tasks_detail", args=[task.pk]), "source": "task"})

    for milestone in Milestone.all_objects.filter(company=company, due_date__gte=start_date, due_date__lte=end_date).select_related("project"):
        items.append({"title": f"Milestone: {milestone.name} ({milestone.project.code})", "type": "deadline", "start": milestone.due_date.isoformat(), "end": milestone.due_date.isoformat(), "all_day": True, "location": "", "url": reverse("projects_milestones_detail", args=[milestone.pk]), "source": "milestone"})

    items.sort(key=lambda item: item["start"])
    return items


def month_grid(year: int, month: int) -> list[list[date]]:
    """Return weeks (Monday-first) of dates covering a month, including adjacent days."""
    cal = pycalendar.Calendar(firstweekday=0)
    weeks = []
    for week in cal.monthdatescalendar(year, month):
        weeks.append(list(week))
    return weeks


def items_by_day(items: list[dict]) -> dict:
    """Group feed items by their start date (YYYY-MM-DD)."""
    grouped: dict[str, list[dict]] = {}
    for item in items:
        day = str(item["start"])[:10]
        grouped.setdefault(day, []).append(item)
    return grouped
