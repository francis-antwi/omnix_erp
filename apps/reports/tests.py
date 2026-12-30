"""Report tests: export formats, module exports and scheduled email delivery."""


from django.core import mail
from django.test import TestCase

from apps.company.models import Company
from apps.company.services import provision_company
from apps.reports import services
from apps.reports.models import ReportSchedule


class ReportTests(TestCase):
    """Report export behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Reports Co")
        provision_company(self.company)

    def test_export_formats(self):
        csv_response = services.export_report(self.company, "trial_balance", "csv")
        self.assertEqual(csv_response["Content-Type"], "text/csv")
        self.assertIn('filename="trial_balance-', csv_response["Content-Disposition"])
        self.assertIn(b"Code,Account,Type,Debit,Credit", csv_response.content)

        xlsx_response = services.export_report(self.company, "inventory_valuation", "excel")
        self.assertEqual(xlsx_response["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertTrue(xlsx_response.content.startswith(b"PK"))

        pdf_response = services.export_report(self.company, "sales_summary", "pdf")
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")
        self.assertTrue(pdf_response.content.startswith(b"%PDF"))

    def test_unknown_report_and_format(self):
        from apps.core.exceptions import BusinessRuleError

        with self.assertRaises(BusinessRuleError):
            services.export_report(self.company, "nope", "csv")
        with self.assertRaises(BusinessRuleError):
            services.export_report(self.company, "trial_balance", "docx")

    def test_module_export_uses_registered_columns(self):
        from apps.customers.models import Customer

        Customer.all_objects.create(company=self.company, name="Alpha Buyer")
        module = services.find_module("customers", "customers")
        response = services.export_module(self.company, module, "csv")
        self.assertIn(b"Alpha Buyer", response.content)

    def test_run_schedule_emails_attachment(self):
        schedule = ReportSchedule.all_objects.create(
            company=self.company,
            name="Weekly trial balance",
            report_type="trial_balance",
            fmt="pdf",
            frequency="weekly",
            recipients="boss@reports.test, cfo@reports.test",
        )
        services.run_schedule(schedule, force=True)
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["boss@reports.test", "cfo@reports.test"])
        self.assertEqual(len(email.attachments), 1)
        self.assertTrue(email.attachments[0][0].endswith(".pdf"))
        schedule.refresh_from_db()
        self.assertIsNotNone(schedule.last_run)
        self.assertIsNotNone(schedule.next_run)

    def test_due_schedule_task(self):
        from apps.reports.tasks import run_due_schedules

        schedule = ReportSchedule.all_objects.create(company=self.company, name="Daily P&L", report_type="payroll_summary", fmt="csv", frequency="daily", recipients="hr@reports.test")
        processed = run_due_schedules()
        self.assertEqual(processed, 1)
        self.assertEqual(len(mail.outbox), 1)
        schedule.refresh_from_db()
        self.assertGreater(schedule.next_run, schedule.last_run)
