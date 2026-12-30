"""HR services: leave workflow and attendance helpers."""

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError

from .models import Attendance, Employee, LeaveRequest


@transaction.atomic
def approve_leave(leave: LeaveRequest, user=None) -> LeaveRequest:
    """Approve a pending leave request and mark attendance as on_leave."""
    if leave.status != "pending":
        raise BusinessRuleError(f"Only pending leave requests can be approved (current status: {leave.status}).")
    leave.status = "approved"
    leave.approved_by = user if (user is not None and user.is_authenticated) else None
    leave.approved_at = timezone.now()
    leave.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    return leave


@transaction.atomic
def reject_leave(leave: LeaveRequest, user=None) -> LeaveRequest:
    """Reject a pending leave request."""
    if leave.status != "pending":
        raise BusinessRuleError(f"Only pending leave requests can be rejected (current status: {leave.status}).")
    leave.status = "rejected"
    leave.approved_by = user if (user is not None and user.is_authenticated) else None
    leave.approved_at = timezone.now()
    leave.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    return leave


def employee_attendance_summary(employee: Employee, start=None, end=None) -> dict:
    """Count attendance statuses for an employee in a date range."""
    qs = Attendance.objects.filter(employee=employee)
    if start:
        qs = qs.filter(date__gte=start)
    if end:
        qs = qs.filter(date__lte=end)
    counts = {row["status"]: row["total"] for row in qs.values("status").annotate(total=Count("id"))}
    return {"present": counts.get("present", 0), "absent": counts.get("absent", 0), "late": counts.get("late", 0), "on_leave": counts.get("on_leave", 0), "half_day": counts.get("half_day", 0)}


def headcount_by_department(company) -> list[dict]:
    """Return active headcount per department."""
    from .models import Department

    rows = []
    for dept in Department.all_objects.filter(company=company):
        rows.append({"department": dept.name, "count": Employee.all_objects.filter(company=company, department=dept, status="active").count()})
    unassigned = Employee.all_objects.filter(company=company, department__isnull=True, status="active").count()
    if unassigned:
        rows.append({"department": "Unassigned", "count": unassigned})
    return sorted(rows, key=lambda r: r["count"], reverse=True)
