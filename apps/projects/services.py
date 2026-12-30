"""Project services: summaries, Kanban board data and Gantt data."""

from decimal import Decimal

from django.db.models import Sum

from .models import Project, ProjectTask


def project_summary(project: Project) -> dict:
    """Aggregate task, time and budget figures for a project."""
    tasks = project.tasks.all()
    task_counts = {status: tasks.filter(status=status).count() for status, _ in ProjectTask.STATUS_CHOICES}
    hours = project.time_entries.aggregate(total=Sum("hours"))["total"] or Decimal("0.00")
    expenses = project.expenses.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    return {
        "tasks_total": tasks.count(),
        "task_counts": task_counts,
        "hours_logged": hours,
        "expenses_total": expenses,
        "budget": project.budget,
        "budget_remaining": (project.budget or Decimal("0.00")) - expenses,
        "progress": project.progress,
    }


def kanban_board(project: Project) -> list[dict]:
    """Return tasks grouped into Kanban columns."""
    columns = []
    for status, label in ProjectTask.STATUS_CHOICES:
        columns.append(
            {
                "status": status,
                "label": label,
                "tasks": list(
                    project.tasks.filter(status=status).values("id", "title", "priority", "assigned_to__first_name", "assigned_to__last_name", "due_date", "progress")
                ),
            }
        )
    return columns


def gantt_data(project: Project) -> list[dict]:
    """Return task bars for a Gantt chart."""
    rows = []
    for task in project.tasks.order_by("start_date", "due_date"):
        rows.append(
            {
                "id": task.pk,
                "title": task.title,
                "start": task.start_date.isoformat() if task.start_date else None,
                "end": task.due_date.isoformat() if task.due_date else None,
                "progress": task.progress,
                "status": task.status,
            }
        )
    return rows


def team_hours_by_user(project: Project) -> list[dict]:
    """Return logged hours grouped by user for collaboration reporting."""
    rows = project.time_entries.values("user__first_name", "user__last_name", "user__email").annotate(hours=Sum("hours"))
    return [{"name": f"{r['user__first_name'] or ''} {r['user__last_name'] or ''}".strip() or r["user__email"] or "Unassigned", "hours": r["hours"] or 0} for r in rows]
