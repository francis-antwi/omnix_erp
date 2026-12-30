"""Visitor tests: registration, host notification, QR and check-in/out."""

from django.test import TestCase

from apps.company.models import Company
from apps.core.exceptions import BusinessRuleError
from apps.notifications.models import Notification
from apps.visitors import services
from apps.visitors.models import Visitor


class VisitorTests(TestCase):
    """Visitor service behaviour."""

    def setUp(self):
        from apps.accounts.models import User

        self.company = Company.objects.create(name="Visitors Co")
        self.host = User.objects.create_user(email="host@visitors.test", password="Str0ngPass!234", first_name="Host", company=self.company)
        self.visitor = Visitor.all_objects.create(company=self.company, full_name="Guest Person", phone="555-0100")

    def test_register_visit_notifies_host(self):
        visit = services.register_visit(self.company, self.visitor, "Meeting", host=self.host)
        self.assertEqual(visit.status, "registered")
        self.assertTrue(visit.host_notified)
        self.assertTrue(Notification.all_objects.filter(company=self.company, recipient=self.host, category="visitors").exists())
        self.assertTrue(services.visit_qr_data_uri(visit).startswith("data:image/png;base64,"))

    def test_check_in_and_out(self):
        visit = services.register_visit(self.company, self.visitor, "Interview")
        with self.assertRaises(BusinessRuleError):
            services.check_out_visit(visit)
        services.check_in_visit(visit)
        visit.refresh_from_db()
        self.assertEqual(visit.status, "checked_in")
        self.assertIsNotNone(visit.check_in)
        services.check_out_visit(visit)
        visit.refresh_from_db()
        self.assertEqual(visit.status, "checked_out")
        self.assertIsNotNone(visit.check_out)
        with self.assertRaises(BusinessRuleError):
            services.check_in_visit(visit)

    def test_blank_purpose_rejected(self):
        with self.assertRaises(BusinessRuleError):
            services.register_visit(self.company, self.visitor, "  ")
