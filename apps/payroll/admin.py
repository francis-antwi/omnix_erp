"""Admin configuration for payroll models."""

from django.contrib import admin

from .models import Bonus, OvertimeRecord, Payslip, PayslipLine, SalaryStructure, TaxBracket


class PayslipLineInline(admin.TabularInline):
    model = PayslipLine
    extra = 0
    readonly_fields = ("company",)


@admin.register(Payslip)
class PayslipAdmin(admin.ModelAdmin):
    list_display = ("number", "employee", "period_start", "period_end", "gross_salary", "net_salary", "status")
    list_filter = ("status", "company")
    search_fields = ("number", "employee__first_name", "employee__last_name")
    inlines = [PayslipLineInline]


class GenericPayrollAdmin(admin.ModelAdmin):
    list_per_page = 25
    list_filter = ("company",)


for _model in [SalaryStructure, TaxBracket, Bonus, OvertimeRecord, PayslipLine]:
    admin.site.register(_model, GenericPayrollAdmin)
