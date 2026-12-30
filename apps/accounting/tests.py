"""Accounting tests: double-entry enforcement and financial statements."""

from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.accounting import services
from apps.accounting.models import Account, JournalEntry
from apps.company.models import Company
from apps.company.services import provision_company
from apps.core.exceptions import BusinessRuleError, UnbalancedJournalError


class AccountingTests(TestCase):
    """Double-entry ledger behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Ledger Co")
        provision_company(self.company)

    def _journal(self, lines, post=True, date_=date(2026, 1, 15)):
        return services.create_journal(self.company, date_, "Test entry", lines, post=post)

    def test_unbalanced_journal_rejected(self):
        with self.assertRaises(UnbalancedJournalError):
            self._journal(
                [
                    {"account": services.get_account(self.company, "1000"), "debit": 100},
                    {"account": services.get_account(self.company, "4000"), "credit": 90},
                ]
            )
        self.assertEqual(JournalEntry.all_objects.filter(company=self.company).count(), 0)

    def test_balanced_journal_posted(self):
        entry = self._journal(
            [
                {"account": services.get_account(self.company, "1010"), "debit": 500},
                {"account": services.get_account(self.company, "3000"), "credit": 500},
            ]
        )
        self.assertEqual(entry.status, "posted")
        self.assertTrue(entry.is_balanced)
        self.assertTrue(entry.number.startswith("JE-"))

    def test_draft_cannot_be_posted_twice(self):
        entry = self._journal(
            [
                {"account": services.get_account(self.company, "1000"), "debit": 10},
                {"account": services.get_account(self.company, "4000"), "credit": 10},
            ]
        )
        with self.assertRaises(BusinessRuleError):
            services.post_journal(entry)

    def test_negative_amount_rejected(self):
        with self.assertRaises(BusinessRuleError):
            self._journal(
                [
                    {"account": services.get_account(self.company, "1000"), "debit": -5},
                    {"account": services.get_account(self.company, "4000"), "credit": -5},
                ]
            )

    def test_trial_balance_and_statements(self):
        # Owner investment 10,000; sale 2,000 cash with 1,200 cost; rent 300.
        self._journal([{"account": services.get_account(self.company, "1010"), "debit": 10000}, {"account": services.get_account(self.company, "3000"), "credit": 10000}], date_=date(2026, 1, 1))
        self._journal([{"account": services.get_account(self.company, "1010"), "debit": 2000}, {"account": services.get_account(self.company, "4000"), "credit": 2000}], date_=date(2026, 1, 10))
        self._journal([{"account": services.get_account(self.company, "5000"), "debit": 1200}, {"account": services.get_account(self.company, "1000"), "credit": 1200}], date_=date(2026, 1, 10))
        self._journal([{"account": services.get_account(self.company, "5200"), "debit": 300}, {"account": services.get_account(self.company, "1010"), "credit": 300}], date_=date(2026, 1, 12))

        tb = services.trial_balance(self.company, date(2026, 1, 31))
        self.assertTrue(tb["balanced"])
        self.assertEqual(tb["total_debit"], tb["total_credit"])

        pnl = services.profit_and_loss(self.company, date(2026, 1, 1), date(2026, 1, 31))
        self.assertEqual(pnl["total_income"], Decimal("2000.00"))
        self.assertEqual(pnl["total_expense"], Decimal("1500.00"))
        self.assertEqual(pnl["net_profit"], Decimal("500.00"))

        bs = services.balance_sheet(self.company, date(2026, 1, 31))
        self.assertTrue(bs["balanced"])
        self.assertEqual(bs["total_assets"], Decimal("10500.00"))
        self.assertEqual(bs["retained_earnings"], Decimal("500.00"))
        self.assertEqual(bs["total_equity"], Decimal("10500.00"))

        cf = services.cash_flow(self.company, date(2026, 1, 1), date(2026, 1, 31))
        self.assertEqual(cf["opening"] + cf["net_change"], cf["closing"])

    def test_general_ledger_running_balance(self):
        bank = services.get_account(self.company, "1010")
        self._journal([{"account": bank, "debit": 1000}, {"account": services.get_account(self.company, "3000"), "credit": 1000}], date_=date(2026, 2, 1))
        self._journal([{"account": bank, "credit": 250}, {"account": services.get_account(self.company, "5200"), "debit": 250}], date_=date(2026, 2, 2))
        ledger = services.general_ledger(bank)
        self.assertEqual([row["balance"] for row in ledger["rows"]], [Decimal("1000.00"), Decimal("750.00")])
        self.assertEqual(ledger["closing"], Decimal("750.00"))

    def test_seed_chart_idempotent(self):
        count = Account.all_objects.filter(company=self.company).count()
        services.seed_chart_of_accounts(self.company)
        self.assertEqual(Account.all_objects.filter(company=self.company).count(), count)
