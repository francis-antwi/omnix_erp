"""Company service tests."""

from django.test import TestCase

from apps.company.models import Branch, Company, FiscalYear
from apps.company.services import provision_company


class ProvisionCompanyTests(TestCase):
    """Provisioning creates the required baseline records."""

    def test_provision_company_creates_baseline(self):
        company = Company.objects.create(name="Acme Ltd", email="hello@acme.test")
        provision_company(company)
        self.assertTrue(Branch.all_objects.filter(company=company, is_head_office=True).exists())
        self.assertEqual(FiscalYear.all_objects.filter(company=company).count(), 1)
        from apps.accounting.models import Account
        from apps.siteconfig.models import SiteSetting

        self.assertTrue(Account.all_objects.filter(company=company).count() >= 20)
        self.assertTrue(SiteSetting.all_objects.filter(company=company).exists())

    def test_slug_generated_unique(self):
        first = Company.objects.create(name="Same Name")
        second = Company.objects.create(name="Same Name")
        self.assertEqual(first.slug, "same-name")
        self.assertEqual(second.slug, "same-name-2")
