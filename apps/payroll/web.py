"""Web URLs and module registry for payroll."""

from django.http import HttpResponse
from django.shortcuts import render
from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.permissions import require_perm
from apps.core.registry import Module, register_modules

from .models import Bonus, OvertimeRecord, Payslip, SalaryStructure, TaxBracket
from .services import generate_bank_transfer_file

app_name = "payroll"


def _m(slug, model, label, icon):
    return Module(app_label="payroll", slug=slug, model=model, label=label, icon=icon, description=f"Manage {label.lower()} records.")


MODULES = register_modules(
    [
        Module(app_label="payroll", slug="payslips", model=Payslip, label="Payslip", icon="bi-receipt", read_only=True, columns=[("number", "Number"), ("employee", "Employee"), ("period_start", "From"), ("period_end", "To"), ("gross_salary", "Gross"), ("net_salary", "Net"), ("status", "Status")], search_fields=["number", "employee__first_name", "employee__last_name"], description="Generated payslips (create via API generate action)."),
        _m("salary-structures", SalaryStructure, "Salary Structure", "bi-cash-stack"),
        _m("tax-brackets", TaxBracket, "Tax Bracket", "bi-percent"),
        _m("bonuses", Bonus, "Bonus", "bi-gift"),
        _m("overtime", OvertimeRecord, "Overtime Record", "bi-clock"),
    ]
)


@require_perm("payroll.view")
def bank_transfer_file(request):
    """Download the bank transfer CSV for the active company."""
    content = generate_bank_transfer_file(request.company) if request.company else ""
    response = HttpResponse(content, content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="bank-transfer-file.csv"'
    return response


@require_perm("payroll.view")
def payslip_print(request, pk):
    """Printable payslip view."""
    slip = Payslip.objects.filter(pk=pk).select_related("employee").prefetch_related("lines").first()
    return render(request, "payroll/payslip_print.html", {"payslip": slip})


urlpatterns = crud_urlpatterns(MODULES) + [
    path("bank-transfer-file/", bank_transfer_file, name="bank_transfer_file"),
    path("print/<int:pk>/", payslip_print, name="payslip_print"),
]
