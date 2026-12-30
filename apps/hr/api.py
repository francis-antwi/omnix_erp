"""REST API for HR models."""

from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.api import TenantModelSerializer, TenantViewSet

from . import services
from .models import (
    Applicant,
    Attendance,
    Benefit,
    Department,
    Designation,
    DisciplinaryRecord,
    Employee,
    EmployeeContract,
    EmployeeDocument,
    EmployeeLoan,
    Holiday,
    JobOpening,
    LeaveRequest,
    LeaveType,
    PerformanceReview,
    Promotion,
    Shift,
    TrainingRecord,
    Transfer,
)


def _serializer(model):
    """Build a plain ModelSerializer subclass for HR models without custom fields."""
    meta = type("Meta", (TenantModelSerializer.Meta,), {"model": model})
    return type(f"{model.__name__}Serializer", (TenantModelSerializer,), {"Meta": meta})


from rest_framework import serializers  # noqa: E402


class EmployeeSerializer(TenantModelSerializer):
    """Employee serializer."""

    department_name = serializers.CharField(source="department.name", read_only=True, default="")
    designation_name = serializers.CharField(source="designation.name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = Employee
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "employee_number")


class LeaveRequestSerializer(TenantModelSerializer):
    """Leave request serializer."""

    days = serializers.IntegerField(read_only=True)
    employee_name = serializers.CharField(source="employee.full_name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = LeaveRequest
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "status", "approved_by", "approved_at")


class LeaveRequestViewSet(TenantViewSet):
    """Leave requests with approve/reject workflow actions."""

    model = LeaveRequest
    serializer_class = LeaveRequestSerializer
    filterset_fields = ["status", "leave_type", "employee"]
    search_fields = ["employee__first_name", "employee__last_name", "reason"]
    ordering_fields = ["start_date", "created_at"]
    select_related_fields = ("employee", "leave_type")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """Approve a pending leave request."""
        leave = self.get_object()
        services.approve_leave(leave, request.user)
        return Response(self.get_serializer(leave).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """Reject a pending leave request."""
        leave = self.get_object()
        services.reject_leave(leave, request.user)
        return Response(self.get_serializer(leave).data)


class DepartmentViewSet(TenantViewSet):
    model = Department
    serializer_class = _serializer(Department)
    search_fields = ["name", "code", "manager_name"]
    ordering_fields = ["name"]


class DesignationViewSet(TenantViewSet):
    model = Designation
    serializer_class = _serializer(Designation)
    filterset_fields = ["department"]
    search_fields = ["name", "grade"]


class EmployeeViewSet(TenantViewSet):
    model = Employee
    serializer_class = EmployeeSerializer
    filterset_fields = ["department", "designation", "status", "employment_type", "branch"]
    search_fields = ["first_name", "last_name", "employee_number", "email", "phone"]
    ordering_fields = ["first_name", "hire_date", "basic_salary"]
    select_related_fields = ("department", "designation", "branch")


class ShiftViewSet(TenantViewSet):
    model = Shift
    serializer_class = _serializer(Shift)
    search_fields = ["name"]


class HolidayViewSet(TenantViewSet):
    model = Holiday
    serializer_class = _serializer(Holiday)
    search_fields = ["name"]
    ordering_fields = ["date"]


class AttendanceViewSet(TenantViewSet):
    model = Attendance
    serializer_class = _serializer(Attendance)
    filterset_fields = ["status", "employee", "date", "shift"]
    search_fields = ["employee__first_name", "employee__last_name", "remarks"]
    ordering_fields = ["date"]


class LeaveTypeViewSet(TenantViewSet):
    model = LeaveType
    serializer_class = _serializer(LeaveType)
    search_fields = ["name"]


class JobOpeningViewSet(TenantViewSet):
    model = JobOpening
    serializer_class = _serializer(JobOpening)
    filterset_fields = ["status", "department"]
    search_fields = ["title", "location"]


class ApplicantViewSet(TenantViewSet):
    model = Applicant
    serializer_class = _serializer(Applicant)
    filterset_fields = ["stage", "job_opening"]
    search_fields = ["first_name", "last_name", "email"]


class PerformanceReviewViewSet(TenantViewSet):
    model = PerformanceReview
    serializer_class = _serializer(PerformanceReview)
    filterset_fields = ["employee"]
    search_fields = ["employee__first_name", "employee__last_name", "reviewer_name"]


class TrainingRecordViewSet(TenantViewSet):
    model = TrainingRecord
    serializer_class = _serializer(TrainingRecord)
    filterset_fields = ["status", "employee"]
    search_fields = ["title", "provider"]


class PromotionViewSet(TenantViewSet):
    model = Promotion
    serializer_class = _serializer(Promotion)
    filterset_fields = ["employee"]
    search_fields = ["employee__first_name", "employee__last_name"]


class TransferViewSet(TenantViewSet):
    model = Transfer
    serializer_class = _serializer(Transfer)
    filterset_fields = ["employee", "from_branch", "to_branch"]


class EmployeeDocumentViewSet(TenantViewSet):
    model = EmployeeDocument
    serializer_class = _serializer(EmployeeDocument)
    filterset_fields = ["employee", "document_type"]
    search_fields = ["title", "document_type"]


class EmployeeContractViewSet(TenantViewSet):
    model = EmployeeContract
    serializer_class = _serializer(EmployeeContract)
    filterset_fields = ["employee", "status", "contract_type"]


class EmployeeLoanViewSet(TenantViewSet):
    model = EmployeeLoan
    serializer_class = _serializer(EmployeeLoan)
    filterset_fields = ["employee", "status"]


class BenefitViewSet(TenantViewSet):
    model = Benefit
    serializer_class = _serializer(Benefit)
    filterset_fields = ["employee", "frequency"]
    search_fields = ["name"]


class DisciplinaryRecordViewSet(TenantViewSet):
    model = DisciplinaryRecord
    serializer_class = _serializer(DisciplinaryRecord)
    filterset_fields = ["employee", "severity"]


from rest_framework.routers import DefaultRouter  # noqa: E402

router = DefaultRouter()
router.register("hr/employees", EmployeeViewSet, basename="hr-employees")
router.register("hr/departments", DepartmentViewSet, basename="hr-departments")
router.register("hr/designations", DesignationViewSet, basename="hr-designations")
router.register("hr/shifts", ShiftViewSet, basename="hr-shifts")
router.register("hr/holidays", HolidayViewSet, basename="hr-holidays")
router.register("hr/attendance", AttendanceViewSet, basename="hr-attendance")
router.register("hr/leave-types", LeaveTypeViewSet, basename="hr-leave-types")
router.register("hr/leave-requests", LeaveRequestViewSet, basename="hr-leave-requests")
router.register("hr/job-openings", JobOpeningViewSet, basename="hr-job-openings")
router.register("hr/applicants", ApplicantViewSet, basename="hr-applicants")
router.register("hr/performance-reviews", PerformanceReviewViewSet, basename="hr-performance-reviews")
router.register("hr/training-records", TrainingRecordViewSet, basename="hr-training-records")
router.register("hr/promotions", PromotionViewSet, basename="hr-promotions")
router.register("hr/transfers", TransferViewSet, basename="hr-transfers")
router.register("hr/employee-documents", EmployeeDocumentViewSet, basename="hr-employee-documents")
router.register("hr/employee-contracts", EmployeeContractViewSet, basename="hr-employee-contracts")
router.register("hr/employee-loans", EmployeeLoanViewSet, basename="hr-employee-loans")
router.register("hr/benefits", BenefitViewSet, basename="hr-benefits")
router.register("hr/disciplinary-records", DisciplinaryRecordViewSet, basename="hr-disciplinary-records")
