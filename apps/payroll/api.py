"""REST API for payroll: structures, tax brackets, payslips, bonuses, overtime and bank files."""

from django.http import HttpResponse
from django.urls import path
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from rest_framework.views import APIView

from apps.core.api import TenantModelSerializer, TenantViewSet, resolve_company

from . import services
from .models import Bonus, OvertimeRecord, Payslip, PayslipLine, SalaryStructure, TaxBracket


class SalaryStructureSerializer(TenantModelSerializer):
    """Salary structure serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = SalaryStructure


class TaxBracketSerializer(TenantModelSerializer):
    """Tax bracket serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = TaxBracket


class PayslipLineSerializer(TenantModelSerializer):
    """Payslip line serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = PayslipLine


class PayslipSerializer(TenantModelSerializer):
    """Payslip with lines and employee name."""

    lines = PayslipLineSerializer(many=True, read_only=True)
    employee_name = serializers.CharField(source="employee.full_name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = Payslip
        read_only_fields = (
            "company", "created_by", "created_at", "updated_at", "number", "status", "journal_entry",
            "paid_at", "gross_salary", "total_deductions", "net_salary",
        )


class BonusSerializer(TenantModelSerializer):
    """Bonus serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = Bonus


class OvertimeRecordSerializer(TenantModelSerializer):
    """Overtime record serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = OvertimeRecord
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "amount")


class PayslipViewSet(TenantViewSet):
    """Payslips with generate, approve and mark-paid actions."""

    model = Payslip
    serializer_class = PayslipSerializer
    filterset_fields = ["status", "employee", "pay_date"]
    search_fields = ["number", "employee__first_name", "employee__last_name"]
    ordering_fields = ["period_end", "net_salary", "created_at"]
    select_related_fields = ("employee",)
    prefetch_related_fields = ("lines",)
    action_permissions = {
        "generate": "payroll.create",
        "approve": "payroll.update",
        "mark_paid": "payroll.update",
    }

    @action(detail=False, methods=["post"])
    def generate(self, request):
        """Generate a draft payslip for an employee and period."""
        from apps.hr.models import Employee

        employee = Employee.objects.filter(pk=request.data.get("employee")).first()
        if employee is None:
            return Response({"employee": ["Employee not found in the active company."]}, status=400)
        if not request.data.get("period_start") or not request.data.get("period_end"):
            return Response({"detail": "period_start and period_end are required."}, status=400)
        try:
            slip = services.generate_payslip(
                employee,
                period_start=request.data.get("period_start"),
                period_end=request.data.get("period_end"),
                user=request.user,
                overtime=request.data.get("overtime", 0),
                bonus=request.data.get("bonus", 0),
                pay_date=request.data.get("pay_date") or None,
                notes=request.data.get("notes", ""),
            )
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(slip).data, status=201)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """Approve a payslip and post the salary journal."""
        slip = services.approve_payslip(self.get_object(), request.user)
        return Response(self.get_serializer(slip).data)

    @action(detail=True, methods=["post"], url_path="mark-paid")
    def mark_paid(self, request, pk=None):
        """Mark an approved payslip as paid."""
        slip = services.mark_payslip_paid(self.get_object(), request.user)
        return Response(self.get_serializer(slip).data)


class SalaryStructureViewSet(TenantViewSet):
    """Salary structures."""

    model = SalaryStructure
    serializer_class = SalaryStructureSerializer
    filterset_fields = ["is_active", "employee"]
    search_fields = ["name"]


class TaxBracketViewSet(TenantViewSet):
    """Progressive tax brackets."""

    model = TaxBracket
    serializer_class = TaxBracketSerializer
    search_fields = ["name"]


class BonusViewSet(TenantViewSet):
    """Bonuses."""

    model = Bonus
    serializer_class = BonusSerializer
    filterset_fields = ["employee", "is_paid"]
    search_fields = ["employee__first_name", "employee__last_name", "reason"]


class OvertimeRecordViewSet(TenantViewSet):
    """Overtime records."""

    model = OvertimeRecord
    serializer_class = OvertimeRecordSerializer
    filterset_fields = ["employee", "approved"]


class BankTransferFileView(APIView):
    """Download the bank transfer CSV for approved payslips."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        content = services.generate_bank_transfer_file(company)
        response = HttpResponse(content, content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="bank-transfer-file.csv"'
        return response


class PayrollSummaryView(APIView):
    """Payroll totals for the active company."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.payroll_summary(company, request.query_params.get("start"), request.query_params.get("end")))


router = DefaultRouter()
router.register("payroll/salary-structures", SalaryStructureViewSet, basename="payroll-salary-structures")
router.register("payroll/tax-brackets", TaxBracketViewSet, basename="payroll-tax-brackets")
router.register("payroll/payslips", PayslipViewSet, basename="payroll-payslips")
router.register("payroll/bonuses", BonusViewSet, basename="payroll-bonuses")
router.register("payroll/overtime", OvertimeRecordViewSet, basename="payroll-overtime")

urlpatterns = [
    path("payroll/bank-transfer-file/", BankTransferFileView.as_view(), name="api_payroll_bank_file"),
    path("payroll/summary/", PayrollSummaryView.as_view(), name="api_payroll_summary"),
]
