"""CRM tests: lead conversion, opportunity closing, pipeline and tracking."""

from decimal import Decimal

from django.test import Client, TestCase

from apps.company.models import Company
from apps.crm import services
from apps.crm.models import EmailTracking, Lead, Opportunity
from apps.customers.models import Customer


class CrmTests(TestCase):
    """CRM service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="CRM Co")
        self.lead = Lead.all_objects.create(company=self.company, name="Jane Prospect", company_name="Prospect LLC", email="jane@prospect.test", estimated_value=Decimal("5000"))

    def test_convert_lead_creates_customer_and_opportunity(self):
        opportunity = services.convert_lead(self.lead)
        self.lead.refresh_from_db()
        self.assertEqual(self.lead.status, "qualified")
        self.assertIsInstance(opportunity, Opportunity)
        self.assertEqual(opportunity.amount, Decimal("5000"))
        self.assertTrue(Customer.all_objects.filter(company=self.company, name="Prospect LLC").exists())

    def test_win_and_lose(self):
        opportunity = services.convert_lead(self.lead)
        services.win_opportunity(opportunity)
        opportunity.refresh_from_db()
        self.assertEqual(opportunity.stage, "closed_won")
        self.assertEqual(opportunity.probability, 100)
        self.lead.refresh_from_db()
        self.assertEqual(self.lead.status, "won")
        from apps.core.exceptions import BusinessRuleError

        with self.assertRaises(BusinessRuleError):
            services.lose_opportunity(opportunity)

    def test_pipeline_summary(self):
        opportunity = services.convert_lead(self.lead)
        services.win_opportunity(opportunity)
        summary = services.pipeline_summary(self.company)
        self.assertEqual(summary["won_value"], Decimal("5000"))

    def test_email_tracking_pixel(self):
        tracking = EmailTracking.all_objects.create(company=self.company, recipient_email="x@y.test", subject="Hello")
        response = Client().get(f"/crm/track/{tracking.token}.gif")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/gif")
        tracking.refresh_from_db()
        self.assertEqual(tracking.opens_count, 1)
        self.assertIsNotNone(tracking.opened_at)
