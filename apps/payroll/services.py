"""Payroll services: payslip calculation, approval postings, payments and bank files."""

import csv
import io
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.accounting import services as accounting
from apps.core.exceptions import BusinessRuleError
from apps.core.utils import next_number
from apps.hr.models import EmployeeLoan

from .models import Payslip, PayslipLine, SalaryStructure, TaxBracket

TWO = Decimal("0.01")


def q(value) -> Decimal:
    """Round a money value to two decimal places."""
    return Decimal(value or 0).quantize(TWO, rounding=ROUND_HALF_UP)


def compute_progressive_tax(company, taxable: Decimal) -> Decimal | None:
    """Compute progressive monthly income tax from TaxBracket rows, or None when no brackets exist."""
    brackets = list(TaxBracket.all_objects.filter(company=company).order_by("min_income"))
    if not brackets:
        return None
    tax = Decimal("0")
    for bracket in brackets:
        if taxable <= bracket.min_income:
            continue
        upper = taxable if bracket.max_income is None else min(taxable, bracket.max_income)
        slice_amount = upper - bracket.min_income
        if slice_amount > 0:
            tax += slice_amount * Decimal(bracket.rate or 0) / Decimal("100")
    return q(tax)


def pick_salary_structure(employee) -> SalaryStructure | None:
    """Return the employee's active structure, falling back to the company default."""
    qs = SalaryStructure.all_objects.filter(company=employee.company, is_active=True)
    return qs.filter(employee=employee).first() or qs.filter(employee__isnull=True).first()


@transaction.atomic
def generate_payslip(employee, period_start, period_end, user=None, overtime=Decimal("0"), bonus=Decimal("0"), loan_deduction=None, pay_date=None, notes="") -> Payslip:
    """Calculate and store a draft payslip (with lines) for one employee and period."""
    if period_end < period_start:
        raise BusinessRuleError("Period end cannot be before period start.")
    company = employee.company
    structure = pick_salary_structure(employee)
    basic = q(structure.basic_salary if structure else employee.basic_salary)
    allowances = q(structure.total_allowances if structure else Decimal("0"))
    tax_rate = Decimal(structure.tax_rate) if structure else Decimal("0")
    pension_rate = Decimal(structure.pension_rate) if structure else Decimal("0")
    other_deductions = q(structure.other_deductions if structure else Decimal("0"))
    overtime = q(overtime)
    bonus = q(bonus)
    gross = q(basic + allowances + overtime + bonus)
    if gross <= 0:
        raise BusinessRuleError("Gross salary must be greater than zero.")

    loan = None
    if loan_deduction is None:
        loan = EmployeeLoan.all_objects.filter(company=company, employee=employee, status="active", balance__gt=0).order_by("start_date").first()
        loan_deduction = min(Decimal(loan.monthly_installment), Decimal(loan.balance)) if loan else Decimal("0")
    loan_deduction = q(loan_deduction)

    bracket_tax = compute_progressive_tax(company, gross)
    tax = bracket_tax if bracket_tax is not None else q(gross * tax_rate / Decimal("100"))
    pension = q(basic * pension_rate / Decimal("100"))
    total_deductions = q(tax + pension + loan_deduction + other_deductions)
    net = q(gross - total_deductions)
    if net < 0:
        raise BusinessRuleError("Deductions exceed gross salary. Check the salary structure or loan installment.")

    payslip = Payslip.all_objects.create(
        company=company,
        employee=employee,
        structure=structure,
        number=next_number(Payslip, "number", "PAY-", company),
        period_start=period_start,
        period_end=period_end,
        pay_date=pay_date,
        basic_salary=basic,
        allowances=allowances,
        overtime=overtime,
        bonus=bonus,
        gross_salary=gross,
        tax=tax,
        pension=pension,
        loan_deduction=loan_deduction,
        other_deductions=other_deductions,
        total_deductions=total_deductions,
        net_salary=net,
        status="draft",
        notes=notes,
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    lines = [("Basic salary", "earning", basic)]
    if allowances:
        lines.append(("Allowances", "earning", allowances))
    if overtime:
        lines.append(("Overtime", "earning", overtime))
    if bonus:
        lines.append(("Bonus", "earning", bonus))
    for label, amount in [("Income tax", tax), ("Pension", pension), ("Loan repayment", loan_deduction), ("Other deductions", other_deductions)]:
        if amount:
            lines.append((label, "deduction", amount))
    for name, category, amount in lines:
        PayslipLine.all_objects.create(company=company, payslip=payslip, name=name, category=category, amount=amount)
    return payslip


@transaction.atomic
def approve_payslip(payslip: Payslip, user=None) -> Payslip:
    """Approve a draft payslip, post the salary journal and reduce any active loan."""
    if payslip.status != "draft":
        raise BusinessRuleError(f"Only draft payslips can be approved (current status: {payslip.status}).")
    company = payslip.company
    lines = [
        {"account": accounting.get_account(company, "5100"), "debit": payslip.gross_salary, "credit": Decimal("0"), "description": f"Gross salary {payslip.employee.full_name}"},
        {"account": accounting.get_account(company, "2200"), "debit": Decimal("0"), "credit": payslip.net_salary, "description": "Net salary payable"},
    ]
    if payslip.tax > 0:
        lines.append({"account": accounting.get_account(company, "2100"), "debit": Decimal("0"), "credit": payslip.tax, "description": "Income tax withheld"})
    if payslip.loan_deduction > 0:
        lines.append({"account": accounting.get_account(company, "1150"), "debit": Decimal("0"), "credit": payslip.loan_deduction, "description": "Employee loan repayment"})
    statutory = payslip.pension + payslip.other_deductions
    if statutory > 0:
        lines.append({"account": accounting.get_account(company, "2300"), "debit": Decimal("0"), "credit": statutory, "description": "Pension and other deductions"})
    entry = accounting.create_journal(
        company=company,
        date_=payslip.pay_date or payslip.period_end,
        description=f"Payroll {payslip.number} - {payslip.employee.full_name}",
        lines=lines,
        reference=payslip.number,
        source="payroll",
        user=user,
        post=True,
    )
    payslip.journal_entry = entry
    payslip.status = "approved"
    payslip.save(update_fields=["journal_entry", "status", "updated_at"])

    if payslip.loan_deduction > 0:
        loan = EmployeeLoan.all_objects.filter(company=company, employee=payslip.employee, status="active", balance__gt=0).order_by("start_date").first()
        if loan is not None:
            loan.balance = max(Decimal("0"), Decimal(loan.balance) - Decimal(payslip.loan_deduction))
            if loan.balance == 0:
                loan.status = "closed"
            loan.save(update_fields=["balance", "status", "updated_at"])
    return payslip


@transaction.atomic
def mark_payslip_paid(payslip: Payslip, user=None) -> Payslip:
    """Mark an approved payslip as paid and post the bank payment journal."""
    if payslip.status != "approved":
        raise BusinessRuleError(f"Only approved payslips can be marked paid (current status: {payslip.status}).")
    company = payslip.company
    accounting.create_journal(
        company=company,
        date_=timezone.localdate(),
        description=f"Salary payment {payslip.number}",
        lines=[
            {"account": accounting.get_account(company, "2200"), "debit": payslip.net_salary, "credit": Decimal("0"), "description": "Settle net salary"},
            {"account": accounting.get_account(company, "1010"), "debit": Decimal("0"), "credit": payslip.net_salary, "description": "Bank payment"},
        ],
        reference=payslip.number,
        source="payroll",
        user=user,
        post=True,
    )
    payslip.status = "paid"
    payslip.paid_at = timezone.now()
    payslip.save(update_fields=["status", "paid_at", "updated_at"])
    return payslip


def payroll_summary(company, start=None, end=None) -> dict:
    """Aggregate payslip totals for a company and optional period."""
    qs = Payslip.all_objects.filter(company=company).exclude(status="cancelled")
    if start:
        qs = qs.filter(period_start__gte=start)
    if end:
        qs = qs.filter(period_end__lte=end)
    totals = {"count": qs.count(), "gross": Decimal("0"), "tax": Decimal("0"), "deductions": Decimal("0"), "net": Decimal("0")}
    for row in qs.values("gross_salary", "tax", "total_deductions", "net_salary"):
        totals["gross"] += row["gross_salary"]
        totals["tax"] += row["tax"]
        totals["deductions"] += row["total_deductions"]
        totals["net"] += row["net_salary"]
    return {k: (str(q(v)) if isinstance(v, Decimal) else v) for k, v in totals.items()}


def generate_bank_transfer_file(company, pay_date=None) -> str:
    """Build a CSV bank transfer file for approved/paid payslips."""
    qs = Payslip.all_objects.filter(company=company, status__in=["approved", "paid"]).select_related("employee").order_by("employee__employee_number")
    if pay_date:
        qs = qs.filter(pay_date=pay_date)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Employee Number", "Employee Name", "Bank Name", "Bank Account", "Amount", "Currency", "Reference"])
    for slip in qs:
        emp = slip.employee
        writer.writerow([emp.employee_number, emp.full_name, emp.bank_name, emp.bank_account, f"{slip.net_salary:.2f}", company.currency, slip.number])
    return buffer.getvalue()
