"""Audit logging tests."""

from django.test import RequestFactory, TestCase

from apps.accounts.models import User
from apps.audit.models import ActivityLog
from apps.audit.services import log_activity
from apps.company.models import Company


class AuditTests(TestCase):
    """Activity logging basics."""

    def test_log_activity(self):
        company = Company.objects.create(name="Audit Co")
        user = User.objects.create_user(email="auditor@audit.test", password="Str0ngPass!234", first_name="Aud", company=company)
        request = RequestFactory().post("/sales/invoices/new/", REMOTE_ADDR="10.0.0.5")
        log = log_activity(user, company, "create", request=request, object_repr="Invoice INV-00001")
        self.assertEqual(log.action, "create")
        self.assertEqual(log.ip_address, "10.0.0.5")
        self.assertEqual(ActivityLog.objects.filter(company=company).count(), 1)

    def test_log_activity_never_raises(self):
        result = log_activity(None, None, "other")
        self.assertIsNone(result) if not ActivityLog.all_objects.exists() else self.assertIsNotNone(result)
