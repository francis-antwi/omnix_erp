"""Payroll tests: calculation, progressive tax, journals and loans."""

from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.accounting import services as accounting
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError
from apps.hr.models import Employee, EmployeeLoan
from apps.payroll import services
from apps.payroll.models import Payslip, SalaryStructure, TaxBracket


class PayrollTests(TestCase):
    """Payslip generation and posting."""

    def setUp(self):
        self.company = Company.objects.create(name="Payroll Co", currency="USD")
        provision_company(self.company)
        self.employee = Employee.all_objects.create(company=self.company, first_name="Grace", last_name="Hopper", basic_salary=Decimal("4000"), bank_name="First Bank", bank_account="123456")
        SalaryStructure.all_objects.create(
            company=self.company,
            name="Default",
            basic_salary=Decimal("4000"),
            house_allowance=Decimal("500"),
            transport_allowance=Decimal("250"),
            tax_rate=Decimal("10"),
            pension_rate=Decimal("5"),
        )

    def test_generate_payslip_calculations(self):
        slip = services.generate_payslip(self.employee, date(2026, 1, 1), date(2026, 1, 31), overtime=Decimal("100"), bonus=Decimal("300"))
        self.assertEqual(slip.gross_salary, Decimal("5150.00"))
        self.assertEqual(slip.tax, Decimal("515.00"))
        self.assertEqual(slip.pension, Decimal("200.00"))
        self.assertEqual(slip.net_salary, Decimal("4435.00"))
        self.assertTrue(slip.number.startswith("PAY-"))
        self.assertGreaterEqual(slip.lines.count(), 4)

    def test_progressive_tax_brackets(self):
        TaxBracket.all_objects.create(company=self.company, name="Low", min_income=0, max_income=3000, rate=5)
        TaxBracket.all_objects.create(company=self.company, name="High", min_income=3000, max_income=None, rate=15)
        slip = services.generate_payslip(self.employee, date(2026, 2, 1), date(2026, 2, 28), bonus=Decimal("750"))
        # taxable = 4000 + 750 + 750 = 5500 -> 3000*5% + 2500*15% = 150 + 375 = 525
        self.assertEqual(slip.tax, Decimal("525.00"))

    def test_approve_and_mark_paid_post_balanced_journals(self):
        slip = services.generate_payslip(self.employee, date(2026, 3, 1), date(2026, 3, 31))
        services.approve_payslip(slip)
        slip.refresh_from_db()
        self.assertEqual(slip.status, "approved")
        self.assertIsNotNone(slip.journal_entry)
        self.assertTrue(slip.journal_entry.is_balanced)
        services.mark_payslip_paid(slip)
        slip.refresh_from_db()
        self.assertEqual(slip.status, "paid")
        self.assertEqual(Payslip.all_objects.filter(company=self.company, status="paid").count(), 1)

    def test_loan_deduction_reduces_balance(self):
        loan = EmployeeLoan.all_objects.create(company=self.company, employee=self.employee, amount=Decimal("1000"), monthly_installment=Decimal("400"), start_date=date(2026, 1, 1))
        slip = services.generate_payslip(self.employee, date(2026, 4, 1), date(2026, 4, 30))
        self.assertEqual(slip.loan_deduction, Decimal("400.00"))
        services.approve_payslip(slip)
        loan.refresh_from_db()
        self.assertEqual(loan.balance, Decimal("600.00"))
        self.assertEqual(loan.status, "active")

    def test_invalid_period_raises(self):
        with self.assertRaises(BusinessRuleError):
            services.generate_payslip(self.employee, date(2026, 5, 31), date(2026, 5, 1))

    def test_bank_transfer_file(self):
        slip = services.generate_payslip(self.employee, date(2026, 6, 1), date(2026, 6, 30), pay_date=date(2026, 6, 30))
        services.approve_payslip(slip)
        content = services.generate_bank_transfer_file(self.company, date(2026, 6, 30))
        self.assertIn("First Bank", content)
        self.assertIn("123456", content)
        self.assertIn(slip.number, content)

    def test_trial_balance_after_payroll(self):
        slip = services.generate_payslip(self.employee, date(2026, 7, 1), date(2026, 7, 31))
        services.approve_payslip(slip)
        tb = accounting.trial_balance(self.company)
        self.assertTrue(tb["balanced"])
