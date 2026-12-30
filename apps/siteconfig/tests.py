"""Site configuration tests."""

from django.test import TestCase

from apps.company.models import Company
from apps.siteconfig.models import SiteSetting


class SiteSettingTests(TestCase):
    """Site settings are scoped to the company."""

    def test_settings_str(self):
        company = Company.objects.create(name="Settings Co")
        setting = SiteSetting.objects.create(company=company, site_name="Portal")
        self.assertEqual(str(setting), "Settings for Settings Co")
        self.assertEqual(setting.default_theme, "dark")
