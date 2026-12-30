"""Admin configuration for HR models."""

from django.contrib import admin

from .models import (
    Applicant, Attendance, Benefit, Department, Designation, DisciplinaryRecord, Employee,
    EmployeeContract, EmployeeDocument, EmployeeLoan, Holiday, JobOpening, LeaveRequest,
    LeaveType, PerformanceReview, Promotion, Shift, TrainingRecord, Transfer,
)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("employee_number", "first_name", "last_name", "department", "designation", "status", "basic_salary")
    list_filter = ("status", "employment_type", "department", "company")
    search_fields = ("employee_number", "first_name", "last_name", "email")


@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
    list_display = ("employee", "leave_type", "start_date", "end_date", "status")
    list_filter = ("status", "leave_type")
    search_fields = ("employee__first_name", "employee__last_name")


class GenericHRAdmin(admin.ModelAdmin):
    list_per_page = 25
    list_filter = ("company",)


for _model in [Department, Designation, Attendance, LeaveType, Shift, Holiday, JobOpening, Applicant,
               PerformanceReview, TrainingRecord, Promotion, Transfer, EmployeeDocument,
               EmployeeContract, EmployeeLoan, Benefit, DisciplinaryRecord]:
    admin.site.register(_model, GenericHRAdmin)
