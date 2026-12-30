"""Finance tests: bank reconciliation and expense claims."""

from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.accounting import services as accounting
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError
from apps.finance import services
from apps.finance.models import BankAccount, ExpenseClaim


class FinanceTests(TestCase):
    """Finance service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Finance Co")
        provision_company(self.company)
        self.bank_account = BankAccount.all_objects.create(company=self.company, name="Operating", bank_name="City Bank", account_number="0011223344")

    def test_reconciliation_matches_ledger(self):
        accounting.create_journal(self.company, date(2026, 1, 5), "Deposit", [{"account": accounting.get_account(self.company, "1010"), "debit": 1000}, {"account": accounting.get_account(self.company, "3000"), "credit": 1000}])
        reconciliation = services.reconcile_bank_account(self.bank_account, date(2026, 1, 31), Decimal("1000.00"))
        self.assertEqual(reconciliation.book_balance, Decimal("1000.00"))
        self.assertEqual(reconciliation.difference, Decimal("0.00"))
        self.assertEqual(reconciliation.status, "reconciled")
        mismatch = services.reconcile_bank_account(self.bank_account, date(2026, 1, 31), Decimal("950.00"))
        self.assertEqual(mismatch.difference, Decimal("-50.00"))
        self.assertEqual(mismatch.status, "open")

    def test_expense_claim_approval_posts_journal(self):
        claim = ExpenseClaim.all_objects.create(company=self.company, title="Taxi to client", category="travel", amount=Decimal("45.50"), expense_date=date(2026, 1, 10))
        services.approve_expense_claim(claim)
        claim.refresh_from_db()
        self.assertEqual(claim.status, "approved")
        self.assertTrue(claim.journal_entry.is_balanced)
        pnl = accounting.profit_and_loss(self.company)
        self.assertEqual(pnl["total_expense"], Decimal("45.50"))
        services.pay_expense_claim(claim)
        claim.refresh_from_db()
        self.assertEqual(claim.status, "paid")

    def test_rejected_claim_cannot_be_approved(self):
        claim = ExpenseClaim.all_objects.create(company=self.company, title="Hotel", category="travel", amount=Decimal("200.00"))
        services.reject_expense_claim(claim)
        with self.assertRaises(BusinessRuleError):
            services.approve_expense_claim(claim)
