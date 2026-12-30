"""Web URLs and module registry for HR."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules
from apps.core.search import register_search

from .models import (
    Applicant, Attendance, Benefit, Department, Designation, DisciplinaryRecord, Employee,
    EmployeeContract, EmployeeDocument, EmployeeLoan, Holiday, JobOpening, LeaveRequest,
    LeaveType, PerformanceReview, Promotion, Shift, TrainingRecord, Transfer,
)

app_name = "hr"


def _m(slug, model, label, icon="bi-people"):
    return Module(app_label="hr", slug=slug, model=model, label=label, icon=icon, description=f"Manage {label.lower()} records.")


MODULES = register_modules(
    [
        _m("employees", Employee, "Employee", "bi-person-badge"),
        _m("departments", Department, "Department", "bi-building"),
        _m("designations", Designation, "Designation"),
        _m("attendance", Attendance, "Attendance", "bi-clock"),
        _m("leave-requests", LeaveRequest, "Leave Request", "bi-calendar-x"),
        _m("leave-types", LeaveType, "Leave Type", "bi-calendar-heart"),
        _m("shifts", Shift, "Shift", "bi-clock-history"),
        _m("holidays", Holiday, "Holiday", "bi-calendar-event"),
        _m("job-openings", JobOpening, "Job Opening", "bi-briefcase"),
        _m("applicants", Applicant, "Applicant", "bi-person-plus"),
        _m("performance-reviews", PerformanceReview, "Performance Review", "bi-star"),
        _m("training-records", TrainingRecord, "Training", "bi-mortarboard"),
        _m("promotions", Promotion, "Promotion", "bi-arrow-up-circle"),
        _m("transfers", Transfer, "Transfer", "bi-arrow-left-right"),
        _m("employee-documents", EmployeeDocument, "Employee Document", "bi-file-earmark-person"),
        _m("employee-contracts", EmployeeContract, "Contract", "bi-file-earmark-text"),
        _m("employee-loans", EmployeeLoan, "Employee Loan", "bi-cash-coin"),
        _m("benefits", Benefit, "Benefit", "bi-gift"),
        _m("disciplinary-records", DisciplinaryRecord, "Disciplinary Record", "bi-exclamation-triangle"),
    ]
)

register_search(Employee, ["first_name", "last_name", "employee_number", "email"], "Employees", "hr_employees_detail", "hr")
register_search(Department, ["name", "code"], "Departments", "hr_departments_detail", "hr")
register_search(LeaveRequest, ["employee__first_name", "employee__last_name", "reason"], "Leave Requests", "hr_leave-requests_detail", "hr")

urlpatterns = crud_urlpatterns(MODULES)
